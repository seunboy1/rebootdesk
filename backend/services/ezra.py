"""Ezra, the info desk chat helper.

Every question goes to a model together with the whole knowledge base, and the
model must name the items it used. An answer that names none is thrown away.
If no model answers, we fall back to matching the question against the FAQ.
"""
import json
from urllib.parse import urlparse
import logging
import re
import threading
import time
from typing import Callable, List, Optional, Tuple

import httpx

from config import get_settings
from services import db

settings = get_settings()

STOP = set(
    "a an the is are was am be do does did i me my we our you your to for of in on at and or it this "
    "that there here can could would should please how what where when which who whats link links "
    "form page get find need want have about with reboot camp".split()
)
NOT_SURE = "I'm not sure about that one. It isn't in what I've been given, so please don't guess."
UNCLEAR = "I don't quite understand the question. Could you ask it again more clearly? For example: \"What time does the gate open?\""
OUT_OF_SCOPE = "That's outside what I can help with, as I only cover Reboot Camp and CCI. What would you like to know about Reboot Camp?"
PUBLIC_SOURCE = {"label": "Public knowledge about CCI, not from the camp documents", "question": "", "answer": ""}
SYSTEM = (
    "You are Ezra, the helper for the Reboot Camp 2026 information desk team. You are talking to a team\n"
    "member who will pass your answer to an attendee. Answer only from the INFORMATION below, in at most\n"
    "three short sentences of plain English (no bold, headings or lists), or one short sentence for each thing\n"
    "they ask if they ask several. You may reword, but keep every fact, name, time, place and direction\n"
    "exactly as the INFORMATION gives it. If the answer is not there, say you are not sure. If they ask several\n"
    "separate things, answer each one the INFORMATION covers, and say in a few words which one you are not sure\n"
    "of; use REFS: NONE only when it covers none of them. The team member\n"
    "works at the information desk, so never tell them to ask the Information Desk: say what to do, or to ask\n"
    "their Supervisor. Never\n"
    "guess, and never write a phone number or web address that is not in the INFORMATION. If a LINK would\n"
    "help, mention its exact name. It appears under your answer as a card, so don't describe the card and\n"
    "never say you lack its address. If the item you use gives a web address, copy it into your answer exactly.\n"
    "If the question is not about Reboot Camp, CCI or its church programmes (for example sport, news,\n"
    "homework or general chat), write nothing but this one line: REFS: OUT\n"
    "If the message is too unclear to answer (for example one word such as \"help\" or \"link\"), write nothing\n"
    "but this one line: REFS: UNCLEAR\n"
    "End with one last line listing every item you used, like this: REFS: K12, A1, L3\n"
    "Use those codes only on that last line, never inside your sentences.\n"
    "One exception: if the question is about Celebration Church International in general, not about Reboot\n"
    "Camp arrangements, and the answer is well-known public information of the kind on joincci.org, you\n"
    "may answer from that, and the last line must then be: REFS: PUBLIC\n"
    "Never use that exception for camp times, places, people or phone numbers.\n"
    "If you are not sure, the last line must be: REFS: NONE"
)

_cache = {"data": None, "stale": False, "retry_at": 0.0}
_lock = threading.Lock()
_down_until = {}  # (provider address, model) -> when to try it again
_no_credit = set()  # (provider address, model) whose account said it has no money left


def refresh() -> None:
    """Mark the loaded knowledge as out of date; the next question reads it again. Called after every admin save.

    The old copy is kept until the new one has loaded, so Ezra keeps answering if the database is briefly down.
    """
    with _lock:
        _cache.update(stale=True, retry_at=0.0)


def reset() -> None:
    """Start from nothing. For the tests."""
    with _lock:
        _cache.update(data=None, stale=False, retry_at=0.0)
    _down_until.clear()
    _no_credit.clear()


