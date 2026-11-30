from services import db, ezra

K = [{"id": "k1", "source": "General FAQ", "section": "Programme and sessions", "question": "What time does the gate open daily?", "answer": "The doors open at 5 am daily."},
     {"id": "k2", "source": "Online desk", "section": "", "question": "Is there parking at the venue?", "answer": "Yes, inside the venue premises."}]
A = [{"id": "a1", "title": "Europe and Australia share one stand", "message": "Beside the Central Information Desk."}]
L = [{"id": "l1", "name": "Join a MAP", "description": "Find a Meet and Pray group", "url": "https://www.joincci.org/map"}]


def test_context_numbers_every_item():
    text = ezra.build_context(K, A, L)
    assert "[K1] (General FAQ › Programme and sessions) Q: What time does the gate open daily? A: The doors open at 5 am daily." in text
    assert "[K2] (Online desk) Q:" in text and "[A1] ANNOUNCEMENT: Europe" in text and "[L1] LINK: Join a MAP: Find" in text


def test_parse_reply():
    assert ezra.parse_reply("Gates open at 5 am.\nrefs: k1 ,L1") == ("Gates open at 5 am.", ["K1", "L1"])
    assert ezra.parse_reply("I am not sure.\nREFS: NONE") == ("I am not sure.", [])
    assert ezra.parse_reply("No refs line here.") == ("No refs line here.", [])
    assert ezra.parse_reply("CCI.\nREFS: PUBLIC") == ("CCI.", ["PUBLIC"])


def test_sourced_answer_with_link():
    r = ezra.reply("when do gates open", [], K, A, L, ask=lambda s, m: "5 am. See Join a MAP.\nREFS: K1, L1")
    assert r["answer"] == "5 am. See Join a MAP." and r["unsure"] is False
    assert r["sources"] == [{"label": "General FAQ › Programme and sessions", "question": K[0]["question"], "answer": K[0]["answer"]}]
    assert r["links"] == [{"id": "l1", "name": "Join a MAP", "url": "https://www.joincci.org/map"}]


def test_announcement_counts_as_a_source():
    r = ezra.reply("where is the europe desk", [], K, A, L, ask=lambda s, m: "Beside the central desk.\nREFS: A1")
    assert r["sources"][0]["label"] == "Announcement" and r["unsure"] is False


def test_unsourced_or_badly_sourced_answer_becomes_not_sure():
    for text in ["Certificates are at gate 3.", "Certificates are at gate 3.\nREFS: K99", "Try this.\nREFS: L1", "Not sure.\nREFS: NONE"]:
        r = ezra.reply("certificates?", [], K, A, L, ask=lambda s, m, t=text: t)
        assert r == {"answer": ezra.NOT_SURE, "sources": [], "links": [], "unsure": True}, text


def test_public_knowledge_is_allowed_and_labelled():
    r = ezra.reply("what does CCI stand for", [], K, A, L, ask=lambda s, m: "Celebration Church International.\nREFS: PUBLIC")
    assert r == {"answer": "Celebration Church International.", "sources": [ezra.PUBLIC_SOURCE], "links": [], "unsure": False}


def test_models_down_falls_back_to_matching():
    r = ezra.reply("What time does the gate open daily?", [], K, A, L, ask=lambda s, m: None)
    assert r["answer"] == "The doors open at 5 am daily." and r["sources"][0]["label"].startswith("General FAQ") and not r["unsure"]
    assert ezra.reply("who won the match", [], K, A, L, ask=None)["unsure"] is True


def test_empty_knowledge_is_not_sure_not_a_crash():
    assert ezra.reply("anything", [], [], [], [], ask=None)["answer"] == ezra.NOT_SURE


def test_only_the_last_six_turns_are_sent():
    seen = {}
    history = [{"me": i % 2 == 0, "text": f"t{i}"} for i in range(10)]
    ezra.reply("q", history, K, A, L, ask=lambda s, m: seen.update(m=m) or "x\nREFS: K1")
    assert [x["content"] for x in seen["m"]] == ["t4", "t5", "t6", "t7", "t8", "t9", "q"]
    assert [x["role"] for x in seen["m"]][:2] == ["user", "assistant"]


def test_chat_route_and_cache_refresh(client, team, monkeypatch):
    monkeypatch.setattr(ezra, "_ask_models", lambda s, m: None)
    body = {"question": "Is there parking at the venue?"}
    assert client.post("/chat", json=body, headers=team).json()["unsure"] is True
    db.insert("knowledge", {"source": "Online desk", "section": "", "question": K[1]["question"], "answer": K[1]["answer"]})
    assert client.post("/chat", json=body, headers=team).json()["unsure"] is True   # still cached
    ezra.refresh()
    assert client.post("/chat", json=body, headers=team).json()["answer"] == "Yes, inside the venue premises."
    assert client.post("/chat", json={"question": ""}, headers=team).status_code == 422
