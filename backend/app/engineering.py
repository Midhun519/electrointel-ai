"""Deterministic engineering estimates and constraint checks."""
import math
from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from io import BytesIO
from xml.sax.saxutils import escape
from fastapi.responses import StreamingResponse
from uuid import uuid4
import json
import difflib

router = APIRouter(prefix="/api/engineering")

@router.get("/provider")
def provider_status():
    from .model_provider import configured
    return {"configured":configured(),"provider":"OpenAI"}
Kind = Literal["ohm", "divider", "series", "parallel", "rc", "reactance", "capacitor_energy", "diode", "rectifier", "inverting", "noninverting", "summing", "switching", "thermal", "thermal_resistance"]

class Calculation(BaseModel):
    kind: Kind
    values: dict[str, float]

def calculate(kind, v):
    def get(name, positive=True):
        if name not in v or not math.isfinite(v[name]) or (v[name] <= 0 if positive else v[name] < 0):
            raise ValueError(f"{name} must be {'positive' if positive else 'nonnegative'}.")
        return v[name]
    if kind == "ohm":
        i,r=get("current",False),get("resistance"); return i*i*r,"W","P = I²R",f"{i}² × {r}","DC current and constant resistance"
    if kind == "divider":
        u,a,b=get("voltage",False),get("r1"),get("r2"); return u*b/(a+b),"V","Vout = Vin × R2 / (R1 + R2)",f"{u} × {b} / ({a} + {b})","Unloaded divider"
    if kind in ("series", "parallel"):
        a,b=get("r1"),get("r2"); return (a+b if kind=="series" else a*b/(a+b)),"Ω",("R = R1 + R2" if kind=="series" else "R = R1 × R2 / (R1 + R2)"),f"R1 = {a}, R2 = {b}","Ideal resistors"
    if kind == "rc":
        r,c=get("resistance"),get("capacitance"); return r*c,"s","τ = R × C",f"{r} × {c}","Ideal RC network; capacitance in farads"
    if kind == "reactance":
        f,c=get("frequency"),get("capacitance"); return 1/(2*math.pi*f*c),"Ω","Xc = 1 / (2πfC)",f"1 / (2π × {f} × {c})","Ideal capacitor, sinusoidal steady state"
    if kind == "capacitor_energy":
        c,u=get("capacitance"),get("voltage",False); return c*u*u/2,"J","E = ½CV²",f"0.5 × {c} × {u}²","Ideal capacitor"
    if kind == "diode":
        i,u=get("current",False),get("forward_voltage",False); return i*u,"W","P = IF × VF",f"{i} × {u}","Constant forward drop"
    if kind == "rectifier":
        peak,drop=get("peak_voltage"),get("forward_voltage",False); return max(0,peak-2*drop),"V","Vpeak,out ≈ Vpeak,in − 2VF",f"{peak} − 2 × {drop}","Bridge rectifier peak; ignores source impedance and ripple"
    if kind in ("inverting", "noninverting"):
        a,b=get("rin"),get("rf"); return (-b/a if kind=="inverting" else 1+b/a),"V/V",("Av = −Rf / Rin" if kind=="inverting" else "Av = 1 + Rf / Rin"),f"Rin = {a}, Rf = {b}","Ideal op amp in linear operation"
    if kind == "summing":
        a,b,r=get("input_a",False),get("input_b",False),get("rf"); r1,r2=get("r1"),get("r2")
        return -r*(a/r1+b/r2),"V","Vout = −Rf × (V1/R1 + V2/R2)",f"−{r} × ({a}/{r1} + {b}/{r2})","Ideal inverting summer in linear operation"
    if kind == "switching":
        u,i,tr,tf,f=get("voltage"),get("current"),get("rise"),get("fall"),get("frequency"); return 0.5*u*i*(tr+tf)*f,"W","P ≈ ½VI(tr + tf)f",f"0.5 × {u} × {i} × ({tr} + {tf}) × {f}","Linear overlap; times in seconds; excludes other losses"
    if kind == "thermal":
        ta=v.get("ambient"); p,r=get("power",False),get("thermal_resistance");
        if ta is None or not math.isfinite(ta) or ta < -273.15: raise ValueError("Invalid ambient temperature.")
        return ta+p*r,"°C","Tj ≈ Ta + P × θJA",f"{ta} + {p} × {r}","Steady state; θJA must match board and airflow"
    if kind == "thermal_resistance":
        rise,p=get("temperature_rise",False),get("power"); return rise/p,"°C/W","θ = ΔT / P",f"{rise} / {p}","Steady state at the stated boundary conditions"
    raise ValueError("Unknown calculation.")

