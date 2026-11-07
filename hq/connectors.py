"""Connectors (decisions › Connector): Claude Code manages them, HQ shows them. Each one's file in connectors/ labels its
tools read, write or act (a tool not listed counts as act); its health is what Claude Code reports, read in the background."""
import re
import subprocess
import threading
import time

from hq.domains import ROOT, front_matter

FOLDER = ROOT / "connectors"
HEALTH: dict[str, str] = {}   # Claude Code's name for it -> ok · signin · failed (missing: off)
CHECKED = {"at": None}        # when Claude Code was last asked


def load_connectors() -> list[dict]:
    """Every connector file, by name. Read fresh on every call."""
    out = []
    for f in sorted(FOLDER.glob("*.md")):
        info = front_matter(f)
        if info:
            out.append(info | {"name": info.get("name") or f.stem, "file": f})
    return out


def prefix(c: dict) -> str:
    """How its tools are named in a session: mcp__<Claude Code's name, other characters as _>__<tool>."""
    return "mcp__" + re.sub(r"[^A-Za-z0-9_-]", "_", str(c.get("mcp") or c["name"])) + "__"


def label(c: dict, tool: str) -> str:
    return str((c.get("tools") or {}).get(tool, "act"))


def live_rows(c: dict, timeout: int = 90) -> list[dict]:
    """A connector that hands over accounts (plaid's `link:`, kraken's `rows:` in its file) gives them as rows, asked now by its own
    program (`python -m hq.<name> rows`), which alone holds the keys: HQ gets the numbers, never a key."""
    from hq.runner import NO_WINDOW, clean_env
    import json
    import sys
    try:
        out = subprocess.run([sys.executable, "-X", "utf8", "-m", f"hq.{c['name']}", "rows"], cwd=ROOT, env=clean_env(),
                             capture_output=True, text=True, encoding="utf-8", timeout=timeout,
                             stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise RuntimeError(f"couldn't ask the accounts through {c['name']} ({type(e).__name__})") from None
    try:
        return json.loads(out.stdout)
    except json.JSONDecodeError:
        last = out.stderr.strip().splitlines()[-1] if out.stderr.strip() else "no answer"
        raise RuntimeError(f"couldn't ask the accounts through {c['name']}: {last[:300]}") from None


def health(c: dict) -> str:
    """ok · signin · failed · off, or checking before Claude Code has answered once."""
    if CHECKED["at"] is None:
        return "checking"
    return HEALTH.get(str(c.get("mcp") or c["name"]), "off")


HEALTH_WORDS = {"ok": "On", "signin": "Needs sign-in", "failed": "Failed to start", "off": "Off: Claude Code doesn't list it",
                "checking": "Checking with Claude Code"}


def ask_claude_code() -> None:
    """One `claude mcp list`: each line is `<name>: <command or URL> - <✔ Connected | ! Needs authentication | ✗ Failed …>`."""
    from hq.runner import NO_WINDOW, clean_env
    try:
        out = subprocess.run(["claude", "mcp", "list"], capture_output=True, text=True, encoding="utf-8", timeout=60,
                             cwd=ROOT, env=clean_env(), stdin=subprocess.DEVNULL, creationflags=NO_WINDOW).stdout
    except (OSError, subprocess.TimeoutExpired):
        return
    found = {}
    for line in out.splitlines():
        name, sep, rest = line.partition(": ")
        if not sep or " - " not in rest:
            continue
        status = rest.rsplit(" - ", 1)[1].lower()
        found[name.strip()] = "ok" if "connected" in status else "signin" if "auth" in status else "failed"
    HEALTH.clear()
    HEALTH.update(found)
    CHECKED["at"] = time.time()


WAKE = threading.Event()  # set by check_soon: a page that shows health was opened


def check_soon(gap: int = 60) -> None:
    """A page that shows health was opened: ask again now, unless the last answer is under a minute old. The page doesn't wait;
    it shows the last answer and the next open shows the new one."""
    if CHECKED["at"] is None or time.time() - CHECKED["at"] >= gap:
        WAKE.set()


def watch_health(every: int = 600) -> None:
    """Ask Claude Code in the background every 10 minutes, and soon after a page that shows health is opened, so pages never
    wait for it. Each `claude mcp list` takes ~30 s and starts every connector's server: every minute slowed the computer
    (owner, 2026-11-06)."""
    def loop():
        while True:
            WAKE.clear()
            ask_claude_code()
            WAKE.wait(every)
    threading.Thread(target=loop, daemon=True).start()
