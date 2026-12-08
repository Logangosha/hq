"""Tell HQ (HQ learns piece 3, owner 2026-12-03; a plain list, owner 2026-12-07): what's broken, what gets in the way
and what would be better, in your words, sent from Improve HQ. Each line is only open or closed: you close it, and you
can open it again; nothing works on it by itself (owner, 2026-12-07: *we just need to have it either open or closed*).
Kept in data/help.sqlite (this PC only, outside git), never deleted.

    python -m hq.helping                              what's open (for a session that fixes things)
    python -m hq.helping closed 3 "why, in one line"  or: open"""
import sqlite3
import re
from pathlib import Path
import sys
import time
from datetime import datetime

from hq.domains import ROOT

DB = ROOT / "data" / "help.sqlite"
KINDS = {"broke": ("Something broke", "bug_report"), "friction": ("Friction", "block"), "idea": ("Idea", "lightbulb")}
STATES = ("open", "closed")
CLOSED = ("closed", "fixed", "not doing")  # fixed and not doing: closed before the plain list (2026-12-07)
TEXT_MAX = 4000
# The improve queue (owner, 2026-12-04): each line's stage, and its suggestion (hq/improve.py writes it)
QUEUE = {"by": "text not null default ''", "stage": "text not null default 'noticed'", "change": "text not null default ''",
         "ckind": "text not null default ''", "watch": "text not null default ''", "s_answer": "text not null default ''",
         "s_why": "text not null default ''", "s_state": "text not null default ''", "s_sprint": "integer", "s_at": "real", "tried": "text not null default '[]'",
         "run": "integer"}  # its run in hq's record: Ready for you, Running, then History (owner, 2026-12-04)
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


def send(kind: str, text: str, came: str, page: str = "") -> int | None:
    """Keep one; None if there's nothing to keep. page: where it came from when it's not a page (Advisor, 2026-12-07)."""
    from hq.stats import page_name
    text = text.strip()[:TEXT_MAX]
    if kind not in KINDS or not text:
        return None
    path = came.split("?")[0][:200] if came.startswith("/") and not came.startswith("//") and came.split("?")[0] not in ("/help", "/improve") else ""
    page = page_name(path) if path else page[:40]
    with connect() as db:
        iid = db.execute("insert into items (kind, text, page, path, error, at) values (?, ?, ?, ?, ?, ?)",
                         (kind, text, page, path, last_error(page) if page else "", time.time())).lastrowid
    return iid


def found(text: str, where: str) -> int:
    """A flaw HQ noticed and you agreed to (Improve HQ, piece 6): friction, found by HQ."""
    with connect() as db:
        iid = db.execute("insert into items (kind, text, page, path, at, by) values ('friction', ?, ?, '', ?, 'hq')",
                         (text.strip()[:TEXT_MAX], where.strip()[:80], time.time())).lastrowid
    return iid


def set_state(iid: int, state: str, why: str = "") -> bool:
    """Close it, or open it again; False when there's no such line, it's already so, or it's not a state."""
    state = "closed" if state in CLOSED else state
    if state not in STATES:
        return False
    with connect() as db:
        was = db.execute("select state from items where id = ?", (iid,)).fetchone()
        if not was or (was[0] in CLOSED) == (state == "closed"):
            return False
        db.execute("update items set state = ?, why = ?, closed = ? where id = ?", (state, why.strip()[:500], time.time() if state == "closed" else None, iid))
    return True


def items(closed: bool = False) -> list[dict]:
    """The open ones, or the closed ones, newest first, ready to show."""
    with connect() as db:
        rows = db.execute("select * from items where state in ('closed', 'fixed', 'not doing') = ? order by " + ("closed desc, " if closed else "") + "at desc, id desc",
                          (int(closed),)).fetchall()
    return [shown(r) for r in rows]


PAGE = 8  # lines a page on Improve HQ (owner, 2026-12-08: *less content on the screen at once*)


