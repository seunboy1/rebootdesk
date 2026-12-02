from config import get_settings
from services import db, ezra

Q = {"question": "Is there a charging point?", "logged_by": "Tolu", "desk": "Lagos Region", "attendee_name": "Mrs Ade",
     "contact_type": "phone", "attendee_contact": "0800 000 0000"}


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

def _break_knowledge_saves(monkeypatch):
    real_insert = db.insert

    def broken(table, data):
        if table == "knowledge":
            raise RuntimeError("database hiccup")
        return real_insert(table, data)
    monkeypatch.setattr(db, "insert", broken)
    return real_insert


def test_teaching_keeps_trying_behind_the_scenes_and_shows_if_it_gives_up(client, team, admin, monkeypatch):
    from routers import admin as admin_routes
    queued = []
    monkeypatch.setattr(admin_routes, "RETRY_WAITS", (0, 0))
    monkeypatch.setattr(admin_routes, "_in_background", lambda work, *args: queued.append((work, args)))
    real_insert = _break_knowledge_saves(monkeypatch)
    qid = client.post("/questions", json=Q, headers=team).json()["id"]
    body = {"answer": "Yes.", "answered_by": "Deborah"}

    # the answer itself is saved; only the teaching is still to do
    assert client.put(f"/admin/questions/{qid}/answer", json=body, headers=admin).json() == {"ok": True, "taught": False}
    q = db.select("questions", id=qid)[0]
    assert q["status"] == "answered" and q["answer"] == "Yes." and q["teach_status"] == "pending"

    # the background tries run out while the database is still failing
    work, args = queued.pop()
    work(*args)
    assert db.select("questions", id=qid)[0]["teach_status"] == "failed" and db.select("knowledge") == []

    # the lead presses "Try again" once things are back
    monkeypatch.setattr(db, "insert", real_insert)
    assert client.post(f"/admin/questions/{qid}/teach", headers=admin).json() == {"ok": True, "taught": True}
    assert db.select("questions", id=qid)[0]["teach_status"] == "" and len(db.select("knowledge")) == 1
    assert client.post(f"/admin/questions/{qid}/teach", headers=admin).status_code == 409  # already taught: no second copy


def test_a_background_try_that_succeeds_teaches_ezra(client, team, admin, monkeypatch):
    from routers import admin as admin_routes
    queued = []
    monkeypatch.setattr(admin_routes, "RETRY_WAITS", (0, 0))
    monkeypatch.setattr(admin_routes, "_in_background", lambda work, *args: queued.append((work, args)))
    monkeypatch.setattr(ezra, "_ask_models", lambda s, m: None)
    real_insert = _break_knowledge_saves(monkeypatch)
    qid = client.post("/questions", json=Q, headers=team).json()["id"]
    client.put(f"/admin/questions/{qid}/answer", json={"answer": "Yes, beside the desk.", "answered_by": "Deborah"}, headers=admin)
    monkeypatch.setattr(db, "insert", real_insert)  # the database recovers before the next try
    work, args = queued.pop()
    work(*args)
    assert db.select("questions", id=qid)[0]["teach_status"] == ""
    assert client.post("/chat", json={"question": Q["question"]}, headers=team).json()["answer"] == "Yes, beside the desk."


def test_important_announcements_are_marked_for_the_moving_bar(client, team, admin):
    client.post("/admin/announcements", json={"title": "Routine", "message": "m"}, headers=admin)
    client.post("/admin/announcements", json={"title": "Gate change", "message": "m", "important": True}, headers=admin)
    got = {a["title"]: a["important"] for a in client.get("/announcements", headers=team).json()}
    assert got == {"Gate change": True, "Routine": False}


def test_giving_accounts_are_managed_shown_and_known_to_ezra(client, team, admin, monkeypatch):
    seen = {}
    monkeypatch.setattr(ezra, "_ask_models", lambda s, m: seen.update(s=s) or None)
    monkeypatch.setattr(ezra, "_providers", lambda: [("u", "k", "m")])
    account = {"bank": "ACCESS BANK", "account_name": "Celebration Church Rebootcamp Account", "account_number": "1911730079"}
    gid = client.post("/admin/giving", json=account, headers=admin).json()["id"]
    assert client.get("/giving", headers=team).json() == [{"id": gid, **account, "note": ""}]
    client.post("/chat", json={"question": "account number?"}, headers=team)
    assert "1911730079" in seen["s"] and "ACCESS BANK" in seen["s"]
    assert client.put(f"/admin/giving/{gid}", json={**account, "active": False}, headers=admin).status_code == 200
    assert client.get("/giving", headers=team).json() == []
    client.post("/chat", json={"question": "account number?"}, headers=team)
    assert "1911730079" not in seen["s"]  # a hidden account is not given out by Ezra either
    assert client.post("/admin/giving", json={**account, "account_number": ""}, headers=admin).status_code == 422


