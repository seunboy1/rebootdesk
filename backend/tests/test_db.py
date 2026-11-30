import pytest
from services import db


def test_insert_select_update_delete():
    a = db.insert("links", {"name": "Join a MAP", "description": "", "cat": "Connect", "url": "https://www.joincci.org/map", "active": True})
    db.insert("links", {"name": "Hidden", "description": "", "cat": "Camp", "url": "https://x.test", "active": False})
    assert [r["name"] for r in db.select("links", active=True)] == ["Join a MAP"]
    assert db.update("links", a, {"name": "MAP"}) and db.select("links", id=a)[0]["name"] == "MAP"
    assert db.update("links", "no-such-id", {"name": "x"}) is False
    assert db.delete("links", a) and not db.delete("links", a)


def test_newest_first_and_created_at():
    db.insert("announcements", {"title": "first", "message": "m", "active": True})
    db.insert("announcements", {"title": "second", "message": "m", "active": True})
    rows = db.select("announcements", newest_first=True)
    assert [r["title"] for r in rows] == ["second", "first"] and rows[0]["created_at"].endswith("+00:00")


def test_answer_question_only_once():
    q = db.insert("questions", {"question": "Q?", "logged_by": "Tolu", "desk": "Lagos Region", "follow_up": "Attendee on standby or will return"})
    first = db.answer_question(q, "A.", "Deborah")
    assert first["status"] == "answered" and first["answer"] == "A." and first["answered_at"]
    assert db.answer_question(q, "B.", "David") is None


def test_unknown_table_or_column_is_refused():
    with pytest.raises(ValueError):
        db.select("users")
    with pytest.raises(ValueError):
        db.insert("links", {"name": "x", "password": "y"})
