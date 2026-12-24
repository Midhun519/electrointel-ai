from pathlib import Path
from uuid import uuid4
import fitz
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
import json
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import sqlite3
import re
import os
import logging
from contextlib import closing

app = FastAPI(title="ElectroIntel AI", version="0.1.0")
from .engineering import router as engineering_router
app.include_router(engineering_router)
from .circuits import router as circuits_router
app.include_router(circuits_router)
logger = logging.getLogger("electrointel")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["*"], allow_headers=["*"])
IS_SERVERLESS = bool(os.getenv("VERCEL"))
STORE = (Path("/tmp/electrointel/datasheets") if IS_SERVERLESS else Path(__file__).resolve().parent.parent / "data" / "datasheets")
STORE.mkdir(parents=True, exist_ok=True)
DB = STORE.parent / "electrointel.sqlite3"

def connect():
    database_url = os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")
    if database_url:
        import psycopg
        from psycopg.rows import dict_row
        return psycopg.connect(database_url, row_factory=dict_row)
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    return db

def execute(db, statement, params=()):
    if isinstance(db, sqlite3.Connection):
        return db.execute(statement, params)
    return db.execute(statement.replace("?", "%s"), params)

def executemany(db, statement, rows):
    if isinstance(db, sqlite3.Connection):
        return db.executemany(statement, rows)
    # psycopg connections expose execute(), while executemany() belongs to
    # cursors. Keep this helper portable by issuing each parameterized insert
    # through the connection; the surrounding context commits them together.
    for row in rows:
        db.execute(statement.replace("?", "%s"), row)

def initialize_database():
    with connect() as db:
        if isinstance(db, sqlite3.Connection):
            db.executescript("""
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, filename TEXT NOT NULL,
                page_count INTEGER NOT NULL, text_pages INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS document_pages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                page_number INTEGER NOT NULL, text TEXT NOT NULL,
                UNIQUE(document_id, page_number)
            );
            CREATE INDEX IF NOT EXISTS ix_document_pages_document ON document_pages(document_id, page_number);
            """)
        else:
            db.execute("CREATE TABLE IF NOT EXISTS documents (id TEXT PRIMARY KEY, name TEXT NOT NULL, filename TEXT NOT NULL, page_count INTEGER NOT NULL, text_pages INTEGER NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP)")
            db.execute("CREATE TABLE IF NOT EXISTS document_pages (id BIGSERIAL PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE, page_number INTEGER NOT NULL, text TEXT NOT NULL, UNIQUE(document_id, page_number))")
            db.execute("CREATE INDEX IF NOT EXISTS ix_document_pages_document ON document_pages(document_id, page_number)")
        execute(db, "CREATE TABLE IF NOT EXISTS document_table_specs (document_id TEXT PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE, payload TEXT NOT NULL)")
        execute(db, "CREATE TABLE IF NOT EXISTS engineering_projects (id TEXT PRIMARY KEY, title TEXT NOT NULL, payload TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP)")
        execute(db, "CREATE TABLE IF NOT EXISTS component_catalog (id TEXT PRIMARY KEY, name TEXT NOT NULL, payload TEXT NOT NULL)")
        execute(db, "CREATE TABLE IF NOT EXISTS agent_runs (id TEXT PRIMARY KEY, tool TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP)")

initialize_database()

class Question(BaseModel):
    question: str = Field(min_length=2, max_length=1000)

class MosfetInput(BaseModel):
    current_a: float = Field(gt=0)
    rds_on_ohm: float = Field(gt=0)
    switching_frequency_hz: float = Field(default=0, ge=0)
    gate_charge_c: float = Field(default=0, ge=0)
    gate_voltage_v: float = Field(default=0, ge=0)

