import auth


def test_ezra_takes_20_questions_a_minute_from_one_phone(client, team):
    phone = {**team, "X-Device": "phone-a"}
    for _ in range(20):
        assert client.post("/chat", json={"question": "hello"}, headers=phone).status_code == 200
    r = client.post("/chat", json={"question": "hello"}, headers=phone)
    assert r.status_code == 429 and "minute" in r.json()["detail"]
    # another phone on the same stadium network still gets answers
    assert client.post("/chat", json={"question": "hello"}, headers={**team, "X-Device": "phone-b"}).status_code == 200


def test_one_network_address_has_a_ceiling_whatever_phone_it_claims(client, team):
    for n in range(auth.CHAT_PER_ADDRESS):
        assert client.post("/chat", json={"question": "hi"}, headers={**team, "X-Device": f"p{n}"}).status_code == 200
    assert client.post("/chat", json={"question": "hi"}, headers={**team, "X-Device": "new"}).status_code == 429
