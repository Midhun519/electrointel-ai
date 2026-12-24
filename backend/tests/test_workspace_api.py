import fitz
from fastapi.testclient import TestClient
from app import main

def test_workspace_workflow(tmp_path, monkeypatch):
    monkeypatch.setattr(main,"DB",tmp_path/"test.sqlite3")
    monkeypatch.setattr(main,"STORE",tmp_path)
    monkeypatch.setattr(main,"IS_SERVERLESS",False)
    monkeypatch.delenv("DATABASE_URL",raising=False)
    monkeypatch.delenv("POSTGRES_URL",raising=False)
    monkeypatch.delenv("BLOB_STORE_ID",raising=False)
    main.initialize_database()
    client=TestClient(main.app)
    pdf=fitz.open(); page=pdf.new_page(); page.insert_text((50,60),"Supply voltage max 5 V at 25 C")
    upload=client.post("/api/documents",files={"file":("example.pdf",pdf.tobytes(),"application/pdf")})
    assert upload.status_code==200
    doc=upload.json()["id"]
    assert client.get(f"/api/documents/{doc}/specifications").json()["specifications"]
    assert client.post(f"/api/documents/{doc}/reindex-tables").status_code==200
    result=client.post("/api/engineering/calculate",json={"kind":"divider","values":{"voltage":5,"r1":1000,"r2":1000}})
    assert result.json()["value"]==2.5
    assert client.post("/api/engineering/research",json={"question":"Supply voltage"}).json()["evidence"]
    circuit=client.post("/api/circuits/analyze",json={"netlist":"V1 in 0 5\nR1 in out 1000\nR2 out 0 1000"})
    assert circuit.json()["node_voltages"]["out"]==2.5
    saved=client.post("/api/engineering/projects",json={"title":"Example","sections":{"Notes":"Test"}}).json()
    assert client.get('/api/engineering/projects/'+saved["id"]).json()["title"]=="Example"
    report=client.post("/api/engineering/report",json={"title":"Example","sections":{"Notes":"Test"}})
    assert report.content.startswith(b"%PDF")
    agent=client.post("/api/engineering/assist",json={"tool":"calculate","arguments":{"kind":"divider","values":{"voltage":5,"r1":1000,"r2":1000}}})
    assert agent.json()["result"]["value"]==2.5
    assert client.get("/api/engineering/runs").json()
    assert client.post("/api/circuits/schematic-draft",json={"image":"invalid","allow_external":False}).status_code==400
