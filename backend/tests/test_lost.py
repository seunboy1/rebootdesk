import base64

from services import db

PHOTO = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0 pretend jpeg bytes").decode()
ITEM = {"name": "Black Samsung phone", "description": "Cracked top corner, red sticker inside the case.",
        "session": "Thursday Evening", "received_by": "Ada"}


def test_log_an_item_with_a_photo_and_see_it_in_the_list(client, team):
    r = client.post("/lost", json={**ITEM, "photo": PHOTO}, headers=team)
    assert r.status_code == 201
    items = client.get("/lost", headers=team).json()
    assert [(i["name"], i["status"], i["has_photo"]) for i in items] == [("Black Samsung phone", "with us", True)]
    assert "photo" not in items[0]  # the list stays small; the picture is fetched on its own
    photo = client.get(f"/lost/{r.json()['id']}/photo", headers=team)
    assert photo.status_code == 200 and photo.headers["content-type"] == "image/jpeg"
    assert photo.content == b"\xff\xd8\xff\xe0 pretend jpeg bytes"


def test_add_a_photo_later(client, team):
    item_id = client.post("/lost", json=ITEM, headers=team).json()["id"]
    assert client.get("/lost", headers=team).json()[0]["has_photo"] is False
    assert client.get(f"/lost/{item_id}/photo", headers=team).status_code == 404
    assert client.put(f"/lost/{item_id}/photo", json={"photo": PHOTO}, headers=team).json() == {"ok": True}
    assert client.get("/lost", headers=team).json()[0]["has_photo"] is True
    assert client.put("/lost/nope/photo", json={"photo": PHOTO}, headers=team).status_code == 404


def test_record_who_collected_it_once(client, team):
    item_id = client.post("/lost", json=ITEM, headers=team).json()["id"]
    who = {"collected_by": "Ibrahim K.", "collector_phone": "0800 000 0000", "proof": "Unlocked the phone", "released_by": "Seyi"}
    assert client.put(f"/lost/{item_id}/collect", json=who, headers=team).json() == {"ok": True}
    item = client.get("/lost", headers=team).json()[0]
    assert item["status"] == "collected" and item["collected_by"] == "Ibrahim K." and item["proof"] == "Unlocked the phone" and item["collected_at"]
    assert client.put(f"/lost/{item_id}/collect", json=who, headers=team).status_code == 409  # can't be released twice
    assert client.put("/lost/nope/collect", json=who, headers=team).status_code == 404
    assert client.put(f"/lost/{item_id}/collect", json={**who, "proof": "  "}, headers=team).status_code == 422


def test_what_is_refused(client, team, monkeypatch):
    assert client.post("/lost", json={**ITEM, "session": "Monday"}, headers=team).status_code == 422
    assert client.post("/lost", json={**ITEM, "photo": "data:text/html;base64,PGI+"}, headers=team).status_code == 422
    assert client.post("/lost", json={**ITEM, "photo": "data:image/jpeg;base64," + "A" * 700_001}, headers=team).status_code == 422
    assert client.post("/lost", json=ITEM).status_code == 401
    assert client.get("/lost").status_code == 401


def test_a_photo_opens_from_a_plain_image_address(client, team):
    """A picture on a page can't send the sign-in header, so the token may ride in the address."""
    item_id = client.post("/lost", json={**ITEM, "photo": PHOTO}, headers=team).json()["id"]
    token = team["Authorization"].split()[1]
    assert client.get(f"/lost/{item_id}/photo").status_code == 401
    assert client.get(f"/lost/{item_id}/photo", params={"token": token}).status_code == 200


def test_newest_item_first(client, team):
    client.post("/lost", json={**ITEM, "name": "Wallet"}, headers=team)
    client.post("/lost", json={**ITEM, "name": "Car key"}, headers=team)
    assert [i["name"] for i in client.get("/lost", headers=team).json()] == ["Car key", "Wallet"]
    assert db.select("lost_items", columns=["name"])[0] == {"name": "Wallet"}