STOP_WORDS = {"what", "which", "does", "this", "that", "with", "from", "have", "has", "for", "the", "and", "are", "is", "can", "value", "give", "tell", "about", "on", "at"}
ALIASES = {
    "vds": {"drain-source voltage", "drain source voltage", "breakdown voltage"},
    "id": {"drain current", "continuous drain current"},
    "rds": {"on resistance", "drain-source on resistance", "drain source on resistance"},
    "vgs": {"gate-source voltage", "gate source voltage"},
    "vth": {"threshold voltage", "gate threshold voltage"},
    "qg": {"gate charge", "total gate charge"},
    "rth": {"thermal resistance", "junction to ambient", "junction-to-ambient"},
}

def query_terms(question: str) -> list[str]:
    normalized = re.sub(r"[^a-z0-9]+", " ", question.lower())
    terms = [word for word in normalized.split() if len(word) > 1 and word not in STOP_WORDS]
    if re.search(r"\bhow fast\b", question, re.I):
        terms.extend(["frequency", "clock", "MHz".lower()])
    if "gate voltage" in question.lower():
        terms.append("vgs")
    if {"sram", "flash", "memory"}.intersection(terms) and {"size", "capacity", "much"}.intersection(terms):
        terms.extend(["memory", "kbytes", "kb", "size"])
    if {"clock", "speed", "frequency"}.intersection(terms):
        terms.extend(["clock", "speed", "frequency"])
    if {"cpu", "core", "processor"}.intersection(terms):
        terms.extend(["cpu", "core", "processor"])
    for acronym, phrases in ALIASES.items():
        if acronym in terms or any(phrase in question.lower() for phrase in phrases):
            terms.extend([acronym, *[word for phrase in phrases for word in phrase.split() if word not in STOP_WORDS]])
    return list(dict.fromkeys(terms))

SPEC_QUERY = re.compile(r"\b(max(?:imum)?|min(?:imum)?|rating|rated|current|voltage|resistance|charge|package|value|frequency|speed|capacity|memory)\b", re.I)
GRAPH_CONTEXT = re.compile(r"\b(figure|graph|plot|characteristic|vs\.?|versus)\b", re.I)
NUMBER = re.compile(r"(?<![a-z0-9])\d+(?:\.\d+)?(?![a-z0-9])", re.I)
ACRONYMS = {"vds", "id", "rds", "vgs", "vth", "qg", "rth"}
PACKAGE_QUERY = re.compile(r"\b(package|packaging|footprint)\b", re.I)
PACKAGE_STYLE = re.compile(r"\b(qfn|son|soic|tssop|vssop|pdip|lqfp|ufqfpn|bga|dfn|sot)\s*[-]?\s*\d", re.I)
COUNT_QUERY = re.compile(r"\b(how many|number of|count|quantity)\b", re.I)
CPU_QUERY_TERMS = {"cpu", "core", "processor"}

