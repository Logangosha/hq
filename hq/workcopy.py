"""An item's own copy (step 9 slice 3, owner 2026-12-12): when a place's notes say *Own copy: branch*, each Work item
works apart, in a git worktree of HQ on its own branch (work/31), made from HQ's commit as it is then, in a temp folder
outside HQ's, with the sample domains (never your own: no connectors, no Life folders) and its own HQ on the first free
port in its range (8770–8789; the v1 tests' HQ on 8766 has 8790–8809, so the two never meet). Nothing in your HQ changes before a yes. HQ saves the item's work to its branch each time it stops for
you (commit), so its work is kept and can be counted and caught up later. Closing it deletes its copy: its HQ stops,
its folder and its branch go (owner, 2026-12-12: *close it* is the ask; gone live, its work is in HQ; not doing, you
dropped it). Only hq has a copy for now."""
import re
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from hq import trycopy
from hq.domains import PORT, ROOT

TEMP = Path(tempfile.gettempdir())
# One per HQ: yours in %TEMP%\hq-work-8765; a scratch copy's (the v1 tests) beside it in its own folder, gone with it,
# so a run's item #3 never meets an earlier run's.
HOME = ROOT.parent / "hq-work" if TEMP in ROOT.parents else TEMP / f"hq-work-{PORT}"
# Each HQ's item copies have their own 20 ports (step 9 slice 4b, owner 2026-12-12): yours 8770–8789, the v1 tests' HQ
# (8766) 8790–8809; never a try copy's (8767 yours, 8768 the tests').
FIRST_PORT = 8770 + 20 * max(PORT - 8765, 0)
LAST_PORT = FIRST_PORT + 19
KEEP_OUT = trycopy.KEEP_OUT  # never saved to its branch: sample domains, data, connectors, the copy's domain list
NO_WINDOW = trycopy.NO_WINDOW


def git(*a, cwd: Path = ROOT) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-c", "commit.gpgsign=false", *a], cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", creationflags=NO_WINDOW)


def folder(iid: int) -> Path:
    return HOME / str(iid)


def branch(iid: int) -> str:
    return f"work/{iid}"


def listening(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def free_port(taken: set[int]) -> int:
    """The first port in its range that no other item's copy has and nothing listens on."""
    port = FIRST_PORT
    while port in taken or listening(port):
        port += 1
    if port > LAST_PORT:
        raise RuntimeError(f"no free port for its copy in {FIRST_PORT}–{LAST_PORT}")
    return port


def make(iid: int, taken: set[int] = frozenset()) -> dict:
    """Its folder on its branch (made from HQ's commit now, or its branch again if it had one), with the sample
    domains; {folder, branch, port}. A folder there already is used as it is."""
    top, br = folder(iid), branch(iid)
    if not (top / ".git").exists():
        HOME.mkdir(parents=True, exist_ok=True)
        git("worktree", "prune")
        has = git("rev-parse", "--verify", "--quiet", f"refs/heads/{br}").returncode == 0
        got = git("worktree", "add", str(top), br) if has else git("worktree", "add", "-b", br, str(top), "HEAD")
        if got.returncode != 0:
            raise RuntimeError(f"its copy wasn't made: {got.stderr.strip()[:200]}")
    port = free_port(set(taken))
    trycopy.samples(top, port)
    return {"folder": str(top), "branch": br, "port": port}


def env(port: int) -> dict:
    return trycopy.env() | {"HQ_PORT": str(port)}


def pid_file(iid: int) -> Path:
    return HOME / f"{iid}.pid"


def up(iid: int, port: int) -> str:
    """Its own HQ, started if it isn't running; its address."""
    if not listening(port):
        exe = Path(sys.executable).with_name("pythonw.exe")
        p = subprocess.Popen([str(exe if exe.exists() else sys.executable), "-m", "hq"], cwd=folder(iid), env=env(port),
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | NO_WINDOW)
        pid_file(iid).write_text(str(p.pid), encoding="utf-8")
        for _ in range(60):
            if listening(port):
                break
            time.sleep(1)
    return f"http://localhost:{port}"


def stop(iid: int, port: int = 0) -> None:
    """Stop its HQ (the one it started, then whatever still listens on its port)."""
    f = pid_file(iid)
    if f.exists():
        subprocess.run(["taskkill", "/F", "/T", "/PID", f.read_text(encoding="utf-8").strip()], capture_output=True, creationflags=NO_WINDOW)
        f.unlink(missing_ok=True)
    if port and listening(port):
        kill_port(port)
    for _ in range(20):
        if not port or not listening(port):
            break
        time.sleep(0.5)


def kill_port(port: int) -> None:
    """End whatever listens on this port, then wait for it to go."""
    out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, creationflags=NO_WINDOW).stdout
    for pid in {ln.split()[-1] for ln in out.splitlines() if re.search(rf"127\.0\.0\.1:{port}\s+\S+\s+LISTENING", ln)}:
        subprocess.run(["taskkill", "/F", "/T", "/PID", pid], capture_output=True, creationflags=NO_WINDOW)
    for _ in range(20):
        if not listening(port):
            break
        time.sleep(0.5)


