"""Permissions (decisions › General › access card; P6). HQ builds an agent's access card fresh from the files,
and the permission hook (hq/hook.py) checks every tool call against it. Anything not on the card is denied, with the reason.

An agent reaches local sources through Claude Code's file tools, and sources behind a connector through its tools:
    read   Read · Grep · Glob on a source its data line gives read (any domain), or its own domain's files outside data/;
           read on hq/definitions (step 17): every domain's files outside data/. No one reads a domain's data/ except
           through a source on their data line
    write  Write · Edit on a source in its own domain its data line gives write
    a connector's tools: those the source's levels map them to, for the levels its data line gives (an act never, until gates)
    start  HQ's run_skill tool (mcp__hq__run_skill) for a skill in its skills list; HQ's ask_agent tool
           (mcp__hq__ask_agent) for an agent in its agents list. Claude Code's own Agent tool is denied: an ask goes
           through HQ, so the first one waits for your OK and every one is recorded
           Claude Code's own Skill tool is denied: a skill runs through HQ, so its run is checked and recorded
           HQ's start_workflow tool (mcp__hq__start_workflow) for a workflow in its workflows list, maybe after other runs
    web    WebFetch · WebSearch for an agent whose card says `web: read` (23b slice 18): reading pages, never sending
Everything else (commands, other tools) isn't on any card yet."""
import json
import os
import re
import sys
from pathlib import Path

from hq.connectors import label, load_connectors, prefix
from hq.domains import PORT, ROOT, front_matter, load_domains
from hq.parts import is_definitions, load_agents, load_skills, source_path, load_sources

# Tools that reach nothing: no data, no commands, no web.
NO_REACH = {"TodoWrite", "ToolSearch", "AskUserQuestion", "EnterPlanMode", "ExitPlanMode",
            "TaskCreate", "TaskUpdate", "TaskList", "TaskGet"}
