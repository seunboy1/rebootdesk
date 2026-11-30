# RebootDesk V1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship the first working RebootDesk: a passcode-protected info desk tool where team members ask Ezra, show links and QR codes, read announcements and log questions, and where leads answer those questions and manage what Ezra knows.

**Architecture:** A Next.js site (Vercel) talks to a FastAPI backend (Render, always on) that stores everything in Supabase Postgres. Ezra sends the whole knowledge base, held in the backend's memory, to a paid AI model with each question and returns the answer with its sources. The code starts from the CCI Ajah Info Desk (`/Users/macbook/Documents/Ceo/infodesk-hub`), with the Google Sheet layer, bookstore, giving and uploaded QR images left behind.

**Tech Stack:** Next.js 15 (pages router, plain JSX, CSS modules), React 18, `qrcode.react`; Python 3.15, FastAPI, Pydantic v2, PyJWT, httpx, psycopg 3 with its pool, pytest; Supabase Postgres; Groq and OpenRouter (OpenAI-compatible chat completions).

**Spec:** `docs/superpowers/specs/2026-11-30-rebootdesk-v1-design.md`

## Global Constraints

- The repository is public. No personal phone number, team-only link (WhatsApp group, Lost and Found form or sheet, MAP database), passcode or key goes into a committed file. Seed data lives in `docs/seed/` and mock-ups in `docs/mockups/`, both gitignored.
- The mock-ups are the visual reference: `docs/mockups/index.html` (team page) and `docs/mockups/admin.html` (admin). Port their CSS; do not redesign.
- Reuse Ajah code where a file is listed as "copy from Ajah". Keep its comment style and plain-language copy.
- Every text box is at least 16px on phones (the Ajah `globals.css` rule), and no page scrolls sideways at 390px wide.
- Ezra answers from the knowledge base, announcements and links. The one exception is well-known public information about CCI in general, which is shown with the label "Public knowledge about CCI, not from the camp documents". Any other answer with no source is replaced by the not-sure message.
- Browser checks are done in the cmux browser (`cmux browser open <url>`), never Chrome or Playwright.
- Commit messages are one plain sentence in the Ajah style and end with `Co-Authored-By: Claude <noreply@anthropic.com>`.
- Desks, in this order: Central Information Desk, Lost and Found, Lagos Region, South West Region, South South Region, Northern Region, Europe Region, United States and Canada Region, Australia Region, Online Information Desk.
- Follow-up choices, in this order: "I will message them on WhatsApp", "They will come back to the desk", "No follow-up needed".

## Review Focus

1. **The model answers without citing a source, or cites one that does not exist.** A team member expects never to be handed an unsourced answer (general public knowledge about CCI is the one exception, and it is labelled as such): Ezra returns the not-sure message with the "Log this question" button. (Test in Task 4.)
2. **Both AI providers are down or slow.** A team member expects Ezra still to answer a question that is word for word in the FAQ, by matching. (Test in Task 4.)
3. **Eighty members sign in from the same network address.** They expect to get in. Only wrong passcodes count towards the limit: 10 a minute per address. (Test in Task 2.)
4. **Two leads answer the same question at the same moment.** The second expects to be told it is already answered, and Ezra's knowledge gains one entry, not two. (Test in Task 5.)
5. **A member types their name differently the second time ("Tolu", " tolu ").** They expect "My questions" to still show their questions. (Test in Task 3.)

## File Structure

```
backend/
  main.py              app, CORS, routers, db.init() at startup, /health
  config.py            settings from the environment
  auth.py              tokens, require_team, require_admin, wrong-passcode limit
  models.py            request bodies
  routers/team.py      /login, /links, /announcements, /questions, /chat
  routers/admin.py     /admin/... CRUD and answering
  services/db.py       the only file that talks to Postgres (or the in-memory store)
  services/ezra.py     prompt, model chain, source parsing, matching fallback, cache
  scripts/seed.py      load docs/seed/*.json into empty tables
  scripts/model_test.py  compare candidate models on real questions
  tests/               conftest.py, test_auth.py, test_team.py, test_ezra.py, test_admin.py, test_seed.py, test_db_live.py
  requirements.txt, .env.example
frontend/
  pages/_app.jsx, pages/index.jsx (team page), pages/admin.jsx (admin)
  components/Gate.jsx, components/Ezra.jsx, components/QrModal.jsx
  lib/api.js, lib/utils.js, lib/constants.js
  styles/globals.css, styles/Directory.module.css, styles/Admin.module.css
  public/ezra.png, package.json, .env.example
README.md
```

---

### Task 1: Backend skeleton and the data layer

**Files:**
- Create: `backend/requirements.txt`, `backend/.env.example`, `backend/config.py`, `backend/main.py`, `backend/services/__init__.py`, `backend/services/db.py`, `backend/tests/conftest.py`, `backend/tests/test_db.py`, `backend/tests/test_db_live.py`

