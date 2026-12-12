"""A try copy of HQ (step 6b-3, owner 2026-12-08: *build and try it in a copy … on a new port with new data*).

HQ's last commit (never another session's uncommitted work) in a temp folder, with the sample domains from hq/testbed
(never your own: no connectors, no Life folders), its own git so what changed there shows, and its own HQ on PORT + 2
(8767 next to yours on 8765). Work on a line is built there (builder, on its job card, with the copy as its place)
and tried there by you before it goes live (hq/restart-hq brings it over). One try copy at a time.
It remembers the HQ commit it was made from (base). HQ may move on while it waits (owner, 2026-12-09: line #17's copy,
made before the Test HQ band, would have undone it on going live), so start and going live first catch it up: HQ's newer
commits are applied to it, its own changes kept on top; if they change the same lines, nothing changes and it says which.
What changed in it is always only its own work, never HQ's catching up."""
import io
import json
import os
import shutil
import socket
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

from hq.domains import PORT, ROOT

TRY_PORT = PORT + 2
HOME = Path(tempfile.gettempdir()) / f"hq-try-{PORT}"  # one per HQ: the test copy's (8766) never meets yours
TOP = HOME / "hq"
PID = HOME / "pid"
BASE = HOME / "base"  # the HQ commit the copy is now even with
KEEP_OUT = [":(exclude)connectors", ":(exclude)domains", ":(exclude)data", ":(exclude)domains.yaml", ":(exclude)groups.yaml", ":(exclude)*.exe"]
LAST: dict = {}  # what the last catch_up did
FIXTURE = ROOT / "hq" / "testbed"
SAMPLES = {"general": "general", "testbed": "testbed", "gauchat-finances": "money", "computer": "computer"}  # its folder in hq/testbed
REAL_CODE = ["budget", "transactions", "net-worth"]  # finance skills' code (no data), as the tests' copy has them
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def git(*a, cwd: Path = TOP, data: bytes | None = None, index: Path | None = None) -> subprocess.CompletedProcess:
    e = os.environ | {"GIT_INDEX_FILE": str(index)} if index else None
    return subprocess.run(["git", *a], cwd=cwd, input=data, capture_output=True, env=e, creationflags=NO_WINDOW)


def hq_head() -> str:
    return git("rev-parse", "HEAD", cwd=ROOT).stdout.decode().strip()


def base() -> str:
    """The HQ commit the copy is even with; a copy made before BASE was kept: HQ's commit at the copy's making."""
    if BASE.exists():
        return BASE.read_text(encoding="utf-8").strip()
    when = git("log", "--reverse", "--format=%cI").stdout.decode().split()[:1]
    return git("log", "-1", "--format=%H", f"--before={when[0]}", cwd=ROOT).stdout.decode().strip() if when else ""


def catch_up() -> dict:
    """HQ's commits since base, applied to the copy, its own work kept: {"caught": files} or {"clash": files} (then
    nothing changed). Only HQ's commits come over, never uncommitted work, never domains, data or connectors."""
    global LAST
    LAST = {}
    head, was = hq_head(), base()
    if not TOP.exists() or not was or was == head:
        return LAST
    upd = git("diff", "--binary", was, head, "--", ".", *KEEP_OUT, cwd=ROOT).stdout
    files = [f for f in git("diff", "--name-only", was, head, "--", ".", *KEEP_OUT, cwd=ROOT).stdout.decode("utf-8", "replace").splitlines() if f]
    if upd.strip():
        tmp = HOME / "catch-up.index"
        git("read-tree", "HEAD", index=tmp)
        ok = git("apply", "--cached", "--binary", "-", data=upd, index=tmp).returncode == 0
        tree = git("write-tree", index=tmp).stdout.decode().strip() if ok else ""
        tmp.unlink(missing_ok=True)
        if not ok or git("apply", "--check", "--binary", "-", data=upd).returncode != 0:
            bad = git("apply", "--check", "--binary", "-", data=upd).stderr.decode("utf-8", "replace")
            LAST = {"clash": sorted({f for f in files if f in bad}) or files}
            return LAST
        new = git("-c", "user.name=try-copy", "-c", "user.email=try@hq.test", "commit-tree", tree, "-p", "HEAD", "-m", f"HQ caught up to {head[:7]}").stdout.decode().strip()
        git("apply", "--binary", "-", data=upd)
        git("update-ref", "HEAD", new)
        git("reset", "-q")  # the index follows the new base; the copy's own work stays in its files
    BASE.write_text(head, encoding="utf-8")
    LAST = {"caught": files}
    return LAST


def up() -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", TRY_PORT)) == 0


