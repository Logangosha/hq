"""Tell HQ (HQ learns piece 3, owner 2026-12-03; a plain list, owner 2026-12-07): what's broken, what gets in the way
and what would be better, in your words, sent from Work (was Improve HQ). Each line is only open or closed: you close it, and you
can open it again; nothing works on it by itself (owner, 2026-12-07: *we just need to have it either open or closed*).
Kept in data/help.sqlite (this PC only, outside git), never deleted.

    python -m hq.helping                              what's open (for a session that fixes things)
    python -m hq.helping closed 3 "why, in one line"  or: open"""
import sqlite3
import re
from pathlib import Path
import sys
import threading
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
         "session": "text not null default ''", "said": "text not null default ''", "restarts": "integer not null default 0",
         "folder": "text not null default ''", "branch": "text not null default ''", "port": "integer",
         "live": "text not null default ''", "live_at": "real", "active_at": "real", "catch": "text not null default ''"}  # catch: went live while it was Working, it catches up at its stop (slice 5a)  # active_at: its chat last moved (slice 4b: a copy quiet 2 h stops)  # going live (step 9 slice 4): waiting, going, done  # its own copy (step 9 slice 3)  # step 8: its chat's session, and the agent's last words (its try steps)  # its run in hq's record: Ready for you, Running, then History (owner, 2026-12-04)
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
    path = came.split("?")[0][:200] if came.startswith("/") and not came.startswith("//") and came.split("?")[0] not in ("/help", "/improve", "/work") else ""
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
        stop_copy(iid)  # its own copy goes: its HQ, folder and branch (owner, 2026-12-12: *close it* is the ask)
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


# Step 8 (owner, 2026-12-11): an item starts by itself when it's added, the rest Queued and started in order; Needs
# you while it's your turn in its chat, Working while it's the agent's. Step 9 slice 7 (owner, 2026-12-13): up to 3
# Working at once, each hq item in its own copy; a place without its own copy (resume) works in its real folder, so one
# at a time there. Your reply makes it Working whatever the count. STARTER opens its chat (hq/web.py work_start): set
# there, so this file needs nothing of the web's.
WORKING_MAX = 3
STARTER = None
TAKE = threading.Lock()  # two stops at once never both start the third (start_next)
PLACE = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")


def add_work(text: str, place: str = "hq", came: str = "", page: str = "", files: list[dict] | None = None) -> int | None:
    """New work, from Add work or advisor's hq/work: kept in its place (hq unless said; a new place too), its files with
    it, then started at once, or Queued while 3 are Working. None if there's nothing to keep, or the place isn't one.
    Place "" is to sort (Add work on Work, owner 2026-12-13: *the agent will decide that for us*): its agent picks it."""
    place = (place or "").strip().lower()
    if place and not PLACE.fullmatch(place):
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


def shares_folder(place: str) -> bool:
    """An item there works in the place's real folder, not its own copy (copy_for's test): one at a time there."""
    return bool(place) and (place != "hq" or own_copy(place) != "branch")  # to sort: it touches no files yet


def queue() -> tuple[list[dict], int]:
    """The Queued, oldest first, each with why it waits (slice 7, drawn 2026-12-13): {"id", "wait": "1st in line" or
    "waits for #45" (one Working, or ahead in the queue, in the same place without its own copy), "may": it could
    start}; and how many are Working."""
    with connect() as db:
        work = db.execute(f"select id, place from items where {STATUS_SQL} = 'working' order by at, id").fetchall()
        queued = db.execute(f"select id, place from items where {STATUS_SQL} = 'queued' order by at, id").fetchall()
    shares = {p: shares_folder(p) for p in {r[1] for r in work} | {r[1] for r in queued}}
    busy = {}
    for iid, place in work:
        if shares[place]:
            busy.setdefault(place, iid)
    out, n = [], 0
    for iid, place in queued:
        if shares[place] and place in busy:
            out.append({"id": iid, "wait": f"waits for #{busy[place]}", "may": False})
            continue
        n += 1
        out.append({"id": iid, "wait": f"{n}{'st' if n == 1 else 'nd' if n == 2 else 'rd' if n == 3 else 'th'} in line", "may": True})
        if shares[place]:
            busy[place] = iid
    return out, len(work)