**Interfaces:**
- Produces `config.get_settings() -> Settings` with fields: `database_url: str = "memory"`, `team_passcode: str = ""` (empty means the team page needs no passcode), `admin_password: str`, `jwt_secret: str`, `jwt_algorithm: str = "HS256"`, `jwt_expire_days: int = 7`, `frontend_url: str = "http://localhost:3000"` (comma-separated list allowed), `groq_api_key: str = ""`, `groq_model: str = "openai/gpt-oss-20b"`, `openrouter_api_key: str = ""`, `openrouter_model: str = "qwen/qwen3.7-flash"`, `ai_timeout_seconds: int = 12`.
- Produces in `services/db.py`:
  - `TABLES: dict[str, list[str]]` = `links: [name, description, cat, url, active]`, `announcements: [title, message, active]`, `knowledge: [source, section, question, answer]`, `questions: [question, logged_by, desk, follow_up, attendee_contact, status, answer, answered_by, answered_at]`. Every row also has `id` (uuid4 string, made in Python) and `created_at` (ISO 8601 UTC string in returned dicts).
  - `init() -> None` creates the four tables if missing (`create table if not exists`; `active boolean default true`, `status text default 'open'`, text columns default `''`, `answered_at timestamptz null`).
  - `select(table: str, newest_first: bool = False, **equals) -> list[dict]`
  - `insert(table: str, data: dict) -> str` returns the new id
  - `update(table: str, row_id: str, data: dict) -> bool` False when no such row
  - `delete(table: str, row_id: str) -> bool`
  - `answer_question(row_id: str, answer: str, answered_by: str) -> dict | None` sets `status='answered'` and `answered_at=now` only where `status='open'`, in one statement; returns the updated row, or None if it was not open.
  - Table and column names are checked against `TABLES` before going into SQL; values always go as parameters.
  - When `database_url == "memory"` the same functions run on a module-level dict of lists. This is what the tests and local preview use.
- Produces `GET /health -> {"status": "ok"}`; `main.py` calls `db.init()` at startup and allows CORS for each `frontend_url` entry with methods GET, POST, PUT, DELETE and headers Content-Type, Authorization.

- [ ] **Step 1: Set up.** Create `backend/venv` with `python3 -m venv venv`. `requirements.txt` takes the Ajah pins for `fastapi`, `uvicorn[standard]`, `PyJWT`, `httpx`, `python-dotenv`, `pydantic-settings`, `anyio`, `certifi`, `idna` (from `/Users/macbook/Documents/Ceo/infodesk-hub/backend/requirements.txt`), and adds `psycopg[binary,pool]` and `pytest` pinned to the versions pip installs today. `.env.example` lists every setting above with empty values and a one-line comment each.

- [ ] **Step 2: Write `tests/conftest.py`.** It sets `DATABASE_URL=memory`, `TEAM_PASSCODE=team-pass`, `ADMIN_PASSWORD=admin-pass`, `JWT_SECRET=test-secret` before any app import, and provides fixtures: `clean_db` (autouse; empties the in-memory store and calls `ezra.refresh()` once that module exists), `client` (FastAPI `TestClient`), `team` and `admin` (headers dicts holding a valid bearer token for each role, added in Task 2).

- [ ] **Step 3: Write the failing tests in `tests/test_db.py`.**

```python
from services import db

def test_insert_select_update_delete():
    a = db.insert("links", {"name": "Join a MAP", "description": "", "cat": "Connect", "url": "https://www.joincci.org/map", "active": True})
    db.insert("links", {"name": "Hidden", "description": "", "cat": "Camp", "url": "https://x.test", "active": False})
    assert [r["name"] for r in db.select("links", active=True)] == ["Join a MAP"]
    assert db.update("links", a, {"name": "MAP"}) and db.select("links", id=a)[0]["name"] == "MAP"
    assert db.update("links", "no-such-id", {"name": "x"}) is False
    assert db.delete("links", a) and not db.delete("links", a)

def test_newest_first_and_created_at():
    db.insert("announcements", {"title": "first", "message": "m", "active": True})
    db.insert("announcements", {"title": "second", "message": "m", "active": True})
    rows = db.select("announcements", newest_first=True)
    assert [r["title"] for r in rows] == ["second", "first"] and rows[0]["created_at"].endswith("+00:00")

def test_answer_question_only_once():
    q = db.insert("questions", {"question": "Q?", "logged_by": "Tolu", "desk": "Lagos Region", "follow_up": "No follow-up needed"})
    first = db.answer_question(q, "A.", "Deborah")
    assert first["status"] == "answered" and first["answer"] == "A." and first["answered_at"]
    assert db.answer_question(q, "B.", "David") is None

def test_unknown_table_or_column_is_refused():
    import pytest
    with pytest.raises(ValueError): db.select("users")
    with pytest.raises(ValueError): db.insert("links", {"name": "x", "password": "y"})
```

- [ ] **Step 4: Run** `cd backend && venv/bin/pytest tests/test_db.py -q`. Expected: FAIL, `services.db` not found.

- [ ] **Step 5: Implement `config.py`, `services/db.py` and `main.py`** to the interfaces above. The Postgres path uses one `psycopg_pool.ConnectionPool` (min 1, max 5) with `dict_row`.

