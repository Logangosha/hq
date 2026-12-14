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
    (r"(?i)(~|[/\x5c]users[/\x5c][^/\x5c\s\"']+)[/\x5c]\.claude([/\x5c\s\"']|$)|\.claude\.json", "it touches ~/.claude, where Claude Code keeps its logins"),  # a domain's own .claude folder is fine (2026-12-07)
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


ALWAYS_ASK = [  # Permissions, Auto (step 12 slice 4, owner 2026-12-13): these always have their card, in every mode
    (r"(?i)\bgit\s+push\b", "it pushes"),
    (r"(?i)\bsend-mailmessage\b|\bgh\s+(pr|issue|release|gist)\s+(create|comment|edit|merge)\b", "it sends something"),
]
AUTO_FLAGS = ("it deletes", "it installs", "it downloads", "it changes the registry", NO_PATH_TEXT := "HQ can't tell where this lands: no full path in it")


def auto_ok(tool: str, args: dict, cwd: str, session: str, asked_in: str = "") -> str | None:
    """Permissions, Auto, outside a job (step 12 slice 4, owner 2026-12-13): the chat you're in is on Auto, and every
    place this write or command lands is inside one of your domains' folders (not HQ's own), with nothing that deletes,
    installs, downloads, changes the registry, pushes or sends: it goes with no card. Why, else None (a card, as before)."""
    from hq.asks import chat_mode, root_chat
    from hq.domains import load_domains
    if chat_mode(root_chat(asked_in or session)) != "auto":
        return None
    text = str(args.get("command") or "") if tool in COMMANDS else ""
    if [f for f in flags_of(tool, args, cwd) if f in AUTO_FLAGS] or any(re.search(p, text) for p, _ in ALWAYS_ASK):
        return None
    where = touches_of(tool, args, cwd)
    homes = [(d["name"], norm(str(d["folder"]))) for d in load_domains() if d["name"] != "hq" and norm(str(d["folder"])) != norm(str(ROOT))]
    if not where or tool in COMMANDS and not any(inside_of(norm(cwd), f) for _, f in homes):
        return None
    hit = [next((n for n, f in homes if inside_of(norm(t), f)), None) for t in where]
    if None in hit:
        return None
    return f"HQ: on Auto, inside {', '.join(dict.fromkeys(hit))}'s folder: the person's Yes covers it"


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


def same_of(tool: str, args: dict, cwd: str = "") -> dict:
    """What would run, for matching: a file is the same file however its path is written (owner's AI test, 2026-11-28: the
    card said C:/Users/.../note1.txt, terminal wrote C:\\Users\\...\\note1.txt, and the step didn't match)."""
    w = what_of(tool, args)
    for k in ("file_path", "notebook_path"):
        if w.get(k):
            w[k] = norm(os.path.join(cwd, str(w[k])) if cwd else str(w[k]))
    return w


def key_of(tool: str, args: dict, cwd: str) -> str:
    return hashlib.sha256(json.dumps([tool, same_of(tool, args, cwd), norm(cwd)], sort_keys=True, ensure_ascii=False).encode()).hexdigest()


LISTING = re.compile(r"""(?i)^\s*(get-childitem|gci|dir|ls)(\s+(-{1,2}[a-z]+|"[^"$`]*"|'[^']*'|[^\s;|&<>`$(){}"']+))*\s*$""")


def free_read(tool: str, args: dict, cwd: str) -> str | None:
    """A folder listing runs free, as reads do (owner, 2026-11-26: *reads (open a file, list a folder) run free*): a plain
    Get-ChildItem, dir or ls with paths and flags and nothing else (no pipe, ;, redirect or $); never in a login place. Why
    it runs free, or None."""
    from hq.access import login_place
    if tool not in COMMANDS or args.get("run_in_background"):
        return None
    text = str(args.get("command") or "")
    if not LISTING.match(text):
        return None
    if any(login_place(norm(os.path.join(cwd, os.path.expanduser(p)))) for p in touches_of(tool, args, cwd) or [cwd]):
        return None
    return "HQ: a folder listing, a read: reads run free"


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