def queue_notes(lines: list[dict]) -> dict:
    """Each Queued line gets "wait" (why it waits); and the counts for the Work list: Working, Queued, the most."""
    order, n = queue()
    why = {q["id"]: q["wait"] for q in order}
    for i in lines:
        if i.get("status") == "queued" and i["id"] in why:
            i["wait"] = why[i["id"]]
    return {"working": n, "queued": len(order), "max": WORKING_MAX}


def start_next() -> int | None:
    """While fewer than WORKING_MAX are Working: start the oldest Queued that may start (not one whose place, without
    its own copy, already has one Working) (its chat opens). Its number, or None. Outside HQ (advisor's hq/work closing
    one, a test) it asks HQ to, since only HQ opens chats."""
    if STARTER is None:
        return ask_hq_next()
    with TAKE:  # the count and the taking as one step: never a 4th
        order, n = queue()
        first = next((q["id"] for q in order if q["may"]), None) if n < WORKING_MAX else None
        if not first:
            return None
        set_status(first, "working")  # taken: a second call doesn't start it twice
    try:
        STARTER(first)
    except Exception as x:  # its chat didn't open: it waits again, with why
        set_status(first, "waiting")
        with connect() as db:
            db.execute("update items set error = ? where id = ?", (f"didn't start: {x}"[:300], first))
        return None
    return first


RESTARTED = "HQ restarted while you were working on #{n}; go on where you left off."  # step 9 slice 1


def after_restart() -> list[int]:
    """HQ just started (step 9 slice 1, owner 2026-12-11): nothing works on an item that was Working, so each goes back
    to Queued and the queue starts them again in order; one with a chat goes on in that same chat (work_start), with
    RESTARTED as HQ's message there, so nothing it did is lost. Their numbers."""
    with connect() as db:
        ids = [r[0] for r in db.execute(f"select id from items where {STATUS_SQL} = 'working' order by at, id")]
        db.executemany("update items set status = 'queued', restarts = restarts + 1 where id = ?", [(i,) for i in ids])
        db.execute("update items set live = 'waiting' where live = 'going' and state not in ('closed', 'fixed', 'not doing')")
    while start_next():
        pass
    live_soon()  # one cut off going live starts again; the queue goes on
    return ids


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
            db.execute("update items set status = 'needs', said = ?, active_at = ? where id = ?", (said[-4000:], time.time(), r[0]))
        else:
            db.execute("update items set status = 'working', active_at = ? where id = ?", (time.time(), r[0]))
    if who == "agent":
        import threading
        threading.Thread(target=at_stop, args=(r[0],), daemon=True).start()  # its work so far, on its branch; a catch-up it waited for
        threading.Thread(target=start_next, daemon=True).start()
    return r[0]


def copy_for(iid: int) -> dict:
    """Its own copy (step 9 slice 3), when its place's notes say *Own copy: branch*: a worktree of HQ on its branch,
    sample domains, its own HQ on the first free port; kept with it. {} for a place without the line (it works as its
    notes say). Only hq for now: another place's folder isn't known to HQ yet."""
    i = one(iid)
    if not i or i["place"] != "hq" or own_copy(i["place"]) != "branch":
        return {}
    from hq import workcopy
    with connect() as db:
        taken = {r[0] for r in db.execute("select port from items where port is not null and id != ? and state not in ('closed', 'fixed', 'not doing')", (iid,))}
    c = workcopy.make(iid, taken)
    with connect() as db:
        db.execute("update items set folder = ?, branch = ?, port = ?, active_at = ? where id = ?", (c["folder"], c["branch"], c["port"], time.time(), iid))
    import threading
    threading.Thread(target=workcopy.up, args=(iid, c["port"]), daemon=True).start()  # its HQ starts while its chat opens
    return c