- [ ] **Step 6: Run** `venv/bin/pytest tests/test_db.py -q`. Expected: 4 passed.

- [ ] **Step 7: Write `tests/test_db_live.py`**: the same four tests, importing `db` after pointing it at `TEST_DATABASE_URL`, skipped with `pytest.mark.skipif` when that variable is unset, and deleting the rows it made. Run it against the local Postgres (`createdb rebootdesk_test`, `TEST_DATABASE_URL=postgresql://localhost/rebootdesk_test venv/bin/pytest tests/test_db_live.py -q`). Expected: 4 passed.

- [ ] **Step 8: Commit** `backend/` with the message "Add the backend skeleton and the data layer".

---

### Task 2: Signing in

**Files:**
- Create: `backend/auth.py`, `backend/models.py`, `backend/routers/__init__.py`, `backend/routers/team.py`, `backend/tests/test_auth.py`
- Modify: `backend/main.py` (include the team router), `backend/tests/conftest.py` (the `team` and `admin` fixtures)

**Interfaces:**
- Produces in `auth.py`: `create_token(role: str) -> str` (payload `{"role", "exp"}`, role is `"team"` or `"admin"`); `require_team(authorization: str | None = Header(default=None)) -> str` returns the role. While `team_passcode` is empty it lets everyone in as `"team"` (a valid admin token still returns `"admin"`). Once a team passcode is set it gives 401 "Not signed in" for a missing, malformed, expired or wrong-signature token; `require_admin(...) -> str` always needs a valid token (401 otherwise) and gives 403 "Leads only" for role `team`; `client_ip(request) -> str` (copy from Ajah `routers/admin.py`); `note_wrong_passcode(ip: str) -> None` raises 429 "Too many wrong passcodes. Try again in a minute." on the 11th wrong attempt within 60 seconds from one address.
- Produces `POST /login` with body `LoginRequest {passcode: str, 1 to 200 chars}` returning `{"token": str, "role": "team" | "admin"}`. The admin password is checked first; the team passcode can only match when one is set; comparison uses `hmac.compare_digest`; a wrong passcode gives 401 "Wrong passcode".
- Produces `GET /config` (no sign-in) returning `{"team_passcode_required": bool}`, so the site knows whether to ask team members for a passcode.

- [ ] **Step 1: Write the failing tests in `tests/test_auth.py`.**

```python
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
```

```python
def test_team_page_is_open_while_no_team_passcode_is_set(client, monkeypatch):
    from config import get_settings
    assert client.get("/config").json() == {"team_passcode_required": True}
    monkeypatch.setattr(get_settings(), "team_passcode", "")
    assert client.get("/config").json() == {"team_passcode_required": False}
    assert client.get("/links").status_code == 200
    assert client.post("/login", json={"passcode": "team-pass"}).status_code == 401
```

  The wrong-passcode counter is module state, so `clean_db` must also clear it. Modules read the passcodes from the shared `get_settings()` object at request time, so the test above can change one.

- [ ] **Step 2: Run** `venv/bin/pytest tests/test_auth.py -q`. Expected: FAIL, 404 on `/login`.

- [ ] **Step 3: Implement** `auth.py`, `LoginRequest` in `models.py`, and in `routers/team.py` the `/login` route plus `GET /links` (active links only, fields `id, name, description, cat, url`, oldest first, guarded by `require_team`).

- [ ] **Step 4: Run** `venv/bin/pytest -q`. Expected: all pass.

- [ ] **Step 5: Commit** with the message "Add team and admin sign-in with a limit on wrong passcodes".

---

### Task 3: Announcements and logged questions for team members

**Files:**
- Modify: `backend/models.py`, `backend/routers/team.py`
- Create: `backend/tests/test_team.py`

**Interfaces:**
- Produces `GET /announcements` (team): active announcements, newest first, fields `id, title, message, created_at`.
- Produces `POST /questions` (team), body `QuestionIn {question: 3 to 1000 chars, logged_by: 2 to 80, desk: one of the ten desks, follow_up: one of the three choices, attendee_contact: up to 200, default ""}`, returns 201 `{"id"}`. `logged_by` and `question` are stored trimmed.
- Produces `GET /questions?logged_by=<name>` (team): that member's questions, newest first, fields `id, question, desk, status, answer, answered_by, created_at, answered_at`. Names match ignoring case and surrounding spaces. `attendee_contact` is never returned here.

- [ ] **Step 1: Write the failing tests in `tests/test_team.py`.**

```python
Q = {"question": "Is there a charging point?", "logged_by": "Tolu", "desk": "Lagos Region", "follow_up": "No follow-up needed"}

def test_log_and_list_my_questions(client, team):
    assert client.post("/questions", json={**Q, "attendee_contact": "0800 000 0000"}, headers=team).status_code == 201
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
    from services import db
    db.insert("announcements", {"title": "old", "message": "m", "active": True})
    db.insert("announcements", {"title": "hidden", "message": "m", "active": False})
    db.insert("announcements", {"title": "new", "message": "m", "active": True})
    assert [a["title"] for a in client.get("/announcements", headers=team).json()] == ["new", "old"]
```

