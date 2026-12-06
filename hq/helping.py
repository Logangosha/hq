"""HQ help (HQ learns piece 3, owner 2026-12-03): what's broken, what gets in the way and what would be better, in your
words, sent from the side menu. Kept in data/help.sqlite (this PC only, outside git), never deleted. Something broke
waits in Ready for you until it's closed; friction and ideas wait for the sprint's end.

    python -m hq.helping                              what's open (for a session that fixes things)
    python -m hq.helping fixed 3 "why, in one line"   or: planned, "not doing", open"""
import sqlite3
import sys
import time
from datetime import datetime

from hq.domains import ROOT

DB = ROOT / "data" / "help.sqlite"
KINDS = {"broke": ("Something broke", "bug_report"), "friction": ("Friction", "block"), "idea": ("Idea", "lightbulb")}
STATES = ("open", "planned", "fixed", "not doing")
CLOSED = ("fixed", "not doing")
TEXT_MAX = 4000
# The improve queue (owner, 2026-12-04): each line's stage, and its suggestion (hq/improve.py writes it)
QUEUE = {"by": "text not null default ''", "stage": "text not null default 'noticed'", "change": "text not null default ''",
         "ckind": "text not null default ''", "watch": "text not null default ''", "s_answer": "text not null default ''",
         "s_why": "text not null default ''", "s_state": "text not null default ''", "s_sprint": "integer", "s_at": "real", "tried": "text not null default '[]'",
         "run": "integer", "setup": "text not null default ''"}  # its run in hq's record: Ready for you, Running, then History (owner, 2026-12-04)
STAGES = ("noticed", "suggested", "building", "tested", "verdict")
RECENT = 1800  # seconds: an error on the page you came from goes with it if it's this fresh


def connect() -> sqlite3.Connection:
    DB.parent.mkdir(exist_ok=True)
    db = sqlite3.connect(DB, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("create table if not exists items (id integer primary key autoincrement, kind text not null, text text not null, page text not null, "
               "path text not null, error text not null default '', at real not null, state text not null default 'open', why text not null default '', closed real)")
    have = {r["name"] for r in db.execute("pragma table_info(items)")}
    for col, kind in QUEUE.items():  # made before HQ found some itself (piece 6), or before the improve queue
        if col not in have:
            db.execute(f"alter table items add column {col} {kind}")
    return db


def last_error(page: str) -> str:
    from hq.stats import connect as stats
    with stats() as db:
        r = db.execute("select what from events where kind = 'error' and page = ? and at >= ? order by at desc limit 1", (page, time.time() - RECENT)).fetchone()
    return r[0] if r else ""


def send(kind: str, text: str, came: str) -> int | None:
    """Keep one; None if there's nothing to keep."""
    from hq.stats import page_name
    text = text.strip()[:TEXT_MAX]
    if kind not in KINDS or not text:
        return None
    path = came.split("?")[0][:200] if came.startswith("/") and not came.startswith("//") and came.split("?")[0] not in ("/help", "/improve") else ""
    page = page_name(path) if path else ""
    with connect() as db:
        iid = db.execute("insert into items (kind, text, page, path, error, at) values (?, ?, ?, ?, ?, ?)",
                         (kind, text, page, path, last_error(page) if page else "", time.time())).lastrowid
    from hq.improve import sync
    sync(iid)
    return iid


def found(text: str, where: str) -> int:
    """A flaw HQ noticed and you agreed to (Improve HQ, piece 6): friction, found by HQ."""
    with connect() as db:
        iid = db.execute("insert into items (kind, text, page, path, at, by) values ('friction', ?, ?, '', ?, 'hq')",
                         (text.strip()[:TEXT_MAX], where.strip()[:80], time.time())).lastrowid
    from hq.improve import sync
    sync(iid)
    return iid


def set_state(iid: int, state: str, why: str = "") -> bool:
    if state not in STATES:
        return False
    with connect() as db:
        ok = db.execute("update items set state = ?, why = ?, closed = ? where id = ?",
                        (state, why.strip()[:500], time.time() if state in CLOSED else None, iid)).rowcount == 1
    if ok:
        from hq.improve import sync
        sync(iid)
    return ok


def items(closed: bool = False) -> list[dict]:
    """The open ones, or the closed ones, newest first, ready to show."""
    with connect() as db:
        rows = db.execute("select * from items where state in ('fixed', 'not doing') = ? order by at desc, id desc", (int(closed),)).fetchall()
    when = lambda t: f"{datetime.fromtimestamp(t):%m-%d %H:%M}"
    return [dict(r) | {"icon": KINDS[r["kind"]][1], "kind_name": KINDS[r["kind"]][0], "when": when(r["at"]), "when_closed": when(r["closed"]) if r["closed"] else ""}
            for r in rows]


def counts() -> tuple[int, int]:
    with connect() as db:
        n, c = db.execute("select count(*), coalesce(sum(state in ('fixed', 'not doing')), 0) from items").fetchone()
    return n - c, c


def ready() -> list[dict]:
    """Ready for you: what broke and isn't closed, oldest first."""
    return [{"domain": "hq", "row": {"icon": "bug_report", "tone": "fail", "title": f"Broke: {i['text'][:80]}" + ("…" if len(i["text"]) > 80 else ""),
                                     "note": i["page"] or i["when"], "href": "/improve"}} for i in reversed(items()) if i["kind"] == "broke"]


def for_statistics() -> list[tuple[str, float, float | None]]:
    """Each one you sent: its kind, when it came and when it closed; never its words."""
    with connect() as db:
        return [tuple(r) for r in db.execute("select kind, at, closed from items where by = ''")]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) > 2:
        ok = sys.argv[2].isdigit() and set_state(int(sys.argv[2]), sys.argv[1], " ".join(sys.argv[3:]))
        print("Done" if ok else f"No such line, or not a state: {', '.join(STATES)}")
        sys.exit(0 if ok else 1)
    for i in items():
        print(f"{i['id']} · {i['kind_name']} · {i['state']} · {i['path'] or 'no page'} · {i['error'] or 'no error'} · {i['when']}\n    {i['text']}")