READ_VERBS = re.compile(r"""(?ix)^\s*(get-childitem|gci|dir|ls|get-content|gc|cat|type|select-string|sls|get-item|gi|test-path|
    resolve-path|get-location|pwd|measure-object|select-object|where-object|sort-object|format-list|format-table|findstr|grep|rg|
    head|tail|wc|echo|write-output|python\s+-m\s+hq\.v1tests|git\s+(status|log|diff|show|branch)\b)(\s|$)""")


def looks_of(tool: str, args: dict) -> bool:
    """Improve #20 (2026-12-10): the card's tag. True only when every part of a command just reads (Get-ChildItem, Get-Content,
    Select-String, git status, a pipe of those) with nothing HQ flags; a write, or anything unsure, changes files."""
    if tool not in COMMANDS:
        return False
    text = str(args.get("command") or "")
    if not text.strip() or [w for pat, w in FLAGS if re.search(pat, text)]:
        return False
    return all(READ_VERBS.match(part) for part in re.split(r"\|\|?|;|&&", text) if part.strip())


def title_of(c: dict, choice: str) -> str:
    """Its line in History (improve #20): a single command or file by its purpose, Search your notes for bees (ran); with no
    purpose, the old way, Run it: <command>."""
    w = c.get("what") or {}
    if c.get("tool") == "job":
        return ("Yes, do it: " if choice == "ok" else "No: ") + str(c.get("why") or "")[:120]
    if c.get("steps"):
        return ("Run all: " if choice == "ok" else "No: ") + f"{len(c['steps'])} steps · {c.get('why') or c.get('changes')}"[:120]
    if c.get("why"):
        return c["why"][:120] + (" (ran)" if choice == "ok" else " (you said No)")
    shown = w.get("command") or w.get("file_path") or w.get("notebook_path") or ""
    return ("Run it: " if choice == "ok" else "No: ") + shown[:120]


def file(cid: int) -> Path:
    return DIR / f"{int(cid)}.json"


def load(cid: int) -> dict:
    return json.loads(file(cid).read_text(encoding="utf-8"))


def save(c: dict) -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    tmp = file(c["id"]).with_suffix(".tmp")
    tmp.write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(file(c["id"]))


def cards(session: str, asked_in: str = "", agent: str = "") -> list[dict]:
    """This session's cards; asked by another agent (3c-2), also the cards terminal made earlier for the same asking chat,
    since each ask is a new session of terminal's: the card you pressed Run it on belongs to that chat."""
    out = []
    for f in DIR.glob("*.json") if DIR.exists() else []:
        try:
            c = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if c.get("session") == session or (asked_in and c.get("asked_in") == asked_in and c.get("agent") == agent):
            out.append(c)
    return sorted(out, key=lambda c: c["id"])


def gate(domain: dict, agent: dict, session: str, tool: str, args: dict, cwd: str, asked_in: str = "") -> tuple[str, str]:
    """The hook's answer for a command or a write: ("allow", why) once you pressed Run it on a card that showed exactly
    this (each card once), else ("deny", what to do): a new card, still waiting, your No, or never."""
    from hq.record import reserve_id
    me = f"{domain['name']}/{agent['name']}"
    agent_file = str(Path(domain["folder"]) / ".claude" / "agents" / f"{agent['name']}.md")
    bad = never(tool, args, cwd, agent_file)
    if bad:
        return "deny", f"never, even with the person's OK: {bad}. Nothing ran; don't try another way around it, tell them"
    free = free_read(tool, args, cwd)
    if free:
        return "allow", free
    k = key_of(tool, args, cwd)
    with LOCK:
        said = job_gate(session, tool, args, cwd, asked_in, me) or step_gate(session, tool, args, asked_in, me)  # the job you said Yes to; 3c-1b: a step of a card you pressed Run all on
        if said:
            return said
        auto = auto_ok(tool, args, cwd, session, asked_in)  # step 12 slice 4: on Auto, inside your domains, nothing risky
        if auto:
            return "allow", auto
        mine = [c for c in cards(session, asked_in, me) if c["key"] == k and not c.get("used")]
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
        save({"id": cid, "session": session, "asked_in": asked_in, "domain": domain["name"], "agent": me, "tool": tool, "what": what_of(tool, args),
              "cwd": cwd, "why": " ".join(str(args.get("description") or "").split())[:300], "flags": flags_of(tool, args, cwd),
              "touches": touches_of(tool, args, cwd), "looks": looks_of(tool, args),
              "changes": changes_of(tool, args, cwd), "key": k, "state": "waiting", "when": time.time()})
    return "deny", (f"this needs the person's Run it: it's on terminal card #{cid} in the chat, with Run it and No. Nothing "
                    "ran yet. Say at most one short line and stop; HQ tells you when they answer, then call it again exactly "
                    "the same (any change is a new card)")