- [ ] **Step 2: Run** `venv/bin/pytest tests/test_team.py -q`. Expected: FAIL, 404.

- [ ] **Step 3: Implement** the three routes. `DESKS` and `FOLLOW_UPS` are tuples in `models.py`, used as `Literal` types. "My questions" filters in Python after `db.select("questions", newest_first=True)`, with the comment `# shortcut: reads every question to filter by name; move the filter into SQL past a few thousand rows`.

- [ ] **Step 4: Run** `venv/bin/pytest -q`. Expected: all pass.

- [ ] **Step 5: Commit** with the message "Let team members log questions and read announcements".

---

### Task 4: Ezra

**Files:**
- Create: `backend/services/ezra.py`, `backend/tests/test_ezra.py`
- Modify: `backend/models.py`, `backend/routers/team.py`

**Interfaces:**
- Consumes `db.select` and the settings from Task 1.
- Produces in `services/ezra.py`:
  - `NOT_SURE = "I'm not sure about that one. It isn't in what I've been given, so please don't guess."`
  - `PUBLIC_SOURCE = {"label": "Public knowledge about CCI, not from the camp documents", "question": "", "answer": ""}`
  - `refresh() -> None` drops the cached data; the next question reloads it.
  - `build_context(knowledge: list[dict], announcements: list[dict], links: list[dict]) -> str`. One line per item, numbered from 1 within its kind: `[K1] (General FAQ › Transportation) Q: … A: …` (just `(General FAQ)` when the section is empty), `[A1] ANNOUNCEMENT: <title>: <message>`, `[L1] LINK: <name>: <description>`.
  - `parse_reply(text: str) -> tuple[str, list[str]]` removes a final line of the form `REFS: K3, A1, L2` (any letter case, spaces optional) and returns the remaining text stripped plus the refs in upper case. `REFS: NONE` or no such line gives an empty list; `REFS: PUBLIC` gives `["PUBLIC"]`.
  - `reply(question: str, history: list[dict], knowledge, announcements, links, ask) -> dict` returning `{"answer": str, "sources": [{"label", "question", "answer"}], "links": [{"id", "name", "url"}], "unsure": bool}`. `ask(system: str, messages: list[dict]) -> str | None` calls the models, or is None to skip them.
  - `answer(question: str, history: list[dict]) -> dict` loads the cache (all knowledge oldest first, active announcements, active links) and calls `reply` with the real model chain.
- Rules for `reply`:
  - `history` items are `{"me": bool, "text": str}`; only the last 6 are sent, as `user` and `assistant` messages, followed by the question.
  - With a model answer: refs that match no item are dropped. If a `K` or `A` ref is left: the parsed text, the cited sources and the cited links (at most 3), `unsure: False`. Else if the refs include `PUBLIC`: the parsed text, the single source `PUBLIC_SOURCE`, no links, `unsure: False`. Otherwise `NOT_SURE`, no sources, no links, `unsure: True`.
  - Source label: `source › section`, or `source` alone, or `Announcement` for an announcement (whose `question` is the title and `answer` the message).
  - With no model answer (`ask` is None or returns None): reuse Ajah's `_words`, `_same`, `_score` and `STOP` (minus `cci ajah church`, plus `reboot camp`) to score the question against each knowledge `question`. A best score of 0.6 or more returns that entry's answer with that entry as the single source; otherwise `NOT_SURE` with `unsure: True`.
- `_providers() -> list[tuple[str, str, str]]` returns `(url, key, model)` for each provider that has a key; `_ask_models(system: str, messages: list[dict]) -> str | None` tries them in order. `answer` passes `ask=None` when `_providers()` is empty.
- The model chain is Ajah's `_ask_models` reduced to two providers in this order, skipping one with no key: Groq (`https://api.groq.com/openai/v1/chat/completions`, `groq_model`), then OpenRouter (`https://openrouter.ai/api/v1/chat/completions`, `openrouter_model`). `temperature` 0.2, `max_tokens` 500, timeout `ai_timeout_seconds` each.
- The system prompt, exactly:

```
You are Ezra, the helper for the Reboot Camp 2026 information desk team. You are talking to a team
member who will pass your answer to an attendee. Answer only from the INFORMATION below, in at most
three short sentences, in plain English. If the answer is not there, say you are not sure. Never
guess, and never write a phone number or web address that is not in the INFORMATION. If a LINK would
help, mention its exact name. Decline anything that is not about Reboot Camp or CCI.
End with one last line listing every item you used, like this: REFS: K12, A1, L3
One exception: if the question is about Celebration Church International in general, not about Reboot
Camp arrangements, and the answer is well-known public information of the kind on joincci.org, you
may answer from that, and the last line must then be: REFS: PUBLIC
Never use that exception for camp times, places, people or phone numbers.
If you are not sure, the last line must be: REFS: NONE
```

  followed by a blank line, `INFORMATION`, and `build_context(...)`.
- Produces `POST /chat` (team), body `ChatRequest {question: 1 to 500 chars, history: list of ChatTurn, at most 8, default []}`, `ChatTurn {me: bool, text: up to 2000 chars}`; returns `ezra.answer(...)`.

