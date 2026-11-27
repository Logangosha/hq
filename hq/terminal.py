"""terminal (Teach HQ 3c, owner 2026-11-26: *something that could run commands anywhere on my PC, like you could in
Claude Code, only it needs to ask, it's not on auto*; *I have to be the door*). An agent whose card says `pc: ask`
reads anywhere on this PC (never a login), and runs a command or writes a file only after your Run it on a card in
its chat: one command or one file per card, run exactly as the card showed it. HQ's permission hook holds each one
(hq/hook.py calls gate() before every Bash, PowerShell, Write or Edit); your press is the only way through. Some
things it never does, even with your OK: change its own file or HQ's gate, touch a login, run as administrator, push."""
import hashlib
import json
import os
import re
import threading
import time
from pathlib import Path

from hq.domains import ROOT

DIR = ROOT / "data" / "terminal"  # one small file per card: what it showed, and what you chose
LOCK = threading.Lock()
COMMANDS = ("Bash", "PowerShell")
WRITES = ("Write", "Edit", "MultiEdit", "NotebookEdit")
GATE_FILES = ("hook.py", "access.py", "terminal.py")  # HQ's gate: never, even with your OK
NEVER_WORDS = [  # (what the command text matches, why it never runs)
    (r"(?i)-verb\s+runas|\brunas(\.exe)?\b|\bsudo\b|\bgsudo\b", "it would run as administrator: run that yourself"),
    (r"(?i)\bgit\b[^|;&\n]*\bpush\b", "it pushes: pushing is yours"),
    (r"(?i)(^|[\\/\s\"'])(hook|access|terminal)\.py\b", "it touches HQ's gate (hook.py, access.py, terminal.py)"),
    (r"(?i)settings(\.local)?\.json", "it touches a .claude settings file, where HQ's gate is set up"),
    (r"(?i)\.claude[\\/]agents[\\/]terminal\.md", "it touches terminal's own file"),
    (r"(?i)(^|[\\/\s\"'])\.(env|ssh|aws|netrc|git-credentials)\b|\.credentials\.json|\bid_rsa\b|\.pem\b|\.key\b",
     "it touches a login (.env, keys, ~/.ssh and the like)"),
    (r"(?i)[\\/]\.claude([\\/\s\"']|$)|\.claude\.json", "it touches ~/.claude, where Claude Code keeps its logins"),
    (r"(?i)\\(google\\chrome|microsoft\\edge|mozilla\\firefox|bravesoftware)\\|\b(1password|bitwarden|keepass)\b|\bcmdkey\b|\bvaultcmd\b",
     "it touches a browser profile or a password store"),
]
FLAGS = [  # HQ flags these on the card (owner, 2026-11-26)
    (r"(?i)\b(remove-item|rm|rmdir|rd|del|erase)\b|\bformat\b|\bclear-content\b", "it deletes"),
    (r"(?i)\b(winget|choco|scoop|pip|npm|msiexec|install-package|install-module)\b[^|;&\n]*\binstall\b|\.msi\b|\bsetup\.exe\b|\binstall\.exe\b", "it installs"),
    (r"(?i)\b(invoke-webrequest|iwr|curl|wget|start-bitstransfer|invoke-restmethod)\b", "it downloads"),
    (r"(?i)(^|[^>])>(?!>)|\bset-content\b|\bout-file\b|-force\b|\bmove-item\b|\bmv\b|\bcopy-item\b[^|;&\n]*-force", "it can overwrite"),
    (r"(?i)\breg(\.exe)?\s+(add|delete)\b|\bset-itemproperty\b|\bnew-itemproperty\b|hklm:|hkcu:", "it changes the registry"),
]


def held(tool: str) -> bool:
    return tool in COMMANDS or tool in WRITES


def norm(p: str) -> str:
    return os.path.normcase(os.path.abspath(p))


def what_of(tool: str, args: dict) -> dict:
    """Exactly what would run: the part of the call the card shows and the key matches."""
    if tool in COMMANDS:
        return {"command": str(args.get("command") or ""), **({"background": True} if args.get("run_in_background") else {})}
    keep = ("file_path", "notebook_path", "content", "old_string", "new_string", "replace_all", "edits", "new_source", "cell_id", "edit_mode")
    return {k: args[k] for k in keep if k in args}


