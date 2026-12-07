"""A run's own copy of its domain (build plan › HQ learns › 2b-2, owner 2026-12-07): a workflow step that says
`copy: true` runs in it. HQ makes one per run, outside every domain, and removes it when the run ends (done, Close,
No, Stop or an error), never left behind; when HQ starts it removes any copy whose run isn't going (*things are being
closed and cleaned up as we go*).

What's copied: each of the domain's folders (its own, and its project folder if Teach HQ gave it one). A git folder
becomes a worktree on a new branch `build/<run>-<words>` (its tracked files, as committed) plus its `data/`, every
login place left out; any other folder is copied whole, logins left out. Each lands in <copy>/<folder name>.
In the copy the step's agent reads, writes and runs commands freely (hq/hook.py, `allows`); anywhere else it's refused."""
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from hq.domains import PORT

MARK = ".hq-copy.json"  # what HQ made, so it can take it all away again


def root() -> Path:
    """Where this HQ keeps its copies: one folder per HQ (its port), so a test HQ never touches the real one's."""
    return Path(tempfile.gettempdir()) / f"hq-builds-{PORT}"


def where(rid: int) -> Path | None:
    p = next(iter(root().glob(f"*-{rid}")), None) if root().exists() else None
    return p if p and (p / MARK).exists() else None


def git(*args: str, cwd: Path) -> subprocess.CompletedProcess:
    from hq.runner import NO_WINDOW
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", creationflags=NO_WINDOW)


def skip_logins(src: Path):
    """copytree's ignore: every login place and .git (a plain copy is files, not history)."""
    from hq.access import login_place, norm
    def ignore(folder, names):
        return [n for n in names if n == ".git" or login_place(norm(Path(folder) / n))]
    return ignore


def words(text: str) -> str:
    w = re.findall(r"[a-z0-9]+", (text or "").lower())[:4]
    return "-".join(w) or "change"


def make(rid: int, domain: str, change: str = "") -> Path:
    """The run's copy (made once; the same one after a restart). Its folder."""
    from hq.building import folders
    have = where(rid)
    if have:
        return have
    top = root() / f"{domain}-{rid}"
    top.mkdir(parents=True, exist_ok=True)
    made = {"run": rid, "domain": domain, "folders": []}
    (top / MARK).write_text(json.dumps(made), encoding="utf-8")
    try:
        for src in folders(domain):
            dest = top / src.name
            if (src / ".git").exists():
                branch = f"build/{rid}-{words(change)}"
                out = git("worktree", "add", "-b", branch, str(dest), "HEAD", cwd=src)
                if out.returncode:
                    raise RuntimeError(f"git couldn't make the copy of {src.name}: {(out.stderr or out.stdout).strip()[:200]}")
                made["folders"].append({"from": str(src), "to": str(dest), "branch": branch})
                (top / MARK).write_text(json.dumps(made), encoding="utf-8")
                if (src / "data").is_dir():
                    shutil.copytree(src / "data", dest / "data", ignore=skip_logins(src / "data"), dirs_exist_ok=True)
            else:
                shutil.copytree(src, dest, ignore=skip_logins(src))
                made["folders"].append({"from": str(src), "to": str(dest)})
                (top / MARK).write_text(json.dumps(made), encoding="utf-8")
    except Exception:
        remove(rid)
        raise
    return top


def remove(rid: int) -> None:
    """Takes the run's copy away: its worktrees and branches, then the folder. Nothing of it is left."""
    from hq import trying
    trying.stop(rid)
    top = where(rid)
    if top is None:
        return
    try:
        made = json.loads((top / MARK).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        made = {"folders": []}
    for f in made.get("folders") or []:
        if f.get("branch"):
            git("worktree", "remove", "--force", f["to"], cwd=Path(f["from"]))
            git("worktree", "prune", cwd=Path(f["from"]))
            git("branch", "-D", f["branch"], cwd=Path(f["from"]))
    shutil.rmtree(top, ignore_errors=True)
    if top.exists():  # a file still open (Windows): try once more after the try process is gone
        shutil.rmtree(top, ignore_errors=True)


def clean_leftovers() -> list[int]:
    """When HQ starts: removes every copy whose run isn't going any more. The runs it removed copies of."""
    from hq.record import current_runs
    if not root().exists():
        return []
    going = {r["id"] for r in current_runs()}
    gone = []
    for p in root().iterdir():
        m = re.search(r"-(\d+)$", p.name)
        if p.is_dir() and m and int(m.group(1)) not in going:
            remove(int(m.group(1))) if (p / MARK).exists() else shutil.rmtree(p, ignore_errors=True)
            gone.append(int(m.group(1)))
    return gone


def of_session(session: str) -> Path | None:
    """The copy a live run's working agent step is in, for its session (the hook's question)."""
    from hq.record import current_runs
    if not session:
        return None
    for r in current_runs():
        sv = r.get("saved") or {}
        if r["kind"] == "workflow" and (sv.get("working") or {}).get("session") == session and sv.get("copy"):
            p = where(r["id"])
            return p
    return None


PATHISH = re.compile(r"""(?:[A-Za-z]:[\\/]|\\\\|(?<![\w.])/(?:[A-Za-z]/)?|~)[^\s"'`;|&<>]*""")


def allows(session: str, tool: str, args: dict, cwd: str) -> bool:
    """Its copy is the agent's own while its step works: reads and writes inside it; a command that starts with
    `cd <copy> &&` (or Set-Location) and names no place outside it, and never climbs out with `..`."""
    from hq.access import READS, WRITES, inside, login_place, norm
    top = of_session(session)
    if top is None:
        return False
    mine = norm(top)
    if tool in READS or tool in WRITES:
        raw = args.get(READS.get(tool) or WRITES.get(tool) or "") or ""
        if not raw:
            return False
        p = norm(Path(cwd) / raw)
        return inside(p, mine) and not login_place(p)
    if tool in ("Bash", "PowerShell"):
        return command_ok(str(args.get("command") or ""), top)
    return False


def command_ok(cmd: str, top: Path) -> bool:
    """A command stays in the copy: it starts with `cd <copy> &&` (or Set-Location), names no place outside it and never
    climbs out with `..` (the builder's commands; Try it's start command too)."""
    from hq.access import inside, login_place, norm
    mine = norm(top)
    if True:
        cmd = cmd.strip()
        m = re.match(r"""^(?:cd|Set-Location|pushd)\s+(?:-LiteralPath\s+)?("[^"]+"|'[^']+'|\S+)\s*(?:&&|;)""", cmd)
        if not m or not inside(norm(Path(m.group(1).strip("\"'"))), mine):
            return False
        if re.search(r"(^|[\s\\/\"'])\.\.([\\/\s\"']|$)", cmd):
            return False
        for raw in PATHISH.findall(cmd):
            raw = raw.rstrip(".,)")
            if raw in ("/", "~") or raw.startswith("~"):
                return False
            if re.match(r"^/[A-Za-z]/", raw):  # Git Bash's /c/... is C:\...
                raw = raw[1] + ":" + raw[2:]
            if len(raw) > 1 and raw.startswith("/") and not re.match(r"^[A-Za-z]:", raw):
                if raw.startswith(("/dev/null",)):
                    continue
                return False  # /tmp, /etc...: outside the copy
            try:
                if not inside(norm(Path(raw)), mine) or login_place(norm(Path(raw))):
                    return False
            except (OSError, ValueError):
                return False
        return True