- [ ] **Step 1: Write the failing tests in `tests/test_ezra.py`.**

```python
from services import ezra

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
    from services import db
    monkeypatch.setattr(ezra, "_ask_models", lambda s, m: None)
    body = {"question": "Is there parking at the venue?"}
    assert client.post("/chat", json=body, headers=team).json()["unsure"] is True
    db.insert("knowledge", {"source": "Online desk", "section": "", "question": K[1]["question"], "answer": K[1]["answer"]})
    assert client.post("/chat", json=body, headers=team).json()["unsure"] is True   # still cached
    ezra.refresh()
    assert client.post("/chat", json=body, headers=team).json()["answer"] == "Yes, inside the venue premises."
    assert client.post("/chat", json={"question": ""}, headers=team).status_code == 422
```

- [ ] **Step 2: Run** `venv/bin/pytest tests/test_ezra.py -q`. Expected: FAIL, `services.ezra` not found.

- [ ] **Step 3: Implement** `services/ezra.py`, the two models and the `/chat` route. Copy `_words`, `_same`, `_score` and the shape of `_ask_models` from `/Users/macbook/Documents/Ceo/infodesk-hub/backend/services/ezra.py`. `answer` must look up `_ask_models` at call time so the test can replace it, and passes None for `ask` when neither key is set.

- [ ] **Step 4: Run** `venv/bin/pytest -q`. Expected: all pass.

- [ ] **Step 5: Commit** with the message "Add Ezra: answers from the knowledge base with sources, and matching when the models are down".

---

### Task 5: Admin: managing content and answering questions

**Files:**
- Create: `backend/routers/admin.py`, `backend/tests/test_admin.py`
- Modify: `backend/models.py`, `backend/main.py`

**Interfaces:**
- Consumes `require_admin`, `db.*`, `ezra.refresh`.
- Produces, all guarded by `require_admin`:
  - For each `resource` in `links`, `announcements`, `knowledge`: `GET /admin/{resource}` (every row, hidden ones included; announcements newest first, the others oldest first), `POST /admin/{resource}` returning 201 `{"id"}`, `PUT /admin/{resource}/{id}` and `DELETE /admin/{resource}/{id}` returning `{"ok": true}` or 404 "Not found". Register the four routes for the three resources from one helper.
  - Bodies: `LinkIn {name: 1 to 120, description: up to 300 default "", cat: 1 to 40, url: 1 to 500, active: bool default True}`; `AnnouncementIn {title: 1 to 150, message: 1 to 2000, active: bool default True}`; `KnowledgeIn {question: 3 to 500, answer: 1 to 3000, source: up to 60 default "Admin", section: up to 100 default ""}`.
  - `GET /admin/questions?status=open|answered` (omit for all), newest first, every field.
  - `PUT /admin/questions/{id}/answer`, body `AnswerIn {answer: 1 to 3000, answered_by: 2 to 80, teach: bool default True}`. 404 "Not found" for an unknown id; 409 "This question has already been answered." when it is not open; otherwise `{"ok": true}`. With `teach`, it also inserts a knowledge entry `{source: "Online desk", section: "", question, answer}`.
  - Every successful write in this router calls `ezra.refresh()`.

- [ ] **Step 1: Write the failing tests in `tests/test_admin.py`.**

```python
from services import db, ezra
Q = {"question": "Is there a charging point?", "logged_by": "Tolu", "desk": "Lagos Region", "follow_up": "No follow-up needed"}

def test_team_cannot_reach_admin(client, team, monkeypatch):
    assert client.get("/admin/links", headers=team).status_code == 403
    assert client.get("/admin/links").status_code == 401
    from config import get_settings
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
```

- [ ] **Step 2: Run** `venv/bin/pytest tests/test_admin.py -q`. Expected: FAIL, 404.

- [ ] **Step 3: Implement** `routers/admin.py` and the four models; include the router in `main.py`.

- [ ] **Step 4: Run** `venv/bin/pytest -q`. Expected: all pass.

- [ ] **Step 5: Commit** with the message "Add the admin side: manage links, announcements and knowledge, and answer logged questions".

---

### Task 6: Seed data from the FAQ documents

**Files:**
- Create: `backend/scripts/__init__.py`, `backend/scripts/seed.py`, `backend/tests/test_seed.py`
- Create, not committed: `docs/seed/knowledge.json`, `docs/seed/links.json`

**Interfaces:**
- Produces `seed(folder: str) -> dict[str, int]`: reads `knowledge.json` (list of `{source, section, question, answer}`) and `links.json` (list of `{name, description, cat, url, active}`), fills a table only if it is empty, and returns how many rows it added to each, for example `{"knowledge": 180, "links": 30}`. Run as `python -m scripts.seed ../docs/seed`; it prints that dict.

- [ ] **Step 1: Write the failing test in `tests/test_seed.py`.** It writes a one-entry `knowledge.json` and a one-entry `links.json` into `tmp_path`, and asserts `seed(tmp_path) == {"knowledge": 1, "links": 1}`, then `seed(tmp_path) == {"knowledge": 0, "links": 0}`, then that `db.select("links")[0]["active"] is True`.

