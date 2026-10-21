"""The record (decisions › Record): every run, written down. One SQLite file in HQ's own data/ folder, outside git.
Append-only: a run is written once, when it ends; nothing edits or deletes an entry."""
import json
import sqlite3
import time

from hq.domains import ROOT

DB = ROOT / "data" / "record.sqlite"

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    parent INTEGER,            -- the run that started it, if any
    domain TEXT NOT NULL,
    kind TEXT NOT NULL,        -- skill, or denial (a tool call the permission hook denied); workflows and sessions come later
    what TEXT NOT NULL,        -- the part, by name
    title TEXT NOT NULL,       -- one line for History, e.g. "Added: Coffee shop, $4.50"
    started_by TEXT NOT NULL,  -- the started_by entry that fired: human, or agent:<name>
    input TEXT,                -- JSON: what it was given
    did TEXT,                  -- JSON: each action, and what allowed it
    outcome TEXT NOT NULL,     -- the result, or "denied: <reason>"
    state TEXT NOT NULL,       -- done or stopped
    started REAL NOT NULL,
    ended REAL NOT NULL,
    cost TEXT,                 -- JSON: tokens used and the budget (model skills)
    result TEXT                -- what the agent hands you, in the about.md format (model skills)
)"""


def connect() -> sqlite3.Connection:
    DB.parent.mkdir(exist_ok=True)
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    db.execute(SCHEMA)
    if "result" not in [c[1] for c in db.execute("PRAGMA table_info(runs)")]:  # added in step 9
        db.execute("ALTER TABLE runs ADD COLUMN result TEXT")
    return db


def write_run(**run) -> int:
    run.setdefault("ended", time.time())
    for k in ("input", "did", "cost"):
        if k in run and not isinstance(run[k], str):
            run[k] = json.dumps(run[k], ensure_ascii=False)
    cols = ", ".join(run)
    with connect() as db:
        return db.execute(f"INSERT INTO runs ({cols}) VALUES ({', '.join('?' * len(run))})", list(run.values())).lastrowid


def runs_for(domain: str) -> list[dict]:
    """A domain's finished top-level runs, newest first: what History shows."""
    with connect() as db:
        rows = db.execute("SELECT * FROM runs WHERE domain = ? AND parent IS NULL ORDER BY started DESC", (domain,)).fetchall()
    return [dict(r) for r in rows]


def get_run(run_id: int) -> dict | None:
    with connect() as db:
        r = db.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    if r is None:
        return None
    r = dict(r)
    for k in ("input", "did", "cost"):
        r[k] = json.loads(r[k]) if r[k] else None
    return r
