"""Try it (build plan › HQ learns › 2b-2, owner 2026-12-07: *lets just add the try it part here too*): a build run
waiting at *Ready to try* has its copy started so you can use it yourself, in a new tab, on its own port. A domain
that lives inside HQ (no project folder of its own: Testbed, sauna) is tried in a copy of HQ that lists just hq and the
changed domain, with its own empty data, nothing on a schedule, and *This is a try* across the top (owner: *when I do
the try I want to be direct to a new port with the app*). A domain with an app of its own runs it the way Build wrote
down from its setup (`try`: `run: <command with {port}>` and `open: <path>`), or shows `steps:` when there's nothing
to start.
HQ picks a free port (you never see it), checks the command stays in the copy (hq/copies.py, as the builder's own
commands), starts it, and opens it. One try at a time: a new one stops the last. A try stops after 30 minutes, when
its run ends, or when HQ starts again; nothing is left running."""
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from hq.domains import ROOT

STORE = ROOT / "data" / "tries.json"
MINUTES = 30
LOCK = threading.Lock()


def load() -> dict:
    try:
        return json.loads(STORE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def keep(tries: dict) -> None:
    STORE.parent.mkdir(parents=True, exist_ok=True)
    STORE.write_text(json.dumps(tries), encoding="utf-8")


def how(text: str) -> dict:
    """Build's `try`, read: {run, open} or {steps}."""
    out = {}
    for line in str(text or "").splitlines():
        k, _, v = line.strip().lstrip("-• ").partition(":")
        k = k.strip("`*_ ").lower()
        if k in ("run", "open", "steps") and v.strip():
            out[k] = v.strip().strip("`")
    if not out.get("run") and not out.get("steps") and str(text or "").strip():
        out["steps"] = str(text).strip()
    return out


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def listening(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def kill(pid: int) -> None:
    from hq.runner import NO_WINDOW
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, creationflags=NO_WINDOW)


def start(rid: int) -> dict:
    """Starts the run's try (or the one going for it): {url} to open, or {steps} to read. Raises ValueError, in plain
    words, when it can't."""
    from hq import copies
    from hq.record import get_current
    from hq.runner import NO_WINDOW, clean_env
    r = get_current(rid)
    top = copies.where(rid)
    if not r or r["state"] != "waiting" or top is None:
        raise ValueError("This build isn't ready to try any more")
    plan = how(((r.get("saved") or {}).get("outputs") or {}).get("try"))
    inside_hq = not plan.get("run") and lives_in_hq(r["domain"])
    if not plan.get("run") and not inside_hq:
        return {"steps": plan.get("steps") or "The builder didn't say how to try it."}
    if plan.get("run") and not copies.command_ok(f'cd "{top}" && {plan["run"]}', top):  # before any try stops for it
        raise ValueError("The way to start it reaches outside its copy, so HQ didn't start it")
    with LOCK:
        tries = load()
        mine = tries.get(str(rid))
        if mine and listening(mine["port"]):
            mine["used"] = time.time()
            keep(tries)
            return {"url": mine["url"]}
        for other in list(tries):  # one try at a time
            kill(tries.pop(other)["pid"])
        keep(tries)
        port = free_port()
        env = clean_env() | {"PORT": str(port), "HQ_PORT": str(port), "HQ_TRY": "1"}
        log = open(top / "try.log", "ab")
        if inside_hq:
            here = hq_copy(top, r["domain"])
            p = subprocess.Popen([sys.executable, "-m", "hq"], cwd=here, env=env, stdin=subprocess.DEVNULL, stdout=log,
                                 stderr=log, creationflags=NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
            url = f"http://localhost:{port}/d/{r['domain']}"
        else:
            cmd = plan["run"].replace("{port}", str(port))
            p = subprocess.Popen(cmd, shell=True, cwd=top, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                 creationflags=NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
            url = f"http://localhost:{port}" + ("/" + plan["open"].lstrip("/") if plan.get("open") else "/")
        tries[str(rid)] = {"pid": p.pid, "port": port, "url": url, "started": time.time(), "used": time.time()}
        keep(tries)
    end = time.time() + 90
    while time.time() < end:
        if listening(port):
            return {"url": url}
        if p.poll() is not None:
            stop(rid)
            raise ValueError("It stopped as soon as it started; the builder's way to start it didn't work")
        time.sleep(0.5)
    stop(rid)
    raise ValueError("It didn't open within a minute, so HQ stopped it")


def lives_in_hq(domain: str) -> bool:
    """A domain with no project folder of its own: what you try is HQ showing it."""
    from hq.building import folders
    return len(folders(domain)) == 1


def hq_copy(top: Path, domain: str) -> Path:
    """A copy of HQ inside the run's copy (made once): HQ's code and definitions as git has them, no connectors, no
    other domains, its own empty data, listing just hq and the run's copy of the domain."""
    from hq.building import folders
    from hq.runner import NO_WINDOW
    here = top / "hq-try"
    if (here / "domains.yaml").exists():
        return here
    listed = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT,
                            capture_output=True, text=True, encoding="utf-8", creationflags=NO_WINDOW).stdout.split("\0")
    for rel in filter(None, listed):
        src = ROOT / rel
        if not src.is_file() or rel.startswith(("connectors/", "domains/", "data/")) or rel.endswith(".exe"):
            continue  # nothing in a try can reach a bank or a mailbox, or your data
        (here / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, here / rel)
    (here / "connectors").mkdir(exist_ok=True)
    mine = (top / folders(domain)[0].name).as_posix()
    (here / "domains.yaml").write_text(f"# A try of a build (hq/trying.py): hq and the changed domain only\nhq: .\n{domain}: {mine}\n",
                                       encoding="utf-8", newline="\n")
    return here


def stop(rid: int) -> None:
    """Stops the run's try, if one is going."""
    with LOCK:
        tries = load()
        mine = tries.pop(str(rid), None)
        if mine:
            kill(mine["pid"])
            keep(tries)


def going(rid: int) -> bool:
    return str(rid) in load()


def sweep() -> None:
    """Stops every try past its 30 minutes, or whose run isn't waiting any more."""
    from hq.record import get_current
    for rid, t in list(load().items()):
        r = get_current(int(rid))
        if not r or time.time() - t.get("used", t["started"]) > MINUTES * 60:
            stop(int(rid))


def watch() -> None:
    """When HQ starts: every try left from before stops; then, each minute, sweep."""
    for rid in list(load()):
        stop(int(rid))
    def loop():
        while True:
            time.sleep(60)
            try:
                sweep()
            except Exception:
                pass
    threading.Thread(target=loop, daemon=True).start()
