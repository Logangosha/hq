"""Going live with a change tried in the try copy (step 6b-5, owner 2026-12-08: *restart only when it's safe, after my OK*).

bring: the copy is caught up with HQ's newer commits first (hq/trycopy.py catch_up), then only its own changes are applied
to HQ's files, line by line, never whole files over HQ's (owner, 2026-12-09: whole files would have undone the Test HQ
band, committed after line #17's copy was made), and committed, only those, as one commit naming the line. If HQ changed
the same lines since, nothing is brought and it says which files. A file that also has uncommitted changes in HQ's folder (another session's half-done work) stops
it: nothing is brought, and it says which. A file the copy deleted isn't deleted here (deleting asks first): it says so.
restart: when nothing but the asking chat is working (hq/status's check), a small helper outside HQ waits a few seconds,
stops whatever listens on HQ's port and starts HQ again, hidden, as it starts with the PC. The asking chat's reply ends
with it; its next message picks the chat up again."""
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from hq import trycopy
from hq.domains import PORT, ROOT

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
WAIT = 6  # seconds before the restart: the skill's answer reaches the chat first


def git(*a) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", creationflags=NO_WINDOW)


def uncommitted() -> list[str]:
    return [ln[3:].strip().strip('"') for ln in git("status", "--porcelain").stdout.splitlines() if ln.strip()]


def bring(why: str) -> dict:
    """{"brought": [...]} or {"refused": "why"}; for a Work item with its own copy (its number first in why, #31 …: step 9
    slice 4) {"live": what happens now}: it waits its turn and HQ makes it live by itself (hq/helping.py go_live)."""
    m = re.match(r"\s*#(\d+)", why)
    if m:
        from hq import helping
        i = helping.one(int(m.group(1)))
        if i and i["branch"]:
            return helping.go_live(i["id"])
    clash = trycopy.catch_up().get("clash")
    if clash:
        return {"refused": "HQ changed the same lines since the try copy was made, in " + ", ".join(clash) + ". Nothing was brought; ask the person"}
    files = trycopy.changes()["files"]
    if not files:
        return {"refused": "nothing changed in the try copy"}
    gone = [f for f in files if not (trycopy.TOP / f).exists()]
    if gone:
        return {"refused": "the change deletes " + ", ".join(gone) + ": deleting asks first, so do that part by hand"}
    clash = sorted(set(files) & set(uncommitted()))
    if clash:
        return {"refused": "these have other uncommitted work in HQ's folder: " + ", ".join(clash) + ". Nothing was brought; ask the person"}
    change = trycopy.patch(files)
    apply = lambda *a: subprocess.run(["git", "apply", "--binary", *a, "-"], cwd=ROOT, input=change, capture_output=True, creationflags=NO_WINDOW)
    if apply("--check").returncode != 0:
        return {"refused": "the try copy's change doesn't fit HQ's files as they are now: " + apply("--check").stderr.decode("utf-8", "replace").strip()[:200] + ". Nothing was brought"}
    if apply().returncode != 0:
        return {"refused": "applying the change failed; nothing was committed"}
    git("add", "--", *files)
    done = git("-c", "commit.gpgsign=false", "commit", "-qm", f"Improve HQ: {why} (tried in the try copy, live after the owner's OK)", "--", *files)
    if done.returncode != 0:
        return {"refused": f"copied, but the commit failed: {(done.stderr or done.stdout).strip()[:200]}"}
    return {"brought": files, "commit": git("rev-parse", "--short", "HEAD").stdout.strip()}


def working(me: str = "") -> list[str]:
    """What a restart would cut off, besides the asking chat and this skill's own run."""
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/busy", timeout=10) as r:
        busy = json.loads(r.read())
    return ([f"a chat with {c['domain']}/{c['agent']} replying" for c in busy["chats"] if c["session"] != me]
            + [f"#{r['id']} {r['title']}" for r in busy["runs"] if not (r["kind"] == "skill" and r["what"] in ("restart-hq", "status"))]
            + [f"#{i} going live" for i in going_live()])


def going_live() -> list[int]:
    """Work items waiting to go live or going live now (step 9 slice 4): a restart waits for them."""
    from hq import helping
    with helping.connect() as db:
        return [r[0] for r in db.execute("select id from items where live in ('waiting', 'going') and state not in ('closed', 'fixed', 'not doing')")]


def restart_later() -> None:
    """Start the helper, outside HQ, and return at once."""
    subprocess.Popen([sys.executable, "-m", "hq.golive", "restart", str(PORT)], cwd=ROOT, env=env(),
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | NO_WINDOW)


def env() -> dict:
    return {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_"))}


def up() -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def restart_now() -> None:
    """The helper: stop what listens on HQ's port, start HQ again, wait until it answers."""
    time.sleep(WAIT)
    out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, creationflags=NO_WINDOW).stdout
    for pid in {ln.split()[-1] for ln in out.splitlines() if re.search(rf"127\.0\.0\.1:{PORT}\s+\S+\s+LISTENING", ln)}:
        subprocess.run(["taskkill", "/F", "/PID", pid], capture_output=True, creationflags=NO_WINDOW)
    for _ in range(40):
        if not up():
            break
        time.sleep(0.5)
    exe = Path(sys.executable).with_name("pythonw.exe")
    subprocess.Popen([str(exe if exe.exists() else sys.executable), "-m", "hq"], cwd=ROOT, env=env(),
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | NO_WINDOW)


if __name__ == "__main__" and sys.argv[1:2] == ["restart"]:
    restart_now()