def view(c: dict) -> dict:
    """What the card shows, with its run once you answered (owner, 2026-12-14: *on the cards lets also have the run #*): the
    run HQ wrote in History for your answer, kept on the card; a card from before that finds it in the record."""
    return card_view(c) | {"domain": c.get("domain"), "run": c.get("run") or (run_of(c["id"]) if c.get("state") in ("ok", "no") else None)}


def run_of(cid: int) -> int | None:
    """The run your answer on card cid wrote (its record row says which card)."""
    from hq.record import connect
    with connect() as db:
        r = db.execute("SELECT id FROM runs WHERE kind = 'terminal' AND json_extract(input, '$.card') = ? ORDER BY id LIMIT 1", (int(cid),)).fetchone()
    return r[0] if r else None


def card_view(c: dict) -> dict:
    if c.get("tool") == "job":  # the job (owner, 2026-12-07): its plan, where it works, your Yes or No
        return {k: c.get(k) for k in ("id", "agent", "tool", "why", "plan", "places", "also", "state")} | {
            "did": len(c.get("did") or []), "open": job_open(c), "auto": bool(c.get("auto")), "stopped": bool(c.get("stopped"))}
    if c.get("steps"):  # 3c-1b: one card, several steps
        return {k: c.get(k) for k in ("id", "agent", "tool", "cwd", "why", "flags", "touches", "changes", "state", "over", "stopped_at")} | {
            "looks": all(looks_of(s.get("tool"), s.get("what") or {}) for s in c["steps"]),  # improve #20: Only looks when every step only reads
            "steps": [{k: s.get(k) for k in ("tool", "what", "why", "flags", "touches", "changes")} | {
                "ran": "done" if s.get("done") else "failed" if s.get("failed") else "running" if s.get("started") else ""} for s in c["steps"]],
            "used": c.get("over") == "done", "ran": sum(1 for s in c["steps"] if s.get("done"))}
    if "touches" not in c:  # a card from before Touches (2026-11-26)
        c = c | {"touches": touches_of(c["tool"], c["what"], c["cwd"])}
    if "looks" not in c:  # a card from before its tag (improve #20)
        c = c | {"looks": looks_of(c["tool"], c.get("what") or {})}
    return {k: c.get(k) for k in ("id", "agent", "tool", "what", "cwd", "why", "flags", "touches", "changes", "looks", "state", "used")}