def wake(session: str) -> str:
    """You wrote in an item's chat (slice 4b): its copy's HQ, stopped by the sweep while quiet, starts again, on its own
    port when that's still free in its range, else on a free one. A line for its agent when the port changed, else ""."""
    with connect() as db:
        r = db.execute("select id, folder, port from items where session = ? and folder != '' and state not in ('closed', 'fixed', 'not doing')",
                       (session,)).fetchone() if session else None
    if not r or not r[2]:
        return ""
    from hq import trycopy, workcopy
    iid, was = r[0], r[2]
    if workcopy.listening(was) or not Path(r[1]).is_dir():
        return ""
    port = was
    if not workcopy.FIRST_PORT <= was <= workcopy.LAST_PORT:
        with connect() as db:
            taken = {x[0] for x in db.execute("select port from items where port is not null and id != ? and state not in ('closed', 'fixed', 'not doing')", (iid,))}
        port = workcopy.free_port(taken)
        trycopy.samples(workcopy.folder(iid), port)
        with connect() as db:
            db.execute("update items set port = ? where id = ?", (port, iid))
    threading.Thread(target=workcopy.up, args=(iid, port), daemon=True).start()
    return "" if port == was else (f"[HQ] Your copy's HQ was stopped while quiet and now runs at http://localhost:{port}"
                                   f" (it was {was}); your try steps link to this port.")


def save_copy(iid: int) -> str:
    """Its copy's work, committed to its branch; "" when it has none or nothing changed."""
    i = one(iid)
    if not i or not i["folder"]:
        return ""
    from hq import workcopy
    return workcopy.commit(iid)


def stop_copy(iid: int) -> None:
    """Closed: its copy is deleted (its HQ stopped, its folder and branch gone); its row keeps the branch's name."""
    i = one(iid)
    if i and i["folder"]:
        from hq import workcopy
        try:
            workcopy.remove(iid, i["port"] or 0)
        except OSError:
            pass
        with connect() as db:
            db.execute("update items set folder = '', port = null where id = ?", (iid,))


# Going live, one at a time (step 9 slice 4, owner 2026-12-12): when you say it works, the item's agent runs
# hq/restart-hq bring with its number, and the item waits its turn to go live. HQ then, for one item at a time: catches
# its branch up with HQ (a clash goes back to its agent), runs its tests in its folder (a failure goes back too), brings
# its branch into HQ (only one that's caught up: never behind, so the second never overwrites the first), closes it as
# live, and once none is left waiting restarts HQ when nothing is working. TELL (hq/web.py) says what stopped it in its
# chat; without a chat (a test) it Needs you with the why in its error.
TELL = None
LIVE_LOCK = threading.Lock()
STOPPED = "Going live stopped for #{n}: {why}"


def go_live(iid: int) -> dict:
    """Queue it to go live: {"live": what happens now} or {"refused": why}. Outside HQ (the skill) it asks HQ to."""
    i = one(iid)
    if not i or i["closed_now"]:
        return {"refused": f"#{iid} isn't an open item"}
    if not i["branch"]:
        return {"refused": f"#{iid} has no own copy (its place's notes don't say Own copy: branch)"}
    if i["live"] in ("waiting", "going"):
        return {"live": f"#{iid} is already going live"}
    with connect() as db:
        db.execute("update items set live = 'waiting', status = 'waiting', error = '' where id = ?", (iid,))
        ahead = db.execute("select count(*) from items where live in ('waiting', 'going') and id != ?", (iid,)).fetchone()[0]
    live_soon()
    import json
    from hq import workcopy
    card = json.dumps(tests_card(iid))
    return {"live": f"#{iid} goes live" + (f" after {ahead} ahead of it" if ahead else " now")
            + ": HQ catches it up, runs " + ("only T1 and its own tests (Quick: the whole fast set is off for now)" if workcopy.QUICK.exists()
                   else "every fast test (no AI, about 30 minutes)") + ", brings its branch in, closes it and restarts by itself when nothing is"
              " working. Don't run do restart. If it stops, HQ says why in this chat. Its tests show live below."
            + f"\n\n## Tests\n```hq-block\n{card}\n```"}  # under a heading: a run's blocks are read by section