def _answer(client, team, admin, text, question=Q):
    qid = client.post("/questions", json=question, headers=team).json()["id"]
    client.put(f"/admin/questions/{qid}/answer", json={"answer": text, "answered_by": "Deborah"}, headers=admin)
    return qid, db.select("questions", id=qid)[0]


def test_an_answer_updates_a_matching_online_desk_entry_and_can_be_undone(client, team, admin, monkeypatch):
    kid = db.insert("knowledge", {"source": "Online desk", "section": "", "question": "Where can I charge my phone?", "answer": "At gate 2."})
    monkeypatch.setattr(ezra, "_ask_models", lambda s, m: "1")  # the model says entry 1 asks the same thing
    qid, q = _answer(client, team, admin, "Beside the Central Information Desk.")
    assert [k["answer"] for k in db.select("knowledge")] == ["Beside the Central Information Desk."]
    assert (q["taught_action"], q["taught_id"], q["taught_before"]) == ("updated", kid, "At gate 2.")
    assert client.post(f"/admin/questions/{qid}/undo-teach", headers=admin).json() == {"ok": True}
    assert db.select("knowledge")[0]["answer"] == "At gate 2." and db.select("questions", id=qid)[0]["taught_action"] == "undone"
    assert client.post(f"/admin/questions/{qid}/undo-teach", headers=admin).status_code == 409
    # Redo: a mistaken Undo is taught again the same way
    assert client.post(f"/admin/questions/{qid}/teach", headers=admin).json() == {"ok": True, "taught": True}
    assert [k["answer"] for k in db.select("knowledge")] == ["Beside the Central Information Desk."]
    assert db.select("questions", id=qid)[0]["taught_action"] == "updated"
    assert client.post(f"/admin/questions/{qid}/teach", headers=admin).status_code == 409  # already known


def test_an_answer_never_overwrites_the_faq(client, team, admin, monkeypatch):
    db.insert("knowledge", {"source": "General FAQ", "section": "Facilities", "question": "Where can I charge my phone?", "answer": "At gate 2."})
    monkeypatch.setattr(ezra, "_ask_models", lambda s, m: "1")
    qid, q = _answer(client, team, admin, "Beside the Central Information Desk.")
    assert [k["answer"] for k in db.select("knowledge")] == ["At gate 2.", "Beside the Central Information Desk."]
    assert q["taught_action"] == "added_beside_faq" and q["taught_before"] == "Where can I charge my phone?"
    client.post(f"/admin/questions/{qid}/undo-teach", headers=admin)
    assert [k["answer"] for k in db.select("knowledge")] == ["At gate 2."]  # undo removes only the new entry


def test_a_new_answer_is_added_when_nothing_matches(client, team, admin, monkeypatch):
    db.insert("knowledge", {"source": "Online desk", "section": "", "question": "Is there parking?", "answer": "Yes."})
    monkeypatch.setattr(ezra, "_ask_models", lambda s, m: "NONE")
    qid, q = _answer(client, team, admin, "Beside the desk.")
    assert len(db.select("knowledge")) == 2 and q["taught_action"] == "added" and q["taught_before"] == ""


def test_an_answer_can_be_updated_and_ezra_follows(client, team, admin, monkeypatch):
    kid = db.insert("knowledge", {"source": "Online desk", "section": "", "question": "Where can I charge my phone?", "answer": "At gate 2."})
    monkeypatch.setattr(ezra, "_ask_models", lambda s, m: "1")
    qid, _ = _answer(client, team, admin, "Beside the Central Information Desk.")
    r = client.put(f"/admin/questions/{qid}/answer-update", json={"answer": "At the charging tent by gate 4.", "answered_by": "Tolu"}, headers=admin)
    assert r.json() == {"ok": True, "ezra_updated": True}
    q = db.select("questions", id=qid)[0]
    assert (q["answer"], q["answered_by"], q["status"]) == ("At the charging tent by gate 4.", "Tolu", "answered")
    assert db.select("knowledge", id=kid)[0]["answer"] == "At the charging tent by gate 4."  # what Ezra says changes too
    client.post(f"/admin/questions/{qid}/undo-teach", headers=admin)
    assert db.select("knowledge", id=kid)[0]["answer"] == "At gate 2."  # Undo still goes back to before Ezra learned it
    # once undone, an update changes only the question; Redo would then teach the new wording
    r = client.put(f"/admin/questions/{qid}/answer-update", json={"answer": "Gate 4.", "answered_by": "Tolu"}, headers=admin)
    assert r.json() == {"ok": True, "ezra_updated": False} and db.select("knowledge", id=kid)[0]["answer"] == "At gate 2."
    open_q = client.post("/questions", json=Q, headers=team).json()["id"]
    assert client.put(f"/admin/questions/{open_q}/answer-update", json={"answer": "x", "answered_by": "Tolu"}, headers=admin).status_code == 409