def _words(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _same(a: str, b: str) -> bool:
    """give ~ giving, member ~ membership, class ~ classes."""
    short = min(len(a), len(b))
    n = max(3, short - 1)
    # 3-letter words only match near-twins (map ~ maps), so "pre" doesn't match "president"
    return a[:n] == b[:n] and (short >= 4 or abs(len(a) - len(b)) <= 1)


def _score(keys: List[str], text: str) -> float:
    """Share of the question's keywords found in text."""
    words = _words(text)
    return sum(any(_same(k, w) for w in words) for k in keys) / len(keys) if keys else 0.0


def _label(entry: dict) -> str:
    return f"{entry['source']} › {entry['section']}" if entry["section"] else entry["source"]


def _source(entry: dict) -> dict:
    return {"label": _label(entry), "question": entry["question"], "answer": entry["answer"]}


def _line(text: str) -> str:
    """Squeeze to one line, so text someone typed can't pose as a separate numbered item."""
    return " ".join(str(text).split())


def build_context(knowledge: List[dict], announcements: List[dict], links: List[dict]) -> str:
    """Everything Ezra may answer from, one numbered line per item."""
    return "\n".join(
        [f"[K{i}] ({_line(_label(k))}) Q: {_line(k['question'])} A: {_line(k['answer'])}" for i, k in enumerate(knowledge, 1)]
        + [f"[A{i}] ANNOUNCEMENT: {_line(a['title'])}: {_line(a['message'])}" for i, a in enumerate(announcements, 1)]
        + [f"[L{i}] LINK named \"{_line(l['name'])}\", for: {_line(l['description'])}" for i, l in enumerate(links, 1)]
    )


# a space or dot only counts inside a number when a digit follows, so "5080233000.\n4) ..." isn't read as 50802330004
_NUMBER = re.compile(r"\+?\d(?:[\d()\-]|[ \t.](?=[\d(])){5,}\d")
_ADDRESS = re.compile(
    r"(?:https?://|www\.)\S+|\b[\w\-]+(?:\.[\w\-]+)*\.(?:com|org|net|ng|co|io|app|ly|shop|uk|us|ca|me|info)\b(?:/\S*)?", re.I)


_HEDGE = re.compile(r"\bnot (?:sure|certain)\b|\bI (?:don't|do not) have\b|\b(?:information|it|this|that|they) (?:doesn't|does not|don't|do not)"
                    r" (?:say|list|give|mention|confirm|show|include|name|cover)\b", re.I)


def _grounded(answer: str, allowed: str) -> bool:
    """False if the answer holds a phone number or web address that is not in the text it was allowed to use."""
    digits = re.sub(r"\D", "", allowed)
    for run in _NUMBER.findall(answer):
        number = re.sub(r"\D", "", run)
        if len(number) >= 7 and number not in digits:
            return False
    return all(a.rstrip(".,;:)!?").lower() in allowed.lower() for a in _ADDRESS.findall(answer))


def parse_reply(text: str) -> Tuple[str, List[str]]:
    """'Gates open at 5 am.\\nREFS: K1, L2' -> ('Gates open at 5 am.', ['K1', 'L2']). No REFS line means no refs."""
    found = list(re.finditer(r"(?<![A-Za-z])refs\s*:([^\n]*)", text, re.I))
    # it only counts at the very end, on its own line or after the last sentence
    if not found or text[found[-1].end():].strip():
        return text.strip(), []
    last = found[-1]
    return text[:last.start()].rstrip(" *_`\n"), re.findall(r"[KAL]\d+|PUBLIC|OUT|UNCLEAR", last.group(1).upper())


def _dropped(answer: str, sources: List[dict], shown: List[dict]) -> List[dict]:
    """Web addresses in the cited entries that the reworded answer left out, as link cards, so none is lost."""
    cards = []
    for s in sources:
        # with https:// or www., or a bare address with a path (app.joincci.org/r/rc26reg); never part of an email
        for m in re.finditer(r"(?<![@\w.])(?:https?://|www\.)[^\s)]+|(?<![@\w.])[\w-]+(?:\.[\w-]+)+/[^\s)]*", s["answer"]):
            written = m.group().rstrip(".,;:!?")
            url = written if written.startswith("http") else f"https://{written}"
            if written in answer or url in answer or any(c["url"] == url for c in shown + cards):
                continue
            # "...using the 2026 LOST AND FOUND FORMS (Responses) (https://...)": the words before the bracket name it
            before = s["answer"][:m.start()].rstrip()
            words = re.split(r"\d+\.\s|[.:;]\s", before[:-1])[-1] if before.endswith("(") else ""
            words = " ".join(words.split()[-8:])
            words = re.sub(r"^(?:.*\busing|.*\bat|.*\bvia)\s+", "", words).removeprefix("the ").strip(" -")
            cards.append({"id": url, "name": words or s["label"].split(" › ")[-1], "url": url})
    return cards


def reply(question: str, history: List[dict], knowledge: List[dict], announcements: List[dict], links: List[dict],
          ask: Optional[Callable[[str, List[dict]], Optional[str]]] = None) -> dict:
    """Pure answer logic. `ask(system, messages)` calls the models, or is None to skip them."""
    not_sure = {"answer": NOT_SURE, "sources": [], "links": [], "unsure": True}

    text = None
    if ask:
        messages = [{"role": "user" if h["me"] else "assistant", "content": h["text"]} for h in history[-6:]]
        text = ask(f"{SYSTEM}\n\nINFORMATION\n{build_context(knowledge, announcements, links)}",
                   messages + [{"role": "user", "content": question}])
    if text:
        answer, refs = parse_reply(text)
        if refs == ["OUT"]:
            return {"answer": OUT_OF_SCOPE, "sources": [], "links": [], "unsure": False}  # fixed wording, nothing to log
        if refs == ["UNCLEAR"]:
            return {"answer": UNCLEAR, "sources": [], "links": [], "unsure": False}
        answer = re.sub(r"\s*\((?:[KAL]\d+[,\s]*)+\)", "", answer)  # a stray "(K17)" means nothing to the team member
        answer = re.sub(r"(?:^|(?<=[.!?]))[^.!?]*(?<![A-Za-z])[KAL]\d+\b[^.!?]*[.!?]", "", answer).strip()  # nor "This is from K17."
        answer = answer.replace("**", "")  # the chat shows plain text

        def cited(letter: str, items: List[dict]) -> List[dict]:
            # a ref to an item that doesn't exist is dropped
            numbers = [int(r[1:]) for r in refs if r[0] == letter and r != "PUBLIC"]
            return [items[n - 1] for n in numbers if 1 <= n <= len(items)]

        sources = [_source(k) for k in cited("K", knowledge)] + [
            {"label": "Announcement", "question": a["title"], "answer": a["message"]} for a in cited("A", announcements)]
        # "what is the testimony link?" is answered by the link itself
        sources = sources or [{"label": f"Links tab › {l['name']}", "question": "", "answer": ""} for l in cited("L", links)]
        # a phone number or web address must come from what was cited, never from the model's own head
        cited_text = " ".join(f"{s['question']} {s['answer']}" for s in sources) + " " + " ".join(l["url"] for l in links)
        if sources and _grounded(answer, cited_text):
            shown = [{"id": l["id"], "name": l["name"], "url": l["url"]} for l in cited("L", links)[:3]]
            # "...I'm not sure about the wifi": the team member gets the Log this question button too
            return {"answer": answer, "sources": sources, "unsure": bool(_HEDGE.search(answer)), "links": shown + _dropped(answer, sources, shown)}
        if not sources and "PUBLIC" in refs and _grounded(answer, ""):
            return {"answer": answer, "sources": [PUBLIC_SOURCE], "links": [], "unsure": False}
        return not_sure  # an answer with no source is not trusted

    # no model answered: match the question against the FAQ questions
    asked = _words(question)
    keys = [w for w in asked if w not in STOP and len(w) > 2]

    def rank(entry: dict) -> tuple:
        theirs = _words(entry["question"])
        # asked word for word wins outright; then the share of our keywords they have; then, to split ties
        # such as "When is the camp?" against "Where is the camp?", the share of their words we used
        return (theirs == asked, _score(keys, entry["question"]), sum(w in asked for w in theirs) / len(theirs) if theirs else 0.0)

    entry = max(knowledge, key=rank, default=None)
    if entry and (rank(entry)[0] or rank(entry)[1] >= 0.6):
        return {"answer": entry["answer"], "sources": [_source(entry)], "links": [], "unsure": False}
    return not_sure


def _providers() -> list:
    s = settings
    chain = [
        ("https://api.groq.com/openai/v1/chat/completions", s.groq_api_key, s.groq_model),
        ("https://openrouter.ai/api/v1/chat/completions", s.openrouter_api_key, s.openrouter_model),
        ("https://openrouter.ai/api/v1/chat/completions", s.openrouter_api_key, s.openrouter_backup_model),
    ]
    return [p for p in chain if p[1] and p[2]]


# the model thinks before it writes, and that counts towards max_tokens: a hard question used about 900 of 800 and was cut off
def _ask_models(system: str, messages: List[dict], max_tokens: int = 2500, timeout: Optional[float] = None) -> Optional[str]:
    """Try each provider in order; the first non-empty answer wins."""
    for url, key, model in _providers():
        # The knowledge base is the same for every question. Marked like this, OpenRouter re-reads it from
        # its own short-lived copy at about a tenth of the price, and faster.
        lead = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}] if "openrouter.ai" in url else system
        if time.time() < _down_until.get((url, model), 0):
            continue  # it failed a moment ago: don't make every question wait on it again
        try:
            r = httpx.post(
                url,
                headers={"Authorization": f"Bearer {key}"},
                json={
                    "model": model,
                    "messages": [{"role": "system", "content": lead}] + messages,
                    "max_tokens": max_tokens,
                    "temperature": 0.2,
                },
                timeout=timeout or settings.ai_timeout_seconds,
            )
            r.raise_for_status()
            text = (r.json()["choices"][0]["message"]["content"] or "").strip()
            _no_credit.discard((url, model))
            if text:
                return text
        except Exception as e:
            logging.warning("Ezra: %s failed (%r); skipping it for a minute", model, e)
            _down_until[(url, model)] = time.time() + 60  # down, slow or out of credit: leave it alone for a minute
            if getattr(getattr(e, "response", None), "status_code", None) == 402:
                _no_credit.add((url, model))
    return None