def make() -> None:
    """A fresh copy of the last commit, with the sample domains and its own git."""
    remove()
    TOP.mkdir(parents=True)
    tar = git("archive", "--format=tar", "HEAD", cwd=ROOT).stdout
    with tarfile.open(fileobj=io.BytesIO(tar)) as t:
        t.extractall(TOP, members=[m for m in t.getmembers() if not m.name.startswith(("connectors/", "domains/", "data/"))
                                   and not m.name.endswith(".exe")], filter="data")
    samples(TOP, TRY_PORT)
    git("init", "-q")
    git("add", "-A")
    git("-c", "user.name=try-copy", "-c", "user.email=try@hq.test", "-c", "commit.gpgsign=false", "commit", "-qm", "HQ's last commit, with sample domains")
    BASE.write_text(hq_head(), encoding="utf-8")


def samples(top: Path, port: int) -> None:
    """A copy's sample domains (never your own: no connectors, no Life folders), groups and domain list, and HQ's hooks
    for its agents; also an item's own copy (hq/workcopy.py, step 9)."""
    (top / "connectors").mkdir(exist_ok=True)
    for f in (top / "connectors").glob("*.md"):  # an item's copy is a git worktree: HQ's connector files came with it
        f.unlink()
    (top / "groups.yaml").write_bytes((FIXTURE / "groups.yaml").read_bytes())
    for name, src in SAMPLES.items():
        shutil.copytree(FIXTURE / src, top / "domains" / name, dirs_exist_ok=True)
        (top / "domains" / name / "data").mkdir(exist_ok=True)
    real = Path.home() / "Documents" / "Life" / "gauchat-finances" / ".claude" / "skills"
    for name in REAL_CODE:
        if (real / name).is_dir() and not (top / "domains" / "gauchat-finances" / ".claude" / "skills" / name).exists():
            shutil.copytree(real / name, top / "domains" / "gauchat-finances" / ".claude" / "skills" / name,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "data"))
    (top / "domains.yaml").write_text("# A copy's domains (hq/trycopy.py): samples only\nhq: .\n"
                                      + "".join(f"{n}: domains/{n}\n" for n in SAMPLES), encoding="utf-8", newline="\n")
    subprocess.run([sys.executable, "-c", "from hq.access import install_hooks; install_hooks()"], cwd=top,
                   env=env() | {"HQ_PORT": str(port)}, capture_output=True, creationflags=NO_WINDOW)


def env() -> dict:
    e = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_", "HQ_TEST_", "V1TESTS_"))}
    return e | {"HQ_PORT": str(TRY_PORT)}


def start() -> str:
    """Start the copy's HQ (making the copy first if there's none, else catching it up: LAST says how); its address."""
    if not TOP.exists():
        make()
    elif catch_up().get("caught") and up():
        stop()  # its HQ runs the old code: start it again on the new
    if not up():
        exe = Path(sys.executable).with_name("pythonw.exe")
        p = subprocess.Popen([str(exe if exe.exists() else sys.executable), "-m", "hq"], cwd=TOP, env=env(),
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | NO_WINDOW)
        PID.write_text(str(p.pid), encoding="utf-8")
        for _ in range(60):
            if up():
                break
            time.sleep(1)
    return f"http://localhost:{TRY_PORT}"


def stop() -> None:
    if PID.exists():
        subprocess.run(["taskkill", "/F", "/T", "/PID", PID.read_text(encoding="utf-8").strip()], capture_output=True, creationflags=NO_WINDOW)
        PID.unlink(missing_ok=True)
        for _ in range(20):
            if not up():
                break
            time.sleep(0.5)


def remove() -> None:
    """Stop it and delete the copy (only ever the try copy's own temp folder)."""
    stop()
    if HOME.exists() and HOME.parent == Path(tempfile.gettempdir()):
        def writable(fn, path, _):  # git's own files are read-only on Windows
            os.chmod(path, stat.S_IWRITE)
            fn(path)
        for _ in range(10):  # its HQ may hold a file a moment after it stops
            try:
                shutil.rmtree(HOME, onexc=writable)
            except OSError:
                pass
            if not HOME.exists():
                break
            time.sleep(0.5)


def changes() -> dict:
    """What the copy's own work changed (since it was made, or last caught up): the files, and the diff (new files too)."""
    if not TOP.exists():
        return {"files": [], "diff": ""}
    git("add", "-A")  # everything, deletes too, against the copy's own first commit
    names = git("diff", "--cached", "HEAD", "--no-renames", "--name-status").stdout.decode("utf-8", "replace").split("\n")
    skip = ("data/", "domains/", "groups.yaml", "domains.yaml")
    files = [ln.split("\t", 1)[1] for ln in names if "\t" in ln and not ln.split("\t", 1)[1].startswith(skip)]
    diff = git("diff", "--cached", "HEAD", "--", *files).stdout.decode("utf-8", "replace") if files else ""
    return {"files": files, "diff": diff}


def patch(files: list) -> bytes:
    """The copy's own work on those files, as a patch HQ can apply (after changes(), which stages it)."""
    return git("diff", "--cached", "--binary", "HEAD", "--", *files).stdout


def state() -> dict:
    return {"made": TOP.exists(), "running": up(), "at": f"http://localhost:{TRY_PORT}", "folder": str(TOP)}


if __name__ == "__main__":
    print(json.dumps(state()))