def tests_card(iid: int) -> dict:
    """Its going live as the Tests block (owner, 2026-12-12: *shows the ui component that it also shows in running*): in
    its chat under the skill's step, keeping itself current from /work/<id>/tests (hq/web.py): waiting or catching up,
    then the fast set's rows live, then how it ended."""
    from hq import testrun, workcopy
    i = one(iid) or {}
    run = testrun.read()
    mine = run and i.get("live_at") and run["started"] >= i["live_at"] - 5 and (
        i.get("live") == "going" or (i.get("live") == "done" and run["started"] <= (i.get("closed") or 0)))  # its own run, never a later one
    if mine:
        b = testrun.block(run)
        b["which"] += f" · #{iid} going live" + (f" · {workcopy.QUICK_SAYS}" if workcopy.QUICK.exists() else "")
        if run.get("ended") and i.get("live") == "done":
            b["state"] += " · live in HQ"
        return b | {"src": f"/work/{iid}/tests"}
    b = testrun.starting({})
    b["which"] = f"the fast set · #{iid} going live" + (f" · {workcopy.QUICK_SAYS}" if workcopy.QUICK.exists() else "")
    if i.get("live") == "waiting":  # honest (owner, 2026-12-12): another only when one really is ahead
        with connect() as db:
            ahead = [r[0] for r in db.execute("select id from items where live in ('waiting', 'going') and id != ? and (live = 'going' or id < ?)"
                                              " and state not in ('closed', 'fixed', 'not doing') order by id", (iid, iid))]
        b |= ({"state": "waiting", "counts": "Waiting for " + ", ".join(f"#{n}" for n in ahead) + " to go live first"} if ahead
              else {"state": "starting", "counts": "Starting…"})
    elif i.get("live") == "going":
        b |= {"state": "catching up", "counts": "Catching up with HQ, then a scratch copy for the tests…"}
    elif i.get("live") == "done":
        b |= {"state": "live in HQ", "ended": True, "counts": "Went live"}
    else:  # the short why; the whole of it is HQ's message in the chat
        why = (i.get("error") or "").split(": ", 1)[-1]
        why = re.split(r"(?<=\.)\s", why, maxsplit=1)[0].rstrip(".") if why else "Stopped"
        b |= {"state": "stopped", "ended": True, "counts": why[:1].upper() + why[1:200] + ": nothing reached HQ."}
    return b | {"src": f"/work/{iid}/tests"}


def chat_tests(session: str) -> list[dict]:
    """Every test run in this chat's item's own copy (builder's few tests before you try it), oldest first, each to show
    in its place in the chat (owner, 2026-12-12: *it needs to stay in its place in chat … we can see both by scrolling
    back up*): {key, started, ended, block}. Going live's own run is left out: restart-hq's step shows it (tests_card)."""
    from hq import testrun
    with connect() as db:
        r = db.execute("select id, folder from items where session = ? and session != ''", (session,)).fetchone()
    if not r or not r["folder"]:
        return []
    return [{"key": f"{run['started'] * 1000:.0f}", "started": run["started"], "ended": bool(run.get("ended")), "block": testrun.block(run)}
            for run in testrun.runs_in(r["folder"]) if not run.get("live")]


def live_soon() -> None:
    """Start going live in the background, inside HQ; outside HQ ask HQ to."""
    if STARTER is None:
        import urllib.request
        from hq.domains import PORT
        try:
            urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}/api/work/live", method="POST", data=b""), timeout=10).close()
        except Exception:
            pass
        return
    threading.Thread(target=live_all, daemon=True).start()


