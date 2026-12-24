"""Limited linear DC circuit analysis for R, independent V and I elements."""
import math
import re
import shutil
import subprocess
import tempfile
import base64
from pathlib import Path
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/circuits")

class Circuit(BaseModel):
    netlist: str = Field(min_length=3,max_length=12000)
    engine: str = Field(default="builtin",pattern="^(builtin|ngspice)$")

def parse(text):
    elements=[]; names=set()
    for line in text.splitlines():
        line=line.strip()
        if not line or line.startswith("*") or line.lower() in (".end", ".op"): continue
        parts=line.split()
        if len(parts)!=4 or not re.fullmatch(r"[RVIrvi][A-Za-z0-9_]+",parts[0]) or not all(re.fullmatch(r"[A-Za-z0-9_]+",n) for n in parts[1:3]):
            raise ValueError("Use R, V or I lines with two nodes and a numeric SI value.")
        name,a,b,raw=parts; name=name.upper(); a=a.lower(); b=b.lower()
        if name in names or a==b: raise ValueError("Duplicate element or identical terminals.")
        names.add(name)
        try: value=float(raw)
        except ValueError: raise ValueError("Use numeric SI values without suffixes.") from None
        if not math.isfinite(value) or (name[0]=="R" and value<=0): raise ValueError("Invalid element value.")
        elements.append((name,a,b,value))
    if not elements or len(elements)>100: raise ValueError("Provide 1 to 100 elements.")
    return elements

def solve(elements):
    nodes=sorted({n for _,a,b,_ in elements for n in (a,b) if n!="0"})
    if not nodes or len(nodes)>50: raise ValueError("Provide a ground node 0 and at most 50 other nodes.")
    index={n:i for i,n in enumerate(nodes)}; sources=[e for e in elements if e[0][0]=="V"]
    size=len(nodes)+len(sources); matrix=[[0.0]*(size+1) for _ in range(size)]
    def add(r,c,v):
        if r is not None and c is not None: matrix[r][c]+=v
    def rhs(r,v):
        if r is not None: matrix[r][size]+=v
    vi=0
    for name,a,b,v in elements:
        x=index.get(a); y=index.get(b)
        if name[0]=="R":
            g=1/v; add(x,x,g);add(y,y,g);add(x,y,-g);add(y,x,-g)
        elif name[0]=="I": rhs(x,-v);rhs(y,v)
        else:
            k=len(nodes)+vi;vi+=1;add(x,k,1);add(y,k,-1);add(k,x,1);add(k,y,-1);rhs(k,v)
    for col in range(size):
        pivot=max(range(col,size),key=lambda r:abs(matrix[r][col]))
        if abs(matrix[pivot][col])<1e-14: raise ValueError("Circuit is singular. Check floating nodes and source constraints.")
        matrix[col],matrix[pivot]=matrix[pivot],matrix[col]
        scale=matrix[col][col];matrix[col]=[v/scale for v in matrix[col]]
        for r in range(size):
            if r!=col:
                factor=matrix[r][col];matrix[r]=[v-factor*w for v,w in zip(matrix[r],matrix[col])]
    return {"0":0.0,**{n:matrix[i][size] for n,i in index.items()}}

@router.post("/analyze")
def analyze(body: Circuit):
    try:
        elements=parse(body.netlist); voltages=solve(elements)
        engine="builtin linear DC"; output=None
        if body.engine=="ngspice":
            executable=shutil.which("ngspice")
            if not executable: raise ValueError("ngspice is not installed in this environment.")
            deck="ElectroIntel DC\n"+"\n".join(f"{n} {a} {b} {v:.15g}" for n,a,b,v in elements)+"\n.op\n.end\n"
            with tempfile.TemporaryDirectory() as folder:
                path=Path(folder)/"circuit.cir";path.write_text(deck,encoding="ascii")
                proc=subprocess.run([executable,"-b",str(path)],capture_output=True,text=True,timeout=10,cwd=folder)
                if proc.returncode: raise ValueError("ngspice could not solve the circuit.")
                output=proc.stdout[:12000];engine="ngspice DC; node voltages from built-in solver"
        bom=[{"reference":n,"type":n[0],"nodes":[a,b],"value_si":v} for n,a,b,v in elements]
        return {"engine":engine,"node_voltages":voltages,"bom":bom,"simulator_output":output,
                "limitations":"Linear DC R/V/I only. No transient, nonlinear or schematic image simulation."}
    except (ValueError,OverflowError,ZeroDivisionError,subprocess.TimeoutExpired) as e:
        raise HTTPException(422,str(e)) from e

class Schematic(BaseModel):
    image: str = Field(max_length=2800000)
    allow_external: bool = False

@router.post("/schematic-draft")
def schematic(body: Schematic):
    from .model_provider import schematic_draft, ProviderUnavailable
    if not body.allow_external: raise HTTPException(400,"External processing requires explicit opt-in.")
    try:
        prefix, encoded=body.image.split(",",1)
        if prefix not in ("data:image/png;base64","data:image/jpeg;base64"): raise ValueError()
        raw=base64.b64decode(encoded,validate=True)
        if len(raw)>2000000 or not (raw.startswith(b"\x89PNG\r\n\x1a\n") or raw.startswith(b"\xff\xd8\xff")): raise ValueError()
    except (ValueError,TypeError): raise HTTPException(422,"Provide a PNG or JPEG under 2 MB.") from None
    try:
        draft=schematic_draft(body.image)
        if draft.get("netlist"):
            try: parse(draft["netlist"])
            except ValueError: draft["unresolved"].append("Draft is outside the supported R/V/I syntax.");draft["netlist"]=""
        return {"draft":draft,"requires_review":True}
    except ProviderUnavailable as e: raise HTTPException(503,str(e)) from e
