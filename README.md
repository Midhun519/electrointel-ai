# ElectroIntel AI

An evidence oriented electronics engineering workspace. The browser supports datasheet upload, OCR, source search, specification candidates, component comparison, a curated component catalog, calculations, constraint checks, circuit analysis, research and PDF reports.

## Run locally

Requirements are Python 3.12 and Node 20 or newer.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

In a second terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open https://electrointel.vercel.app/. Vite proxies API requests to the local backend. SQLite and PDFs are stored under backend/data by default.

Alternatively, run `docker compose -f compose.yml up --build` from the project root and open https://electrointel.vercel.app/. The container includes ngspice. The compose password is intended for local development.

## Workflows

1. Upload a PDF, select it in the library and extract fields. For documents indexed before table support, choose Reindex tables.
2. Select two documents for comparison. Review source rows, rating categories and conditions before using values.
3. Use the calculator, compatibility checks and MOSFET selection tools with verified inputs. The catalog stores user supplied ratings and source references.
4. Research across the library, analyze a linear DC netlist and review its connectivity and bill of materials.
5. Save a project or download a PDF report containing the latest tool results and notes.

## Optional model provider

Local evidence search works without a model key. To enable model interpretation and schematic drafts, set OPENAI_API_KEY and OPENAI_MODEL in the backend environment. The model must support Responses structured outputs and image inputs for schematic drafts. The interface asks for explicit opt-in before sending retrieved excerpts or a schematic image to OpenAI. API usage may incur charges. Draft netlists require review before analysis.

## Deployment

Vercel uses PostgreSQL through DATABASE_URL or POSTGRES_URL and a private Vercel Blob store through BLOB_STORE_ID. Configure environment variables in the linked project. The function upload limit is 4 MB. Scanned pages are processed with Tesseract.js in the browser, with a 20 page limit. Tesseract downloads its runtime and English data on first use.

## Verification

```powershell
cd backend
python -m pytest tests -q
cd ../frontend
npm test
npm run build
```

The benchmark directory contains retrieval experiments and a table row validation script. The latter requires the manufacturer PDFs named in accuracy_report.md and runs with `python benchmarks/validate_tables.py`.

## Boundaries

The built-in solver covers linear DC resistors and independent voltage/current sources. ngspice is optional and is available in the Docker backend. Schematic drafts are tentative and require human review. Table extraction can misread layout and conditions; unknown categories and ambiguous groups are marked for review. Component lifecycle information is user curated and is not a live distributor feed. The experimental ranker is disabled by default. Real model output requires an API key and has not been validated against every schematic type. No physical circuit testing is performed.