def live_all() -> list[int]:
    """Each waiting item in turn (one at a time: the lock); then, if any went live, restart HQ when it's safe."""
    if not LIVE_LOCK.acquire(blocking=False):
        return []  # another is going live: it takes the rest after it
    went = []
    try:
        while (n := live_next()) is not None:
            if n:
                went.append(n)
    finally:
        LIVE_LOCK.release()
    if went and STARTER is not None:
        threading.Thread(target=restart_when_safe, daemon=True).start()
    return went


def live_next() -> int | None:
    """The oldest waiting item goes live: its number if it did, 0 if it stopped, None when none waits."""
    from hq import workcopy
    with connect() as db:
        r = db.execute("select id from items where live = 'waiting' and state not in ('closed', 'fixed', 'not doing') order by id limit 1").fetchone()
        if not r:
            return None
        db.execute("update items set live = 'going', live_at = ? where id = ?", (time.time(), r[0]))
    iid = r[0]
    files = workcopy.changed(iid)  # its own work, for the others' catch-up note
    got = workcopy.go_live(iid)
    if "commit" in got:
        with connect() as db:
            db.execute("update items set live = 'done' where id = ?", (iid,))
        set_state(iid, "closed", f"works: live in HQ ({got['commit']})")
        catch_up_after(iid, files)
        return iid
    stop_live(iid, got["stopped"])
    return 0


# Catch up (step 9 slice 5, owner 2026-12-12): HQ's newer changes are brought into an open item's branch, so it never
# works on an old HQ: (a) right after another in its place goes live, every open item with a copy there (one Working
# waits for its stop: never under its agent's hands); only one that changed a file the live one changed hears of it;
# (b) when you write in its chat and it's behind, before your message reaches its agent. A clash (same lines) goes to
# its agent: both put together in its folder. Its own work is saved to its branch first; its copy's HQ restarts.
CAUGHT = "[HQ] #{n} went live and also changed {files}; caught up, no clash. Say so in one line, nothing else."
CLASH = ("[HQ] #{n} went live and changed the same lines as you in {files}; your folder is unchanged. Put both together"
         " there (keep what's live in HQ, redo yours on top), rerun your tests and give me new try steps.")
BACK = "[HQ] Before this message HQ caught your copy up with HQ ({k} new change{s} there), no clash. Say so in one line at the start of your reply."
BACK_CLASH = ("[HQ] Before this message HQ tried to catch your copy up with HQ and it clashed in {files}; your folder is unchanged."
              " Put both together there (keep what's live in HQ, redo yours on top), rerun your tests, then answer me.")


def tell(iid: int, text: str) -> None:
    """HQ's words in an item's chat (its agent answers); without a chat (a test, no TELL) kept in its error."""
    if TELL:
        try:
            TELL(iid, text)
            return
        except Exception:
            pass
    with connect() as db:
        db.execute("update items set error = ? where id = ?", (text[:500], iid))


def fresh_copy(iid: int) -> None:
    """Its copy's HQ restarted (when running) so it shows what it caught up."""
    from hq import workcopy
    i = one(iid)
    if i and i["port"] and workcopy.listening(i["port"]):
        workcopy.stop(iid, i["port"])
        threading.Thread(target=workcopy.up, args=(iid, i["port"]), daemon=True).start()


def catch_one(iid: int, went: int, files: list[str]) -> dict:
    """One open item catches up after #went went live (files: what #went changed)."""
    from hq import workcopy
    mine = set(workcopy.changed(iid))
    c = workcopy.catch_up(iid)
    with connect() as db:
        db.execute("update items set catch = '' where id = ?", (iid,))
    if "clash" in c:
        tell(iid, CLASH.format(n=went, files=", ".join(c["clash"])))
    else:
        if c["caught"]:
            fresh_copy(iid)
        shared = sorted(mine & set(files))
        if shared:
            tell(iid, CAUGHT.format(n=went, files=", ".join(shared)))
    return c


