from services import db

Q = {"question": "Is there a charging point?", "logged_by": "Tolu", "desk": "Lagos Region", "follow_up": "Attendee on standby or will return", "attendee_name": "Mrs Ade"}


def test_log_and_list_my_questions(client, team):
    got_contact = {**Q, "follow_up": "Contact details taken", "contact_type": "phone", "attendee_contact": "0800 000 0000"}
    assert client.post("/questions", json=got_contact, headers=team).status_code == 201
    client.post("/questions", json={**Q, "logged_by": "Ada", "question": "Other?"}, headers=team)
    mine = client.get("/questions", params={"logged_by": " tolu "}, headers=team).json()
    assert [m["question"] for m in mine] == ["Is there a charging point?"]
    assert mine[0]["status"] == "open" and "attendee_contact" not in mine[0]


def test_question_is_validated(client, team):
    assert client.post("/questions", json={**Q, "desk": "Kitchen"}, headers=team).status_code == 422
    assert client.post("/questions", json={**Q, "follow_up": "Later"}, headers=team).status_code == 422
    assert client.post("/questions", json={**Q, "question": "a"}, headers=team).status_code == 422
    assert client.post("/questions", json=Q).status_code == 401


def test_only_visible_announcements_newest_first(client, team):
    db.insert("announcements", {"title": "old", "message": "m", "active": True})
    db.insert("announcements", {"title": "hidden", "message": "m", "active": False})
    db.insert("announcements", {"title": "new", "message": "m", "active": True})
    assert [a["title"] for a in client.get("/announcements", headers=team).json()] == ["new", "old"]


def test_my_questions_ignores_extra_spaces_inside_a_name(client, team):
    client.post("/questions", json={**Q, "logged_by": "Tolu  Ade"}, headers=team)
    assert len(client.get("/questions", params={"logged_by": "tolu ade"}, headers=team).json()) == 1


def test_contact_details_are_needed_only_when_they_were_taken(client, team):
    taken = {**Q, "follow_up": "Contact details taken"}
    assert client.post("/questions", json=taken, headers=team).status_code == 422                                   # no contact given
    assert client.post("/questions", json={**taken, "contact_type": "email", "attendee_contact": "not-an-email"}, headers=team).status_code == 422
    assert client.post("/questions", json={**taken, "contact_type": "phone", "attendee_contact": "12"}, headers=team).status_code == 422
    assert client.post("/questions", json={**taken, "contact_type": "email", "attendee_contact": "ade@example.com"}, headers=team).status_code == 201
    assert client.post("/questions", json={**taken, "contact_type": "phone", "attendee_contact": "+234 800 000 0000"}, headers=team).status_code == 201
    # on standby: nothing was taken, and anything typed is not kept
    standby = client.post("/questions", json={**Q, "contact_type": "phone", "attendee_contact": "0800 000 0000"}, headers=team)
    row = db.select("questions", id=standby.json()["id"])[0]
    assert row["attendee_contact"] == "" and row["contact_type"] == "" and row["attendee_name"] == "Mrs Ade"
    assert client.post("/questions", json={k: v for k, v in Q.items() if k != "attendee_name"}, headers=team).status_code == 422
    assert client.post("/questions", json={**Q, "follow_up": "No follow-up needed"}, headers=team).status_code == 422