- [ ] **Step 2: Run** `venv/bin/pytest tests/test_seed.py -q`. Expected: FAIL. **Implement** `scripts/seed.py`. **Run again.** Expected: PASS.

- [ ] **Step 3: Build `docs/seed/links.json`** from the `LINKS` array in `docs/mockups/index.html` (30 links, same names, descriptions, categories and order). "Log a question" keeps the address `#questions`.

- [ ] **Step 4: Build `docs/seed/knowledge.json`** from `docs/FAQ-CCI REBOOT CAMP 2026.docx` and `docs/REGIONAL FAQ's- REBOOT CAMP .docx` (convert with `textutil -convert txt`). Rules:
  - Every `Q:` / `A:` pair is one entry; `section` is the heading above it in sentence case; `source` is `General FAQ`. Copy answers as written, fixing only stray spaces. Do not correct facts.
  - "Key contact details": one entry per unit, question `Who do I contact for <unit>?`, answer the names and numbers as written.
  - Campus team leads: one entry per row, question `Who is the follow-up lead for CCI <campus>?`, answer `<name>, <role>: <number>`.
  - Campus addresses: one entry per campus, question `Where is <campus> and when are its services?`, answer the address, Sunday times and Wednesday time.
  - Cell churches and seed campuses: one entry per continent listing the names.
  - Regional division and viewing centres: one entry each. Leave Abuja out of the viewing centres answer, since the document gives no address for it.
  - Giving: one entry, `How can someone give or partner with Reboot Camp?`, answered by pointing to the links named "Reboot Camp giving" and "Partner with Reboot Camp".
  - The campus, lead and cell tables appear in both documents; load them once with `source` `Regional FAQ`.
  - Skip the "LINKS" lists (they are links, not knowledge) and the sections that are pictures (directions from major bus stops, regional campus breakdown). List what was skipped in the task report.

- [ ] **Step 5: Check the seed.** Run `DATABASE_URL=memory venv/bin/python -c "from scripts.seed import seed; print(seed('../docs/seed'))"`. Expected: both counts above zero, `links` exactly 30. Then confirm `git status --short` shows nothing under `docs/seed`.

- [ ] **Step 6: Commit** `backend/scripts` and the test with the message "Add the script that loads the starting knowledge and links".

---

### Task 7: The team page

**Files:**
- Create: `frontend/package.json`, `frontend/.env.example`, `frontend/pages/_app.jsx`, `frontend/pages/index.jsx`, `frontend/components/Gate.jsx`, `frontend/components/Ezra.jsx`, `frontend/components/QrModal.jsx`, `frontend/lib/api.js`, `frontend/lib/utils.js`, `frontend/lib/constants.js`, `frontend/styles/globals.css`, `frontend/styles/Directory.module.css`, `frontend/public/ezra.png`

**Interfaces:**
- Consumes the Task 2 to 4 routes.
- Produces in `lib/api.js` (base `NEXT_PUBLIC_API_URL`, default `http://localhost:8000`): every request sends `Authorization: Bearer <localStorage rd_token>`; a 401 from any route except `/login` clears `rd_token` and `rd_role` and reloads the page. Exports: `login(passcode)`, `fetchConfig()`, `fetchLinks()`, `fetchAnnouncements()`, `askEzra(question, history)`, `logQuestion(data)`, `fetchMyQuestions(name)`, `wakeBackend()`, and for Task 8 `adminList(resource)`, `adminCreate(resource, data)`, `adminUpdate(resource, id, data)`, `adminDelete(resource, id)`, `adminQuestions(status)`, `adminAnswer(id, data)`.
- Produces `lib/constants.js`: `DESKS`, `FOLLOW_UPS` (the Global Constraints lists), `LOST_FORM_URL` and `LOST_SHEET_URL` from `NEXT_PUBLIC_LOST_FORM_URL` and `NEXT_PUBLIC_LOST_SHEET_URL`, `SESSIONS` (Thursday Evening, Friday Morning, Friday Evening, Saturday Morning, Saturday Vigil, Sunday Service), and `SAMPLE_ITEMS` (the four example lost items from the mock-up).
- Produces `<Gate role="team" | "admin">{({ signOut }) => …}</Gate>`. For `team` it first asks `GET /config`; when no team passcode is required it shows the page straight away. Otherwise, and always for `admin`, it shows a passcode box until `rd_token` exists with a role that is enough (`admin` satisfies `team`); stores `rd_token` and `rd_role`; shows the server's message on a wrong passcode; an admin page opened with a team token shows "This page is for leads" with a way to sign in again. `signOut` is undefined when nothing was signed in to.
- The member's name is not part of signing in. The question form's "Your name" box saves it to `rd_name` on submit and is pre-filled from it afterwards.
- Produces `<QrModal link onClose />` (the Ajah QR pop-up: name, QR, address, Open Link, Copy, Close) and `<Ezra onLog={question => …} onQr={link => …} />`.

