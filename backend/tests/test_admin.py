from config import get_settings
from services import db, ezra

Q = {"question": "Is there a charging point?", "logged_by": "Tolu", "desk": "Lagos Region", "follow_up": "No follow-up needed"}


def test_team_cannot_reach_admin(client, team, monkeypatch):
    assert client.get("/admin/links", headers=team).status_code == 403
    assert client.get("/admin/links").status_code == 401
    monkeypatch.setattr(get_settings(), "team_passcode", "")   # an open team page must not open admin
    assert client.get("/admin/links").status_code == 401


def test_link_crud_and_hidden_links(client, team, admin):
    link = {"name": "Join a MAP", "cat": "Connect", "url": "https://www.joincci.org/map"}
    lid = client.post("/admin/links", json=link, headers=admin).json()["id"]
    assert client.put(f"/admin/links/{lid}", json={**link, "active": False}, headers=admin).json() == {"ok": True}
    assert client.get("/links", headers=team).json() == []
    assert len(client.get("/admin/links", headers=admin).json()) == 1
    assert client.delete(f"/admin/links/{lid}", headers=admin).status_code == 200
    assert client.delete(f"/admin/links/{lid}", headers=admin).status_code == 404
    assert client.post("/admin/links", json={"name": "", "cat": "x", "url": "y"}, headers=admin).status_code == 422


def test_answering_teaches_ezra_once(client, team, admin, monkeypatch):
    monkeypatch.setattr(ezra, "_ask_models", lambda s, m: None)
    qid = client.post("/questions", json=Q, headers=team).json()["id"]
    assert client.post("/chat", json={"question": Q["question"]}, headers=team).json()["unsure"] is True
    body = {"answer": "Yes, beside the Central Information Desk.", "answered_by": "Deborah"}
    assert client.put(f"/admin/questions/{qid}/answer", json=body, headers=admin).status_code == 200
    assert client.put(f"/admin/questions/{qid}/answer", json=body, headers=admin).status_code == 409
    assert client.put("/admin/questions/nope/answer", json=body, headers=admin).status_code == 404
    assert len(db.select("knowledge")) == 1 and db.select("knowledge")[0]["source"] == "Online desk"
    chat = client.post("/chat", json={"question": Q["question"]}, headers=team).json()
    assert chat["answer"] == body["answer"] and chat["sources"][0]["label"] == "Online desk"
    mine = client.get("/questions", params={"logged_by": "Tolu"}, headers=team).json()[0]
    assert mine["status"] == "answered" and mine["answered_by"] == "Deborah"


def test_answer_without_teaching(client, team, admin):
    qid = client.post("/questions", json=Q, headers=team).json()["id"]
    client.put(f"/admin/questions/{qid}/answer", json={"answer": "A.", "answered_by": "Deborah", "teach": False}, headers=admin)
    assert db.select("knowledge") == []
    assert [q["status"] for q in client.get("/admin/questions", params={"status": "answered"}, headers=admin).json()] == ["answered"]
    assert client.get("/admin/questions", params={"status": "open"}, headers=admin).json() == []


def test_announcement_reaches_ezra_after_save(client, team, admin, monkeypatch):
    seen = {}
    monkeypatch.setattr(ezra, "_ask_models", lambda s, m: seen.update(s=s) or None)
    monkeypatch.setattr(ezra, "_providers", lambda: [("u", "k", "m")])
    client.post("/chat", json={"question": "hello there"}, headers=team)
    client.post("/admin/announcements", json={"title": "Desks merged", "message": "Europe and Australia share one stand."}, headers=admin)
    client.post("/chat", json={"question": "hello there"}, headers=team)
    assert "Desks merged" in seen["s"]


# ── Found in the final review ────────────────────────────────────────────────

def test_blank_text_is_refused(client, team, admin):
    assert client.post("/questions", json={**Q, "question": "      "}, headers=team).status_code == 422
    qid = client.post("/questions", json=Q, headers=team).json()["id"]
    blank = {"answer": "    ", "answered_by": "Deborah"}
    assert client.put(f"/admin/questions/{qid}/answer", json=blank, headers=admin).status_code == 422
    assert db.select("questions", id=qid)[0]["status"] == "open" and db.select("knowledge") == []


def test_health_says_where_the_data_is_kept(client):
    assert client.get("/health").json() == {"status": "ok", "store": "memory"}


# ── Asked for by the owner after the first build ─────────────────────────────

def test_a_failed_teaching_reopens_the_question_so_the_lead_can_retry(client, team, admin, monkeypatch):
    qid = client.post("/questions", json=Q, headers=team).json()["id"]
    real_insert = db.insert

    def broken(table, data):
        if table == "knowledge":
            raise RuntimeError("database hiccup")
        return real_insert(table, data)
    monkeypatch.setattr(db, "insert", broken)
    body = {"answer": "Yes.", "answered_by": "Deborah"}
    assert client.put(f"/admin/questions/{qid}/answer", json=body, headers=admin).status_code == 503
    assert db.select("questions", id=qid)[0]["status"] == "open"
    monkeypatch.setattr(db, "insert", real_insert)
    assert client.put(f"/admin/questions/{qid}/answer", json=body, headers=admin).status_code == 200
    assert len(db.select("knowledge")) == 1


def test_important_announcements_are_marked_for_the_moving_bar(client, team, admin):
    client.post("/admin/announcements", json={"title": "Routine", "message": "m"}, headers=admin)
    client.post("/admin/announcements", json={"title": "Gate change", "message": "m", "important": True}, headers=admin)
    got = {a["title"]: a["important"] for a in client.get("/announcements", headers=team).json()}
    assert got == {"Gate change": True, "Routine": False}
