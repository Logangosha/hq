"""Sessions (decisions › Display › Sessions live in Claude Code; HQ links to them). New session opens a Claude Code
terminal on this PC with the agent and a session ID HQ picks; HQ records only that it started. Reopen = claude --resume.
The session's name is the one Claude Code gives it, read live from its file; HQ never stores it."""
import json
import re
import shutil
import sys
import time
import uuid
from pathlib import Path

from hq.domains import ROOT
from hq.record import write_run


def open_terminal(folder: Path, title: str, args: list[str], domain: dict | None = None, first: str | None = None) -> None:
    """A new Windows Terminal window in the domain's folder, running claude with these arguments. An agent's session
    gets only its card's tools (access.session_tools), like its workflow steps. A first message goes through say.py."""
    from hq.access import agent_env, agent_flags, card, session_tools
    from hq.parts import load_agents
    agent = next((a for a in load_agents(domain) if a["name"] == title), None) if domain else None
    c = card(domain, agent) if agent else None
    tools = session_tools(c) if c else []
    claude = ["claude", *agent_flags(), *tools, *args]
    if first:
        f = ROOT / "data" / "say" / f"{uuid.uuid4()}.txt"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(first, encoding="utf-8")
        python = Path(sys.executable).with_name("python.exe")  # HQ runs as pythonw, which has no console to share
        claude = [str(python), "-I", str(ROOT / "hq" / "say.py"), str(f), *claude]
    from hq.desktop import open_terminal_in_front
    open_terminal_in_front(["wt", "-w", "new", "-d", str(folder), "--title", title, *claude], env=agent_env(c))


def start_session(domain: dict, agent: str, first: str | None = None) -> str:
    """New session; from Home's Talk to an agent, with your first message already sent (it isn't recorded)."""
    sid = str(uuid.uuid4())
    now = time.time()
    write_run(domain=domain["name"], kind="session", what=agent, title=f"Session with {agent}", started_by="human",
              input={"session": sid}, did=[], outcome="started", state="done", started=now, ended=now)
    open_terminal(domain["folder"], agent, ["--agent", agent, "--session-id", sid], domain, first)
    return sid


def reopen_session(domain: dict, agent: str, sid: str) -> None:
    """Resume it; one where nothing was said yet has no file to resume, so it starts again under the same ID."""
    if session_here(domain["folder"], sid):
        open_terminal(domain["folder"], agent, ["--resume", sid], domain)
    else:
        open_terminal(domain["folder"], agent, ["--agent", agent, "--session-id", sid], domain)


def session_file(folder: Path, sid: str) -> Path:
    """Where Claude Code keeps a session: ~/.claude/projects/<the folder, every other character as ->/<id>.jsonl."""
    return Path.home() / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(folder)) / f"{sid}.jsonl"


def find_session(folder: Path, sid: str) -> Path | None:
    """Its file, here or, after the domain moved (step 21), under the folder it was started in; None if there's none."""
    here = session_file(folder, sid)
    if here.exists():
        return here
    return next((Path.home() / ".claude" / "projects").glob(f"*/{sid}.jsonl"), None)


def session_here(folder: Path, sid: str) -> bool:
    """Claude Code resumes only sessions filed under the folder it runs in, so a session started before the domain
    moved is copied there first (the old copy stays). False if it has no file at all."""
    found = find_session(folder, sid)
    if found is None:
        return False
    here = session_file(folder, sid)
    if found != here:
        here.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(found, here)
    return True


def session_name(folder: Path, sid: str) -> str | None:
    """The name you gave it (/rename), else the one Claude Code made; None if it has none yet or is gone."""
    f = find_session(folder, sid)
    if f is None:
        return None
    custom = ai = None
    try:
        with f.open(encoding="utf-8") as lines:
            for line in lines:
                if '"custom-title"' in line or '"ai-title"' in line:
                    d = json.loads(line)
                    custom = d.get("customTitle") or custom
                    ai = d.get("aiTitle") or ai
    except (OSError, json.JSONDecodeError):
        return None
    return custom or ai
