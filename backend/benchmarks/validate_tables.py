"""Check selected manually reviewed source rows in downloaded manufacturer PDFs."""
from pathlib import Path
import sys
import pymupdf
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.table_specs import extract_tables

ROOT=Path(__file__).with_name("independent_pdfs")
CASES={
    "atmega328p":[(41,"threshold voltage (falling)","min","1.0"),(41,"threshold voltage (falling)","typ","1.3"),(41,"threshold voltage (falling)","max","1.6")],
    "lm358b":[(7,"current per amplifier","typ","300"),(7,"current per amplifier","max","460")],
    "ne555":[(5,"current(1)","typ","30"),(5,"current(1)","max","250")],
    "sn74hc00":[(5,"supply current","max","2"),(5,"supply current","max","20")],
}
passed=total=0
for name,cases in CASES.items():
    with pymupdf.open(ROOT/(name+".pdf")) as pdf: rows=extract_tables(pdf)
    for page,parameter,limit,value in cases:
        hit=any(r["page"]==page and parameter in r["parameter"].lower() and r["limit"]==limit and r["value"]==value for r in rows)
        print(name,page,parameter,limit,value,"PASS" if hit else "MISS")
        total+=1;passed+=hit
print(f"Selected row checks {passed}/{total}")
raise SystemExit(0 if passed==total else 1)
