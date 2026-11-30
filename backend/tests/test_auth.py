from config import get_settings


def test_team_and_admin_passcodes(client):
    assert client.post("/login", json={"passcode": "team-pass"}).json()["role"] == "team"
    assert client.post("/login", json={"passcode": "admin-pass"}).json()["role"] == "admin"
    assert client.post("/login", json={"passcode": "nope"}).status_code == 401


def test_many_correct_logins_from_one_address_are_never_limited(client):
    for _ in range(80):
        assert client.post("/login", json={"passcode": "team-pass"}).status_code == 200


def test_wrong_passcodes_are_limited(client):
    codes = [client.post("/login", json={"passcode": "nope"}).status_code for _ in range(11)]
    assert codes[:10] == [401] * 10 and codes[10] == 429


def test_token_gates(client, team, admin):
    assert client.get("/links").status_code == 401
    assert client.get("/links", headers={"Authorization": "Bearer junk"}).status_code == 401
    assert client.get("/links", headers=team).status_code == 200
    assert client.get("/links", headers=admin).status_code == 200


def test_team_page_is_open_while_no_team_passcode_is_set(client, monkeypatch):
    assert client.get("/config").json() == {"team_passcode_required": True}
    monkeypatch.setattr(get_settings(), "team_passcode", "")
    assert client.get("/config").json() == {"team_passcode_required": False}
    assert client.get("/links").status_code == 200
    assert client.post("/login", json={"passcode": "team-pass"}).status_code == 401
