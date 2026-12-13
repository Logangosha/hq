"""The sweep (step 9 slice 4b, owner 2026-12-12): when HQ starts and every hour after, no AI, HQ tidies up after the
Work list's copies so nothing left behind gets in the way:
- an HQ on one of its item-copy ports (8770–8789) that isn't an open item's copy is stopped;
- an open item's copy whose chat has been quiet 2 hours has its HQ stopped (its folder, branch and port kept; it starts
  again when you write in its chat, hq/helping.py wake);
- a closed item's leftover folder, and its work/N branch, are deleted.
Each is one line in hq's History. It never closes an item, never touches HQ itself (8765), a try copy, the v1 tests'
ports (their HQ, 8766, has its own range and its own sweep) or an item going live. An item's own copy (a git worktree)
doesn't sweep: its branches are HQ's."""
import re
import shutil
import threading
import time
from pathlib import Path

from hq import workcopy
from hq.domains import ROOT

QUIET = 2 * 3600  # seconds: an open item's copy with no chat for this long has its HQ stopped
EVERY = 3600  # seconds between sweeps
LOCK = threading.Lock()
OPEN = "state not in ('closed', 'fixed', 'not doing')"


def note(title: str) -> None:
    from hq.record import write_run
    now = time.time()
    write_run(domain="hq", kind="skill", what="sweep", title=title[:90], started_by="hq", input={}, did=[],
              outcome=title, state="done", started=now, ended=now, result=title)


def sweep(now: float | None = None) -> list[str]:
    """One sweep (one at a time); what it did, each also a History line."""
    with LOCK:
        return _sweep(now)


def _sweep(now: float | None) -> list[str]:
    from hq import helping
    if not (ROOT / ".git").is_dir():  # an item's copy: never its own sweep
        return []
    now = now or time.time()
    did = []
    with helping.connect() as db:
        open_rows = db.execute(f"select id, port, folder, status, live, coalesce(active_at, at) from items where {OPEN}").fetchall()
        closed = {r[0] for r in db.execute(f"select id from items where not ({OPEN})")}
    mine = {r[1] for r in open_rows if r[1]}
    for port in range(workcopy.FIRST_PORT, workcopy.LAST_PORT + 1):
        if port not in mine and workcopy.listening(port):
            workcopy.kill_port(port)
            did.append(f"Sweep: stopped a stray HQ on port {port} (no open item's copy)")
    for iid, port, folder, status, live, at in open_rows:
        if port and folder and status != "working" and not live and now - float(at or 0) > QUIET and workcopy.listening(port):
            workcopy.stop(iid, port)
            did.append(f"Sweep: stopped #{iid}'s copy HQ on port {port} (quiet {int((now - float(at or 0)) // 3600)} h); folder and branch kept")
    home = workcopy.HOME
    for d in sorted(home.iterdir()) if home.is_dir() else []:
        n = int(d.stem) if re.fullmatch(r"\d+", d.stem) else None
        if n is None or n not in closed:
            continue
        if d.is_dir():
            workcopy.remove(n)
            if d.exists():
                shutil.rmtree(d, ignore_errors=True)
            did.append(f"Sweep: deleted closed #{n}'s leftover copy folder")
        elif d.suffix == ".pid":
            d.unlink(missing_ok=True)
    workcopy.git("worktree", "prune")
    for br in workcopy.git("branch", "--list", "work/*", "--format=%(refname:short)").stdout.split():
        n = br.split("/", 1)[1]
        if n.isdigit() and int(n) in closed and workcopy.git("branch", "-D", br).returncode == 0:
            did.append(f"Sweep: deleted closed #{n}'s branch {br}")
    for d in did:
        note(d)
    return did


def loop() -> None:
    while True:
        try:
            sweep()
        except Exception as x:  # a sweep that fails waits for the next hour
            print(f"sweep: {x}")
        time.sleep(EVERY)


def start() -> None:
    t = threading.Timer(10, loop)
    t.daemon = True
    t.start()
