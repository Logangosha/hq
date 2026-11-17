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
    result TEXT,               -- what the agent hands you, in the about.md format (model skills)
    after TEXT,                -- JSON: the runs it waited for (Runner › Waiting on other runs), if any
    todo TEXT                  -- JSON: the to-do list it was on ({"id": its first run, "name": ...}), if any
);
CREATE TABLE IF NOT EXISTS current (
    id INTEGER PRIMARY KEY,    -- the ID it will keep in runs
    domain TEXT NOT NULL,
    kind TEXT NOT NULL,
    what TEXT NOT NULL,
    title TEXT NOT NULL,       -- one line for Running, e.g. "draft-email · Dana"
    started_by TEXT NOT NULL,
    input TEXT,
    state TEXT NOT NULL,       -- running, pausing, paused, waiting or blocked (queued comes later)
    started REAL NOT NULL,
    step TEXT,                 -- a workflow run: the step it's on
    saved TEXT,                -- a workflow run: JSON, saved after every step (outputs so far, steps taken, tokens used)
    after TEXT,                -- JSON: the runs it waits for, while blocked (step 16)
    todo TEXT,                 -- JSON: the to-do list it's on
    parent INTEGER             -- the run whose step started it (a fan-out, step 16b)
)"""
JSON_COLS = ("input", "did", "cost", "after", "todo")


def connect() -> sqlite3.Connection:
    DB.parent.mkdir(exist_ok=True)
    # Wait its turn instead of failing at once (owner, 2026-11-06: review stopped on "database is locked" while another
    # run was writing); WAL lets pages read while a run writes
    db = sqlite3.connect(DB, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript(SCHEMA)
    have = [c[1] for c in db.execute("PRAGMA table_info(runs)")]
    for col in ("result", "after", "todo", "look"):  # added in steps 9, 16 and 23b (slice 11: look)
        if col not in have:
            db.execute(f"ALTER TABLE runs ADD COLUMN {col} TEXT")
    have = [c[1] for c in db.execute("PRAGMA table_info(current)")]
    for col in ("step", "saved", "after", "todo", "parent"):  # added in steps 13b and 16
        if col not in have:
            db.execute(f"ALTER TABLE current ADD COLUMN {col} {'INTEGER' if col == 'parent' else 'TEXT'}")
    return db


def write_run(**run) -> int:
    """Write a run down. One that was current keeps the runs it waited for, its to-do list and its parent."""
    run.setdefault("ended", time.time())
    live = get_current(run["id"]) if "id" in run else None
    for k in ("after", "todo", "parent"):
        if live and live.get(k) and k not in run:
            run[k] = live[k]
    for k in JSON_COLS:
        if k in run and not isinstance(run[k], str):
            run[k] = json.dumps(run[k], ensure_ascii=False)
    cols = ", ".join(run)
    with connect() as db:
        if run.get("look") == "waiting":  # a newer look replaces the older one of the same skill (owner, 2026-10-28)
            db.execute("UPDATE runs SET look = 'replaced' WHERE domain = ? AND kind = ? AND what = ? AND look = 'waiting'",
                       (run["domain"], run["kind"], run["what"]))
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
    for k in ("saved", "after", "todo"):
        if k in run and not isinstance(run[k], str):
            run[k] = json.dumps(run[k], ensure_ascii=False)
    with connect() as db:
        db.execute(f"INSERT INTO current ({', '.join(run)}) VALUES ({', '.join('?' * len(run))})", list(run.values()))


def update_current(run_id: int, **fields) -> None:
    for k in ("saved", "after", "todo"):
        if k in fields and fields[k] is not None and not isinstance(fields[k], str):
            fields[k] = json.dumps(fields[k], ensure_ascii=False)
    with connect() as db:
        db.execute(f"UPDATE current SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?", [*fields.values(), run_id])


def runs_started_by(parent: int) -> list[dict]:
    """The runs a workflow run started (its steps' skill and agent runs), oldest first."""
    with connect() as db:
        rows = db.execute("SELECT * FROM runs WHERE parent = ? ORDER BY started", (parent,)).fetchall()
    return [loads(r) for r in rows]


def runs_in_ask(ask: dict) -> list[dict]:
    """The skill runs an asked agent made while it answered (the budget it checked), oldest first. An ask's own runs
    carry no parent, so they're the asked agent's runs in its domain inside the ask's time."""
    with connect() as db:
        rows = db.execute("SELECT * FROM runs WHERE domain = ? AND kind = 'skill' AND started_by = ? AND started >= ? "
                          "AND started <= ? ORDER BY started", (ask["domain"], f"agent:{ask['what']}", ask["started"],
                                                                ask["ended"] or ask["started"])).fetchall()
    return [loads(r) for r in rows]


def started_since(domain: str, started_by: str, since: float) -> list[dict]:
    """Runs (going or done) started_by started in this domain since then, oldest first: what an asked agent started."""
    with connect() as db:
        done = db.execute("SELECT * FROM runs WHERE domain = ? AND started_by = ? AND started >= ? AND parent IS NULL",
                          (domain, started_by, since)).fetchall()
        live = db.execute("SELECT * FROM current WHERE domain = ? AND started_by = ? AND started >= ?",
                          (domain, started_by, since)).fetchall()
    out = {r["id"]: r for r in map(loads, done)} | {r["id"]: r for r in (loads(x, ("input", "saved", "after", "todo")) for x in live)}
    return sorted(out.values(), key=lambda r: r["started"])


def ask_sessions(session: str) -> list[str]:
    """The asked agents' own sessions, for the asks this session made (12c-7: advisor hears what you chose on
    part-manager's change)."""
    if not session:
        return []
    with connect() as db:
        rows = db.execute("SELECT * FROM runs WHERE kind = 'ask' AND did LIKE ?", (f'%"asked_in": "{session}"%',)).fetchall()
    return [d["session"] for r in map(loads, rows) for d in r["did"] or [] if d.get("asked_in") == session and d.get("session")]


def end_current(run_id: int) -> None:
    with connect() as db:
        db.execute("DELETE FROM current WHERE id = ?", (run_id,))


def current_runs(domain: str | None = None) -> list[dict]:
    """What's going now, oldest first; one domain's, or everything."""
    with connect() as db:
        rows = db.execute("SELECT * FROM current" + (" WHERE domain = ?" if domain else "") + " ORDER BY started",
                          (domain,) if domain else ()).fetchall()
    return [loads(r, ("input", "saved", "after", "todo")) for r in rows]


def get_current(run_id: int) -> dict | None:
    return next((r for r in current_runs() if r["id"] == run_id), None)


def runs_for(domain: str) -> list[dict]:
    """A domain's finished top-level runs, newest first: what History shows. A run an agent started from a workflow
    step (a fan-out) is its own run, so it shows too; a step's own skill, agent and gate runs don't."""
    with connect() as db:
        rows = db.execute("SELECT * FROM runs WHERE domain = ? AND (parent IS NULL OR started_by LIKE 'agent:%') "
                          "ORDER BY started DESC", (domain,)).fetchall()
    return [dict(r) for r in rows]


def get_run(run_id: int) -> dict | None:
    with connect() as db:
        r = db.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    return loads(r) if r is not None else None


def loads(row, cols=JSON_COLS) -> dict:
    r = dict(row)
    for k in cols:
        r[k] = json.loads(r[k]) if r.get(k) else None
    return r


def to_look() -> list[dict]:
    """Finished runs that asked you to look at them (a skill's reply `review`), not yet OK'd: Ready for you shows them."""
    with connect() as db:
        rows = db.execute("SELECT * FROM runs WHERE look = 'waiting' ORDER BY id").fetchall()
    return [loads(r) for r in rows]


def looked(run_id: int, how: str = "seen") -> None:
    """You OK'd a run you looked at (`seen`), or a chat showed it to you (`chat`, 23b): it leaves Ready for you and stays in History."""
    with connect() as db:
        db.execute("UPDATE runs SET look = ? WHERE id = ? AND look = 'waiting'", (how, run_id))


def keep_look(run_id: int) -> None:
    """A watch's match waits in Ready for you beside the others (12c-6): each one shows once, none replaces another."""
    with connect() as db:
        db.execute("UPDATE runs SET look = 'waiting' WHERE id = ?", (run_id,))


def ask_look(run_id: int) -> None:
    """A finished run waits in Ready for you after all (12c-2: a scheduled run that failed, or one set to show: ready).
    A newer look replaces the older one of the same part, as when a run asks for it itself; a reminder only the same
    reminder, a scheduled session only one of the same name (12c-5: one row each, never piled up)."""
    with connect() as db:
        r = db.execute("SELECT domain, kind, what, title, input FROM runs WHERE id = ?", (run_id,)).fetchone()
        if r is None:
            return
        same = (" AND input = ?", (r["input"],)) if r["what"] == "remind" else (" AND title = ?", (r["title"],)) if r["kind"] == "session" else ("", ())
        db.execute("UPDATE runs SET look = 'replaced' WHERE domain = ? AND kind = ? AND what = ? AND look = 'waiting' AND id != ?" + same[0],
                   (r["domain"], r["kind"], r["what"], run_id) + same[1])
        db.execute("UPDATE runs SET look = 'waiting' WHERE id = ?", (run_id,))


def runs_on_list(todo: int) -> list[dict]:
    """Every finished run that was on a to-do list (Runner › Waiting on other runs), oldest first."""
    with connect() as db:
        rows = db.execute("SELECT * FROM runs WHERE json_extract(todo, '$.id') = ? ORDER BY id", (todo,)).fetchall()
    return [loads(r) for r in rows]


def decided_in(session: str) -> list[dict]:
    """Runs an agent in this session started that waited for your choice at a gate, and you've chosen (step 18a)."""
    if not session:
        return []
    with connect() as db:
        rows = db.execute("SELECT * FROM runs WHERE did LIKE ? ORDER BY id", (f'%"session": "{session}"%',)).fetchall()
    return [r for r in map(loads, rows) if any(d.get("session") == session and d.get("decided") for d in r["did"] or [])]
