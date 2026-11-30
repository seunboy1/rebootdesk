"""Ezra, the info desk chat helper.

Every question goes to a model together with the whole knowledge base, and the
model must name the items it used. An answer that names none is thrown away.
If no model answers, we fall back to matching the question against the FAQ.
"""
import re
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
PUBLIC_SOURCE = {"label": "Public knowledge about CCI, not from the camp documents", "question": "", "answer": ""}
SYSTEM = (
    "You are Ezra, the helper for the Reboot Camp 2026 information desk team. You are talking to a team\n"
    "member who will pass your answer to an attendee. Answer only from the INFORMATION below, in at most\n"
    "three short sentences, in plain English. If the answer is not there, say you are not sure. Never\n"
    "guess, and never write a phone number or web address that is not in the INFORMATION. If a LINK would\n"
    "help, mention its exact name. Decline anything that is not about Reboot Camp or CCI.\n"
    "End with one last line listing every item you used, like this: REFS: K12, A1, L3\n"
    "One exception: if the question is about Celebration Church International in general, not about Reboot\n"
    "Camp arrangements, and the answer is well-known public information of the kind on joincci.org, you\n"
    "may answer from that, and the last line must then be: REFS: PUBLIC\n"
    "Never use that exception for camp times, places, people or phone numbers.\n"
    "If you are not sure, the last line must be: REFS: NONE"
)

_cache = {"data": None}


def refresh() -> None:
    """Forget the loaded knowledge; the next question reads it again. Called after every admin save."""
    _cache["data"] = None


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


def build_context(knowledge: List[dict], announcements: List[dict], links: List[dict]) -> str:
    """Everything Ezra may answer from, one numbered line per item."""
    return "\n".join(
        [f"[K{i}] ({_label(k)}) Q: {k['question']} A: {k['answer']}" for i, k in enumerate(knowledge, 1)]
        + [f"[A{i}] ANNOUNCEMENT: {a['title']}: {a['message']}" for i, a in enumerate(announcements, 1)]
        + [f"[L{i}] LINK: {l['name']}: {l['description']}" for i, l in enumerate(links, 1)]
    )


def parse_reply(text: str) -> Tuple[str, List[str]]:
    """'Gates open at 5 am.\\nREFS: K1, L2' -> ('Gates open at 5 am.', ['K1', 'L2']). No REFS line means no refs."""
    lines = text.strip().splitlines()
    last = re.match(r"^\W*refs\s*:(.*)$", lines[-1], re.I) if lines else None
    if not last:
        return text.strip(), []
    return "\n".join(lines[:-1]).strip(), re.findall(r"[KAL]\d+|PUBLIC", last.group(1).upper())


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

        def cited(letter: str, items: List[dict]) -> List[dict]:
            # a ref to an item that doesn't exist is dropped
            numbers = [int(r[1:]) for r in refs if r[0] == letter and r != "PUBLIC"]
            return [items[n - 1] for n in numbers if 1 <= n <= len(items)]

        sources = [_source(k) for k in cited("K", knowledge)] + [
            {"label": "Announcement", "question": a["title"], "answer": a["message"]} for a in cited("A", announcements)]
        if sources:
            return {"answer": answer, "sources": sources, "unsure": False,
                    "links": [{"id": l["id"], "name": l["name"], "url": l["url"]} for l in cited("L", links)[:3]]}
        if "PUBLIC" in refs:
            return {"answer": answer, "sources": [PUBLIC_SOURCE], "links": [], "unsure": False}
        return not_sure  # an answer with no source is not trusted

    # no model answered: match the question against the FAQ questions
    keys = [w for w in _words(question) if w not in STOP and len(w) > 2]
    best, entry = max(((_score(keys, k["question"]), k) for k in knowledge), key=lambda p: p[0], default=(0.0, None))
    if best >= 0.6:
        return {"answer": entry["answer"], "sources": [_source(entry)], "links": [], "unsure": False}
    return not_sure


def _providers() -> list:
    s = settings
    chain = [
        ("https://api.groq.com/openai/v1/chat/completions", s.groq_api_key, s.groq_model),
        ("https://openrouter.ai/api/v1/chat/completions", s.openrouter_api_key, s.openrouter_model),
    ]
    return [p for p in chain if p[1]]


def _ask_models(system: str, messages: List[dict]) -> Optional[str]:
    """Try each provider in order; the first non-empty answer wins."""
    for url, key, model in _providers():
        try:
            r = httpx.post(
                url,
                headers={"Authorization": f"Bearer {key}"},
                json={
                    "model": model,
                    "messages": [{"role": "system", "content": system}] + messages,
                    "max_tokens": 500,
                    "temperature": 0.2,
                },
                timeout=settings.ai_timeout_seconds,
            )
            r.raise_for_status()
            text = (r.json()["choices"][0]["message"]["content"] or "").strip()
            if text:
                return text
        except Exception:
            continue  # down, slow or out of credit: try the next one
    return None


def _knowledge():
    """Loaded once and kept in memory, so a question never waits on the database."""
    if _cache["data"] is None:
        _cache["data"] = (db.select("knowledge"), db.select("announcements", newest_first=True, active=True),
                          db.select("links", active=True))
    return _cache["data"]


def answer(question: str, history: List[dict]) -> dict:
    knowledge, announcements, links = _knowledge()
    # looked up here, not at import, so a test can swap the model call
    ask = (lambda system, messages: _ask_models(system, messages)) if _providers() else None
    return reply(question, history, knowledge, announcements, links, ask)