def catch_up_after(went: int, files: list[str]) -> list[int]:
    """(a) #went just went live: each open item with a copy in its place catches up, or waits for its stop while
    Working. The ones caught up now."""
    import json
    w = one(went)
    with connect() as db:
        rows = db.execute("select id, status from items where folder != '' and place = ? and id != ? and live = ''"
                          " and state not in ('closed', 'fixed', 'not doing') order by id", (w["place"] if w else "hq", went)).fetchall()
        for r in rows:
            if r["status"] == "working":
                db.execute("update items set catch = ? where id = ?", (json.dumps({"n": went, "files": files}), r["id"]))
    done = []
    for r in rows:
        if r["status"] != "working":
            catch_one(r["id"], went, files)
            done.append(r["id"])
    return done


def at_stop(iid: int) -> None:
    """It stopped for you: its work saved to its branch, then the catch-up it waited for while Working."""
    import json
    save_copy(iid)
    i = one(iid)
    if i and i["catch"] and i["folder"]:
        c = json.loads(i["catch"])
        catch_one(iid, c["n"], c["files"])


def catch_back(session: str) -> str:
    """(b) You wrote in its chat: if its copy is behind HQ (and its agent isn't mid-work), it catches up first. A line
    for its agent, or ""."""
    from hq import workcopy
    with connect() as db:
        r = db.execute("select id, folder, status, live from items where session = ? and folder != ''"
                       " and state not in ('closed', 'fixed', 'not doing')", (session,)).fetchone() if session else None
    if not r or r["status"] == "working" or r["live"] or not Path(r["folder"]).is_dir():
        return ""
    iid, top, head = r["id"], Path(r["folder"]), workcopy.hq_head()
    k = workcopy.git("rev-list", "--count", f"HEAD..{head}", cwd=top).stdout.strip()
    if not k.isdigit() or int(k) == 0:
        return ""
    c = workcopy.catch_up(iid)
    if "clash" in c:
        return BACK_CLASH.format(files=", ".join(c["clash"]))
    fresh_copy(iid)
    return BACK.format(k=k, s="" if k == "1" else "s")


def stop_live(iid: int, why: str) -> None:
    """It didn't go live: back to its agent, with why."""
    say = STOPPED.format(n=iid, why=why)
    with connect() as db:
        db.execute("update items set live = '', status = ?, error = ? where id = ?", ("working" if TELL else "needs", say[:500], iid))
    if TELL:
        try:
            TELL(iid, say)
        except Exception:
            set_status(iid, "needs")


def restart_when_safe(wait: int = 20, tries: int = 180) -> bool:
    """Restart HQ once nothing is working (hq/golive's check), trying for up to an hour."""
    from hq import golive
    for _ in range(tries):
        try:
            if not golive.working():
                golive.restart_later()
                return True
        except OSError:
            pass
        time.sleep(wait)
    return False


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


PAGE = 8  # lines a page on Work (owner, 2026-12-08: *less content on the screen at once*)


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
    copy_notes(out)
    busy = queue_notes(out)
    return {"lines": out, "busy": busy, "total": total, "page": page, "last": last, "first": page * PAGE + 1 if total else 0,
            "upto": min(total, (page + 1) * PAGE), "statuses": statuses, "places": place_list, "all_places": known, "words": words}


def copy_notes(lines: list[dict]) -> list[dict]:
    """How far behind, and who else (step 9 slice 6, owner 2026-12-13, drawn in chat): each open line with its own copy
    gets "sync": {"text": "12 changes behind HQ · Also changing web.py: #46", "clash": another open item changes a file
    it changes too}. Worked out from the branches each time it's shown."""
    from hq import workcopy
    with connect() as db:
        ids = [r[0] for r in db.execute("select id from items where folder != '' and branch != '' and state not in ('closed', 'fixed', 'not doing')")]
    if not ids or not any(i["id"] in ids for i in lines):
        return lines
    files = {n: set(workcopy.changed(n)) for n in ids}
    for i in lines:
        if i["id"] not in files or i.get("closed_now"):
            continue
        k = workcopy.behind(i["id"])
        also = [", ".join(sorted({Path(f).name for f in files[i["id"]] & fs})) + f": #{o}" for o, fs in sorted(files.items())
                if o != i["id"] and files[i["id"]] & fs]
        i["sync"] = {"text": (f"{k} change{'' if k == 1 else 's'} behind HQ" if k else "Up to date with HQ")
                     + (" · Also changing " + "; ".join(also) if also else ""), "clash": bool(also),
                     "behind": k, "also": "Also changing " + "; ".join(also) if also else ""}
    return lines