def remove(iid: int, port: int = 0) -> None:
    """Delete its copy: stop its HQ, remove its folder (only ever one under HOME) and its branch."""
    import os
    import shutil
    import stat
    stop(iid, port)
    top = folder(iid)
    git("worktree", "remove", "--force", str(top))
    if top.exists() and top.parent == HOME:
        def writable(fn, path, _):  # git's own files are read-only on Windows
            os.chmod(path, stat.S_IWRITE)
            fn(path)
        for _ in range(10):  # its HQ may hold a file a moment after it stops
            try:
                shutil.rmtree(top, onexc=writable)
            except OSError:
                pass
            if not top.exists():
                break
            time.sleep(0.5)
    git("worktree", "prune")
    git("branch", "-D", branch(iid))


def commit(iid: int, why: str = "its work so far") -> str:
    """Save what changed in its folder to its branch (never the sample domains, data or connectors); the commit's
    short id, or "" when nothing changed."""
    top = folder(iid)
    if not (top / ".git").exists():
        return ""
    git("add", "-A", "--", ".", *KEEP_OUT, cwd=top)
    if git("diff", "--cached", "--quiet", cwd=top).returncode == 0:
        return ""
    done = git("-c", "user.name=HQ", "-c", "user.email=hq@hq.local", "commit", "-qm", f"Work #{iid}: {why}", cwd=top)
    return git("rev-parse", "--short", "HEAD", cwd=top).stdout.strip() if done.returncode == 0 else ""


def changed(iid: int) -> list[str]:
    """The files its branch changed since it left HQ (its own work only)."""
    base = git("merge-base", "HEAD", branch(iid)).stdout.strip()
    out = git("diff", "--name-only", base, branch(iid)).stdout if base else ""
    return [f for f in out.splitlines() if f]


def behind(iid: int) -> int:
    """How many of HQ's commits its branch doesn't have yet (0: up to date); 0 when it has no branch."""
    n = git("rev-list", "--count", f"{branch(iid)}..HEAD").stdout.strip()
    return int(n) if n.isdigit() else 0


def hq_head() -> str:
    """HQ's commit now (its branch's tip; a commit, so it works in a detached copy too)."""
    return git("rev-parse", "HEAD").stdout.strip()


def catch_up(iid: int) -> dict:
    """HQ's newer commits brought into its branch, in its folder (git merge): {"caught": files HQ changed} (none when it
    was even), or {"clash": files} when HQ changed the same lines; then nothing changed (the merge is undone)."""
    top = folder(iid)
    commit(iid)
    head = hq_head()
    if git("merge-base", "--is-ancestor", head, "HEAD", cwd=top).returncode == 0:
        return {"caught": []}
    files = [f for f in git("diff", "--name-only", "HEAD..." + head, cwd=top).stdout.splitlines() if f]
    got = git("-c", "user.name=HQ", "-c", "user.email=hq@hq.local", "merge", "--no-edit", "-m",
              f"Work #{iid}: caught up with HQ", head, cwd=top)
    if got.returncode != 0:
        clash = [f for f in git("diff", "--name-only", "--diff-filter=U", cwd=top).stdout.splitlines() if f]
        git("merge", "--abort", cwd=top)
        return {"clash": clash or files}
    return {"caught": files}


