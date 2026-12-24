from fastapi.testclient import TestClient
from app import main
from app.main import app
import fitz

client = TestClient(app)

def test_mosfet_conduction_calculation():
    response = client.post('/api/calculations/mosfet', json={'current_a': 5, 'rds_on_ohm': 0.02})
    assert response.status_code == 200
    assert response.json()['results'][0]['value'] == 0.5

def test_rejects_negative_current():
    assert client.post('/api/calculations/mosfet', json={'current_a': -1, 'rds_on_ohm': 0.02}).status_code == 422

def test_rejects_non_pdf():
    assert client.post('/api/documents', files={'file': ('notes.txt', b'abc', 'text/plain')}).status_code == 415

def test_pdf_pages_persist_and_are_searchable(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'DB', tmp_path / 'test.sqlite3')
    main.initialize_database()
    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((72, 72), 'Maximum drain current is 12 amperes')
    raw = pdf.tobytes()
    pdf.close()
    uploaded = client.post('/api/documents', files={'file': ('mosfet.pdf', raw, 'application/pdf')})
    assert uploaded.status_code == 200
    doc_id = uploaded.json()['id']
    assert any(d['id'] == doc_id for d in client.get('/api/documents').json())
    result = client.post(f'/api/documents/{doc_id}/ask', json={'question': 'maximum drain current'})
    assert result.status_code == 200
    assert result.json()['evidence'][0]['page'] == 1
    with main.connect() as db:
        assert db.execute('select text from document_pages where document_id=?', (doc_id,)).fetchone()[0]

def test_query_expands_common_mosfet_abbreviations():
    terms = main.query_terms('What is maximum drain-source voltage VDS?')
    assert 'vds' in terms
    assert 'voltage' in terms

def test_search_ranks_matching_evidence_and_keeps_page_reference(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'DB', tmp_path / 'rank.sqlite3')
    main.initialize_database()
    import uuid
    doc_id = str(uuid.uuid4())
    with main.connect() as db:
        db.execute("insert into documents(id,name,filename,page_count,text_pages) values(?,?,?,?,?)", (doc_id, 'sample.pdf', 'sample.pdf', 2, 2))
        db.execute("insert into document_pages(document_id,page_number,text) values(?,?,?)", (doc_id, 1, 'Current rating\nID = 10 A\nAt VGS = 10 V'))
        db.execute("insert into document_pages(document_id,page_number,text) values(?,?,?)", (doc_id, 2, 'Absolute maximum\nContinuous drain current rating\nID = 8 A'))
    result = client.post(f'/api/documents/{doc_id}/ask', json={'question': 'drain current'})
    evidence = result.json()['evidence']
    assert evidence
    assert all('page' in item and item['excerpt'] for item in evidence)

def test_search_prefers_spec_value_over_graph_label_and_deduplicates():
    pages = [
        {
            'page_number': 5,
            'text': 'D004 VDS - Drain-to-Source Voltage (V)\nFigure 1. Typical Characteristics',
        },
        {
            'page_number': 1,
            'text': 'VDS Drain-to-Source Voltage\n60\nVDS Drain-to-Source Voltage\n60',
        },
    ]
    evidence = main.search_evidence_pages(pages, 'What is the drain-source voltage rating?')
    assert evidence[0]['page'] == 1
    assert '60' in evidence[0]['excerpt']
    page_one = [item['excerpt'] for item in evidence if item['page'] == 1]
    assert len(page_one) <= 2
    assert len(page_one) == len(set(page_one))

def test_search_preserves_numeric_test_condition():
    pages = [
        {'page_number': 1, 'text': 'RDS(on) Drain-to-Source On Resistance VGS = 10 V'},
        {'page_number': 3, 'text': 'RDS(on) Drain-to-Source On Resistance VGS = 4.5 V, ID = 28 A'},
    ]
    evidence = main.search_evidence_pages(pages, 'What is RDS(on) at VGS 4.5 V?')
    assert evidence[0]['page'] == 3
    assert '4.5 V' in evidence[0]['excerpt']

def test_search_does_not_treat_datasheet_row_ids_as_values():
    assert main.NUMBER.search('D004 VDS - Drain-to-Source Voltage') is None

def test_scanned_pdf_has_no_searchable_text_without_ocr(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'DB', tmp_path / 'scanned.sqlite3')
    monkeypatch.setattr(main, 'STORE', tmp_path / 'datasheets')
    monkeypatch.setattr(main, 'IS_SERVERLESS', False)
    main.STORE.mkdir(parents=True, exist_ok=True)
    main.initialize_database()

    source = fitz.open()
    page = source.new_page(width=612, height=792)
    page.insert_text((72, 100), 'Scanned datasheet: maximum input voltage 12 V', fontsize=18)
    png = page.get_pixmap(matrix=fitz.Matrix(1, 1), colorspace=fitz.csGRAY, alpha=False).tobytes('png')
    source.close()

    scanned = fitz.open()
    page = scanned.new_page(width=612, height=792)
    page.insert_image(page.rect, stream=png)
    raw = scanned.tobytes()
    scanned.close()

    uploaded = client.post('/api/documents', files={'file': ('scan.pdf', raw, 'application/pdf')})
    assert uploaded.status_code == 200
    document = uploaded.json()
    assert document['pages'] == 1
    assert document['text_pages'] == 0
    result = client.post(f"/api/documents/{document['id']}/ask", json={'question': 'maximum input voltage'})
    assert result.status_code == 200
    assert result.json()['evidence'] == []
    assert 'OCR' in result.json()['answer']

def test_search_prioritizes_package_codes_and_pin_counts():
    package_pages = [
        {'page_number': 29, 'text': 'Pins for communication with in-package flash'},
        {'page_number': 1, 'text': 'QFN32 (5x5 mm) package'},
    ]
    package_evidence = main.search_evidence_pages(package_pages, 'Which package is listed on the datasheet cover?')
    assert package_evidence[0]['page'] == 1

    gpio_pages = [
        {'page_number': 13, 'text': 'GPIO count is listed in the series comparison table'},
        {'page_number': 4, 'text': 'Programmable GPIOs\n22 for ESP32-C3'},
    ]
    gpio_evidence = main.search_evidence_pages(gpio_pages, 'How many programmable GPIO pins are available on ESP32-C3?')
    assert gpio_evidence[0]['page'] == 4
    assert '22' in gpio_evidence[0]['excerpt']

def test_search_matches_clock_speed_and_clock_frequency_wording():
    pages = [
        {'page_number': 33, 'text': 'JTAG for debugging. See the high-performance CPU section.'},
        {'page_number': 33, 'text': 'CPU clock frequency up to 160 MHz'},
    ]
    evidence = main.search_evidence_pages(pages, 'What is the maximum CPU clock speed?')
    assert '160' in evidence[0]['excerpt']
