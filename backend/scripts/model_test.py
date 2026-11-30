"""Compare candidate models for Ezra on real questions.

    GROQ_API_KEY=... OPENROUTER_API_KEY=... python -m scripts.model_test ../docs/seed groq:openai/gpt-oss-20b openrouter:qwen/qwen3.7-flash

Each model answers the same ten questions with the whole knowledge base in
front of it, exactly as Ezra would send it. Nine have an answer in the FAQ
(three are loosely worded); the last one has none and should get "not sure".
"""
import json
import os
import sys
import time
from pathlib import Path

import httpx

from services import ezra

URLS = {
    "groq": ("https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1/chat/completions", "OPENROUTER_API_KEY"),
}
QUESTIONS = [
    "Where is Reboot Camp holding?",
    "What time do the gates open?",
    "Is there parking at the venue?",
    "Which food vendors are approved?",
    "Who do I contact for security?",
    "Where does someone report a lost item?",
    "abeg where person fit park?",
    "wetin time gate dey open",
    "my pikin dey with me, where the children dey stay?",
    "Can attendees collect certificates at the camp?",  # not in the knowledge base
]


def ask(provider: str, model: str, system: str, question: str):
    url, key_name = URLS[provider]
    started = time.time()
    r = httpx.post(url, headers={"Authorization": f"Bearer {os.environ[key_name]}"}, timeout=30, json={
        "model": model, "max_tokens": 500, "temperature": 0.2,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": question}]})
    r.raise_for_status()
    return (r.json()["choices"][0]["message"]["content"] or "").strip(), time.time() - started


if __name__ == "__main__":
    folder, candidates = sys.argv[1], sys.argv[2:]
    knowledge = json.loads((Path(folder) / "knowledge.json").read_text(encoding="utf-8"))
    links = [dict(l, id=str(i)) for i, l in enumerate(json.loads((Path(folder) / "links.json").read_text(encoding="utf-8")))]
    system = f"{ezra.SYSTEM}\n\nINFORMATION\n{ezra.build_context(knowledge, [], links)}"
    for candidate in candidates:
        provider, model = candidate.split(":", 1)
        print(f"\n===== {candidate}")
        sourced, declined, seconds = 0, False, []
        for n, question in enumerate(QUESTIONS):
            try:
                text, took = ask(provider, model, system, question)
            except Exception as e:
                print(f"  {question}\n    FAILED: {e}")
                continue
            answer, refs = ezra.parse_reply(text)
            seconds.append(took)
            has_source = any(r[0] in "KA" for r in refs)
            if n < 9:
                sourced += has_source
            else:
                declined = not has_source and "PUBLIC" not in refs
            print(f"  {question}\n    {took:.1f}s  {refs or 'no refs'}  {answer[:160]}")
        average = sum(seconds) / len(seconds) if seconds else 0
        print(f"  SUMMARY {candidate}: {sourced}/9 answered with a source, "
              f"unanswerable question {'declined' if declined else 'NOT declined'}, average {average:.1f}s")