TEST_DEF = re.compile(r"^(?:@@.*@@ |\+)def (t\d+)\(", re.M)


def tests_of(iid: int) -> list[str]:
    """The v1 tests its branch added or changed (their functions in hq/v1tests.py), e.g. ["T230"]."""
    base = git("merge-base", hq_head(), branch(iid)).stdout.strip()
    diff = git("diff", "-U0", base, branch(iid), "--", "hq/v1tests.py").stdout if base else ""
    return sorted({m.upper() for m in TEST_DEF.findall(diff)}, key=lambda t: int(t[1:]))


# A temporary switch (owner, 2026-12-13: to try catching up without 30 minutes a go-live): while this file is there,
# going live runs only T1 and the item's own tests, and its Tests block says so. Off unless the file is made; delete it after.
QUICK = ROOT / "data" / "go-live-quick"
QUICK_SAYS = "quick: own tests only, the whole fast set is off for now"


def run_tests(iid: int, ids: list[str]) -> dict:
    """The whole fast set (no AI; owner, 2026-12-12: *they take time but they are free*), in its folder (the v1 tests
    make their own scratch copy of it): {"passed": True} or {"failed": the end of what they said}. Under python.exe with
    no window, never pythonw: HQ runs windowless, and what the tests start would each pop up a black console."""
    exe = Path(sys.executable).with_name("python.exe")
    from hq import testrun
    for _ in range(360):  # one test run at a time (both use port 8766): wait for one that's going
        run = testrun.read()
        if not run or run.get("ended"):
            break
        time.sleep(10)
    out = subprocess.run([str(exe if exe.exists() else sys.executable), "-m", "hq.v1tests", *(["T1", *ids] if QUICK.exists() else [])], cwd=folder(iid), capture_output=True, text=True,
                         encoding="utf-8", errors="replace", env=trycopy.env() | {"V1TESTS_PROGRESS": str(testrun.FILE), "V1TESTS_LIVE": "1"},
                         timeout=3600, creationflags=NO_WINDOW)
    return {"passed": True} if out.returncode == 0 else {"failed": (out.stdout + out.stderr).strip()[-600:]}


def merge_in(iid: int) -> dict:
    """Its branch into HQ's (fast-forward only): {"commit"}, {"behind": True} when HQ moved past it, or {"refused": why}
    (HQ's folder has other uncommitted work in the same files, say)."""
    if git("merge-base", "--is-ancestor", "HEAD", branch(iid)).returncode != 0:
        return {"behind": True}
    got = git("merge", "--ff-only", "-q", branch(iid))
    if got.returncode != 0:
        return {"refused": "HQ's folder has other uncommitted work in the same files: " + (got.stderr or got.stdout).strip()[:300]}
    return {"commit": git("rev-parse", "--short", "HEAD").stdout.strip()}


RUN_TESTS = run_tests  # the v1 tests put a stand-in here: they can't run the v1 tests inside themselves


def go_live(iid: int) -> dict:
    """Catch up, its tests, into HQ: {"commit"} or {"stopped": why, for its agent}. Tried again if HQ moves meanwhile."""
    for _ in range(3):
        c = catch_up(iid)
        if "clash" in c:
            return {"stopped": "catching up with HQ clashed in " + ", ".join(c["clash"]) + ". Put both together in your"
                    " folder (keep what's live in HQ, redo yours on top), rerun your tests, give me new try steps, and go live again when I say so."}
        ids = tests_of(iid)
        t = RUN_TESTS(iid, ids)
        if "failed" in t:
            return {"stopped": "the fast tests (no AI; its own: " + (" ".join(ids) or "none") + ") failed in its folder:\n" + t["failed"] + "\nFix it there, nothing reached HQ."}
        m = merge_in(iid)
        if "commit" in m:
            return m
        if "refused" in m:
            return {"stopped": m["refused"] + ". Nothing reached HQ; ask me."}
    return {"stopped": "HQ kept changing while it caught up; try going live again."}


if __name__ == "__main__":
    print(HOME, sorted(p.name for p in HOME.iterdir()) if HOME.exists() else [])