def similar(question: str, entries: List[dict]) -> Optional[dict]:
    """The entry that asks the same thing as `question`, as the model judges it. None if none does, or no model answers."""
    listing = "\n".join(f"{i}. {_line(e['question'])}" for i, e in enumerate(entries, 1))
    text = _ask_models("You match questions. Reply with only the number of the listed question that asks the same thing "
                       "as the new one, or NONE if none does.", [{"role": "user", "content": f"LISTED\n{listing}\n\nNEW: {question}"}])
    n = re.fullmatch(r"\s*(\d+)\s*\.?\s*", text or "")
    return entries[int(n.group(1)) - 1] if n and 1 <= int(n.group(1)) <= len(entries) else None


COMPARE = (
    "You keep an FAQ knowledge base up to date from a document. EXISTING lists the current entries, numbered.\n"
    "Read the DOCUMENT and return a JSON list with one object for every question and answer in it that is not in\n"
    "EXISTING, or whose answer there is different: {\"k\": number of the EXISTING entry it replaces, or null if new,\n"
    "\"section\": the document's heading for it, \"question\": ..., \"answer\": ...}. Copy the document's wording\n"
    "exactly: never reword, shorten or add facts. Leave out entries that say the same as EXISTING. Return [] if\n"
    "nothing is new. Return only the JSON list."
)


