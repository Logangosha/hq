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
# One Work list (steps 7-9, owner 2026-12-11): each line has a place (a domain or group; Improve HQ is hq's) and, while
# open, a status; closed is the Closed status. A line open from before has no status yet: it's Waiting (owner: *bring
# them in as waiting*). Nothing starts by itself yet (step 8).
STATUSES = {"needs": "Needs you", "working": "Working", "queued": "Queued", "waiting": "Waiting", "closed": "Closed"}
OPEN_STATUSES = ("needs", "working", "queued", "waiting")
CLOSED = ("closed", "fixed", "not doing")  # fixed and not doing: closed before the plain list (2026-12-07)
TEXT_MAX = 4000
# The improve queue (owner, 2026-12-04): each line's stage, and its suggestion (hq/improve.py writes it)
QUEUE = {"by": "text not null default ''", "stage": "text not null default 'noticed'", "change": "text not null default ''",
         "ckind": "text not null default ''", "watch": "text not null default ''", "s_answer": "text not null default ''",
         "s_why": "text not null default ''", "s_state": "text not null default ''", "s_sprint": "integer", "s_at": "real", "tried": "text not null default '[]'",
         "run": "integer", "place": "text not null default 'hq'", "status": "text not null default ''", "chat": "text not null default ''",
         "session": "text not null default ''", "said": "text not null default ''"}  # step 8: its chat's session, and the agent's last words (its try steps)  # its run in hq's record: Ready for you, Running, then History (owner, 2026-12-04)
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
    if (kind and kind not in KINDS) or not text:  # no kind: a work item (owner, 2026-12-11: no kind to pick)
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
        db.execute("update items set state = ?, why = ?, closed = ?, status = ? where id = ?",
                   (state, why.strip()[:500], time.time() if state == "closed" else None, "" if state == "closed" else "waiting", iid))
    if state == "closed":
        start_next()  # a closed one frees its place: the next Queued starts (step 8)
    return True


def set_status(iid: int, status: str, chat: str = "", session: str = "") -> bool:
    """An open line's status (Working when its chat starts, with the chat's address and session); False if closed, gone or not one."""
    if status not in OPEN_STATUSES:
        return False
    with connect() as db:
        n = db.execute("update items set status = ?, chat = case when ? != '' then ? else chat end, session = case when ? != '' then ? else session end"
                       " where id = ? and state not in ('closed', 'fixed', 'not doing')", (status, chat[:200], chat[:200], session[:80], session[:80], iid)).rowcount
    return bool(n)


# Step 8 (owner, 2026-12-11): an item starts by itself when it's added; one Working at a time until step 9 (each in its
# own copy), the rest Queued and started in order; Needs you while it's your turn in its chat, Working while it's the
# agent's. STARTER opens its chat (hq/web.py work_start): set there, so this file needs nothing of the web's.
WORKING_MAX = 1
STARTER = None
PLACE = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")


def add_work(text: str, place: str = "hq", came: str = "", page: str = "", files: list[dict] | None = None) -> int | None:
    """New work, from Add work or advisor's hq/work: kept in its place (hq unless said; a new place too), its files with
    it, then started at once, or Queued while another is Working. None if there's nothing to keep, or the place isn't one."""
    place = (place or "hq").strip().lower()
    if not PLACE.fullmatch(place):
        return None
    iid = send("", text, came, page)
    if not iid:
        return None
    with connect() as db:
        db.execute("update items set place = ?, status = 'queued' where id = ?", (place, iid))
    keep_files(iid, files or [])
    start_next()
    return iid


def working() -> int:
    with connect() as db:
        return db.execute(f"select count(*) from items where {STATUS_SQL} = 'working'").fetchone()[0]