Behaviour to build, all visible in `docs/mockups/index.html`:
- **Header and tabs:** "Reboot Info Desk"; tabs Links, Announcements, Questions, Lost & Found; pills on a laptop, bottom bar on a phone.
- **Links (landing):** moving announcements bar with "See all N" (hidden when there are none); search; category filter built from the links; grid/list switch; tiles with "QR Code" and "Copy Link". A link whose address starts with `#` is an in-app link: its main button reads "Open form" and switches to that tab, and Copy Link copies the page address plus that `#…`. On load the page opens the tab named in `location.hash` if there is one.
- **Announcements:** cards, newest first, with the date and time in Lagos time.
- **Questions:** the form (name pre-filled from `rd_name`, desk, question, follow-up radios, optional attendee contact), then "My questions" from `fetchMyQuestions(rd_name)` (empty until a name is known), reloaded when the tab opens and after a submit. Answered ones show the answer and who answered.
- **Lost & Found:** two buttons, "Log a found item ↗" (`LOST_FORM_URL`) and "Open the records sheet ↗" (`LOST_SHEET_URL`), each hidden when its address is unset. Below them, the mock-up's search box, session filter and item cards, running on the four example items from the mock-up (kept in `lib/constants.js` as `SAMPLE_ITEMS`), under a clearly visible banner: "Example items. Search and collection records go live once the records sheet is connected. Until then, record collections in the sheet." "Record collection" works on the examples in the page only and saves nothing.
- **Ezra:** hovering angel bottom-right; chat window (sheet on phones); sends the last 6 earlier messages as history; each answer shows its sources as "Source: <label>", and tapping one shows the entry's question and answer (the public-knowledge source has none and does not open); link cards have "QR code" (calls `onQr`) and "Copy link"; an `unsure` answer shows "Log this question", which closes the chat, opens the Questions tab and fills the question in. Chips: "Gate opening time", "Shuttle buses", "Where is the venue?". Footer note: "Ezra can get things wrong. If unsure, escalate to your lead."
- **Footer:** "Reboot Camp 2026 Info Desk · Admin" (to `/admin`) and "Sign out".

- [ ] **Step 1: Scaffold.** Copy `package.json` (rename to `rebootdesk-frontend`), `pages/_app.jsx`, `lib/utils.js`, `styles/globals.css` and `public/ezra.png` from `/Users/macbook/Documents/Ceo/infodesk-hub/frontend`. Run `npm install`.

- [ ] **Step 2: Build** `lib/api.js`, `lib/constants.js`, `Gate.jsx`, `QrModal.jsx`, `Ezra.jsx`, `index.jsx` and `Directory.module.css`. Start `index.jsx` and `Ezra.jsx` from the Ajah files of the same name; take the CSS from the `<style>` block of `docs/mockups/index.html` (it is the Ajah CSS plus the new form, pill, source and answer styles). Data is fetched in the browser after sign-in; there is no `getStaticProps`, because the data is private.

- [ ] **Step 3: Verify the build.** Run `npm run build`. Expected: compiles with no errors.

- [ ] **Step 4: Verify in the cmux browser.** Start the backend with `DATABASE_URL=memory TEAM_PASSCODE=team ADMIN_PASSWORD=admin JWT_SECRET=dev venv/bin/python -c "from scripts.seed import seed; import uvicorn, main; seed('../docs/seed'); uvicorn.run(main.app, port=8000)"`, run `npm run dev`, and open `http://localhost:3000` with `cmux browser open`. Check, and screenshot each at 390px and at laptop width:
  1. A wrong passcode shows "Wrong passcode"; `team` gets in. Restart the backend without `TEAM_PASSCODE` and confirm the page opens with no passcode box and no "Sign out".
  2. Thirty link tiles; search "map" narrows them; QR Code opens the pop-up; "Log a question" opens the form.
  3. Submitting the form adds the question to "My questions" as Open.
  3b. Lost & Found shows the example banner; searching "wallet" leaves one item; "Record collection" on an item marks it Collected.
  4. Ezra: "What time does the gate open daily?" returns the 5 am answer with a source (matching, since no AI key is set); "Can I collect a certificate?" returns the not-sure message and "Log this question" fills the form.
  5. `document.documentElement.scrollWidth === innerWidth` at 390px on every tab.

- [ ] **Step 5: Commit** `frontend/` with the message "Add the team page: links with QR codes, announcements, the question form and Ezra".

---

### Task 8: The admin page

**Files:**
- Create: `frontend/pages/admin.jsx`, `frontend/styles/Admin.module.css`

**Interfaces:**
- Consumes `Gate`, the admin exports of `lib/api.js`, and the Task 5 routes.