def chat_band(session: str) -> dict | None:
    """Its chat's band (slice 6, owner 2026-12-13: *more detached like the test header*): under the chat's header while
    its copy is behind HQ (grey) or another open item changes a file it changes too (amber); None once it's caught up
    and alone in its files (owner: *when it's caught up it removes it*), or for a chat that isn't an item's with a copy."""
    with connect() as db:
        r = db.execute("select id from items where session = ? and session != '' and folder != ''"
                       " and state not in ('closed', 'fixed', 'not doing')", (session,)).fetchone() if session else None
    i = one(r[0]) if r else None
    sync = copy_notes([i])[0].get("sync") if i else None
    if not sync or not (sync["behind"] or sync["clash"]):
        return None
    k = sync["behind"]
    behind = f"{k} change{'' if k == 1 else 's'} behind HQ" if k else ""
    if sync["clash"]:
        return {"kind": "clash", "head": sync["also"], "rest": " · ".join(x for x in (behind, "a clash may come when one goes live") if x)}
    return {"kind": "behind", "head": behind, "rest": "catches up when you write"}


def shown(r) -> dict:
    when = lambda t: f"{datetime.fromtimestamp(t):%m-%d %H:%M}"
    closed = r["state"] in CLOSED
    status = "closed" if closed else (r["status"] or "waiting")
    kind = KINDS.get(r["kind"], ("", "task_alt"))
    name = STATUSES[status]
    if not closed and r["live"] in LIVE_NAMES:
        name = LIVE_NAMES[r["live"]]
    return dict(r) | {"icon": kind[1], "kind_name": kind[0], "when": when(r["at"]), "when_closed": when(r["closed"]) if r["closed"] else "",
                      "closed_now": closed, "status": status, "status_name": name}


LIVE_NAMES = {"waiting": "Waiting to go live", "going": "Going live"}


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


PLACES = ROOT / "data" / "places"  # a one-off place's notes (no folder of its own): <place>.md


def notes_file(place: str) -> Path:
    """Where a place's notes are kept (step 9 slice 2, owner 2026-12-12: *write it down, keep it updated, and let the
    agent see that information*): hq's in working-on-hq.md; a domain's in working-on.md in its folder; any other place's
    in data/places/<place>.md."""
    if place == "hq":
        return GUIDE
    from hq.domains import load_domains
    try:
        folder = next((Path(d["folder"]) for d in load_domains() if d["name"] == place), None)
    except Exception:
        folder = None
    return folder / "working-on.md" if folder else PLACES / f"{place}.md"


def place_guide(place: str) -> str:
    """A place's notes, in our words (how we work on it, what never to do); none yet: ""."""
    f = notes_file(place)
    return f.read_text(encoding="utf-8").strip() if f.is_file() else ""


def save_notes(place: str, text: str) -> Path:
    """A place's notes, whole (hq/setup-work do: save, after the person's yes)."""
    f = notes_file(place)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text.strip() + "\n", encoding="utf-8", newline="\n")
    return f


def add_note(place: str, line: str) -> Path:
    """One more line in a place's notes (a rule said in a chat, after the person's yes); notes made if there were none."""
    have = place_guide(place)
    return save_notes(place, (have + "\n" if have else "") + "- " + line.strip().lstrip("- "))


def noted_places() -> list[str]:
    """Every place that has notes, hq first."""
    return [p for p in places() + sorted({f.stem for f in PLACES.glob("*.md")} - set(places())) if place_guide(p)]