def find(states=("open",), kinds=tuple(KINDS), words: str = "", page: int = 0) -> dict:
    """Improve HQ's one list (owner, 2026-12-08): the lines in these states and kinds whose words, kind or page hold
    words (or #15: that line), newest sent first, a page at a time. An empty states or kinds is every one."""
    states = [x for x in states if x in STATES] or list(STATES)
    kinds = [k for k in kinds if k in KINDS] or list(KINDS)
    words = " ".join(str(words or "").split())[:100]
    sql, args = "select * from items where kind in (%s)" % ",".join("?" * len(kinds)), list(kinds)
    if len(states) == 1:
        sql += " and state " + ("not " if states[0] == "open" else "") + "in ('closed', 'fixed', 'not doing')"
    one = re.fullmatch(r"#?(\d+)", words)
    if one:
        sql, args = sql + " and id = ?", args + [int(one.group(1))]
    elif words:
        named = [k for k, (name, _) in KINDS.items() if words.lower() in name.lower()]
        like = "%" + words.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
        sql += " and (text like ? escape '!' or page like ? escape '!'" + (" or kind in (%s)" % ",".join("?" * len(named)) if named else "") + ")"
        args += [like, like, *named]
    with connect() as db:
        total = db.execute(sql.replace("select *", "select count(*)", 1), args).fetchone()[0]
        last = max(0, (total - 1) // PAGE)
        page = min(max(0, int(page or 0)), last)
        rows = db.execute(sql + " order by at desc, id desc limit ? offset ?", args + [PAGE, page * PAGE]).fetchall()
    out = [shown(r) for r in rows]
    if words and not one:  # the words it matched, marked
        for i in out:
            k = i["text"].lower().find(words.lower())
            i["hit"] = (i["text"][:k], i["text"][k:k + len(words)], i["text"][k + len(words):]) if k >= 0 else None
    return {"lines": out, "total": total, "page": page, "last": last, "first": page * PAGE + 1 if total else 0,
            "upto": min(total, (page + 1) * PAGE), "states": states, "kinds": kinds, "words": words}


def shown(r) -> dict:
    when = lambda t: f"{datetime.fromtimestamp(t):%m-%d %H:%M}"
    return dict(r) | {"icon": KINDS[r["kind"]][1], "kind_name": KINDS[r["kind"]][0], "when": when(r["at"]), "when_closed": when(r["closed"]) if r["closed"] else "",
                      "closed_now": r["state"] in CLOSED}


def one(iid: int) -> dict | None:
    """One line, ready to show (its page, owner 2026-12-07), or None."""
    with connect() as db:
        r = db.execute("select * from items where id = ?", (iid,)).fetchone()
    return shown(r) if r else None


GUIDE = Path(__file__).with_name("working-on-hq.md")  # the guideline a line's chat starts with (owner, 2026-12-08)


def subject(i: dict) -> str:
    """A session's first message, the line as its subject (owner, 2026-12-07: *start a session with it*), then the
    guideline for working on HQ (2026-12-08: no fixed flow, the points to keep)."""
    where = (f", from {i['page']}" if i["page"] else "") + (" (found by HQ)" if i["by"] == "hq" else "")
    state = f"closed {i['when_closed']}" + (f" ({i['why']})" if i["why"] else "") if i["closed_now"] else f"open since {i['when']}"
    return (f"Improve HQ line #{i['id']} · {i['kind_name']}{where} · {state}:\n{i['text']}"
            + (f"\nIts last error: {i['error']}" if i["error"] else "")
            + "\n\nThis chat is about this line: start by sorting it, in a few lines." + "\n\n" + GUIDE.read_text(encoding="utf-8").strip())


def counts() -> tuple[int, int]:
    with connect() as db:
        n, c = db.execute("select count(*), coalesce(sum(state in ('closed', 'fixed', 'not doing')), 0) from items").fetchone()
    return n - c, c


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
