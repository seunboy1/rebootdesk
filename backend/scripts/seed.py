"""Load the starting knowledge and links.

    python -m scripts.seed ../docs/seed

The folder holds knowledge.json, links.json and giving.json (optional). They are kept out of the
repository because they contain phone numbers and team-only links. A table
that already has rows is left alone, so running this twice is safe.
"""
import json
import sys
from pathlib import Path

from services import db


def seed(folder: str) -> dict:
    added = {}
    for table in ("knowledge", "links", "giving"):
        file = Path(folder) / f"{table}.json"
        rows = json.loads(file.read_text(encoding="utf-8")) if file.exists() else []
        if db.select(table):
            rows = []
        for row in rows:
            db.insert(table, row)
        added[table] = len(rows)
    return added


if __name__ == "__main__":
    db.init()
    print(seed(sys.argv[1]))