def start_next() -> int | None:
    """While fewer than WORKING_MAX are Working: start the oldest Queued (its chat opens). Its number, or None. Outside
    HQ (advisor's hq/work closing one, a test) it asks HQ to, since only HQ opens chats."""
    if STARTER is None:
        return ask_hq_next()
    if working() >= WORKING_MAX:
        return None
    with connect() as db:
        r = db.execute(f"select id from items where {STATUS_SQL} = 'queued' order by at, id limit 1").fetchone()
    if not r:
        return None
    set_status(r[0], "working")  # taken: a second call doesn't start it twice
    try:
        STARTER(r[0])
    except Exception as x:  # its chat didn't open: it waits again, with why
        set_status(r[0], "waiting")
        with connect() as db:
            db.execute("update items set error = ? where id = ?", (f"didn't start: {x}"[:300], r[0]))
        return None
    return r[0]


def ask_hq_next() -> int | None:
    """HQ's /api/work/next: start the next Queued there; None if HQ isn't up."""
    import json
    import urllib.request
    from hq.domains import PORT
    try:
        with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}/api/work/next", method="POST", data=b""), timeout=30) as r:
            return json.loads(r.read()).get("id")
    except Exception:
        return None


def turn(session: str, who: str, said: str = "") -> int | None:
    """Its chat moved (hq/chat.py): the agent finished its reply (who: agent) and it Needs you, its words kept for its
    try steps; or you said something (who: you) and it's Working again. The next Queued starts when it frees. Its number."""
    if not session:
        return None
    with connect() as db:
        r = db.execute("select id from items where session = ? and state not in ('closed', 'fixed', 'not doing')", (session,)).fetchone()
        if not r:
            return None
        if who == "agent":
            db.execute("update items set status = 'needs', said = ? where id = ?", (said[-4000:], r[0]))
        else:
            db.execute("update items set status = 'working' where id = ?", (r[0],))
    if who == "agent":
        import threading
        threading.Thread(target=start_next, daemon=True).start()
    return r[0]


def needs_you() -> list[dict]:
    """The ones that need you, oldest first, for Ready for you on Home."""
    with connect() as db:
        rows = db.execute(f"select * from items where {STATUS_SQL} = 'needs' order by at, id").fetchall()
    return [shown(r) for r in rows]


STATUS_SQL = "(case when state in ('closed', 'fixed', 'not doing') then 'closed' when status = '' then 'waiting' else status end)"


def places() -> list[str]:
    """Every place a line has, hq first."""
    with connect() as db:
        got = [r[0] for r in db.execute("select distinct place from items order by place")]
    return sorted(set(got) | {"hq"}, key=lambda p: (p != "hq", p))


def items(closed: bool = False) -> list[dict]:
    """The open ones, or the closed ones, newest first, ready to show."""
    with connect() as db:
        rows = db.execute("select * from items where state in ('closed', 'fixed', 'not doing') = ? order by " + ("closed desc, " if closed else "") + "at desc, id desc",
                          (int(closed),)).fetchall()
    return [shown(r) for r in rows]


PAGE = 8  # lines a page on Improve HQ (owner, 2026-12-08: *less content on the screen at once*)


def find(statuses=OPEN_STATUSES, place_list=("hq",), words: str = "", page: int = 0) -> dict:
    """The Work list's table (owner, 2026-12-11; one list, 2026-12-08): the lines in these statuses and places whose
    words or page hold words (or #15: that line), newest first, a page at a time. Empty statuses or places is every one."""
    statuses = [x for x in statuses if x in STATUSES] or list(STATUSES)
    known = places()
    place_list = [x for x in place_list if x in known] or known
    words = " ".join(str(words or "").split())[:100]
    sql = f"select * from items where {STATUS_SQL} in (%s) and place in (%s)" % (",".join("?" * len(statuses)), ",".join("?" * len(place_list)))
    args = list(statuses) + list(place_list)
    one = re.fullmatch(r"#?(\d+)", words)
    if one:
        sql, args = sql + " and id = ?", args + [int(one.group(1))]
    elif words:
        like = "%" + words.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
        sql += " and (text like ? escape '!' or page like ? escape '!')"
        args += [like, like]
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
            "upto": min(total, (page + 1) * PAGE), "statuses": statuses, "places": place_list, "all_places": known, "words": words}


