"""Permissions (decisions › General › access card; P6). HQ builds an agent's access card fresh from the files,
and the permission hook (hq/hook.py) checks every tool call against it. Anything not on the card is denied, with the reason.

So far an agent reaches data through Claude Code's file tools, and only local sources exist:
    read   Read · Grep · Glob on a source its data line gives read (any domain), or its own domain's files outside data/
    write  Write · Edit on a source in its own domain its data line gives write
    start  the Skill and Agent tools, for what its skills and agents lists name
Everything else (commands, the web, other tools) isn't on any card yet."""
import json
import os
import sys
from pathlib import Path

from hq.domains import ROOT, load_domains
from hq.parts import load_agents, load_skills, source_path, load_sources

# Tools that reach nothing: no data, no commands, no web.
NO_REACH = {"TodoWrite", "ToolSearch", "AskUserQuestion", "EnterPlanMode", "ExitPlanMode",
            "TaskCreate", "TaskUpdate", "TaskList", "TaskGet"}
READS = {"Read": "file_path", "Grep": "path", "Glob": "path", "NotebookRead": "notebook_path"}
WRITES = {"Write": "file_path", "Edit": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path"}
# Where logins are kept on this PC (T14): no agent reads these, whatever its card says.
HOME_DIR = Path.home()
LOGIN_PLACES = [HOME_DIR / ".claude", HOME_DIR / ".claude.json", HOME_DIR / ".ssh", HOME_DIR / ".aws", HOME_DIR / ".config" / "gh",
                HOME_DIR / ".git-credentials", HOME_DIR / ".netrc"]
LOGIN_NAMES = (".env", ".credentials.json", "credentials.json", ".pem", ".key")


def login_place(path: str) -> bool:
    return any(inside(path, norm(p)) for p in LOGIN_PLACES) or path.endswith(LOGIN_NAMES) or os.sep + ".env." in path


def norm(p: Path) -> str:
    return os.path.normcase(str(p.resolve()))


def inside(path: str, root: str) -> bool:
    return path == root or path.startswith(root.rstrip("\\/") + os.sep)


def card(domain: dict, agent: dict) -> dict:
    """What an agent may use: every local source (any domain) with the levels its data line gives, plus what it can start."""
    data = agent.get("data") or {}
    sources = []
    for d in load_domains():
        for src in load_sources(d):
            levels = data.get(f"{d['name']}/{src['name']}") or (data.get(src["name"]) if d["name"] == domain["name"] else None)
            path = source_path(d, src)
            sources.append({"domain": d["name"], "name": src["name"], "levels": levels or [],
                            "path": norm(path) if path else None})
    skills = {k["name"]: k for k in load_skills(domain)}
    writers = {}  # source -> the agent's skill that can add to it
    for k in agent.get("skills") or []:
        for ref, levels in ((skills.get(k) or {}).get("data") or {}).items():
            if "write" in levels:
                writers.setdefault(ref.rpartition("/")[2], k)
    return {"agent": agent["name"], "domain": domain["name"], "folder": norm(domain["folder"]), "sources": sources,
            "skills": agent.get("skills") or [], "agents": agent.get("agents") or [], "writers": writers}


def card_note(c: dict) -> str:
    """The short "what you can use" note an agent gets when its session starts."""
    mine = [s for s in c["sources"] if s["levels"]]
    lines = [f"HQ access card for {c['agent']} ({c['domain']}). You may use only what is listed here; "
             "anything else is denied by HQ, with the reason."]
    lines += [f"- {s['domain']}/{s['name']}: {', '.join(s['levels'])} ({s['path']})" for s in mine] or ["- no data"]
    lines.append(f"Skills you can start: {', '.join(c['skills']) or 'none'}. Agents you can ask: {', '.join(c['agents']) or 'none'}.")
    lines.append("You can't run commands, use the web, or change HQ's definition files.")
    return "\n".join(lines)


def source_at(c: dict, path: str) -> dict | None:
    return next((s for s in c["sources"] if s["path"] and inside(path, s["path"])), None)


def check(c: dict, tool: str, args: dict, cwd: str) -> str | None:
    """None if the card allows this tool call; else the reason it's denied, in plain words."""
    who = c["agent"]
    if tool in NO_REACH:
        return None
    if tool == "Skill":
        name = str(args.get("skill") or args.get("command") or "").lstrip("/")
        return None if name in c["skills"] else f"{who} can't start skill {name}: it isn't in its skills list"
    if tool in ("Agent", "Task"):
        name = args.get("subagent_type") or "a helper agent"
        return None if name in c["agents"] else f"{who} can't ask {name}: it isn't in its agents list"
    if tool in READS or tool in WRITES:
        raw = args.get(READS.get(tool) or WRITES.get(tool)) or cwd
        path = norm(Path(cwd) / raw)
        if login_place(path):
            return f"{who} can't touch {raw}: logins are kept there, and no agent ever reads or writes a login"
        src = source_at(c, path)
        own = inside(path, c["folder"])
        data_dir = inside(path, os.path.join(c["folder"], "data"))
        if tool in READS:
            if src and "read" in src["levels"]:
                return None
            if src:
                return f"{who} can't read {src['domain']}/{src['name']}: it isn't on its data line"
            hidden = [s for s in c["sources"] if s["path"] and inside(s["path"], path) and "read" not in s["levels"]]
            if own and not data_dir and not (tool == "Grep" and hidden):
                return None
            if own and tool == "Grep":
                return f"{who} can't search there: it holds {hidden[0]['name']}, which isn't on its data line; search a source or file on its list"
            return f"{who} can't read {raw}: it's outside {c['domain']} and not a source on its data line"
        if src and src["domain"] != c["domain"]:
            return (f"{who} can't change {src['domain']}/{src['name']}: only {src['domain']}'s own parts change its data; "
                    f"run one of its skills or ask one of its agents")
        if src and "write" in src["levels"]:
            return None
        if src:
            how = f"its data line gives {', '.join(src['levels'])} only" if src["levels"] else "it isn't on its data line"
            via = c["writers"].get(src["name"])
            return f"{who} can't change {src['domain']}/{src['name']}: {how}" + (f"; add to it with the {via} skill" if via else "")
        if own and not data_dir:
            return f"{who} can't change {Path(raw).name}: HQ's definitions change only through HQ's part tools, with your OK"
        return f"{who} can't change {raw}: it isn't a source on its data line"
    if tool in ("Bash", "PowerShell", "Monitor"):
        return f"{who} can't run commands: no source on its data line gives it run"
    if tool in ("WebFetch", "WebSearch"):
        return f"{who} can't use the web: it isn't on its list"
    return f"{who} can't use {tool}: it isn't on its list"


def target_of(tool: str, args: dict) -> str:
    """What a call reached for, in a few words: the path or the name, never the content (nothing secret lands in the record)."""
    key = READS.get(tool) or WRITES.get(tool)
    if key:
        return str(args.get(key) or "(this folder)")
    for k in ("skill", "subagent_type", "url", "query"):
        if args.get(k):
            return str(args[k])[:200]
    if tool in ("Bash", "PowerShell"):
        return str(args.get("description") or "a command")[:200]
    return ""


HOOK_FILE = Path(".claude") / "settings.local.json"  # this PC's paths, so never in git


def install_hooks() -> None:
    """Every domain with agents gets the permission hook, before every tool call and at session start (the card)."""
    cmd = f'"{Path(sys.executable).as_posix()}" "{(ROOT / "hq" / "hook.py").as_posix()}"'
    want = {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": cmd}]}],
                      "PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": cmd}]}]}}
    for d in load_domains():
        f = d["folder"] / HOOK_FILE
        if not load_agents(d):
            continue
        text = json.dumps(want, indent=2) + "\n"
        if not f.exists() or f.read_text(encoding="utf-8") != text:
            f.parent.mkdir(exist_ok=True)
            f.write_text(text, encoding="utf-8")