def decide(cid: int, choice: str, session: str) -> dict:
    """Your Run it (ok) or No on a card: kept, and written in its domain's History."""
    from hq.record import write_run
    if choice not in ("ok", "no"):
        raise ValueError("Run it or No")
    with LOCK:
        c = load(cid)
        if session not in (c.get("session"), c.get("asked_in")):  # 3c-2: the chat that asked terminal answers it too
            raise KeyError(cid)
        if c["state"] != "waiting":
            raise ValueError("Already answered")
        c.update(state=choice, decided=time.time())
        save(c)
    w = c.get("what") or {}
    job = c.get("tool") == "job"
    now = time.time()
    c["run"] = write_run(domain=c["domain"], kind="terminal", what=c["agent"].rpartition("/")[2],
              title=title_of(c, choice), started_by=f"agent:{c['agent']}",
              input={"card": c["id"], "tool": c["tool"], "what": {"plan": c["plan"], "places": c["places"], "also": c.get("also") or []} if job else
                     w or [{"tool": x["tool"], "what": x["what"]} for x in c["steps"]], "where": c["cwd"], "why": c["why"], "flags": c.get("flags") or []},
              did=[{"decided": choice, "gate": "terminal card"}], outcome="ok" if choice == "ok" else "no", state="done",
              started=c["when"], ended=now)
    with LOCK:
        save(load(cid) | {"run": c["run"]})
    return view(c)


def news(session: str) -> str:
    """What you chose on this chat's cards since the agent last heard, with your next message, once each."""
    lines = []
    with LOCK:
        for c in cards(session):
            if c["state"] in ("ok", "no") and not c.get("told"):
                if c.get("tool") == "job":
                    lines.append(f"job card #{c['id']}: " + (job_go(c) if c["state"] == "ok" else "they said No: nothing will be done; ask in one short line what to do instead"))
                elif c.get("steps"):
                    lines.append(f"terminal card #{c['id']}: " + (
                        f"they pressed Run all: call its {len(c['steps'])} steps now, one at a time, in order, each exactly as on the "
                        "card; if one fails, stop and tell them (the rest won't run)" if c["state"] == "ok"
                        else "they said No: none of its steps will run; ask what to do instead"))
                else:
                    lines.append(f"terminal card #{c['id']}: " + ("they pressed Run it: call it again exactly the same, now" if c["state"] == "ok"
                                                                else "they said No: it won't run; ask what to do instead"))
                c["told"] = True
                save(c)
        for c in asked_cards(session):  # 3c-2: cards terminal showed in this chat, asked by this agent
            if c["state"] in ("ok", "no") and not c.get("told_asker"):
                who = c["agent"]
                if c.get("tool") == "job":
                    lines.append(f"job card #{c['id']} (from {who}): " + (
                        f"they said Yes: ask {who} again now (ask_agent), saying to go on with job card #{c['id']}; it does the job and tells you what it did"
                        if c["state"] == "ok" else "they said No: nothing was done; ask them in one short line what to do instead"))
                    c["told_asker"] = True
                    save(c)
                    continue
                lines.append(f"terminal card #{c['id']} (from {who}): " + (
                    f"they pressed {'Run all' if c.get('steps') else 'Run it'}: ask {who} again (ask_agent) to go on with card "
                    f"#{c['id']}, now" if c["state"] == "ok" else "they said No: nothing ran; ask them what to do instead"))
                c["told_asker"] = True
                save(c)
    return ("HQ: " + "; ".join(lines) + ".") if lines else ""


def asked_cards(session: str) -> list[dict]:
    """The cards another agent's terminal showed in this chat (3c-2)."""
    out = []
    for f in DIR.glob("*.json") if DIR.exists() else []:
        try:
            c = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if c.get("asked_in") == session:
            out.append(c)
    return sorted(out, key=lambda c: c["id"])


# One card, several steps (3c-1b, owner 2026-11-27: *instead of asking me each time ... group together a few different
# tasks at once and ask permission for all at once*; *in a drop down so in case it wants to do 10 things I do not have
# to see all of that at once*). When terminal knows the steps up front it puts them on one card (HQ's run_steps tool);
# your Run all lets exactly those through, each once, in order, each only after the one before it finished (the hook
# hears that after each call); one that fails stops the card. Anything not on it is a card of its own.
MAX_STEPS = 20