def score_evidence_anchor(anchor: str, context: str, terms: list[str], question: str) -> float:
    anchor_lower = anchor.lower()
    context_lower = context.lower()
    score = 0.0
    for term in terms:
        pattern = r"\b" + re.escape(term) + r"\b"
        if re.search(pattern, anchor_lower):
            score += 3.0 if term in ACRONYMS else 1.5
        elif re.search(pattern, context_lower):
            score += 0.35 if term in ACRONYMS else 0.3

    # Datasheet specification rows often place the value beside a label on a
    # neighboring extracted line. Reward those rows for rating questions.
    if SPEC_QUERY.search(question):
        if NUMBER.search(anchor):
            score += 2.5
        elif NUMBER.search(context):
            score += 0.5
        direct_parameter = any(
            acronym in terms and re.search(r"\b" + acronym + r"\b", context_lower)
            for acronym in ACRONYMS
        )
        graph_marker = GRAPH_CONTEXT.search(context) or re.search(r"\bD\d{3,}\b", context)
        if NUMBER.search(context) and direct_parameter and "=" not in context and not graph_marker:
            # A label/value row such as "VDS Drain-to-Source Voltage 60" is
            # stronger evidence for a rating than an operating-point row.
            # PyMuPDF can split the label and value across adjacent lines.
            score += 25.0

    if re.search(r"\bhow fast\b", question, re.I) and re.search(r"\b\d+(?:\.\d+)?\s*MHz\b", context, re.I):
        score += 15.0
    if re.search(r"\b(size|capacity|how much)\b", question, re.I) and re.search(r"\b\d+\s*(?:kbytes|kb|kib)\b", context, re.I):
        if any(term in context_lower for term in ("sram", "flash", "ram")):
            score += 12.0
    if re.search(r"\bresistance\b", question, re.I) and "rds" in context_lower:
        if any(re.search(r"\b" + re.escape(value) + r"\b", context) for value in NUMBER.findall(question)):
            score += 12.0
    if re.search(r"on[ -]resistance", question, re.I) and re.search(r"on[ -]resistance", anchor, re.I):
        if any(value in context for value in NUMBER.findall(question)):
            score += 35.0
    for parameter in ("sram", "flash"):
        if parameter in question.lower() and parameter in anchor_lower:
            if re.search(r"\b\d+\s*(?:kbytes|kb|kib)\b", anchor, re.I):
                score += 35.0
            elif re.search(r"\b\d+\s*(?:kbytes|kb|kib)\b", context, re.I):
                score += 15.0

    if PACKAGE_QUERY.search(question) and PACKAGE_STYLE.search(anchor):
        score += 8.0
    elif PACKAGE_QUERY.search(question) and PACKAGE_STYLE.search(context):
        score += 3.0

    if COUNT_QUERY.search(question) and NUMBER.search(anchor):
        count_labels = {"gpio", "gpios", "pin", "pins", "channel", "channels", "timer", "timers"}
        if any(re.search(r"\b" + re.escape(term) + r"\b", context_lower) for term in count_labels):
            score += 6.0

    cpu_terms = CPU_QUERY_TERMS.intersection(terms)
    if cpu_terms and any(re.search(r"\b" + term + r"\b", anchor_lower) for term in cpu_terms):
        score += 3.0

    # Preserve explicit test-condition queries such as VGS = 4.5 V.
    for value in NUMBER.findall(question):
        pattern = r"(?<![a-z0-9])" + re.escape(value) + r"(?![a-z0-9])"
        if re.search(pattern, anchor_lower):
            score += 6.0
        elif re.search(pattern, context_lower):
            score += 0.75

    # Axis labels and figure captions tend to repeat parameter names without
    # giving the specification value the user asked for.
    if GRAPH_CONTEXT.search(anchor):
        score -= 4.0
    elif GRAPH_CONTEXT.search(context):
        score -= 1.0
    return score

def search_evidence_pages(rows, question: str, limit: int = 12) -> list[dict]:
    terms = query_terms(question)
    model_scores = {}
    if os.getenv("ELECTROINTEL_EXPERIMENTAL_RANKER") == "1":
        from .page_ranker import page_scores
        model_scores = page_scores(question, rows)
    candidates = []
    seen_excerpts = set()
    for page in rows:
        text = page["text"]
        if not text:
            continue
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        for index, line in enumerate(lines):
            context_lines = lines[max(0, index - 1):min(len(lines), index + 2)]
            context = " ".join(context_lines)
            score = score_evidence_anchor(line, context, terms, question)
            if score <= 0:
                continue
            score += 0.5 * model_scores.get(page["page_number"], 0)
            excerpt = context[:500]
            key = (page["page_number"], re.sub(r"\s+", " ", excerpt).casefold())
            if key in seen_excerpts:
                continue
            seen_excerpts.add(key)
            candidates.append({"page": page["page_number"], "excerpt": excerpt, "score": score})
    candidates.sort(key=lambda item: (-item["score"], item["page"], item["excerpt"].casefold()))
    # Keep a small number of distinct excerpts per page so useful secondary
    # rows remain visible without allowing repeated line windows to dominate.
    matches = []
    page_counts = {}
    for item in candidates:
        if page_counts.get(item["page"], 0) >= 2:
            continue
        page_counts[item["page"]] = page_counts.get(item["page"], 0) + 1
        matches.append({"page": item["page"], "excerpt": item["excerpt"]})
        if len(matches) == limit:
            break
    return matches

@app.get("/api/health")
def health(): return {"status": "ok", "service": "electrointel-api"}