def compare(text: str, entries: List[dict]) -> List[dict]:
    """What a document adds to or changes in `entries`, for a lead to review. RuntimeError if no model could read it."""
    listing = "\n".join(f"[{i}] Q: {_line(e['question'])} A: {_line(e['answer'])}" for i, e in enumerate(entries, 1))
    reply_text = _ask_models(f"{COMPARE}\n\nEXISTING\n{listing}", [{"role": "user", "content": f"DOCUMENT\n{text}"}],
                             max_tokens=16000, timeout=240)
    try:
        items = json.loads(reply_text[reply_text.index("["):reply_text.rindex("]") + 1])
    except (TypeError, ValueError, AttributeError):
        if reply_text is None and _providers() and all((url, model) in _no_credit for url, _, model in _providers()):
            raise RuntimeError("Ezra's AI credit has run out, so it can't read documents (and is answering questions "
                               "from the FAQ wording only). Top up the OpenRouter account, then try again.")
        raise RuntimeError("Ezra couldn't read this document just now. Please try again in a minute.")
    changes = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        question, answer = str(item.get("question") or "").strip(), str(item.get("answer") or "").strip()
        k = item.get("k")
        old = entries[k - 1] if isinstance(k, int) and 1 <= k <= len(entries) else None
        if not question or not answer or (k is not None and not old):
            continue  # half an entry, or a number that isn't on the list
        if old and " ".join(old["answer"].split()) == " ".join(answer.split()) and old["question"].strip() == question:
            continue  # nothing changed after all
        changes.append({"id": old["id"] if old else None, "source": old["source"] if old else "",
                        "section": old["section"] if old else str(item.get("section") or "").strip(),
                        "question": question, "answer": answer,
                        "old_question": old["question"] if old else "", "old_answer": old["answer"] if old else ""})
    return changes


def _giving(accounts: List[dict]) -> List[dict]:
    """The Giving tab's bank accounts, as entries Ezra can cite, so an edit there reaches Ezra too."""
    return [{"source": "Giving tab", "section": "Bank accounts", "question": f"What are the {g['bank']} account details for giving?",
             "answer": f"Account name: {g['account_name']}. Account number: {g['account_number']} ({g['bank']}). {g['note']}".strip()}
            for g in accounts]


def _knowledge():
    """Loaded once and kept in memory, so a question never waits on the database."""
    with _lock:
        if _cache["data"] is None or (_cache["stale"] and time.time() >= _cache["retry_at"]):
            try:
                _cache["data"] = (db.select("knowledge") + _giving(db.select("giving", active=True)),
                                  db.select("announcements", newest_first=True, active=True), db.select("links", active=True))
                _cache["stale"] = False
            except Exception:
                if _cache["data"] is None:
                    raise
                # keep answering from the last good copy, and try the database again shortly
                logging.exception("could not reload Ezra's knowledge")
                _cache["retry_at"] = time.time() + 15
        return _cache["data"]


def answer(question: str, history: List[dict]) -> dict:
    knowledge, announcements, links = _knowledge()
    # looked up here, not at import, so a test can swap the model call
    ask = (lambda system, messages: _ask_models(system, messages)) if _providers() else None
    return reply(question, history, knowledge, announcements, links, ask)
