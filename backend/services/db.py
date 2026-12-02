"""The only file that talks to the database.

The tables are all read and written through the same few functions. With
DATABASE_URL=memory the same functions run on plain lists, for tests and
local preview.
"""
import uuid
from datetime import datetime, timezone
from functools import lru_cache
from typing import List, Optional

from config import get_settings

settings = get_settings()

# every row also has id and created_at
TABLES = {
    "links": ["name", "description", "cat", "url", "active"],
    "announcements": ["title", "message", "active", "important"],
    "knowledge": ["source", "section", "question", "answer"],
    "giving": ["bank", "account_name", "account_number", "note", "active"],
    "questions": ["question", "logged_by", "desk", "attendee_name", "follow_up", "contact_type", "attendee_contact",
                  "status", "answer", "answered_by", "answered_at", "teach_status",
                  # what teaching did to Ezra's knowledge, so it can be undone: added / updated / added_beside_faq / undone
                  "taught_id", "taught_action", "taught_before"],
    # photo is the picture itself, as text; has_photo lets the list say there is one without carrying it
    "lost_items": ["name", "description", "session", "received_by", "photo", "has_photo", "status",
                   "collected_by", "collector_phone", "proof", "released_by", "collected_at",
                   # a picture of the item being handed over, taken by a lead; it shows a person, so only leads see it
                   "handover_photo", "has_handover"],
}
_TYPES = {"active": "boolean not null default true", "important": "boolean not null default false", "has_photo": "boolean not null default false", "has_handover": "boolean not null default false", "collected_at": "timestamptz", "status": "text not null default 'open'", "answered_at": "timestamptz"}
_TEXT = "text not null default ''"
_MEM_DEFAULTS = {"active": True, "important": False, "has_photo": False, "has_handover": False, "collected_at": None, "status": "open", "answered_at": None}

_mem = {table: [] for table in TABLES}


def _check(table: str, columns=()) -> None:
    """Names go into the SQL text, so only names from TABLES are allowed. Values always go as parameters."""
    if table not in TABLES:
        raise ValueError(f"Unknown table: {table}")
    for column in columns:
        if column not in ("id", "created_at") and column not in TABLES[table]:
            raise ValueError(f"Unknown column: {table}.{column}")


def _in_memory() -> bool:
    return settings.database_url == "memory"


@lru_cache(maxsize=1)
def _pool():
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool
    # prepare_threshold=None: Supabase's pooler hands each statement to any connection, which breaks prepared statements
    return ConnectionPool(settings.database_url, min_size=1, max_size=5, timeout=10, open=True,
                          check=ConnectionPool.check_connection,  # the pooler drops idle connections overnight
                          kwargs={"row_factory": dict_row, "prepare_threshold": None, "autocommit": True})


def _run(sql: str, params=()) -> List[dict]:
    with _pool().connection() as conn:
        cur = conn.execute(sql, params)
        return cur.fetchall() if cur.description else []


def _row(row: dict) -> dict:
    """Dates leave as ISO text in UTC; the ordering column stays inside."""
    out = {k: v for k, v in row.items() if k != "seq"}
    for key in ("created_at", "answered_at", "collected_at"):
        if isinstance(out.get(key), datetime):
            out[key] = out[key].astimezone(timezone.utc).isoformat()
    return out


def init() -> None:
    """Create the tables on first run."""
    if _in_memory():
        return
    for table, columns in TABLES.items():
        cols = ", ".join(f"{c} {_TYPES.get(c, _TEXT)}" for c in columns)
        _run(f"create table if not exists {table} (id text primary key, {cols}, "
             f"created_at timestamptz not null default now(), seq bigint generated always as identity)")
        for c in columns:  # a column added in a later version reaches a table that already exists
            _run(f"alter table {table} add column if not exists {c} {_TYPES.get(c, _TEXT)}")
        # Supabase also serves tables over its own public API; with this on and no policies, only this backend can read them
        _run(f"alter table {table} enable row level security")


def select(table: str, newest_first: bool = False, columns: Optional[List[str]] = None, **equals) -> List[dict]:
    """columns picks which fields come back (all of them when left out)."""
    _check(table, [*equals, *(columns or [])])
    if _in_memory():
        rows = [_row(r) for r in _mem[table] if all(r[k] == v for k, v in equals.items())]
        rows = [{k: r[k] for k in columns} for r in rows] if columns else rows
        return rows[::-1] if newest_first else rows
    where = " and ".join(f"{k} = %s" for k in equals)
    sql = f"select {', '.join(columns) if columns else '*'} from {table}" + (
        f" where {where}" if where else "") + f" order by seq {'desc' if newest_first else 'asc'}"
    return [_row(r) for r in _run(sql, list(equals.values()))]


def insert(table: str, data: dict) -> str:
    _check(table, data)
    row_id = str(uuid.uuid4())
    if _in_memory():
        defaults = {c: _MEM_DEFAULTS.get(c, "") for c in TABLES[table]}
        _mem[table].append({"id": row_id, **defaults, **data, "created_at": datetime.now(timezone.utc).isoformat()})
        return row_id
    columns = ["id", *data]
    _run(f"insert into {table} ({', '.join(columns)}) values ({', '.join(['%s'] * len(columns))})", [row_id, *data.values()])
    return row_id


def update(table: str, row_id: str, data: dict) -> bool:
    """False when there is no such row."""
    _check(table, data)
    if _in_memory():
        for row in _mem[table]:
            if row["id"] == row_id:
                row.update(data)
                return True
        return False
    sets = ", ".join(f"{k} = %s" for k in data)
    return bool(_run(f"update {table} set {sets} where id = %s returning id", [*data.values(), row_id]))


def update_where(table: str, row_id: str, data: dict, **expect) -> bool:
    """Update a row only if it still holds the expected values, in one step. False if it did not (or is gone)."""
    _check(table, [*data, *expect])
    if _in_memory():
        for row in _mem[table]:
            if row["id"] == row_id and all(row[k] == v for k, v in expect.items()):
                row.update(data)
                return True
        return False
    sets = ", ".join(f"{k} = %s" for k in data)
    where = "".join(f" and {k} = %s" for k in expect)
    return bool(_run(f"update {table} set {sets} where id = %s{where} returning id", [*data.values(), row_id, *expect.values()]))


def delete(table: str, row_id: str) -> bool:
    _check(table)
    if _in_memory():
        before = len(_mem[table])
        _mem[table][:] = [r for r in _mem[table] if r["id"] != row_id]
        return len(_mem[table]) < before
    return bool(_run(f"delete from {table} where id = %s returning id", [row_id]))


def answer_question(row_id: str, answer: str, answered_by: str) -> Optional[dict]:
    """Mark an open question answered. None if it was not open, so two leads can't both answer it."""
    if _in_memory():
        for row in _mem["questions"]:
            if row["id"] == row_id and row["status"] == "open":
                row.update(status="answered", answer=answer, answered_by=answered_by,
                           answered_at=datetime.now(timezone.utc).isoformat())
                return dict(row)
        return None
    # one statement, so the database itself decides which of two simultaneous answers wins
    rows = _run("update questions set status = 'answered', answer = %s, answered_by = %s, answered_at = now() "
                "where id = %s and status = 'open' returning *", [answer, answered_by, row_id])
    return _row(rows[0]) if rows else None
