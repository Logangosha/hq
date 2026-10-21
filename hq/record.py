"""The record (decisions › Record): every run, written down. One SQLite file in HQ's own data/ folder, outside git.
Append-only: a run is written once, when it ends; nothing edits or deletes an entry.

Beside it, the "current runs" table (decisions › Runner › What's saved): what is going right now. A run gets its ID
when it starts (reserved in the record's numbering), sits in current while it goes, and keeps that ID in the record."""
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
);
CREATE TABLE IF NOT EXISTS current (
    id INTEGER PRIMARY KEY,    -- the ID it will keep in runs
    domain TEXT NOT NULL,
    kind TEXT NOT NULL,
    what TEXT NOT NULL,
    title TEXT NOT NULL,       -- one line for Running, e.g. "draft-email · Dana"
    started_by TEXT NOT NULL,
    input TEXT,
    state TEXT NOT NULL,       -- running or paused (queued and blocked come later)
    started REAL NOT NULL,
    step TEXT,                 -- a workflow run: the step it's on
    saved TEXT                 -- a workflow run: JSON, saved after every step (outputs so far, steps taken, tokens used)
)"""


def connect() -> sqlite3.Connection:
    DB.parent.mkdir(exist_ok=True)
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    if "result" not in [c[1] for c in db.execute("PRAGMA table_info(runs)")]:  # added in step 9
        db.execute("ALTER TABLE runs ADD COLUMN result TEXT")
    have = [c[1] for c in db.execute("PRAGMA table_info(current)")]
    for col in ("step", "saved"):  # added in step 13b
        if col not in have:
            db.execute(f"ALTER TABLE current ADD COLUMN {col} TEXT")
    return db


def write_run(**run) -> int:
    run.setdefault("ended", time.time())
    for k in ("input", "did", "cost"):
        if k in run and not isinstance(run[k], str):
            run[k] = json.dumps(run[k], ensure_ascii=False)
    cols = ", ".join(run)
    with connect() as db:
        return db.execute(f"INSERT INTO runs ({cols}) VALUES ({', '.join('?' * len(run))})", list(run.values())).lastrowid


def reserve_id() -> int:
    """The next run ID, taken now so nothing else gets it: the run keeps it from Running to History."""
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM sqlite_sequence WHERE name = 'runs'").fetchone():
            top = db.execute("SELECT COALESCE(MAX(id), 0) FROM runs").fetchone()[0]
            db.execute("INSERT INTO sqlite_sequence (name, seq) VALUES ('runs', ?)", (top,))
        db.execute("UPDATE sqlite_sequence SET seq = seq + 1 WHERE name = 'runs'")
        return db.execute("SELECT seq FROM sqlite_sequence WHERE name = 'runs'").fetchone()[0]


def add_current(**run) -> None:
    if not isinstance(run.get("input"), str):
        run["input"] = json.dumps(run.get("input"), ensure_ascii=False)
    if "saved" in run and not isinstance(run["saved"], str):
        run["saved"] = json.dumps(run["saved"], ensure_ascii=False)
    with connect() as db:
        db.execute(f"INSERT INTO current ({', '.join(run)}) VALUES ({', '.join('?' * len(run))})", list(run.values()))


def update_current(run_id: int, **fields) -> None:
    if "saved" in fields and not isinstance(fields["saved"], str):
        fields["saved"] = json.dumps(fields["saved"], ensure_ascii=False)
    with connect() as db:
        db.execute(f"UPDATE current SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?", [*fields.values(), run_id])


def runs_started_by(parent: int) -> list[dict]:
    """The runs a workflow run started (its steps' skill and agent runs), oldest first."""
    with connect() as db:
        rows = db.execute("SELECT * FROM runs WHERE parent = ? ORDER BY started", (parent,)).fetchall()
    out = [dict(r) for r in rows]
    for r in out:
        for k in ("input", "did", "cost"):
            r[k] = json.loads(r[k]) if r[k] else None
    return out


def end_current(run_id: int) -> None:
    with connect() as db:
        db.execute("DELETE FROM current WHERE id = ?", (run_id,))


def current_runs(domain: str | None = None) -> list[dict]:
    """What's going now, oldest first; one domain's, or everything."""
    with connect() as db:
        rows = db.execute("SELECT * FROM current" + (" WHERE domain = ?" if domain else "") + " ORDER BY started",
                          (domain,) if domain else ()).fetchall()
    out = [dict(r) for r in rows]
    for r in out:
        r["input"] = json.loads(r["input"]) if r["input"] else None
        r["saved"] = json.loads(r["saved"]) if r.get("saved") else None
    return out


def get_current(run_id: int) -> dict | None:
    return next((r for r in current_runs() if r["id"] == run_id), None)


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