def shown(r) -> dict:
    when = lambda t: f"{datetime.fromtimestamp(t):%m-%d %H:%M}"
    closed = r["state"] in CLOSED
    status = "closed" if closed else (r["status"] or "waiting")
    kind = KINDS.get(r["kind"], ("", "task_alt"))
    return dict(r) | {"icon": kind[1], "kind_name": kind[0], "when": when(r["at"]), "when_closed": when(r["closed"]) if r["closed"] else "",
                      "closed_now": closed, "status": status, "status_name": STATUSES[status]}


def one(iid: int) -> dict | None:
    """One line, ready to show (its page, owner 2026-12-07), or None."""
    with connect() as db:
        r = db.execute("select * from items where id = ?", (iid,)).fetchone()
    return shown(r) | {"files": file_names(iid)} if r else None


FILES = ROOT / "data" / "help_files"  # what you added with + on Add work, one folder per item (owner, 2026-12-11)


def file_name(name: str) -> str:
    """A safe file name: no folders, nothing odd."""
    import re
    name = re.sub(r"[^\w.\- ]", "_", Path(name).name).strip(". ") or "file"
    return name[:80]


def keep_files(iid: int, files: list[dict]) -> None:
    """The files that came with it (name, type, data), kept beside the list, outside git."""
    if not files:
        return
    to = FILES / str(iid)
    to.mkdir(parents=True, exist_ok=True)
    for f in files:
        (to / file_name(f["name"])).write_bytes(f["data"])


def files_of(iid: int) -> list[dict]:
    """Its files (name, type, data), for its chat when it starts."""
    import mimetypes
    d = FILES / str(iid)
    return [{"name": f.name, "type": mimetypes.guess_type(f.name)[0] or "", "data": f.read_bytes()}
            for f in sorted(d.iterdir()) if f.is_file()] if d.is_dir() else []


def file_names(iid: int) -> list[str]:
    d = FILES / str(iid)
    return sorted(f.name for f in d.iterdir() if f.is_file()) if d.is_dir() else []


GUIDE = Path(__file__).with_name("working-on-hq.md")  # hq's own guideline
GENERAL = Path(__file__).with_name("working-on-work.md")  # every item's (step 8, owner 2026-12-11: prompts in layers)


def place_guide(place: str) -> str:
    """A place's own guideline: hq's is working-on-hq.md; a domain's is working-on.md in its folder; none: ""."""
    if place == "hq":
        return GUIDE.read_text(encoding="utf-8").strip()
    from hq.domains import load_domains
    try:  # a group has no folder of its own: the general guideline only
        folder = next((Path(d["folder"]) for d in load_domains() if d["name"] == place), None)
    except Exception:
        folder = None
    f = folder / "working-on.md" if folder else None
    return f.read_text(encoding="utf-8").strip() if f and f.is_file() else ""  # the guideline a line's chat starts with (owner, 2026-12-08)


def subject(i: dict) -> str:
    """A session's first message, the line as its subject (owner, 2026-12-07: *start a session with it*), then the
    guideline for working on HQ (2026-12-08: no fixed flow, the points to keep)."""
    where = (f", from {i['page']}" if i["page"] else "") + (" (found by HQ)" if i["by"] == "hq" else "")
    state = f"closed {i['when_closed']}" + (f" ({i['why']})" if i["why"] else "") if i["closed_now"] else f"open since {i['when']}"
    return (f"Work item #{i['id']} · {i['place']}" + (f" · {i['kind_name']}" if i["kind_name"] else "") + f"{where} · {state}:\n{i['text']}"
            + (f"\nIts last error: {i['error']}" if i["error"] else "")
            + (f"\nAdded with it: {', '.join(i['files'])} (attached)" if i.get("files") else "")
            + "\n\nThis chat is about this item: start by sorting it, in a few lines."
            + "\n\n" + GENERAL.read_text(encoding="utf-8").strip()
            + ((f"\n\nFor {i['place']}:\n" + guide) if (guide := place_guide(i["place"])) else ""))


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