def step_key(tool: str, args: dict) -> str:
    """A step matches by what it runs, not where the shell happens to be (each step's places are full paths)."""
    return hashlib.sha256(json.dumps([tool, same_of(tool, args)], sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def summary_of(steps: list[dict]) -> str:
    """What the card does, in a few words: 1 command, 9 new files."""
    n = {"command": 0, "new file": 0, "replaced file": 0, "changed file": 0}
    for s in steps:
        n["command" if s["tool"] in COMMANDS else "new file" if s["changes"].startswith("a new file") else
          "replaced file" if s["changes"].startswith("replaces") else "changed file"] += 1
    return ", ".join(f"{v} {k}{'s' if v > 1 else ''}" for k, v in n.items() if v)


def place_of(touches: list[str]) -> list[str]:
    """Where the card lands, short: the one folder they all share, else each place (up to 4)."""
    uniq = list(dict.fromkeys(touches))
    if len(uniq) <= 2:
        return uniq
    try:
        common = os.path.commonpath(uniq)
    except ValueError:  # different drives
        common = ""
    if common and os.path.dirname(common) != common:  # not a drive's root
        return [common]
    return uniq[:4] + ([f"and {len(uniq) - 4} more"] if len(uniq) > 4 else [])


def plan(domain: dict, agent: dict, session: str, steps: list, why: str, asked_in: str = "") -> tuple[int | None, str]:
    """A card with several steps, waiting for your Run all or No. (card number, "") or (None, why not)."""
    from hq.record import reserve_id
    if not isinstance(steps, list) or not steps:
        return None, "give steps: each {tool, and what it runs}"
    if len(steps) > MAX_STEPS:
        return None, f"at most {MAX_STEPS} steps on one card: split it"
    cwd = str(domain["folder"])
    agent_file = str(Path(domain["folder"]) / ".claude" / "agents" / f"{agent['name']}.md")
    out = []
    for i, st in enumerate(steps, 1):
        st = st if isinstance(st, dict) else {}
        tool = str(st.get("tool") or "")
        if not held(tool):
            return None, f"step {i}: tool is one of Bash, PowerShell, Write, Edit (a read needs no card: just do it)"
        args = {k: v for k, v in st.items() if k != "tool"}
        if tool in WRITES and not os.path.isabs(str(args.get("file_path") or args.get("notebook_path") or "")):
            return None, f"step {i}: give the file as a full path (C:/Users/...)"
        if tool in COMMANDS and not str(args.get("command") or "").strip():
            return None, f"step {i}: give the command"
        bad = never(tool, args, cwd, agent_file)
        if bad:
            return None, f"step {i} never runs, even with the person's OK: {bad}. Nothing was shown; tell them"
        out.append({"tool": tool, "what": what_of(tool, args), "key": step_key(tool, args),
                    "why": " ".join(str(args.get("description") or "").split())[:200], "flags": flags_of(tool, args, cwd),
                    "touches": touches_of(tool, args, cwd), "changes": changes_of(tool, args, cwd)})
    flags = list(dict.fromkeys(f"step {i}: {f}" for i, s in enumerate(out, 1) for f in s["flags"]))
    with LOCK:
        cid = reserve_id()
        save({"id": cid, "session": session, "asked_in": asked_in, "domain": domain["name"], "agent": f"{domain['name']}/{agent['name']}",
              "tool": "steps", "steps": out, "cwd": cwd, "why": " ".join(str(why or "").split())[:300], "flags": flags,
              "touches": place_of([t for s in out for t in s["touches"]]), "changes": summary_of(out),
              "key": "", "state": "waiting", "when": time.time()})
    return cid, ""


def step_gate(session: str, tool: str, args: dict, asked_in: str = "", me: str = "") -> tuple[str, str] | None:
    """Inside gate's lock: the hook's answer when this call is a step of one of this chat's step cards, else None."""
    sk = step_key(tool, args)
    for g in cards(session, asked_in, me):
        if not g.get("steps") or g["state"] != "ok":
            continue
        todo = [i for i, s in enumerate(g["steps"]) if s["key"] == sk and not s.get("started")]
        if not todo:
            continue
        i, n = todo[0], len(g["steps"])
        if g.get("over") == "stopped":
            return "deny", (f"card #{g['id']} stopped at step {g['stopped_at']}: it failed, so the rest won't run. Nothing ran. "
                            "Tell the person what failed in one short line; anything more is a new card")
        nxt = next(j for j, s in enumerate(g["steps"]) if not s.get("started"))
        if i != nxt:
            return "deny", f"that's step {i + 1} of {n} on card #{g['id']}, but step {nxt + 1} comes first: run them in order. Nothing ran"
        if i and not g["steps"][i - 1].get("done"):
            return "deny", f"step {i} of card #{g['id']} hasn't finished yet: run the steps one at a time. Nothing ran"
        g["steps"][i]["started"] = time.time()
        save(g)
        return "allow", f"HQ: the person pressed Run all on card #{g['id']}: step {i + 1} of {n}"
    return None


def after(session: str, tool: str, args: dict, ok: bool, asked_in: str = "", me: str = "") -> None:
    """The hook after a call (PostToolUse, or PostToolUseFailure when it failed): a step of a card finished or failed."""
    if not held(tool):
        return
    sk = step_key(tool, args)
    with LOCK:
        for g in cards(session, asked_in, me):
            for i, s in enumerate(g.get("steps") or []):
                if s["key"] == sk and s.get("started") and not s.get("done") and not s.get("failed"):
                    s["done" if ok else "failed"] = time.time()
                    if not ok:
                        g.update(over="stopped", stopped_at=i + 1)
                    elif all(x.get("done") for x in g["steps"]):
                        g["over"] = "done"
                    save(g)
                    return


def go_on(asked_in: str, me: str) -> str:
    """Asked again from the chat where you pressed Run it (3c-2): each ask is a new session of terminal's, so HQ hands it
    exactly what the card showed, to call as it is. Handed once (owner, 2026-12-14): if the run never reaches the card
    (chat 4393: card #4447 ran but stayed unstarted), it isn't put in front of every later ask."""
    out = []
    for c in cards("", asked_in, me):
        if c["state"] != "ok" or (c.get("tool") != "job" and c.get("sent")):
            continue
        if c.get("tool") == "job":
            if job_open(c) and not c.get("went"):
                with LOCK:
                    c["went"] = time.time()
                    save(c)
                return "HQ: " + job_go(c) + "\n\n"
            continue
        if c.get("steps") and c.get("over") is None and not any(s.get("started") for s in c["steps"]):
            calls = [{"tool": s["tool"], "input": s["what"]} for s in c["steps"]]
            out.append(f"card #{c['id']} (Run all): call these {len(calls)}, one at a time, in order, each exactly as given: "
                       + json.dumps(calls, ensure_ascii=False))
        elif not c.get("steps") and not c.get("used"):
            out.append(f"card #{c['id']} (Run it): call {c['tool']} exactly with " + json.dumps(c["what"], ensure_ascii=False))
        else:
            continue
        with LOCK:
            c["sent"] = time.time()
            save(c)
    return ("HQ: the person pressed Run it on your terminal " + "; ".join(out) + ". Nothing else; then say in one line what happened.\n\n") if out else ""


def pc_ref(ref: str, home: str) -> bool:
    """Whether an agent ref (computer/terminal) is an agent whose card says pc: ask."""
    from hq.access import card
    from hq.domains import load_domains
    from hq.parts import load_agents
    dom_name, _, name = ref.rpartition("/")
    d = next((x for x in load_domains() if x["name"] == (dom_name or home)), None)
    a = next((x for x in load_agents(d) if x["name"] == name), None) if d else None
    return bool(a and card(d, a).get("pc"))


# The job (owner, 2026-12-07: *I want to be shown a plan / proposal then I want to say yes or no and then when its done I
# look and see if its working right*; *I do not want to have to baby sit*). The worker puts what it will do on one card:
# the plan in a few plain lines and the folders it will work in. Your Yes lets every command and file change inside those
# folders through, no more cards, for JOB_HOURS: the way Claude Code works in a folder. What's never allowed stays never;
# outside the folders, or installing, downloading or the registry unless the card said so, is a card of its own.
JOB_HOURS = 2
ALSO = {"installs": "it installs", "downloads": "it downloads", "registry": "it changes the registry"}
MAX_PLAN = 12


def job(domain: dict, agent: dict, session: str, plan_lines: list, places: list, why: str, also: list | None = None,
        asked_in: str = "", auto: bool = False) -> tuple[int | None, str]:
    """A job card, waiting for your Yes or No. (card number, "") or (None, why not). auto (Permissions, step 12 slice 3,
    owner 2026-12-13): the chat is on Auto, so the card is answered Yes at once, marked so, unless it installs,
    downloads or changes the registry (those always wait for you)."""
    from hq.access import login_place
    from hq.record import reserve_id
    lines = [" ".join(str(x).split())[:300] for x in plan_lines or [] if str(x).strip()] if isinstance(plan_lines, list) else []
    if not lines:
        return None, "give plan: what you'll do, a few plain lines"
    if len(lines) > MAX_PLAN:
        return None, f"at most {MAX_PLAN} plan lines: say it shorter"
    if not isinstance(places, list) or not places or len(places) > 6:
        return None, "give places: the folders you'll change things in, full paths, 1 to 6"
    out = []
    for p in places:
        p = str(p or "").strip()
        if not os.path.isabs(p):
            return None, f"{p or 'a place'}: give each folder as a full path (C:/Users/...)"
        n = norm(p)
        if os.path.dirname(n) == n or n == norm(str(Path.home())):
            return None, f"{p}: too wide, name the folder the job works in"
        if login_place(n) or re.search(r"(?i)[\\/]\.(claude|ssh|aws)([\\/]|$)", n):
            return None, f"{p}: a place with logins or HQ's own settings, never"
        out.append(n)
    extra = [a for a in also or [] if a not in ALSO]
    if extra:
        return None, f"also takes only {', '.join(ALSO)}"
    with LOCK:
        cid = reserve_id()
        save({"id": cid, "session": session, "asked_in": asked_in, "domain": domain["name"], "agent": f"{domain['name']}/{agent['name']}",
              "tool": "job", "plan": lines, "places": list(dict.fromkeys(out)), "also": [ALSO[a] for a in dict.fromkeys(also or [])],
              "why": " ".join(str(why or "").split())[:200], "cwd": str(domain["folder"]), "flags": [], "touches": [], "changes": "",
              "key": "", "state": "waiting", "when": time.time()})
    if auto and not also:
        with LOCK:
            c = load(cid)
            c.update(state="ok", decided=time.time(), auto=True, told=True, told_asker=True)  # the worker goes on at once: nothing to pass on
            save(c)
        from hq.record import write_run
        rid = write_run(domain=c["domain"], kind="terminal", what=c["agent"].rpartition("/")[2], title=("Auto: " + title_of(c, "ok"))[:90],
                  started_by=f"agent:{c['agent']}", input={"card": cid, "tool": "job", "what": {"plan": c["plan"], "places": c["places"], "also": []},
                  "where": c["cwd"], "why": c["why"], "flags": []}, did=[{"decided": "ok", "gate": "job card", "by": "Auto"}], outcome="ok",
                  state="done", started=c["when"], ended=time.time())
        with LOCK:
            save(load(cid) | {"run": rid})
    return cid, ""


def stop_job(cid: int, session: str) -> dict:
    """Stop on a job card (step 12 slice 3): the job ends here; anything more asks you again. Written in History."""
    from hq.record import write_run
    with LOCK:
        c = load(cid)
        if c.get("tool") != "job" or session not in (c.get("session"), c.get("asked_in")):
            raise KeyError(cid)
        if c.get("state") != "ok" or c.get("stopped"):
            raise ValueError("Not working")
        c["stopped"] = time.time()
        save(c)
    write_run(domain=c["domain"], kind="terminal", what=c["agent"].rpartition("/")[2], title=f"Stopped: {c['why']}"[:90],
              started_by="human", input={"card": cid, "tool": "job"}, did=[{"decided": "stop", "gate": "job card"}], outcome="stopped",
              state="done", started=time.time(), ended=time.time())
    return view(c)


def job_open(c: dict) -> bool:
    """A job you said Yes to, still in its time."""
    return c.get("tool") == "job" and c.get("state") == "ok" and not c.get("stopped") and time.time() - (c.get("decided") or 0) < JOB_HOURS * 3600


def job_go(c: dict) -> str:
    """What the worker is told once you said Yes."""
    return (f"they said Yes to job card #{c['id']} ({c['why']}). Do the job now, as its plan says: " + "; ".join(c["plan"]) +
            ". Inside these folders you write, change and run commands with no more cards: " + ", ".join(c["places"]) +
            ". Outside them" + ("" if len(c.get("also") or []) == len(ALSO) else ", or anything that installs, downloads or changes the registry unless the card said so,") +
            " a call is a card of its own. Check your work (run what checks it: check-parts, its tests). When it's done, answer in a few plain lines: what you changed, "
            "and how they can see it works")


def job_gate(session: str, tool: str, args: dict, cwd: str, asked_in: str = "", me: str = "") -> tuple[str, str] | None:
    """Inside gate's lock: ("allow", why) when a job you said Yes to covers this call, else None (a card, as before)."""
    jobs = [g for g in cards(session, asked_in, me) if job_open(g)]
    if not jobs:
        return None
    where = touches_of(tool, args, cwd) or ([norm(cwd)] if tool in COMMANDS else [])
    flags = flags_of(tool, args, cwd)
    for g in jobs:
        if where and all(any(inside_of(t, p) for p in g["places"]) for t in where) and (tool not in COMMANDS or any(inside_of(norm(cwd), p) for p in g["places"]) or touches_of(tool, args, cwd)):
            if [f for f in flags if f in ALSO.values() and f not in (g.get("also") or [])]:
                continue
            if g.get("auto") and ("it deletes" in flags or any(re.search(p, str(args.get("command") or "")) for p, _ in ALWAYS_ASK)):
                continue  # a job Auto said Yes to (step 12 slice 4): deleting, pushing or sending still has its own card
            g.setdefault("did", []).append({"tool": tool, "at": time.time(), "touches": where[:5]})
            save(g)
            return "allow", f"HQ: inside job card #{g['id']}, which the person said Yes to"
    return None


def job_for(session: str, me: str, paths: list) -> dict | None:
    """A job you said Yes to, this agent's, for this chat, whose folders hold every path (owner, 2026-12-07: one OK, not
    a chain): a part change it sends through HQ (change-part) while it works needs no second OK. Claude Code itself
    won't let an agent write a .claude file, so HQ writes it."""
    if not session or not me or not paths:
        return None
    from hq.asks import root_chat
    up = root_chat(session)
    for g in cards(session, up if up != session else "", me):
        if job_open(g) and all(any(inside_of(str(p), pl) for pl in g["places"]) for p in paths):
            return g
    return None


def job_did(g: dict, what: str, paths: list) -> None:
    g.setdefault("did", []).append({"tool": what, "at": time.time(), "touches": [str(p) for p in paths][:5]})
    save(g)


def inside_of(path: str, folder: str) -> bool:
    path, folder = norm(path), norm(folder)
    return path == folder or path.startswith(folder.rstrip("\\/") + os.sep)


def new_cards(asked_in: str, since: float) -> list[int]:
    """The cards terminal showed in this chat since then, still waiting (3c-2, owner's try 2026-11-28: terminal wrote
    *Terminal card #2672* and *Card #2688*, so the chat drew neither; HQ finds them itself)."""
    return [c["id"] for c in asked_cards(asked_in) if c.get("when", 0) >= since and c["state"] == "waiting"]
