"""The same checks against a real Postgres. Runs only when TEST_DATABASE_URL is set."""
import os
import pytest
from services import db

pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL is not set")


@pytest.fixture(autouse=True)
def real_database(monkeypatch):
    monkeypatch.setattr(db.settings, "database_url", os.environ.get("TEST_DATABASE_URL", ""))
    db._pool.cache_clear()
    db.init()
    made = {table: {r["id"] for r in db.select(table)} for table in db.TABLES}
    yield
    for table, before in made.items():  # remove only the rows these tests added
        for row in db.select(table):
            if row["id"] not in before:
                db.delete(table, row["id"])
    db._pool.cache_clear()


def test_insert_select_update_delete():
    a = db.insert("links", {"name": "Live test link", "cat": "Test", "url": "https://x.test"})
    hidden = db.insert("links", {"name": "Live hidden", "cat": "Test", "url": "https://x.test", "active": False})
    visible = [r["id"] for r in db.select("links", active=True)]
    assert a in visible and hidden not in visible
    assert db.select("links", id=a)[0]["description"] == ""
    assert db.update("links", a, {"name": "MAP"}) and db.select("links", id=a)[0]["name"] == "MAP"
    assert db.update("links", "no-such-id", {"name": "x"}) is False
    assert db.delete("links", a) and not db.delete("links", a)


def test_newest_first_and_created_at():
    db.insert("announcements", {"title": "live first", "message": "m"})
    db.insert("announcements", {"title": "live second", "message": "m"})
    rows = db.select("announcements", newest_first=True)
    assert [r["title"] for r in rows][:2] == ["live second", "live first"] and rows[0]["created_at"].endswith("+00:00")


def test_answer_question_only_once():
    q = db.insert("questions", {"question": "Live Q?", "logged_by": "Tolu", "desk": "Lagos Region", "follow_up": "Attendee on standby or will return"})
    assert db.select("questions", id=q)[0]["status"] == "open"
    first = db.answer_question(q, "A.", "Deborah")
    assert first["status"] == "answered" and first["answer"] == "A." and first["answered_at"].endswith("+00:00")
    assert db.answer_question(q, "B.", "David") is None


def test_unknown_table_or_column_is_refused():
    with pytest.raises(ValueError):
        db.select("users")
    with pytest.raises(ValueError):
        db.insert("links", {"name": "x", "password": "y"})


def test_tables_are_closed_to_supabase_public_keys():
    """Row level security on, with no policies: only the backend's own database user can read the tables."""
    for table in db.TABLES:
        assert db._run("select relrowsecurity from pg_class where relname = %s", [table])[0]["relrowsecurity"] is True


def test_lost_item_photo_and_collection_on_a_real_database():
    from datetime import datetime, timezone
    item = db.insert("lost_items", {"name": "Live wallet", "session": "Friday Morning", "received_by": "Ada",
                                    "photo": "data:image/jpeg;base64,AAAA", "has_photo": True, "status": "with us"})
    listed = [r for r in db.select("lost_items", newest_first=True, columns=["id", "created_at", "name", "has_photo", "status"]) if r["id"] == item][0]
    assert listed["has_photo"] is True and "photo" not in listed and listed["created_at"].endswith("+00:00")
    assert db.select("lost_items", columns=["photo"], id=item)[0]["photo"] == "data:image/jpeg;base64,AAAA"
    taken = {"status": "collected", "collected_by": "Ibrahim", "collected_at": datetime.now(timezone.utc)}
    assert db.update_where("lost_items", item, taken, status="with us") is True
    assert db.update_where("lost_items", item, taken, status="with us") is False
    assert db.select("lost_items", columns=["collected_at"], id=item)[0]["collected_at"].endswith("+00:00")