Behaviour to build, all visible in `docs/mockups/admin.html`:
- Wrapped in `<Gate role="admin">`. Side rail (top bar with a scrolling row on phones): Questions (badge = open count, red when above zero), Ezra's Knowledge, Links & QR Codes, Announcements, each with its row count; "View Info Desk" (to `/`) and "Sign Out".
- **Questions:** filters Open, Answered, All; columns Question (with time), Logged by (name and desk), Follow-up (with the attendee contact under it when present), Status, Action. "Answer" opens a box showing the question, an answer field, a "Your name" field (saved to and pre-filled from `rd_name`) and a ticked "Teach Ezra this answer" option; saving calls `adminAnswer` with that name as `answered_by`. A 409 shows the server's message and reloads the list. Answered rows show the answer under the question.
- **Knowledge, Links, Announcements:** table with Edit and Delete; "+ Add …" opens a form; Delete asks "Delete this?" inside the page first. Knowledge has a search box filtering on question and answer. Links and announcements have a "Show to the team" tick. Drive the three from one table-and-form component and a field list per resource.
- The Questions list reloads every 30 seconds while that section is open, so a lead sees new questions without refreshing.

- [ ] **Step 1: Build** `admin.jsx` and `Admin.module.css`, taking the CSS from the `<style>` block of `docs/mockups/admin.html`.

- [ ] **Step 2: Verify the build.** Run `npm run build`. Expected: compiles with no errors.

- [ ] **Step 3: Verify in the cmux browser** against the same local backend, at laptop width and at 390px:
  1. Signing in at `/admin` with the team passcode shows "This page is for leads"; `admin` gets in.
  2. The question logged in Task 7 is listed as Open. Answer it with "Teach Ezra" ticked. It moves to Answered and the Knowledge count rises by one.
  3. On the team page, Ezra now answers that question with the source "Online desk", and "My questions" shows it Answered.
  4. Add an announcement; it appears in the team page's moving bar after a reload. Hide a link; it disappears from the team page.
  5. No sideways scroll at 390px in any section.

- [ ] **Step 4: Commit** with the message "Add the admin page for leads and the online desk".

---

### Task 9: Choose the model, deploy, and check it live

**Files:**
- Create: `backend/scripts/model_test.py`, `README.md` (replace the two-line one)

**Interfaces:**
- Produces `python -m scripts.model_test ../docs/seed <provider:model> …`, where provider is `groq` or `openrouter`. For each model and each of ten fixed questions it prints the seconds taken, the answer and the sources cited, then a per-model line: answered-with-source count out of 9, and whether the unanswerable question got the not-sure message. The ten questions: nine drawn from the FAQ, of which three are loosely worded ("abeg where person fit park?", "wetin time gate dey open", "my pikin dey with me, where the children dey stay?"), and one with no answer in the knowledge base ("Can attendees collect certificates at the camp?"). It reuses `ezra.build_context`, `ezra.parse_reply` and the system prompt; it does not go through the fallback.

These steps need the owner's accounts. Ask for each value when its step comes up; never write one into a committed file.

- [ ] **Step 1: Write `scripts/model_test.py`** and run it with the owner's keys against three candidates: the Groq default, `qwen/qwen3.7-flash` on OpenRouter, and Claude Haiku 5.5 on OpenRouter (confirm each model's exact id in the provider's model list first). Show the owner the summary lines and set `GROQ_MODEL` and `OPENROUTER_MODEL` to their choice of main and backup.

- [ ] **Step 2: Database.** The owner creates a Supabase project (region Frankfurt, or whichever matches Render) and supplies the pooled connection string. Run `TEST_DATABASE_URL=<it> venv/bin/pytest tests/test_db_live.py -q` (expected: 4 passed), then `DATABASE_URL=<it> venv/bin/python -m scripts.seed ../docs/seed` (expected: the counts from Task 6).

- [ ] **Step 3: Backend on Render.** New web service from `seunboy1/rebootdesk`, root directory `backend`, build `pip install -r requirements.txt`, start `uvicorn main:app --host 0.0.0.0 --port $PORT`, the paid always-on plan, same region as Supabase. Environment: `DATABASE_URL`, `ADMIN_PASSWORD`, `JWT_SECRET` (64 random characters), `TEAM_PASSCODE` only if the unit decides the team page needs one, `FRONTEND_URL`, `GROQ_API_KEY`, `GROQ_MODEL`, `OPENROUTER_API_KEY`, `OPENROUTER_MODEL`. Expected: `curl https://<render address>/health` returns `{"status":"ok"}`.

- [ ] **Step 4: Site on Vercel.** Import the repository, root directory `frontend`, environment `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_LOST_FORM_URL`, `NEXT_PUBLIC_LOST_SHEET_URL`. Then set Render's `FRONTEND_URL` to the Vercel address.

- [ ] **Step 5: Live check, in the cmux browser and on the owner's phone.** Repeat the Task 7 and Task 8 check lists against the live addresses, plus: Ezra answers "abeg where person fit park?" with a source in under five seconds; a second question in the same chat ("and is it safe?") is understood as a follow-up.

- [ ] **Step 6: Write `README.md`**: what RebootDesk is, the file layout above, the environment variables, how to run it locally in memory mode, how to seed, and how to run the tests. No passcodes, keys, phone numbers or team-only links.

- [ ] **Step 7: Commit** with the message "Add the model comparison script and the README", and push.

- [ ] **Step 8: Report to the owner** what is live, what was skipped from the FAQ documents in Task 6, and the two items waiting on the team leads: the scenario and code-of-conduct text for Ezra, and access to the Lost and Found sheet.