@router.post("/calculate")
def calculation(body: Calculation):
    try:
        value,unit,formula,substitution,assumption=calculate(body.kind,body.values)
        if not math.isfinite(value): raise ValueError("Result is outside the supported range.")
    except (ValueError, OverflowError, ZeroDivisionError) as e: raise HTTPException(422,str(e)) from e
    return {"value":value,"unit":unit,"formula":formula,"substitution":substitution,"assumptions":[assumption]}

class Constraints(BaseModel):
    supply: float = Field(gt=0)
    supply_min: float = Field(gt=0)
    supply_max: float = Field(gt=0)
    load_current: float = Field(gt=0)
    current_limit: float = Field(gt=0)
    ambient: float | None = None
    power: float | None = Field(default=None, ge=0)
    theta_ja: float | None = Field(default=None, gt=0)
    junction_max: float | None = None
    output_high_min: float | None = None
    input_high_min: float | None = None
    output_low_max: float | None = None
    input_low_max: float | None = None
    regulator_output: float | None = None
    regulator_dropout: float | None = Field(default=None,ge=0)

@router.post("/check")
def check(body: Constraints):
    if body.supply_min > body.supply_max: raise HTTPException(422,"Supply range is reversed.")
    checks=[]
    def add(severity, description, action): checks.append({"severity":severity,"description":description,"action":action})
    add("Critical" if not body.supply_min<=body.supply<=body.supply_max else "Informational",
        "Supply outside recommended range." if not body.supply_min<=body.supply<=body.supply_max else "Supply is within the provided range.","Verify recommended operating limits and transients.")
    add("Warning" if body.load_current>body.current_limit else "Informational",
        "Load exceeds provided current limit." if body.load_current>body.current_limit else "Load is within the provided current limit.","Check derating, package and thermal conditions.")
    if all(x is not None for x in (body.ambient,body.power,body.theta_ja,body.junction_max)):
        tj=body.ambient+body.power*body.theta_ja
        add("Critical" if tj>body.junction_max else "Informational",f"Estimated junction temperature {tj:.1f} °C.","Verify thermal resistance for the actual board and airflow.")
    else: add("Warning","Thermal check lacks inputs.","Provide ambient temperature, power, θJA and maximum junction temperature.")
    if body.output_high_min is not None and body.input_high_min is not None:
        add("Critical" if body.output_high_min<body.input_high_min else "Informational","Logic high margin: "+str(body.output_high_min-body.input_high_min)+" V.","Check worst-case output and input thresholds.")
    if body.output_low_max is not None and body.input_low_max is not None:
        add("Critical" if body.output_low_max>body.input_low_max else "Informational","Logic low margin: "+str(body.input_low_max-body.output_low_max)+" V.","Check worst-case output and input thresholds.")
    if body.regulator_output is not None and body.regulator_dropout is not None:
        add("Warning" if body.supply<body.regulator_output+body.regulator_dropout else "Informational","Regulator headroom check.","Verify dropout at the actual load and temperature.")
    return {"checks":checks,"basis":"User supplied limits; partial checks only."}

class Candidate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    document_id: str
    page: int = Field(gt=0)
    vds: float = Field(gt=0)
    current_limit: float = Field(gt=0)
    vgs_limit: float = Field(gt=0)
    rds: float = Field(gt=0)
    rds_gate: float = Field(gt=0)
    theta_ja: float = Field(gt=0)
    junction_max: float

class Selection(BaseModel):
    voltage: float = Field(gt=0)
    current: float = Field(gt=0)
    gate: float = Field(gt=0)
    ambient: float
    candidates: list[Candidate] = Field(min_length=1, max_length=30)

class CatalogEntry(BaseModel):
    candidate: Candidate
    manufacturer: str = Field(default="",max_length=100)
    lifecycle: str = Field(default="Unknown",max_length=100)
    lifecycle_source: str = Field(default="",max_length=500)

@router.post("/catalog")
def save_component(body: CatalogEntry):
    from .main import connect, execute
    c=body.candidate
    with connect() as db:
        if not execute(db,"SELECT text FROM document_pages WHERE document_id=? AND page_number=?",(c.document_id,c.page)).fetchone():
            raise HTTPException(422,"Source page not found.")
        identifier=str(uuid4())
        execute(db,"INSERT INTO component_catalog(id,name,payload) VALUES(?,?,?)",(identifier,c.name,body.model_dump_json()))
    return {"id":identifier,"name":c.name}

@router.get("/catalog")
def catalog(q: str = ""):
    from .main import connect, execute
    with connect() as db:
        rows=execute(db,"SELECT id,name,payload FROM component_catalog ORDER BY name LIMIT 500").fetchall()
    return [{"id":r["id"],**json.loads(r["payload"])} for r in rows if q.casefold() in r["name"].casefold()]

class CatalogImport(BaseModel):
    entries: list[CatalogEntry] = Field(min_length=1,max_length=100)