@app.get("/api/documents")
def list_documents():
    with connect() as db:
        rows = execute(db, "SELECT id, name, page_count AS pages FROM documents ORDER BY created_at DESC").fetchall()
    return [dict(row) for row in rows]

@app.post("/api/documents")
async def upload_document(file: UploadFile = File(...), ocr_text: str = Form("{}")):
    if IS_SERVERLESS and not ((os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")) and os.getenv("BLOB_STORE_ID")):
        raise HTTPException(503, "Uploads require connected PostgreSQL and Vercel Blob storage.")
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(415, "Upload a PDF datasheet.")
    raw = await file.read()
    if len(raw) > 4 * 1024 * 1024: raise HTTPException(413, "PDF exceeds the 4 MB server upload limit.")
    try:
        scanned_text = json.loads(ocr_text)
        if not isinstance(scanned_text, dict) or len(scanned_text) > 20 or any(not isinstance(v, str) or len(v) > 100000 for v in scanned_text.values()):
            raise ValueError()
    except (ValueError, TypeError):
        raise HTTPException(400, "Invalid OCR text.") from None
    try:
        pdf = fitz.open(stream=raw, filetype="pdf")
        pages = []
        for i, page in enumerate(pdf):
            text = page.get_text().strip()
            if not text:
                text = scanned_text.get(str(i + 1), "").strip()
            pages.append({"page": i + 1, "text": text})
    except HTTPException:
        raise
    except Exception as exc: raise HTTPException(400, "Could not read this PDF.") from exc
    if not pages: raise HTTPException(400, "PDF has no pages.")
    doc_id = str(uuid4())
    safe_name = Path(file.filename).name
    text_pages = sum(bool(p["text"]) for p in pages)
    from .table_specs import extract_tables
    table_specs = extract_tables(pdf)
    blob_path = f"datasheets/{doc_id}.pdf"
    try:
        if os.getenv("BLOB_STORE_ID"):
            from vercel import blob
            stored = await blob.put_blob(blob_path, raw, access="private", content_type="application/pdf")
            blob_path = stored.pathname
        else:
            target = STORE / f"{doc_id}.pdf"
            target.write_bytes(raw)
        with connect() as db:
            execute(db, "INSERT INTO documents(id,name,filename,page_count,text_pages) VALUES(?,?,?,?,?)", (doc_id, safe_name, blob_path, len(pages), text_pages))
            executemany(db, "INSERT INTO document_pages(document_id,page_number,text) VALUES(?,?,?)", [(doc_id, p["page"], p["text"]) for p in pages])
            execute(db, "INSERT INTO document_table_specs(document_id,payload) VALUES(?,?)", (doc_id, json.dumps(table_specs)))
    except Exception as exc:
        logger.exception("Document upload persistence failed (document_id=%s)", doc_id)
        if not os.getenv("BLOB_STORE_ID"):
            (STORE / f"{doc_id}.pdf").unlink(missing_ok=True)
        raise HTTPException(500, "The PDF was read, but storage could not save the document record.") from exc
    return {"id": doc_id, "name": safe_name, "pages": len(pages), "text_pages": text_pages}

@app.post("/api/documents/{doc_id}/ask")
def ask_document(doc_id: str, body: Question):
    with connect() as db:
        rows = execute(db, "SELECT page_number, text FROM document_pages WHERE document_id=? ORDER BY page_number", (doc_id,)).fetchall()
    if not rows: raise HTTPException(404, "Document not found or has no indexed pages.")
    matches = search_evidence_pages(rows, body.question)
    return {"answer": "Matching text from the uploaded datasheet is shown below. Verify the test conditions and table context before using a value." if matches else "No matching text was found. This document may need OCR or a more specific search term.", "evidence": matches[:12], "mode": "evidence search; no generated specifications"}

@app.get("/api/documents/{doc_id}/specifications")
def document_specifications(doc_id: str):
    from .specifications import extract_specifications
    with connect() as db:
        rows = execute(db, "SELECT page_number, text FROM document_pages WHERE document_id=? ORDER BY page_number", (doc_id,)).fetchall()
        table_row = execute(db, "SELECT payload FROM document_table_specs WHERE document_id=?", (doc_id,)).fetchone()
    if not rows:
        raise HTTPException(404, "Document not found.")
    table_specs = json.loads(table_row["payload"]) if table_row else []
    return {"specifications": [{**s,"document_id":doc_id} for s in table_specs + extract_specifications(rows)], "mode": "table rows and explicit text candidates", "conditions_verified": False}

@app.post("/api/documents/{doc_id}/reindex-tables")
async def reindex_tables(doc_id: str):
    from uuid import UUID
    from .table_specs import extract_tables
    try: identifier=str(UUID(doc_id))
    except ValueError: raise HTTPException(400,"Invalid document ID.") from None
    with connect() as db:
        row=execute(db,"SELECT filename FROM documents WHERE id=?",(identifier,)).fetchone()
    if not row: raise HTTPException(404,"Document not found.")
    try:
        if os.getenv("BLOB_STORE_ID"):
            from vercel import blob
            raw=(await blob.get_blob(row["filename"],access="private")).body
        else: raw=(STORE / f"{identifier}.pdf").read_bytes()
        with fitz.open(stream=raw,filetype="pdf") as pdf: tables=extract_tables(pdf)
    except Exception:
        logger.exception("Could not reindex document %s",identifier)
        raise HTTPException(503,"Could not read the stored PDF for reindexing.") from None
    with connect() as db:
        execute(db,"INSERT INTO document_table_specs(document_id,payload) VALUES(?,?) ON CONFLICT(document_id) DO UPDATE SET payload=excluded.payload",(identifier,json.dumps(tables)))
    return {"table_candidates":len(tables),"conditions_verified":False}

@app.get("/api/comparison")
def compare_documents(a: str, b: str):
    if a == b:
        raise HTTPException(400, "Select two different documents.")
    left = document_specifications(a)["specifications"]
    right = document_specifications(b)["specifications"]
    def key(spec):
        name = spec.get("symbol") or spec["parameter"]
        return (re.sub(r"\s+", "", name).casefold(), spec["unit"].strip(), spec["limit"], spec.get("rating_category", "unknown"))
    right_index = {}
    for spec in right:
        right_index.setdefault(key(spec), []).append(spec)
    pairs = []
    for spec in left:
        for other in right_index.get(key(spec), []):
            conditions_match = bool(spec.get("method") == "table" and other.get("method") == "table" and
                spec.get("rating_category", "unknown") != "unknown" and spec["limit"] != "unspecified" and
                not spec.get("ambiguous_header") and not other.get("ambiguous_header") and spec.get("conditions") and other.get("conditions") and
                re.sub(r"\s+", " ", spec["conditions"]).strip().casefold() == re.sub(r"\s+", " ", other["conditions"]).strip().casefold())
            pairs.append({"a": spec, "b": other, "conditions_match": conditions_match})
            if len(pairs) >= 100:
                return {"pairs": pairs, "truncated": True}
    return {"pairs": pairs, "truncated": False}

@app.post("/api/calculations/mosfet")
def mosfet_calculation(x: MosfetInput):
    conduction = x.current_a ** 2 * x.rds_on_ohm
    gate_power = x.gate_charge_c * x.gate_voltage_v * x.switching_frequency_hz
    return {"results": [{"name": "Conduction loss", "value": conduction, "unit": "W", "formula": "P = I² × RDS(on)", "substitution": f"{x.current_a}² × {x.rds_on_ohm}"}, {"name": "Gate-drive power estimate", "value": gate_power, "unit": "W", "formula": "P = Qg × Vdrive × f", "substitution": f"{x.gate_charge_c} × {x.gate_voltage_v} × {x.switching_frequency_hz}"}], "assumptions": ["Uses supplied RDS(on) as constant; actual value varies with junction temperature and gate voltage.", "Switching overlap loss is not included; gate-drive estimate excludes driver losses."], "missing": ["thermal resistance and ambient temperature for junction temperature estimate"]}