def key_of(tool: str, args: dict, cwd: str) -> str:
    return hashlib.sha256(json.dumps([tool, what_of(tool, args), norm(cwd)], sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def never(tool: str, args: dict, cwd: str, agent_file: str) -> str | None:
    """Why this never runs, even with your OK; else None."""
    from hq.access import login_place
    if tool in WRITES:
        path = norm(os.path.join(cwd, str(args.get("file_path") or args.get("notebook_path") or "")))
        name = os.path.basename(path)
        if path == norm(agent_file):
            return "it's terminal's own file"
        if name in GATE_FILES and norm(os.path.dirname(path)) == norm(str(ROOT / "hq")):
            return f"it's HQ's gate ({name})"
        if re.fullmatch(r"settings(\.local)?\.json", name) and os.path.basename(os.path.dirname(path)) == ".claude":
            return "it's a .claude settings file, where HQ's gate is set up"
        if path.startswith(norm(str(DIR))):
            return "it's where HQ keeps terminal's cards"
        if login_place(path):
            return "logins are kept there"
        return None
    text = str(args.get("command") or "")
    for pat, why in NEVER_WORDS:
        if re.search(pat, text):
            return why
    if "data" in text and re.search(r"(?i)data[\\/]+terminal", text):
        return "it touches where HQ keeps terminal's cards"
    return None


QUOTED = re.compile(r"""(['"])((?:[A-Za-z]:[\\/]|~[\\/]|\\\\)[^'"]*)\1""")
BARE = re.compile(r"""(?<![\w'"])((?:[A-Za-z]:[\\/]|~[\\/])[^\s'"|;&<>()]*)""")
NO_PATH = "HQ can't tell where this lands: no full path in it"


def touches_of(tool: str, args: dict, cwd: str) -> list[str]:
    """Where it lands (owner, 2026-11-26: the card said In ... Life/computer, the folder went on the Desktop): every full
    path in the command, or the file a write changes."""
    if tool in WRITES:
        return [os.path.abspath(os.path.join(cwd, str(args.get("file_path") or args.get("notebook_path") or "")))]
    text = str(args.get("command") or "")
    found = [m.group(2) for m in QUOTED.finditer(text)]
    rest = QUOTED.sub(" ", text)
    found += [m.group(1) for m in BARE.finditer(rest)]
    return list(dict.fromkeys(p.rstrip(".,") for p in found))[:8]


def flags_of(tool: str, args: dict, cwd: str) -> list[str]:
    if tool in WRITES:
        path = os.path.join(cwd, str(args.get("file_path") or args.get("notebook_path") or ""))
        return ["it replaces a file that's there"] if tool == "Write" and os.path.exists(path) else []
    text = str(args.get("command") or "")
    return [why for pat, why in FLAGS if re.search(pat, text)] + ([] if touches_of(tool, args, cwd) else [NO_PATH])


def changes_of(tool: str, args: dict, cwd: str) -> str:
    """What it changes, in plain words, for the card."""
    if tool in COMMANDS:
        return "whatever the command does (see above)"
    path = os.path.join(cwd, str(args.get("file_path") or args.get("notebook_path") or ""))
    if tool == "Write":
        n = len(str(args.get("content") or "").splitlines())
        return (f"replaces the file ({n} lines)" if os.path.exists(path) else f"a new file, {n} lines")
    return "changes part of the file (shown above)"


def file(cid: int) -> Path:
    return DIR / f"{int(cid)}.json"


def load(cid: int) -> dict:
    return json.loads(file(cid).read_text(encoding="utf-8"))


def save(c: dict) -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    tmp = file(c["id"]).with_suffix(".tmp")
    tmp.write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(file(c["id"]))


def cards(session: str) -> list[dict]:
    out = []
    for f in DIR.glob("*.json") if DIR.exists() else []:
        try:
            c = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if c.get("session") == session:
            out.append(c)
    return sorted(out, key=lambda c: c["id"])


def gate(domain: dict, agent: dict, session: str, tool: str, args: dict, cwd: str) -> tuple[str, str]:
    """The hook's answer for a command or a write: ("allow", why) once you pressed Run it on a card that showed exactly
    this (each card once), else ("deny", what to do): a new card, still waiting, your No, or never."""
    from hq.record import reserve_id
    me = f"{domain['name']}/{agent['name']}"
    agent_file = str(Path(domain["folder"]) / ".claude" / "agents" / f"{agent['name']}.md")
    bad = never(tool, args, cwd, agent_file)
    if bad:
        return "deny", f"never, even with the person's OK: {bad}. Nothing ran; don't try another way around it, tell them"
    k = key_of(tool, args, cwd)
    with LOCK:
        mine = [c for c in cards(session) if c["key"] == k and not c.get("used")]
        for c in mine:
            if c["state"] == "ok":
                c.update(used=True, ran=time.time())
                save(c)
                return "allow", f"HQ: the person pressed Run it on terminal card #{c['id']}"
            if c["state"] == "waiting":
                return "deny", (f"still waiting for the person's Run it on terminal card #{c['id']}. Nothing ran. Stop here; "
                                "HQ tells you when they answer")
            if c["state"] == "no":
                c["used"] = True
                save(c)
                return "deny", (f"the person said No on terminal card #{c['id']}: it didn't run. Ask them in one short line "
                                "what to do instead; calling it again shows a new card")
        cid = reserve_id()
        save({"id": cid, "session": session, "domain": domain["name"], "agent": me, "tool": tool, "what": what_of(tool, args),
              "cwd": cwd, "why": " ".join(str(args.get("description") or "").split())[:300], "flags": flags_of(tool, args, cwd),
              "touches": touches_of(tool, args, cwd),
              "changes": changes_of(tool, args, cwd), "key": k, "state": "waiting", "when": time.time()})
    return "deny", (f"this needs the person's Run it: it's on terminal card #{cid} in the chat, with Run it and No. Nothing "
                    "ran yet. Say at most one short line and stop; HQ tells you when they answer, then call it again exactly "
                    "the same (any change is a new card)")


def view(c: dict) -> dict:
    if "touches" not in c:  # a card from before Touches (2026-11-26)
        c = c | {"touches": touches_of(c["tool"], c["what"], c["cwd"])}
    return {k: c.get(k) for k in ("id", "agent", "tool", "what", "cwd", "why", "flags", "touches", "changes", "state", "used")}


def decide(cid: int, choice: str, session: str) -> dict:
    """Your Run it (ok) or No on a card: kept, and written in its domain's History."""
    from hq.record import write_run
    if choice not in ("ok", "no"):
        raise ValueError("Run it or No")
    with LOCK:
        c = load(cid)
        if c.get("session") != session:
            raise KeyError(cid)
        if c["state"] != "waiting":
            raise ValueError("Already answered")
        c.update(state=choice, decided=time.time())
        save(c)
    w = c["what"]
    shown = w.get("command") or w.get("file_path") or w.get("notebook_path") or ""
    now = time.time()
    write_run(domain=c["domain"], kind="terminal", what=c["agent"].rpartition("/")[2],
              title=("Run it: " if choice == "ok" else "No: ") + shown[:120], started_by=f"agent:{c['agent']}",
              input={"card": c["id"], "tool": c["tool"], "what": w, "where": c["cwd"], "why": c["why"], "flags": c["flags"]},
              did=[{"decided": choice, "gate": "terminal card"}], outcome="ok" if choice == "ok" else "no", state="done",
              started=c["when"], ended=now)
    return view(c)


def news(session: str) -> str:
    """What you chose on this chat's cards since the agent last heard, with your next message, once each."""
    lines = []
    with LOCK:
        for c in cards(session):
            if c["state"] in ("ok", "no") and not c.get("told"):
                lines.append(f"terminal card #{c['id']}: " + ("they pressed Run it: call it again exactly the same, now" if c["state"] == "ok"
                                                            else "they said No: it won't run; ask what to do instead"))
                c["told"] = True
                save(c)
    return ("HQ: " + "; ".join(lines) + ".") if lines else ""