@router.post("/catalog/import")
def import_catalog(body: CatalogImport):
    # Feed adapters can map external records to this documented format.
    from .main import connect, execute
    with connect() as db:
        for entry in body.entries:
            c=entry.candidate
            if not execute(db,"SELECT text FROM document_pages WHERE document_id=? AND page_number=?",(c.document_id,c.page)).fetchone():
                raise HTTPException(422,f"Source page not found for {c.name}.")
        for entry in body.entries:
            execute(db,"INSERT INTO component_catalog(id,name,payload) VALUES(?,?,?)",(str(uuid4()),entry.candidate.name,entry.model_dump_json()))
    return {"imported":len(body.entries)}

@router.get("/knowledge")
def knowledge():
    entries=catalog()
    edges=[]
    for entry in entries:
        c=entry["candidate"]
        edges.append({"from":c["name"],"relation":"has datasheet evidence","to":c["document_id"],"page":c["page"]})
        if entry["manufacturer"]:
            edges.append({"from":c["name"],"relation":"manufacturer","to":entry["manufacturer"]})
    return {"edges":edges,"basis":"User curated catalog metadata."}

@router.post("/select")
def select(body: Selection):
    from .main import connect, execute
    if body.ambient < -273.15: raise HTTPException(422,"Invalid ambient temperature.")
    results=[]
    with connect() as db:
        for c in body.candidates:
            page=execute(db,"SELECT text FROM document_pages WHERE document_id=? AND page_number=?",(c.document_id,c.page)).fetchone()
            if not page: raise HTTPException(422,f"Source page not found for {c.name}.")
            problems=[]
            if c.vds < 1.25*body.voltage: problems.append("Below the assumed 1.25× voltage margin.")
            if c.current_limit < body.current: problems.append("Current rating below load.")
            if body.gate > c.vgs_limit: problems.append("Gate drive exceeds absolute gate rating.")
            if c.rds_gate > body.gate: problems.append("RDS(on) is specified above the available gate drive.")
            power=body.current**2*c.rds
            tj=body.ambient+power*c.theta_ja
            if tj >= c.junction_max: problems.append("Estimated junction temperature reaches the supplied limit.")
            results.append({"name":c.name,"document_id":c.document_id,"page":c.page,"power_w":power,
                            "junction_c":tj,"issues":problems,"status":"Review" if not problems else "Fails basic checks"})
    results.sort(key=lambda r:(bool(r["issues"]),len(r["issues"]),r["power_w"]))
    return {"candidates":results,"assumptions":["User-entered ratings and source pages require verification.",
        "Uses a 1.25× voltage margin, constant RDS(on), and steady-state θJA. Switching losses and derating are not included."]}

class Research(BaseModel):
    question: str = Field(min_length=2,max_length=1000)
    document_ids: list[str] = Field(default_factory=list,max_length=20)
    use_model: bool = False

@router.post("/research")
def research(body: Research):
    from .main import connect, execute, search_evidence_pages
    from .research_providers import LocalVectorRetriever, EvidenceOnlyAnswer
    with connect() as db:
        docs=execute(db,"SELECT id,name FROM documents ORDER BY created_at DESC").fetchall()
        evidence=[]
        for doc in docs:
            if body.document_ids and doc["id"] not in body.document_ids: continue
            rows=execute(db,"SELECT page_number,text FROM document_pages WHERE document_id=? ORDER BY page_number",(doc["id"],)).fetchall()
            matches=search_evidence_pages(rows,body.question,limit=3)
            # Fall back to local vector retrieval when lexical evidence is absent.
            if not matches:
                ranked=LocalVectorRetriever().rank(body.question,rows)
                by_page={r["page_number"]:r["text"] for r in rows}
                matches=[{"page":p,"excerpt":by_page[p][:500]} for score,p in ranked[:2] if score>=0.18]
            for match in matches:
                evidence.append({**match,"document":doc["name"],"document_id":doc["id"]})
            if len(evidence)>=60: break
    interpretation=None
    if body.use_model:
        from .model_provider import research_answer, ProviderUnavailable
        try: interpretation=research_answer(body.question,evidence)
        except ProviderUnavailable as e: raise HTTPException(503,str(e)) from e
    return {"evidence":evidence,"interpretation":interpretation,"answer":EvidenceOnlyAnswer().answer(body.question,evidence),
            "mode":"Source retrieval; interpretations require engineering review."}

class Report(BaseModel):
    title: str = Field(min_length=1,max_length=150)
    sections: dict[str,str] = Field(max_length=20)