HQ_RUN_SKILL = "mcp__hq__run_skill"
HQ_ASK_AGENT = "mcp__hq__ask_agent"
HQ_START_WORKFLOW = "mcp__hq__start_workflow"
HQ_LOOK = "mcp__hq__look"  # step 2c: the group, domain and section cards, top-down; cards only, never lines
HQ_OFFER_NEW = "mcp__hq__offer_new"  # step 2e: a new group, domain or section, shown to you as a card to make it
HQ_READ_CHAT = "mcp__hq__read_chat"  # owner, 2026-11-18: another chat of its domain, each read after your Yes on a card
HQ_OFFER_SAVE = "mcp__hq__offer_save"  # step 2d: what it would keep, shown to you as a Save tray in the chat
HQ_RUN_STEPS = "mcp__hq__run_steps"  # terminal 3c-1b: several commands and writes on one card, one Run all
HQ_PROPOSE_JOB = "mcp__hq__propose_job"  # the job (owner, 2026-12-07): a plan and its folders, one Yes for all of it
READS = {"Read": "file_path", "Grep": "path", "Glob": "path", "NotebookRead": "notebook_path"}
WRITES = {"Write": "file_path", "Edit": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path"}
# Where logins are kept on this PC (T14): no agent reads these, whatever its card says.
HOME_DIR = Path.home()
LOGIN_PLACES = [HOME_DIR / ".claude", HOME_DIR / ".claude.json", HOME_DIR / ".ssh", HOME_DIR / ".aws", HOME_DIR / ".config" / "gh",
                HOME_DIR / ".git-credentials", HOME_DIR / ".netrc"]
LOGIN_NAMES = (".env", ".credentials.json", "credentials.json", ".pem", ".key")


def own_card_file(tool: str, args: dict, cwd: str, c: dict, session: str) -> bool:
    """The one thing an agent may read under ~/.claude: its own access card, when Claude Code saved it to a file because
    it was too long to hand over whole (over 10,000 characters). This session's, this domain's, Read only; resolving the
    path first means a link or a .. can't reach anything else."""
    if tool != "Read" or not re.fullmatch(r"[0-9a-fA-F-]{36}", session or ""):
        return False
    path = norm(Path(cwd) / str(args.get("file_path") or ""))
    project = re.sub(r"[^a-zA-Z0-9]", "-", str(c["folder"]))
    return (os.path.dirname(path) == norm(HOME_DIR / ".claude" / "projects" / project / session / "tool-results")
            and re.fullmatch(r"hook-[0-9a-f-]{36}-\d+-additionalcontext\.txt", os.path.basename(path), re.I) is not None)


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
    defs = False  # read on HQ's definitions: every domain's files outside data/
    for d in load_domains():
        for src in load_sources(d):
            if is_definitions(src):
                levels = data.get(f"{d['name']}/{src['name']}") or (data.get(src["name"]) if d["name"] == domain["name"] else None)
                defs = defs or "read" in (levels or [])
            levels = data.get(f"{d['name']}/{src['name']}") or (data.get(src["name"]) if d["name"] == domain["name"] else None)
            path = source_path(d, src)
            where = src.get("where") if isinstance(src.get("where"), dict) else {}
            sources.append({"domain": d["name"], "name": src["name"], "levels": levels or [],
                            "path": norm(path) if path else None, "connector": where.get("connector"),
                            "tools": src.get("levels") or {}})
    skills = {k["name"]: k for k in load_skills(domain)}
    every = {f"{d['name']}/{k['name']}": k for d in load_domains() for k in load_skills(d)}
    skill_inputs, skill_use = {}, {}  # use: how whoever starts it should use it, kept with the skill (23b slice 18)
    for ref in agent.get("skills") or []:
        k = skills.get(ref) if "/" not in ref else every.get(ref)
        skill_inputs[ref] = inputs_note((k or {}).get("inputs"))
        if (k or {}).get("use"):
            skill_use[ref] = " ".join(str(k["use"]).split())
    from hq.workflows import load_workflows
    flows = {f"{d['name']}/{w['name']}": w for d in load_domains() for w in load_workflows(d)}
    wf_inputs = {}
    for ref in agent.get("workflows") or []:
        wf_inputs[ref] = inputs_note((flows.get(ref if "/" in ref else f"{domain['name']}/{ref}") or {}).get("inputs"))
    writers = {}  # source -> the agent's skill that can add to it
    for k in agent.get("skills") or []:
        for ref, levels in ((skills.get(k) or {}).get("data") or {}).items():
            if "write" in levels:
                writers.setdefault(ref.rpartition("/")[2], k)
    every_dom = load_domains()
    shared = shared_skills(domain["name"], agent.get("skills") or [], skills, every, every_dom)
    for g in shared:  # one line on the card for these (12b-1); the skills list itself, and so every check, is unchanged
        for ref in g["refs"]:
            skill_inputs.pop(ref, None)
            skill_use.pop(ref, None)
    return {"agent": agent["name"], "domain": domain["name"], "folder": norm(domain["folder"]), "sources": sources,
            "data_dirs": [norm(d["folder"] / "data") for d in every_dom],
            "definitions": [norm(d["folder"]) for d in every_dom] if defs else [],
            "skills": agent.get("skills") or [], "agents": agent.get("agents") or [], "writers": writers,
            "skill_inputs": skill_inputs, "skill_use": skill_use, "shared": shared,
            "workflows": agent.get("workflows") or [], "wf_inputs": wf_inputs,
            "personality": str(agent.get("personality") or "").strip(), "web": agent.get("web") == "read",
            "pc": agent.get("pc") == "ask"}  # terminal (3c): anywhere on this PC, each command or write after your Run it


def shared_skills(home: str, refs: list, skills: dict, every: dict, doms: list[dict]) -> list[dict]:
    """The toolkit skills an agent may start in two or more domains (step 12b-1, owner 2026-11-14), as one card line
    each: [{toolkit, names, domains, every, refs, inputs, use, extra}]. A domain's version only adds to its base (C16), so
    the base's inputs are true in every domain; new section names and sources show nothing (look gives the sections),
    and only an input a caller must give extra is said, per domain. A renamed part or a domain's own skill isn't
    shared: it keeps its own line."""
    from hq.toolkits import find_toolkit
    on = {d["name"]: set(front_matter(d["folder"] / "domain.md").get("toolkits") or []) for d in doms}
    found = {}  # (toolkit, name) -> {domain: ref}
    for ref in refs:
        dom, _, name = ref.rpartition("/")
        k = skills.get(ref) if not dom else every.get(ref)
        tk, _, base = str((k or {}).get("from") or "").partition("/")
        if k and base == name and tk in on.get(dom or home, set()):
            found.setdefault((tk, name), {})[dom or home] = ref
    groups = {}  # (toolkit, its domains) -> names
    for (tk, name), where in found.items():
        if len(where) > 1:
            groups.setdefault((tk, tuple(where)), []).append(name)
    out = []
    for (tk, where), names in groups.items():
        t = find_toolkit(tk)
        bases = {p["name"]: p["info"] for p in (t or {}).get("parts") or []}
        g = {"toolkit": tk, "names": names, "domains": list(where), "refs": [found[(tk, n)][d] for n in names for d in where],
             "every": set(where) == {d for d, tks in on.items() if tk in tks}, "inputs": {}, "use": {}, "extra": {}}
        for n in names:
            base_inputs = (bases.get(n) or {}).get("inputs") or {}
            g["inputs"][n] = inputs_note(base_inputs)
            if (bases.get(n) or {}).get("use"):
                g["use"][n] = " ".join(str(bases[n]["use"]).split())
            for d in where:
                ref = found[(tk, n)][d]
                mine = ((skills.get(ref) if "/" not in ref else every.get(ref)) or {}).get("inputs") or {}
                more = {i: v for i, v in mine.items() if i not in base_inputs and not (v or {}).get("optional")}
                if more:
                    g["extra"].setdefault(n, {})[d] = inputs_note(more)
        out.append(g)
    return out


def inputs_note(ins) -> str:
    """Each input as the agent needs it (step 22b): its kind, a pick-one's choices, optional, and its default, e.g.
    `kind (pick-one: Idea, Task, Other), day (date, default today)`. Without the choices an agent can only guess."""
    out = []
    for n, i in (ins or {}).items():
        i = i or {}
        kind = i.get("kind", "text")
        said = [f"{kind}: {', '.join(map(str, i['options']))}" if kind == "pick-one" and i.get("options") else kind]
        said += ["optional"] if i.get("optional") else []
        said += [f"default {i['default']}"] if i.get("default") is not None else []
        out.append(f"{n} ({', '.join(said)})")
    return ", ".join(out) or "no inputs"


def council_names() -> list[str]:
    """The council's names, from What guides us (never fails a session start)."""
    try:
        from hq.guides import read_guides
        return [x["title"] for x in read_guides()["council"]]
    except Exception:
        return []


def card_note(c: dict) -> str:
    """The short note an agent gets when its session starts: its personality, then what it can use. The personality
    lives only in the agent file's front matter, which Claude Code doesn't hand the agent, so until step 20c no agent
    ever saw it (owner, 2026-10-23: Gauchat's lawyer didn't know it was meant to sound like Saul Goodman)."""
    mine = [s for s in c["sources"] if s["levels"] and s["path"] or s["connector"] and s["levels"]]  # definitions: below
    lines = [f"Your personality, as {c['agent']}: {c['personality']}. Speak and act this way throughout.", ""] if c.get("personality") else []
    if c["agent"] == "advisor":  # the council's names (owner, 2026-12-02): for its lesson line and Ask the council; what we take: recall
        names = council_names()
        if names:
            lines += [f"Your council (What guides us › Council, {len(names)}; what we take from each: recall frame council): "
                      + ", ".join(names) + ".", ""]
    lines += [f"HQ access card for {c['agent']} ({c['domain']}). You may use only what is listed here; "
              "anything else is denied by HQ, with the reason."]
    def through(s):
        if s["connector"]:
            tools = [t for lv in s["levels"] for t in s["tools"].get(lv) or []]
            return f"through the {s['connector']} connector's tools: {', '.join(tools) or 'none'}"
        return s["path"]
    def acts(s):
        a = [lv for lv in s["levels"] if lv not in ("read", "write", "run")]
        return (f"; {', '.join(a)} is an act: do it with one of your skills, and HQ asks the person first unless "
                "you're pre-approved for that case") if a else ""
    folders = [s for s in mine if s["name"] == "project" and not s["connector"]]  # Teach HQ (owner, 2026-11-25): a project's
    mine = [s for s in mine if s not in folders]  # folder isn't on every chat's card; look(domain) shows it where it belongs
    lines += [f"- {s['domain']}/{s['name']}: {', '.join(s['levels'])} ({through(s)}{acts(s)})" for s in mine]
    if folders:
        lines.append(f"- project folders: {len(folders)}, read only; look(domain) shows a domain's folder when you get there")
    if c.get("definitions"):
        lines.append("- hq/definitions: read (every domain's files outside data/: " + ", ".join(c["definitions"]) + ")")
    if not mine and not folders and not c.get("definitions"):
        lines.append("- no data")
    lines.append("Skills you can start, each with HQ's run_skill tool (give its name and inputs; HQ runs it and records it):")
    use = c.get("skill_use") or {}
    lines += [f"- {k}: {inputs}" + (f". Use: {use[k]}" if k in use else "") for k, inputs in c["skill_inputs"].items()] or (
        [] if c.get("shared") else ["- none"])
    for g in c.get("shared") or []:  # one line for a skill in many domains (12b-1)
        where = (f"in every domain with the {g['toolkit']} toolkit on ({len(g['domains'])}; look shows them)"  # names: look (owner, 2026-11-25: the card stays under 10,000)
                 if g["every"] else f"in {', '.join(g['domains'])}")
        lines.append(f"- {', '.join(g['names'])}: {where}. Name the domain: {next((d for d in g['domains'] if d != c['domain']), g['domains'][0])}/{g['names'][0]}"
                     + (f"; in {c['domain']}, just {g['names'][0]}" if c["domain"] in g["domains"] else "")
                     + ". The same inputs everywhere; a domain's subjects are its sections (look gives them):")
        for n in g["names"]:
            extra = "".join(f"; in {d}, also: {x}" for d, x in (g["extra"].get(n) or {}).items())
            lines.append(f"  - {n}: {g['inputs'][n]}{extra}" + (f". Use: {g['use'][n]}" if n in g["use"] else ""))
    if c["wf_inputs"]:
        lines.append("Workflows you can start, each with HQ's start_workflow tool (give its name and inputs; several runs for "
                     "one request go on one to-do list, the same list name on each; give after only where order matters):")
        lines += [f"- {w}: {inputs}" for w, inputs in c["wf_inputs"].items()]
    lines.append(f"Agents you can ask, each with HQ's ask_agent tool (give the agent and your question; the first ask in a "
                 f"session asks the person yes or no first): {', '.join(c['agents']) or 'none'}.")
    if recalls(c):
        lines.append("Finding, top-down, with HQ's look tool (cards only, no lines): look() gives the groups; look(group) "
                     "the groups inside it and its domains (go down until you reach a domain); look(domain) its sections with how many lines each. Then recall in that section.")
    if remembers(c):
        lines.append("Saving, top-down: pick the place the same way with look, then offer it with HQ's offer_save tool; the "
                     "person sees a Save tray and decides. Only when they told you to save, remember, or log something, "
                     "save it yourself with remember. When no section, domain or group fits, propose a new one with "
                     "HQ's offer_new tool; the person makes it with a button.")
    if c.get("web"):
        lines.append("The web: read (WebFetch, WebSearch: read pages and search; never fill in or send anything).")
    if c.get("pc"):  # terminal (3c, owner 2026-11-26)
        lines.append("This PC: you read anywhere on it (Read, Grep, Glob), never a login. To look (does a folder exist, what's in it), "
                     "use Read or Glob, never a command: a command always needs a card (owner, 2026-11-27). Glob lists files only, so an empty "
                     "folder looks missing: Read the folder's path (a folder answers that it's a directory, a missing one that it "
                     "doesn't exist). To see what a folder holds, empty folders too, list it: a plain Get-ChildItem or ls with the path and "
                     "nothing else (no pipe, ;, redirect or $) is a read and runs free, no card. You run commands (Bash, PowerShell) and "
                     "write or change files (Write, Edit) anywhere, but each one waits for the person's Run it on a card in this "
                     "chat: one command or one file per call, with description its purpose in short plain words, what it does and why (Search your notes for bees), shown as the card's header, and every place it touches as a full path (C:/Users/…), never a lookup "
                     "like GetFolderPath or $env:, so the card shows where it lands (look the path up first: that's a read). When HQ says it's on "
                     "a card, stop and wait; when they press Run it, call it again exactly the same. When you know several steps up front (a folder "
                     "and the files in it, or more than two commands), put them all on one card with HQ's run_steps tool instead "
                     "(up to 20, each with full paths); when they press Run all, call each step exactly as on the card, one at a "
                     "time, in order; if one fails, stop and tell them. Never join several changes in one command (; or &&): for more "
                     "than one change, use run_steps, one change per step. Asked by another agent (advisor, builder), it's the same: your card shows in their chat; "
                     "answer in one line naming it (terminal card #N) and stop; asked again after the person's Run it, call it "
                     "exactly as on the card. A job of several changes (owner, 2026-12-07: one Yes, then no babysitting): look first, then put it on one "
                     "card with HQ's propose_job tool, the plan in a few plain lines and the folders you'll change things in; nothing changes before "
                     "their Yes. After it, inside those folders you write and run commands with no more cards; then say what you did and how they can see it works. "
                     "Never: your own file, HQ's "
                     "gate (hook.py, access.py, terminal.py, .claude settings files), logins, running as administrator, git push.")
    else:
        lines.append("You can't run commands" + ("" if c.get("web") else ", use the web") + ", or change HQ's definition files.")
    ref = pc_agent(c)
    if ref and not c.get("pc"):  # 3c-2 (owner's try, 2026-11-28: asked what's on the Desktop, advisor offered Teach HQ)
        lines.append(f"This PC beyond your own reads (what's in a folder like the Desktop, a file, a command, a change): ask {ref} "
                     "with ask_agent right away, without asking the person first; looking is free, and a change shows them its card.")
    return "\n".join(lines)


def pc_agent(c: dict) -> str:
    """The terminal on this agent's agents list (3c-2), or ""."""
    from hq.terminal import pc_ref
    return next((r for r in c.get("agents") or [] if pc_ref(r, c["domain"])), "")


def pc_hint(c: dict) -> str:
    ref = pc_agent(c)
    return f"; to look there, ask {ref} (ask_agent): it reads anywhere on this PC" if ref and not c.get("pc") else ""


def source_at(c: dict, path: str) -> dict | None:
    return next((s for s in c["sources"] if s["path"] and inside(path, s["path"])), None)


def check(c: dict, tool: str, args: dict, cwd: str) -> str | None:
    """None if the card allows this tool call; else the reason it's denied, in plain words."""
    who = c["agent"]
    if tool in NO_REACH:
        return None
    if tool == "Skill":
        name = str(args.get("skill") or args.get("command") or "").lstrip("/")
        if name in c["skills"]:
            return f"{who} runs {name} through HQ: call the run_skill tool (mcp__hq__run_skill) with its inputs instead"
        return f"{who} can't start skill {name}: it isn't in its skills list"
    if tool == HQ_RUN_SKILL:
        name = str(args.get("skill") or "")
        if not name:
            return "run_skill needs skill (the skill's name) and inputs (each input by name)"
        return None if name in c["skills"] else f"{who} can't start skill {name}: it isn't in its skills list"
    if tool == HQ_ASK_AGENT:
        name = str(args.get("agent") or "")
        return None if name in c["agents"] else f"{who} can't ask {name}: it isn't in its agents list"
    if tool == HQ_LOOK:
        return None if recalls(c) else f"{who} can't look: it has no recall skill"
    if tool == HQ_READ_CHAT:  # every agent in a session; HQ's card asks you before each read
        return None
    if tool in (HQ_RUN_STEPS, HQ_PROPOSE_JOB):  # terminal 3c-1b: a card of steps, each run only after your Run all; a job, after your Yes
        return None if c.get("pc") else f"{who} can't run commands: its card doesn't say pc: ask"
    if tool == HQ_OFFER_SAVE:
        return None if remembers(c) else f"{who} can't offer to save: it has no remember skill"
    if tool == HQ_OFFER_NEW:
        return None if remembers(c) else f"{who} can't propose a new group, domain or section: it has no remember skill"
    if tool == HQ_START_WORKFLOW:
        name = str(args.get("workflow") or "")
        return None if name in c["workflows"] else f"{who} can't start workflow {name}: it isn't in its workflows list"
    if tool in ("Agent", "Task"):
        name = args.get("subagent_type") or "a helper agent"
        mine = next((a for a in c["agents"] if a.rpartition("/")[2] == name), None)
        if mine:
            return f"{who} asks {mine} through HQ: call the ask_agent tool (mcp__hq__ask_agent) with your question instead"
        return f"{who} can't ask {name}: it isn't in its agents list"
    if c.get("pc") and (tool in READS or tool in WRITES or tool in ("Bash", "PowerShell")):  # terminal (3c, owner 2026-11-26)
        raw = args.get(READS.get(tool) or WRITES.get(tool) or "") or cwd
        if tool in READS and login_place(norm(Path(cwd) / raw)):
            return f"{who} can't read {raw}: logins are kept there, and no agent ever reads a login"
        if tool in READS and inside(norm(Path(cwd) / raw), norm(ROOT / "data" / "terminal")):
            return f"{who} can't read its own cards' store"
        return None  # reads run free; a command or a write is held by the hook for your Run it (hq/terminal.py)
    if tool in READS or tool in WRITES:
        raw = args.get(READS.get(tool) or WRITES.get(tool)) or cwd
        path = norm(Path(cwd) / raw)
        if login_place(path):
            return f"{who} can't touch {raw}: logins are kept there, and no agent ever reads or writes a login"
        src = source_at(c, path)
        own = inside(path, c["folder"])
        data_dir = any(inside(path, d) for d in c.get("data_dirs") or []) or inside(path, os.path.join(c["folder"], "data"))
        if tool in READS:
            if src and "read" in src["levels"]:
                return None
            if src:
                return f"{who} can't read {src['domain']}/{src['name']}: it isn't on its data line"
            hidden = [s for s in c["sources"] if s["path"] and inside(s["path"], path) and "read" not in s["levels"]]
            own_data = os.path.join(c["folder"], "data")  # its own data/ was already covered by the sources check, except HQ's
            holds_data = tool == "Grep" and any(inside(d, path) for d in c.get("data_dirs") or []
                                                if d != own_data or c["domain"] == "hq")
            readable = own or any(inside(path, d) for d in c.get("definitions") or [])
            if readable and not data_dir and not (tool == "Grep" and (hidden or holds_data)):
                return None
            if readable and tool == "Grep" and not data_dir:
                what = hidden[0]["name"] + ", which isn't on its data line" if hidden else "a domain's data/"
                return f"{who} can't search there: it holds {what}; search a source or a narrower folder"
            if data_dir:
                return f"{who} can't read {raw}: it's in a domain's data/, and not a source on its data line"
            return f"{who} can't read {raw}: it's outside {c['domain']} and not a source on its data line" + pc_hint(c)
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
    if tool.startswith("mcp__hq__"):
        return f"{who} can't use {tool[9:]}: HQ has no such tool"
    if tool.startswith("mcp__"):
        return check_connector(c, tool)
    if tool in ("Bash", "PowerShell", "Monitor"):
        return f"{who} can't run commands: no source on its data line gives it run"
    if tool in ("WebFetch", "WebSearch"):
        return None if c.get("web") else f"{who} can't use the web: its card doesn't say web: read"
    return f"{who} can't use {tool}: it isn't on its list"


HQ_TOOLS = [HQ_RUN_SKILL, HQ_ASK_AGENT, HQ_START_WORKFLOW, HQ_LOOK, HQ_OFFER_SAVE, HQ_OFFER_NEW, HQ_READ_CHAT, HQ_RUN_STEPS, HQ_PROPOSE_JOB]


def recalls(c: dict) -> bool:
    """An agent with any recall skill finds top-down, so it gets HQ's look tool (step 2c)."""
    return any(k.rpartition("/")[2] == "recall" for k in c["skills"])


def remembers(c: dict) -> bool:
    """An agent with any remember skill offers what it would keep as a Save tray (step 2d): HQ's offer_save tool."""
    return any(k.rpartition("/")[2] == "remember" for k in c["skills"])
ASK_WAIT = 30 * 60  # seconds an ask to another agent may take (owner, 2026-12-14; chat 4393: builds and test runs took
# 8+ minutes, Claude Code gave up on HQ's tools after 5 and HQ stopped builder after 10, so the reports were lost)
HQ_ENTRY = {"type": "http", "url": f"http://127.0.0.1:{PORT}/mcp", "timeout": ASK_WAIT * 1000}  # timeout in ms: how long Claude Code waits on a call
HQ_SERVER = {"mcpServers": {"hq": HQ_ENTRY}}
HQ_MCP = ROOT / "data" / "hq-mcp.json"  # HQ's tool server alone, for an agent with no connector on its card


def step_tools(c: dict, starts: bool = False) -> list[str]:
    """The tool list for an agent's workflow step, built from its card (decisions › Claude Code: the runner turns its
    lists into the tool list each run). No run_skill or asking: a step does only its own job; a step that starts runs
    (`starts`, step 16b) also gets HQ's start_workflow, and nothing else of HQ's."""
    return card_tools(c, {HQ_START_WORKFLOW} if starts else set())


def ask_tools(c: dict) -> list[str]:
    """The tool list for an asked agent (23b slice 21): its card's tools plus run_skill for its own skills, so it can do the
    work it's asked for; no asking on. Its own workflows too (12c-7: builder, asked by advisor, starts part-rollout
    for a big change)."""
    return card_tools(c, ({HQ_RUN_SKILL} if c["skills"] else set()) | ({HQ_LOOK} if recalls(c) else set()) |
                      ({HQ_START_WORKFLOW} if c["workflows"] else set()) | ({HQ_RUN_STEPS, HQ_PROPOSE_JOB} if c.get("pc") else set()) |
                      ({HQ_ASK_AGENT} if asks_pc(c) else set()))  # 3c-2: asked, it may still ask terminal (and only terminal)


def asks_pc(c: dict) -> bool:
    """An agent whose agents list has terminal (builder) may ask it even while it's answering an ask."""
    from hq.terminal import pc_ref
    return any(pc_ref(r, c["domain"]) for r in c["agents"])


def session_tools(c: dict) -> list[str]:
    """The tool list for a session with an agent (owner, 2026-10-23): only what its card gives, as in a workflow step,
    plus HQ's tools for what it may start (run_skill for its skills, ask_agent for its agents, start_workflow for its
    workflows). None of Claude Code's other tools, servers, skills or plugins: a session is that agent and nothing
    more. What it needs and can't do is a change to its card, through builder."""
    return card_tools(c, {t for t, have in ((HQ_RUN_SKILL, c["skills"]), (HQ_ASK_AGENT, c["agents"]),
                                          (HQ_START_WORKFLOW, c["workflows"]), (HQ_LOOK, recalls(c)),
                                          (HQ_OFFER_SAVE, remembers(c)), (HQ_OFFER_NEW, remembers(c)), (HQ_READ_CHAT, True),
                                          (HQ_RUN_STEPS, c.get("pc")), (HQ_PROPOSE_JOB, c.get("pc"))) if have})


def card_tools(c: dict, hq: set) -> list[str]:
    """Only what the card can use is sent, so the model isn't handed the manual for tools it may never touch: the file
    tools for local sources it reads (and Write, Edit for ones it writes), a connector's tools only those its sources'
    levels give, and these of HQ's tools. The hook still checks every call."""
    reads = any(s["levels"] and "read" in s["levels"] and s["path"] for s in c["sources"]) or bool(c["definitions"]) or (
        "hq/teach" in c["skills"])  # Teach HQ 2a: after Start it reads the project's folder (the hook lets only that in)
    writes = any("write" in s["levels"] and s["path"] and s["domain"] == c["domain"] for s in c["sources"])
    if c.get("pc"):  # terminal (3c): the hook holds each command and write for your Run it
        reads, writes = True, True
    builtin = (["Read", "Grep", "Glob"] if reads else []) + (["Write", "Edit"] if writes else []) + (["Bash", "PowerShell"] if c.get("pc") else []) + (
        ["WebFetch", "WebSearch"] if c.get("web") else []) + (
        ["AskUserQuestion"] if HQ_ASK_AGENT in hq else [])  # its first ask's permission question (19b)
    flags = ["--tools", ",".join(builtin)]
    wanted = {}  # connector name -> the tools its sources on the card give
    for s in c["sources"]:
        if s["connector"]:
            for lv in s["levels"]:
                wanted.setdefault(s["connector"], set()).update(s["tools"].get(lv) or [])
    unwanted_hq = [t for t in HQ_TOOLS if t not in hq]
    if not wanted:  # no connector on its card: no MCP server but HQ's own, if it needs one of HQ's tools
        if not hq:
            return flags + ["--strict-mcp-config"]
        text = json.dumps(HQ_SERVER)
        if not HQ_MCP.exists() or HQ_MCP.read_text(encoding="utf-8") != text:
            HQ_MCP.parent.mkdir(exist_ok=True)
            HQ_MCP.write_text(text, encoding="utf-8")
        return flags + ["--strict-mcp-config", "--mcp-config", str(HQ_MCP)] + (
            ["--disallowedTools", ",".join(unwanted_hq)] if unwanted_hq else [])
    from hq.connectors import HEALTH
    conns = {k["name"]: k for k in load_connectors()}
    keep = {prefix(conns[n]) for n in wanted if n in conns} | ({"mcp__hq__"} if hq else set())
    deny = [p.rstrip("_") for p in ("mcp__" + re.sub(r"[^A-Za-z0-9_-]", "_", server) + "__" for server in [*HEALTH, "hq"])
            if p not in keep]  # every other server, whole
    for n, tools in wanted.items():
        if n in conns:
            deny += [prefix(conns[n]) + t for t in (conns[n].get("tools") or {}) if t not in tools]
    if hq:
        deny += unwanted_hq
    return flags + ["--disallowedTools", ",".join(deny)] if deny else flags


def check_connector(c: dict, tool: str) -> str | None:
    """A connector's tool: allowed only through a source on the card whose levels map to it."""
    who = c["agent"]
    conn = next((k for k in load_connectors() if tool.startswith(prefix(k))), None)
    if conn is None:
        return f"{who} can't use {tool.split('__')[1]}: it isn't a connector in HQ"
    name = tool[len(prefix(conn)):]
    behind = [s for s in c["sources"] if s["connector"] == conn["name"] and s["levels"]]
    if any(name in (s["tools"].get(lv) or []) for s in behind for lv in s["levels"]):
        return None
    if not behind:
        return f"{who} can't use {conn['name']}: no source on its data line is behind it"
    if label(conn, name) == "act":
        return f"{who} can't use {conn['name']}'s {name}: it's an act, and acts wait at a gate HQ doesn't have yet"
    s = behind[0]
    return f"{who} can't use {conn['name']}'s {name}: {s['domain']}/{s['name']}'s levels don't give it to {', '.join(s['levels'])}"


def target_of(tool: str, args: dict) -> str:
    """What a call reached for, in a few words: the path or the name, never the content (nothing secret lands in the record)."""
    if tool == HQ_RUN_SKILL:
        return str(args.get("skill") or "")
    if tool == HQ_START_WORKFLOW:
        return str(args.get("workflow") or "")
    if tool.startswith("mcp__"):
        return tool.split("__")[1]  # the connector only: never a search or a message (real mail stays out of the record)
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
MCP_FILE = Path(".mcp.json")  # HQ's own tool server, for this domain's sessions; written by HQ, never in git


AGENT_SETTINGS = ROOT / "data" / "agent-settings.json"  # this PC's paths, so outside git


def agent_flags() -> list[str]:
    """Claude Code settings for every agent HQ starts (sessions, steps, asks, tests): HQ's own CLAUDE.md is the build
    rules for whoever builds HQ, not for an agent working in HQ's folder (owner, 2026-10-23), so it's left out. A code
    domain's own CLAUDE.md still reaches its agents."""
    want = json.dumps({"claudeMdExcludes": [(ROOT / "CLAUDE.md").as_posix()]})
    if not AGENT_SETTINGS.exists() or AGENT_SETTINGS.read_text(encoding="utf-8") != want:
        AGENT_SETTINGS.parent.mkdir(exist_ok=True)
        AGENT_SETTINGS.write_text(want, encoding="utf-8")
    return ["--settings", str(AGENT_SETTINGS)]


def agent_env(c: dict | None) -> dict:
    """The environment for every agent HQ starts: Claude Code also loads the connectors of your claude.ai account
    (Gmail, Claude Docs…), even with --strict-mcp-config, so a lawyer's session saw Gmail's tools (owner, 2026-10-23,
    step 20b). They're left out unless the card reaches a source behind one of them (c None: a run with no tools)."""
    from hq.runner import clean_env
    conns = {k["name"]: k for k in load_connectors()}
    needs = c is not None and any(s["connector"] and s["levels"] and str((conns.get(s["connector"]) or {}).get("mcp", "")).startswith("claude.ai")
                                  for s in c["sources"])
    # Claude Code gives up on an MCP tool after about a minute, and an agent then calls it again: an ask that ran
    # update-accounts, budget and net-worth took 65 s, so general asked twice and every run happened twice (owner,
    # 2026-10-28, 23b slice 21). HQ's tools wait as long as an ask may run (10 minutes), plus a little.
    return clean_env() | {"MCP_TOOL_TIMEOUT": "660000"} | ({} if needs else {"ENABLE_CLAUDEAI_MCP_SERVERS": "false"})


TERM_TOOLS = "Bash|PowerShell|Write|Edit|MultiEdit|NotebookEdit"  # terminal's held tools (hq/terminal.py)


def install_hooks() -> None:
    """Every domain with agents gets the permission hook (before every tool call, the card at session start, and with
    each message you type what you chose at its runs' gates) and HQ's own tool server (run_skill)."""
    cmd = f'"{Path(sys.executable).as_posix()}" "{(ROOT / "hq" / "hook.py").as_posix()}"'
    settings = {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": cmd}]}],
                          "UserPromptSubmit": [{"hooks": [{"type": "command", "command": cmd}]}],  # your gate choices (18a)
                          "PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": cmd}]}],
                          "PostToolUse": [{"matcher": "AskUserQuestion", "hooks": [{"type": "command", "command": cmd}]},  # 19b
                                          {"matcher": TERM_TOOLS, "hooks": [{"type": "command", "command": cmd}]}],  # 3c-1b: a step finished
                          "PostToolUseFailure": [{"matcher": TERM_TOOLS, "hooks": [{"type": "command", "command": cmd}]}]},  # 3c-1b: it failed
                "enabledMcpjsonServers": ["hq"]}
    servers = {"mcpServers": {"hq": HQ_ENTRY}}
    for d in load_domains():
        if not load_agents(d):
            continue
        for f, want in ((d["folder"] / HOOK_FILE, settings), (d["folder"] / MCP_FILE, servers)):
            text = json.dumps(want, indent=2) + "\n"
            if not f.exists() or f.read_text(encoding="utf-8") != text:
                f.parent.mkdir(exist_ok=True)
                f.write_text(text, encoding="utf-8")