def own_copy(place: str) -> str:
    """The one line HQ itself reads in a place's notes, *Own copy: branch* (each item its own branch, folder and port);
    "" when it doesn't say."""
    m = re.search(r"^[-*\s]*own copy:\s*([a-z]+)", place_guide(place), re.I | re.M)
    return m.group(1).lower() if m else ""


NO_NOTES = ("{place} has no notes yet on how we work there. A question or research: just answer it. Before a change: look"
            " around first, then stop and ask me how I work on it (where it is, how to try a change, how it goes live, anything"
            " never to do), suggesting what you can from what you saw; after my yes save my answer as {place}'s notes with"
            " hq/setup-work (do: save, place: {place}), then go on.")


def subject(i: dict) -> str:
    """A session's first message, the line as its subject (owner, 2026-12-07: *start a session with it*), then the
    guideline for working on HQ (2026-12-08: no fixed flow, the points to keep)."""
    where = (f", from {i['page']}" if i["page"] else "") + (" (found by HQ)" if i["by"] == "hq" else "")
    state = f"closed {i['when_closed']}" + (f" ({i['why']})" if i["why"] else "") if i["closed_now"] else f"open since {i['when']}"
    return (f"Work item #{i['id']} · {i['place'] or 'to sort'}" + (f" · {i['kind_name']}" if i["kind_name"] else "") + f"{where} · {state}:\n{i['text']}"
            + (f"\nIts last error: {i['error']}" if i["error"] else "")
            + (f"\nAdded with it: {', '.join(i['files'])} (attached)" if i.get("files") else "")
            + "\n\nThis chat is about this item: start by sorting it, in a few lines."
            + ("\n\n" + copy_text(i) if i.get("folder") else "")
            + "\n\n" + GENERAL.read_text(encoding="utf-8").strip()
            + "\n\n" + (place_text(i) if i["place"] else NO_PLACE.format(n=i["id"])))


def copy_text(i: dict) -> str:
    return (f"Your own copy of HQ (Own copy: branch): folder {i['folder']}, branch {i['branch']}, its HQ at"
            f" http://localhost:{i['port']} with sample data. Build and try only there (builder's job place is this folder),"
            " never in HQ's own folder; your try steps link to this port. HQ saves your work to the branch each time you stop for me."
            f" When I say it works and to go live: hq/restart-hq do bring, why starting #{i['id']}; HQ makes it live by itself"
            " (catches your branch up, runs every fast test, no AI, brings it in, closes this item, restarts HQ). Never do restart yourself."
            " With your try steps, say in one line whether its AI tests should run too (only when it changes what an agent says or does; usually no).")


def place_text(i: dict) -> str:
    """Its place's notes, or how to get them."""
    guide = place_guide(i["place"])
    return f"For {i['place']}:\n" + guide if guide else NO_NOTES.format(place=i["place"])


NO_PLACE = ("This item has no place yet. First, from its words, pick where it belongs: hq for HQ itself, a domain for its"
            " area (careatc, tinker…), or a new short name for something else (resume); unsure, ask me. Set it with"
            " hq/work (do: place, item: {n}, place: …) and say it in one line (Put this in hq); its place's notes come back"
            " to you then, and for a place with its own copy, the copy to work in. Nothing else before it has a place.")


def set_place(iid: int, place: str) -> dict | None:
    """Its agent picked its place (the Work area, owner 2026-12-13): kept, and when the place has its own copy (hq) the
    copy is made now (never before it has a place). What the agent needs next: {"place", "notes", "copy"}; None when
    it isn't an open item or the place isn't one. Only in HQ (its copy's HQ runs there): the skill asks /api/work/N/place."""
    place = (place or "").strip().lower()
    i = one(iid)
    if not i or i["closed_now"] or not PLACE.fullmatch(place):
        return None
    with connect() as db:
        db.execute("update items set place = ? where id = ?", (place, iid))
    copy = copy_for(iid) if not i["folder"] and i["status"] in ("working", "needs") else {}
    i = one(iid)
    return {"place": place, "notes": place_text(i), "copy": copy_text(i) if i["folder"] else ""}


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