@router.post("/report")
def report(body: Report):
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from reportlab.lib.units import inch
    buffer=BytesIO(); styles=getSampleStyleSheet()
    story=[Paragraph(escape(body.title),styles["Title"]),Spacer(1,0.2*inch)]
    def readable(value, depth=0):
        if depth>5: return [str(value)[:500]]
        if isinstance(value,dict):
            lines=[]
            for key,item in value.items():
                if item is None: continue
                if isinstance(item,(dict,list)):
                    lines.append(str(key).replace("_"," ").title())
                    lines.extend(readable(item,depth+1))
                else: lines.append(str(key).replace("_"," ").title()+": "+str(item))
            return lines[:300]
        if isinstance(value,list):
            lines=[]
            for item in value[:50]: lines.extend(readable(item,depth+1));lines.append("")
            return lines[:300]
        return [str(value)]
    for heading,content in body.sections.items():
        if len(heading)>150 or len(content)>30000: raise HTTPException(422,"Report section too long.")
        story.append(Paragraph(escape(heading),styles["Heading2"]))
        try: lines=readable(json.loads(content))
        except (ValueError,TypeError): lines=content.splitlines()
        for line in lines:
            if line: story.append(Paragraph(escape(line).replace("\n","<br/>"),styles["BodyText"]))
            else: story.append(Spacer(1,0.06*inch))
        story.append(Spacer(1,0.12*inch))
    SimpleDocTemplate(buffer).build(story); buffer.seek(0)
    return StreamingResponse(buffer,media_type="application/pdf",headers={"Content-Disposition":"attachment; filename=electrointel-report.pdf"})

@router.post("/projects")
def save_project(body: Report):
    from .main import connect, execute
    payload=body.model_dump_json()
    if len(payload)>250000: raise HTTPException(422,"Project is too large.")
    identifier=str(uuid4())
    with connect() as db:
        execute(db,"INSERT INTO engineering_projects(id,title,payload) VALUES(?,?,?)",(identifier,body.title,payload))
    return {"id":identifier,"title":body.title}

@router.get("/projects")
def projects():
    from .main import connect, execute
    with connect() as db:
        return [dict(row) for row in execute(db,"SELECT id,title,created_at FROM engineering_projects ORDER BY created_at DESC LIMIT 50").fetchall()]

@router.get("/projects/{identifier}")
def project(identifier: str):
    from .main import connect, execute
    with connect() as db:
        row=execute(db,"SELECT payload FROM engineering_projects WHERE id=?",(identifier,)).fetchone()
    if not row: raise HTTPException(404,"Project not found.")
    return json.loads(row["payload"])

@router.get("/revisions")
def revisions(a: str, b: str):
    from .main import connect, execute
    if a==b: raise HTTPException(400,"Choose two documents.")
    def lines(db,identifier):
        rows=execute(db,"SELECT page_number,text FROM document_pages WHERE document_id=? ORDER BY page_number",(identifier,)).fetchall()
        if not rows: raise HTTPException(404,"Document not found.")
        return [(r["page_number"],line.strip()) for r in rows for line in r["text"].splitlines() if line.strip()][:15000]
    with connect() as db:
        left,right=lines(db,a),lines(db,b)
    matcher=difflib.SequenceMatcher(None,[x[1] for x in left],[x[1] for x in right])
    changes=[]
    for tag,i,j,k,l in matcher.get_opcodes():
        if tag!="equal":
            changes.append({"type":tag,"before":[{"page":p,"text":t} for p,t in left[i:j]][:15],
                            "after":[{"page":p,"text":t} for p,t in right[k:l]][:15]})
        if len(changes)>=100: break
    return {"changes":changes,"limitations":"Text differences only; verify revision and table context."}

class AgentRequest(BaseModel):
    tool: Literal["research", "calculate", "check", "select", "circuit"]
    arguments: dict

@router.post("/assist")
def assist(body: AgentRequest):
    from pydantic import ValidationError
    from .circuits import Circuit, analyze
    from .main import connect, execute
    try:
        if body.tool=="research": result=research(Research.model_validate(body.arguments))
        elif body.tool=="calculate": result=calculation(Calculation.model_validate(body.arguments))
        elif body.tool=="check": result=check(Constraints.model_validate(body.arguments))
        elif body.tool=="select": result=select(Selection.model_validate(body.arguments))
        else: result=analyze(Circuit.model_validate(body.arguments))
    except ValidationError as e: raise HTTPException(422,"Invalid tool inputs.") from e
    identifier=str(uuid4())
    with connect() as db:
        execute(db,"INSERT INTO agent_runs(id,tool) VALUES(?,?)",(identifier,body.tool))
    return {"run_id":identifier,"tool":body.tool,"result":result}

@router.get("/runs")
def runs():
    from .main import connect, execute
    with connect() as db:
        return [dict(row) for row in execute(db,"SELECT id,tool,created_at FROM agent_runs ORDER BY created_at DESC LIMIT 50").fetchall()]
