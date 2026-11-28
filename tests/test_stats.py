import pytest
from app.db import DB
from app.models import Decision

def test_deflection_stats_empty(tmp_path):
    db = DB(str(tmp_path / "empty.db"))
    s = db.deflection_stats()
    assert s["deflection_rate"] == 0.0
    assert s["total"] == 0
    assert s["deflected"] == 0
    assert s["ticketed"] == 0
    assert s["refused"] == 0

def test_deflection_stats_with_data(tmp_path):
    db = DB(str(tmp_path / "test.db"))
    for outcome in ["ANSWERED", "PARTIAL", "TICKET_RAISED", "REFUSED"]:
        db.save(Decision(user="alice", outcome=outcome))
    s = db.deflection_stats()
    assert s["total"] == 4
    assert s["deflected"] == 2
    assert s["ticketed"] == 1
    assert s["refused"] == 1
    assert s["deflection_rate"] == 66.7


