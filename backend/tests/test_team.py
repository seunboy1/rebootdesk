from services import db

Q = {"question": "Is there a charging point?", "logged_by": "Tolu", "desk": "Lagos Region", "attendee_name": "Mrs Ade",
     "contact_type": "phone", "attendee_contact": "0800 000 0000"}


def test_log_and_list_my_questions(client, team):
    assert client.post("/questions", json=Q, headers=team).status_code == 201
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


def test_attendee_contact_is_always_needed(client, team):
    bare = {k: v for k, v in Q.items() if k not in ("contact_type", "attendee_contact")}
    assert client.post("/questions", json=bare, headers=team).status_code == 422                                     # no contact given
    assert client.post("/questions", json={**Q, "contact_type": "email", "attendee_contact": "not-an-email"}, headers=team).status_code == 422
    assert client.post("/questions", json={**Q, "attendee_contact": "12"}, headers=team).status_code == 422
    assert client.post("/questions", json={**Q, "contact_type": "email", "attendee_contact": "ade@example.com"}, headers=team).status_code == 201
    assert client.post("/questions", json={**Q, "attendee_contact": "+234 800 000 0000"}, headers=team).status_code == 201


def test_attendee_contact_must_look_real(client, team):
    def status(kind, contact):
        return client.post("/questions", json={**Q, "contact_type": kind, "attendee_contact": contact}, headers=team).status_code
    for wrong in ("1346489305", "0803 123 456", "0803 123 45678", "0603 123 4567", "+234 0803 123 4567", "+12"):
        assert status("phone", wrong) == 422, wrong
    for right in ("08031234567", "0905-123-4567", "+2348031234567", "2348031234567", "+44 7700 900123"):
        assert status("phone", right) == 201, right
    for wrong in ("ade@gmail.con", "ade@gmial.com", "ade@yahoo.con", "ade@example", "ade..b@example.com"):
        assert status("email", wrong) == 422, wrong
    detail = client.post("/questions", json={**Q, "contact_type": "email", "attendee_contact": "ade@gmail.con"}, headers=team).json()
    assert "gmail.com" in str(detail)


def test_old_form_still_needs_contact(client, team):
    bare = {k: v for k, v in Q.items() if k not in ("contact_type", "attendee_contact")}
    # a phone still showing the old form sends "on standby": the contact is needed all the same
    assert client.post("/questions", json={**bare, "follow_up": "Attendee on standby or will return"}, headers=team).status_code == 422
    assert client.post("/questions", json={k: v for k, v in Q.items() if k != "attendee_name"}, headers=team).status_code == 422
