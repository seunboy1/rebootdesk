import json

from scripts.seed import seed
from services import db


def test_seed_fills_only_empty_tables(tmp_path):
    (tmp_path / "knowledge.json").write_text(json.dumps([
        {"source": "General FAQ", "section": "Feeding", "question": "Can I bring my own food?", "answer": "Yes."}]))
    (tmp_path / "links.json").write_text(json.dumps([
        {"name": "Join a MAP", "description": "", "cat": "Connect", "url": "https://www.joincci.org/map", "active": True}]))
    assert seed(str(tmp_path)) == {"knowledge": 1, "links": 1}
    assert seed(str(tmp_path)) == {"knowledge": 0, "links": 0}  # a second run adds nothing
    assert db.select("links")[0]["active"] is True
