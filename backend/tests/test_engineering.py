import pytest
from app.engineering import calculate
from app.circuits import parse, solve
from app.specifications import extract_specifications
from app.table_specs import extract_tables

def test_calculations():
    assert calculate("divider", {"voltage":5,"r1":1000,"r2":1000})[0] == 2.5
    assert calculate("parallel", {"r1":100,"r2":100})[0] == 50
    assert calculate("thermal", {"ambient":25,"power":2,"thermal_resistance":10})[0] == 45
    with pytest.raises(ValueError): calculate("rc", {"resistance":0,"capacitance":1})

def test_dc_divider():
    elements=parse("V1 in 0 5\nR1 in out 1000\nR2 out 0 1000\n.end")
    assert solve(elements)["out"] == pytest.approx(2.5)
    with pytest.raises(ValueError): solve(parse("R1 a b 100"))
    with pytest.raises(ValueError): parse(".control\nquit\n.endc")

def test_explicit_values():
    specs=extract_specifications([{"page_number":3,"text":"Supply voltage max 5 V at 25°C"}])
    assert specs[0]["value"] == "5"
    assert specs[0]["limit"] == "max"
    assert specs[0]["conditions"] == "25°C"

def test_table_columns():
    class Page:
        def get_text(self, mode=None):
            if mode != "words": return "Parameter Min Typ Max Unit"
            def word(x,y,s): return (x,y,x+12,y+8,s,0,0,0)
            return [word(10,10,"Parameter"),word(100,10,"Min"),word(140,10,"Typ"),word(180,10,"Max"),word(220,10,"Unit"),
                    word(10,30,"Voltage"),word(140,30,"3.3"),word(180,30,"5"),word(220,30,"V")]
    rows=extract_tables([Page()])
    assert [(r["limit"],r["value"]) for r in rows] == [("typ","3.3"),("max","5")]
