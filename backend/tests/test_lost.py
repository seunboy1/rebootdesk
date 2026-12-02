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


def test_only_leads_release_items_and_see_who_took_them(client, team, admin):
    item_id = client.post("/lost", json=ITEM, headers=team).json()["id"]
    who = {"collected_by": "Ibrahim K.", "collector_phone": "0803 000 0000", "proof": "Unlocked the phone", "released_by": "Seyi", "handover_photo": PHOTO}
    assert client.put(f"/lost/{item_id}/collect", json=who, headers=team).status_code in (404, 405)  # the team page can't release
    assert client.put("/admin/lost/nope/release", json=who, headers=admin).status_code == 404
    assert client.put(f"/admin/lost/{item_id}/release", json={**who, "proof": "  "}, headers=admin).status_code == 422
    bad = client.put(f"/admin/lost/{item_id}/release", json={**who, "collector_phone": "0803 123"}, headers=admin)
    assert bad.status_code == 422 and "11 digits" in bad.text  # a phone number that is given must be a real one
    assert client.put(f"/admin/lost/{item_id}/release", json=who, headers=admin).json() == {"ok": True}
    seen = client.get("/lost", headers=team).json()[0]
    assert seen["status"] == "collected" and seen["collected_at"] and "collected_by" not in seen and "collector_phone" not in seen
    assert client.get("/lost", headers=admin).json()[0]["collector_phone"] == "0803 000 0000"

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


def test_a_lead_releases_an_item_with_a_handover_photo(client, team, admin):
    item_id = client.post("/lost", json=ITEM, headers=team).json()["id"]
    who = {"collected_by": "Ibrahim K.", "collector_phone": "0803 123 4567", "proof": "Unlocked the phone", "released_by": "Seyi"}
    assert client.put(f"/admin/lost/{item_id}/release", json={**who, "handover_photo": PHOTO}, headers=team).status_code == 403
    assert client.put(f"/admin/lost/{item_id}/release", json=who, headers=admin).status_code == 422  # the photo is required
    assert client.put(f"/admin/lost/{item_id}/release", json={**who, "handover_photo": PHOTO}, headers=admin).json() == {"ok": True}
    item = client.get("/lost", headers=admin).json()[0]
    assert item["status"] == "collected" and item["has_handover"] is True and "handover_photo" not in item
    assert client.put(f"/admin/lost/{item_id}/release", json={**who, "handover_photo": PHOTO}, headers=admin).status_code == 409
    # the handover photo shows a person, so only leads can open it
    assert client.get(f"/lost/{item_id}/handover-photo", headers=team).status_code == 403
    token = admin["Authorization"].split()[1]
    photo = client.get(f"/lost/{item_id}/handover-photo?token={token}")
    assert photo.status_code == 200 and photo.headers["content-type"] == "image/jpeg"
