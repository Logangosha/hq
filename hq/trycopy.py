"""A try copy of HQ (step 6b-3, owner 2026-12-08: *build and try it in a copy … on a new port with new data*).

HQ's last commit (never another session's uncommitted work) in a temp folder, with the sample domains from hq/testbed
(never your own: no connectors, no Life folders), its own git so what changed there shows, and its own HQ on PORT + 2
(8767 next to yours on 8765). Work on a line is built there (part-manager, on its job card, with the copy as its place)
and tried there by you before it goes live (hq/restart-hq brings it over). One try copy at a time."""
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
FIXTURE = ROOT / "hq" / "testbed"
SAMPLES = {"general": "general", "testbed": "testbed", "gauchat-finances": "money", "computer": "computer"}  # its folder in hq/testbed
REAL_CODE = ["budget", "transactions", "net-worth"]  # finance skills' code (no data), as the tests' copy has them
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def git(*a, cwd: Path = TOP) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, creationflags=NO_WINDOW)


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
    (TOP / "connectors").mkdir(exist_ok=True)
    (TOP / "groups.yaml").write_bytes((FIXTURE / "groups.yaml").read_bytes())
    for name, src in SAMPLES.items():
        shutil.copytree(FIXTURE / src, TOP / "domains" / name)
        (TOP / "domains" / name / "data").mkdir(exist_ok=True)
    real = Path.home() / "Documents" / "Life" / "gauchat-finances" / ".claude" / "skills"
    for name in REAL_CODE:
        if (real / name).is_dir() and not (TOP / "domains" / "gauchat-finances" / ".claude" / "skills" / name).exists():
            shutil.copytree(real / name, TOP / "domains" / "gauchat-finances" / ".claude" / "skills" / name,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "data"))
    (TOP / "domains.yaml").write_text("# The try copy's domains (hq/trycopy.py): samples only\nhq: .\n"
                                      + "".join(f"{n}: domains/{n}\n" for n in SAMPLES), encoding="utf-8", newline="\n")
    subprocess.run([sys.executable, "-c", "from hq.access import install_hooks; install_hooks()"], cwd=TOP,
                   env=env(), capture_output=True, creationflags=NO_WINDOW)
    git("init", "-q")
    git("add", "-A")
    git("-c", "user.name=try-copy", "-c", "user.email=try@hq.test", "-c", "commit.gpgsign=false", "commit", "-qm", "HQ's last commit, with sample domains")


def env() -> dict:
    e = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_", "HQ_TEST_", "V1TESTS_"))}
    return e | {"HQ_PORT": str(TRY_PORT)}


def start() -> str:
    """Start the copy's HQ (making the copy first if there's none); its address."""
    if not TOP.exists():
        make()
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
    """What was changed in the copy since it was made: the files, and the diff (new files too)."""
    if not TOP.exists():
        return {"files": [], "diff": ""}
    git("add", "-A")  # everything, deletes too, against the copy's own first commit
    names = git("diff", "--cached", "HEAD", "--no-renames", "--name-status").stdout.decode("utf-8", "replace").split("\n")
    skip = ("data/", "domains/", "groups.yaml", "domains.yaml")
    files = [ln.split("\t", 1)[1] for ln in names if "\t" in ln and not ln.split("\t", 1)[1].startswith(skip)]
    diff = git("diff", "--cached", "HEAD", "--", *files).stdout.decode("utf-8", "replace") if files else ""
    return {"files": files, "diff": diff}


def state() -> dict:
    return {"made": TOP.exists(), "running": up(), "at": f"http://localhost:{TRY_PORT}", "folder": str(TOP)}


if __name__ == "__main__":
    print(json.dumps(state()))
