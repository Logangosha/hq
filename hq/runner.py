"""The runner, for skills so far. A skill never touches data: it returns actions, and HQ checks and does them.
A model skill is a short Claude Code run with no tools; it replies in the same shape (see ask_model).

A script skill is `run.py` in the skill's folder. It reads JSON on stdin:
    {"inputs": {...}, "sources": {"<name>": <contents>}}   (only the sources it may read)
and prints JSON on stdout, one of:
    {"errors": {"<input>": "<message>"}}                    (nothing is written; the form shows them)
    {"actions": [{"add_row": {"source": "<name>", "row": {...}}}], "summary": "<one line>"}
A memory source (step 23b, hq/memory.py) is never handed over whole: HQ searches it from the run's inputs and hands over
    {"rows": [...]} (only the matches); writes to it are memory actions: {"memory": {"source": "<name>", "do": "add", ...}}.
An action can also be an act on a source (step 14b): {"act": {"source": "<name>", "act": "send", "row": {...}}}.
HQ does it only when a step gate OK'd in the same run covers it, or the agent that started the run pre-approved it;
otherwise the run waits at the act's action gate (Ready for you) until you choose. On a local source, an act adds its
row to the source's file (sample: sending puts the email in the outbox); on HQ's definitions (step 17) it writes the
draft's files (hq/drafts.py).
Before HQ does an act it marks the run "acting" (step 15b): a restart that finds the mark doesn't do it again; the run
waits on a Stopped page instead, since the act may already have happened. A run waiting at an action gate saves what it
will do, so after a restart it waits there as it was."""
import json
import os
import subprocess
import sys
import threading
import time
from datetime import date
from pathlib import Path

from hq import memory
from hq.checks import act_pairs, acts_of, checks_now
from hq.domains import ROOT, front_matter, load_domains
from hq.parts import is_definitions, source_path
from hq.record import add_current, end_current, get_current, reserve_id, update_current, write_run


class Refused(Exception):
    """The run can't start or can't finish: the reason is recorded (args: reason, run id) and shown."""


class StoppedRun(Exception):
    """You pressed Stop while this was working: it was cut off and nothing was written."""


class Ctl:
    """A run's controls, shared with whatever is working for it: Stop sets stopped and ends the process it's waiting on."""

    def __init__(self):
        self.stopped = False
        self.pause = False
        self.proc = None

    def stop(self):
        self.stopped = True
        if self.proc is not None:
            kill_tree(self.proc)


def kill_tree(p: subprocess.Popen) -> None:
    """End a run's process and everything it started (v1-tests: the test run under run.py, owner 2026-11-24)."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, creationflags=NO_WINDOW)
    try:
        p.kill()
    except OSError:
        pass


NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # HQ runs with no window (pythonw): its runs get none either


def run_proc(cmd: list, text_in: str, timeout: int, ctl: Ctl | None = None, **kw) -> subprocess.CompletedProcess:
    """subprocess.run, but Stop can end it: the process is kept on the run's controls while it works."""
    if ctl is not None and ctl.stopped:
        raise StoppedRun()
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, encoding="utf-8", creationflags=NO_WINDOW, **kw)
    if ctl is not None:
        ctl.proc = p
    try:
        out, err = p.communicate(text_in, timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_tree(p)
        p.communicate()
        raise
    finally:
        if ctl is not None:
            ctl.proc = None
    if ctl is not None and ctl.stopped:
        raise StoppedRun()
    return subprocess.CompletedProcess(cmd, p.returncode, out, err)


GATES: dict[int, dict] = {}  # skill runs waiting at an action gate: run id -> {"event", "decision"}


def gates_of(domain: dict) -> list[dict]:
    listed = front_matter(domain["folder"] / "domain.md").get("gates") or []
    return [g | {"name": n} for n in listed if (g := front_matter(domain["folder"] / "gates" / f"{n}.md"))]


def action_gate(domain: dict, sname: str, act: str) -> dict | None:
    """The action gate that names this act on this source (C6), if there is one."""
    for g in gates_of(domain):
        for u in g.get("used_by") or [] if g.get("type") == "action" else []:
            s = u.get("source") if isinstance(u, dict) else None
            if isinstance(s, dict) and s.get("name") in (sname, f"{domain['name']}/{sname}") and str(s.get("act")) == act:
                return g
    return None


def covered_by(parent: int | None, domain: dict, sname: str, act: str) -> str | None:
    """No double asks: a step gate you OK'd earlier in the same workflow run whose `covers` names this act."""
    run = get_current(parent) if parent is not None else None
    if not run:
        return None
    home = next((d for d in load_domains() if d["name"] == run["domain"]), None)
    if home is None:
        return None
    names = {f"{domain['name']}/{sname}"} | ({sname} if home["name"] == domain["name"] else set())
    last = {t["who"]: t for t in ((run.get("saved") or {}).get("taken") or []) if t.get("kind") == "gate"}
    for gname, t in last.items():
        g = next((g for g in gates_of(home) if g["name"] == gname), None)
        if t.get("outcome") == "ok" and g and any(a == act and ref in names for ref, a in act_pairs(g.get("covers"))):
            return f"your OK at {gname} (run #{parent}) covers {domain['name']}/{sname}: {act}"
    return None


def who(domain: dict, started_by: str) -> str:
    """agent:part-manager, started in its own domain, as agent:hq/part-manager (the way a job card names it)."""
    return f"agent:{domain['name']}/{started_by[6:]}" if started_by.startswith("agent:") and "/" not in started_by else started_by


def job_covered(started_by: str, session: str | None, a: dict) -> str | None:
    """One OK, not a chain (owner, 2026-12-07): a part change (change or add, never remove) the agent sends while a job
    you said Yes to holds every file it writes."""
    if a["source"] != "definitions" or a["act"] not in ("change", "add") or not started_by.startswith("agent:") or not session:
        return None
    from hq.drafts import DraftError, parse, target
    from hq.terminal import job_did, job_for
    try:
        files = parse(str((a.get("row") or {}).get("files") or ""))
    except DraftError:
        return None
    paths = [target(f) for f in files]
    g = None if any(f["remove"] for f in files) else job_for(session, started_by[6:], paths)
    if not g:
        return None
    job_did(g, "part change", paths)
    return f"your Yes on job card #{g['id']} covers it"


def pre_approved(domain: dict, started_by: str, sname: str, act: str, row: dict) -> str | None:
    """The agent that started the run pre-approved this act for this case: every field it names has one of its values."""
    if not started_by.startswith("agent:"):
        return None
    from hq.parts import load_agents
    dom_name, _, aname = started_by[6:].rpartition("/")
    home = next((d for d in load_domains() if d["name"] == (dom_name or domain["name"])), None)
    agent = next((a for a in load_agents(home) if a["name"] == aname), None) if home else None
    block = (agent or {}).get("pre_approved") or {}
    mine = block.get(f"{domain['name']}/{sname}") or (block.get(sname) if home and home["name"] == domain["name"] else None) or {}
    rule = mine.get(act, False) if isinstance(mine, dict) else False
    if rule is False:
        return None
    rule = rule or {}
    as_list = lambda v: v if isinstance(v, list) else [v]
    if all(str(row.get(f, "")).strip().lower() in [str(v).strip().lower() for v in as_list(vals)] for f, vals in rule.items()):
        case = " · ".join(f"{f} {', '.join(map(str, as_list(v)))}" for f, v in rule.items())
        return f"{aname}'s pre-approval: {domain['name']}/{sname}: {act}" + (f" ({case})" if case else "")
    return None


def decide_act(rid: int, choice: str, comment: str) -> bool:
    """Your choice at the action gate a skill run waits at. False if it isn't waiting any more."""
    w = GATES.get(rid)
    if w is None or w["event"].is_set():
        return False
    w["decision"] = (choice, comment)
    w["event"].set()
    return True


def wait_at_gate(rid: int, gate: dict, a: dict, ctl: Ctl | None, plan: dict, since: float | None = None) -> tuple[str, str]:
    """The run sits in Ready for you as waiting at the gate, showing the act's row, until you choose (or Stop).
    plan: everything it will do once you OK it, so it can wait here again after a restart."""
    GATES[rid] = {"event": threading.Event(), "decision": None}
    update_current(rid, state="waiting", step=gate["name"],
                   saved={"since": since or time.time(), "gate": gate["name"], "source": a["source"], "act": a["act"],
                          "show": a["row"], "plan": plan})
    try:
        while not GATES[rid]["event"].wait(0.5):
            if ctl is not None and ctl.stopped:
                raise StoppedRun()
        update_current(rid, state="running")
        return GATES[rid]["decision"]
    finally:
        GATES.pop(rid, None)


def check_inputs(skill: dict, raw: dict) -> tuple[dict, dict]:
    """Form values → typed inputs, plus an error per input that breaks its kind (required, number, date, choice)."""
    values, errors = {}, {}
    for name, spec in (skill.get("inputs") or {}).items():
        spec = spec or {}
        text = (raw.get(name) or "").strip()
        if not text and spec.get("default") is not None:  # left out: its default, as the form fills it in (step 22b)
            text = date.today().isoformat() if spec["default"] == "today" else str(spec["default"])
        if not text:
            if not spec.get("optional"):
                errors[name] = "needed"
            values[name] = None
            continue
        kind = spec.get("kind", "text")
        if kind == "number":
            try:
                n = float(text)
                values[name] = int(n) if n.is_integer() else n
            except ValueError:
                errors[name] = "must be a number"
        elif kind == "date":
            try:
                values[name] = date.fromisoformat(text).isoformat()
            except ValueError:
                errors[name] = "must be a date"
        elif kind == "pick-one":  # any case, kept as the skill spells it ("task" → "Task"); a miss names the choices
            options = [str(o) for o in spec.get("options") or []]
            match = next((o for o in options if o.lower() == text.lower()), None)
            if match is None:
                errors[name] = "pick one of: " + ", ".join(options)
            values[name] = match or text
        else:
            values[name] = text
    return values, errors


def levels_on(part: dict, domain: str, source: str) -> list[str]:
    data = part.get("data") or {}
    return data.get(f"{domain}/{source}") or data.get(source) or []


def parse_tokens(v) -> int | None:
    """50k → 50000, 1M → 1000000, 2000 → 2000."""
    if v is None:
        return None
    s = str(v).strip().lower().replace(",", "")
    mult = {"k": 1_000, "m": 1_000_000}.get(s[-1:], 1)
    try:
        return int(float(s.rstrip("km")) * mult)
    except ValueError:
        return None


def readable_sources(domain: dict, skill: dict, sources: dict, values: dict | None = None) -> dict:
    """What a skill may read, handed to it whole: JSON sources as data, other files as text. A memory source: only the
    rows HQ's search finds for the run's inputs."""
    out = {}
    # Another domain's memory, read only (2a). A section name is a domain's own (general's people, us's alison), so across
    # domains the search goes by words only; a subject with no words reads only this domain's section (owner, 2026-11-13:
    # *wife Alison* in people missed us › alison).
    across = {k: v for k, v in (values or {}).items() if k != "subject"}
    for ref, (dom, src) in other_memories(domain, skill).items():
        if (values or {}).get("subject") and not (values or {}).get("words") and not (values or {}).get("key") and not (values or {}).get("id") and not (values or {}).get("open"):
            out[ref] = {"rows": []}
            continue
        out[ref] = {"rows": [r | {"domain": dom["name"]} for r in memory.search(memory.memory_path(dom, src), across)]}
    for sname, src in sources.items():
        if memory.is_memory(src):
            if "read" in levels_on(skill, domain["name"], sname):
                out[sname] = {"rows": memory.search(memory.memory_path(domain, src), values or {})}
            continue
        where = src.get("where") if isinstance(src.get("where"), dict) else {}
        if where.get("connector"):  # behind a connector that hands over accounts (plaid, kraken): asked now
            from hq.connectors import live_rows, load_connectors
            conn = next((k for k in load_connectors() if k["name"] == where["connector"]
                         and (k.get("link") or k.get("rows"))), None)
            if conn and "read" in levels_on(skill, domain["name"], sname):
                try:
                    out[sname] = live_rows(conn)
                except RuntimeError as e:
                    out[sname] = {"error": str(e)}
            continue
        from hq.parts import read_web, web_url
        if web_url(src):  # a web page (12c-6): read now, as HQ; what went wrong goes to the skill as an error
            if "read" in levels_on(skill, domain["name"], sname):
                try:
                    out[sname] = read_web(web_url(src))
                except RuntimeError as e:
                    out[sname] = {"error": str(e)}
            continue
        path = source_path(domain, src)
        if "read" in levels_on(skill, domain["name"], sname) and path and path.is_file():
            text = path.read_text(encoding="utf-8")
            out[sname] = json.loads(text) if path.suffix == ".json" else text
    return out


def other_memories(domain: dict, skill: dict) -> dict:
    """Other domains' memory sources this skill's data line lets it read: {"<domain>/<source>": (that domain, source)}."""
    from hq.parts import load_sources
    out = {}
    for ref, levels in (skill.get("data") or {}).items():
        dname, _, sname = str(ref).rpartition("/")
        if not dname or dname == domain["name"] or "read" not in (levels or []):
            continue
        dom = next((d for d in load_domains() if d["name"] == dname), None)
        src = next((s for s in load_sources(dom) if s["name"] == sname), None) if dom else None
        if src and memory.is_memory(src):
            out[ref] = (dom, src)
    return out


def clean_env() -> dict:
    """A run starts fresh: no markers from the Claude Code session that may have started HQ."""
    return {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_"))}


def guides_for(skill: dict) -> dict:
    """What guides us, for a script skill whose `guides:` asks for frames (12d-5b-4, owner 2026-11-24: plan lists the big
    goals so advisor knows them): {frame: [{key, title, done, domain}]}, every domain's open lines, read only."""
    want = [f for f in (skill.get("guides") or []) if isinstance(f, str)]
    if not want:
        return {}
    from hq.guides import read_guides
    g = read_guides()
    return {f: [{"key": f"{x['domain']}#{x['id']}", "title": x["title"], "done": x["done"], "domain": x["domain"]}
                for x in g.get(f, [])] for f in want}


def ask_script(script: Path, values: dict, readable: dict, deny, ctl: Ctl | None = None, limit: int = 30, guides: dict | None = None,
               by: dict | None = None) -> dict:
    """limit: seconds it may take (a skill's `timeout:`, e.g. run-tests; else 30). guides: guides_for(skill), when it asks.
    by: who started it, from which session (change-part: a job you said Yes to covers it, 2026-12-07)."""
    got = {"inputs": values, "sources": readable} | ({"guides": guides} if guides else {}) | (by or {})
    try:
        out = run_proc([sys.executable, "-I", "-X", "utf8", str(script)],  # utf8: Windows reads · and é, not cp1252
                       json.dumps(got), limit, ctl, cwd=script.parent)
    except subprocess.TimeoutExpired:
        deny(f"run.py took more than {limit} s")
    try:
        return json.loads(out.stdout)
    except json.JSONDecodeError:
        last = out.stderr.strip().splitlines()[-1] if out.stderr.strip() else ""
        deny(f"run.py didn't reply with JSON{': ' + last if last else ''}")


MODEL_RULES = """You are running one HQ skill, once. You have no tools. Everything you need is below.
Reply with JSON only, no other text:
{"result": "<markdown for the person: start with '## Summary' and one or two plain sentences; then any '## <Heading>' sections, e.g. the draft itself>",
 "actions": [{"add_row": {"source": "<source name>", "row": {<only the fields in that source's shape>}}}]}
Use only the sources listed under "You may write". Leave actions empty if there is nothing to write."""


def ask_model(domain: dict, skill: dict, values: dict, readable: dict, sources: dict, deny, ctl: Ctl | None = None) -> tuple[dict, dict]:
    """A model skill: a short Claude Code run with no tools. Returns (reply, cost)."""
    writable = {s: (src.get("shape") or {}) for s, src in sources.items() if "write" in levels_on(skill, domain["name"], s)}
    body = (domain["folder"] / ".claude" / "skills" / skill["name"] / "SKILL.md").read_text(encoding="utf-8").split("---", 2)[2]
    system = f"{MODEL_RULES}\n\n# The skill: {skill['name']}\n{skill.get('description', '')}\n{body.strip()}"
    prompt = json.dumps({"inputs": values, "you may read": readable, "you may write": writable}, ensure_ascii=False, indent=1)
    budget = parse_tokens((skill.get("budget") or {}).get("tokens"))
    guess = (len(system) + len(prompt)) // 4  # about 4 characters a token
    if budget is not None and guess > budget:
        deny(f"over its {skill['budget']['tokens']}-token budget before it starts (the prompt alone is about {guess:,} tokens)")
    workdir = ROOT / "data" / "runs"  # outside every domain, so no CLAUDE.md or project settings load
    workdir.mkdir(parents=True, exist_ok=True)
    cmd = ["claude", "-p", "--model", str(skill.get("model", "sonnet")), "--tools", "", "--strict-mcp-config",
           "--disable-slash-commands", "--no-session-persistence", "--output-format", "json", "--system-prompt", system]
    try:
        from hq.access import agent_env
        out = run_proc(cmd, prompt, 300, ctl, cwd=workdir, env=agent_env(None))
    except FileNotFoundError:
        deny("Claude Code isn't installed on this PC (no claude command)")
    except subprocess.TimeoutExpired:
        deny("the model took more than 5 minutes")
    try:
        res = json.loads(out.stdout)
    except json.JSONDecodeError:
        deny(f"Claude Code didn't reply: {(out.stderr or out.stdout).strip()[:200]}")
    if res.get("is_error"):
        msg = res.get("result") or "unknown error"
        if "authenticate" in msg.lower() or "oauth" in msg.lower():
            msg = f"Claude Code couldn't sign in ({msg}). Open a terminal, run claude, then /login"
        deny(msg)
    u = res.get("usage") or {}
    used = sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"))
    cost = {"tokens": used, "budget": budget, "model": skill.get("model")}
    text = (res.get("result") or "").strip()
    if text.startswith("```"):
        text = text.strip("`").split("\n", 1)[1] if "\n" in text else text
    bare = text.lstrip().startswith("## Summary")  # the result alone, not wrapped in JSON (2026-11-23: Suzy's week)
    try:
        reply = json.loads(text[text.index("{"):text.rindex("}") + 1])
        if bare and not (isinstance(reply, dict) and "result" in reply):
            raise ValueError
    except ValueError:
        if not bare:
            deny("the model didn't reply in HQ's format")
        reply = {"result": text, "actions": []}
    if budget is not None and used > budget:
        reply["over_budget"] = True
    return reply, cost


def last_refresh(domain: str, skill: str, before: float | None = None) -> dict | None:
    """The last run of a `fresh` skill (update-accounts) that really asked, before a time (else now): done, not an
    *Up to date* skip. A stopped or refused one counts too, so a view can say the refresh failed."""
    from hq.record import runs_for
    for r in runs_for(domain):
        if r["what"] == skill and r["kind"] == "skill" and (before is None or r["started"] < before)                 and not str(r.get("outcome") or "").startswith("Up to date:") and r.get("state") in ("done", "stopped"):
            return r
    return None


BACKGROUND_MAX = 3600  # a background skill (no one waits on it: v1-tests) may take an hour (owner, 2026-11-24); others 30 min


def run_skill(domain: dict, skill: dict, values: dict, started_by: str = "human", rid: int | None = None,
              parent: int | None = None, ctl: Ctl | None = None, session: str | None = None) -> tuple[int | None, dict]:
    """Run a script or model skill. Returns (run id, form errors). Errors in the inputs: no run, nothing written.
    rid: the ID reserved when it started in the background (hq/live.py); the record keeps it.
    parent: the workflow run it's a step of; ctl: that run's controls (Stop cuts it off, recorded as stopped).
    session: the Claude Code session whose agent started it, so your choice at its gate reaches that session (step 18a)."""
    from hq.parts import load_sources
    name = skill["name"]
    started = time.time()
    record = dict(domain=domain["name"], kind="skill", what=name, started_by=started_by, input=values, started=started)
    if rid is not None:
        record["id"] = rid
    if parent is not None:
        record["parent"] = parent
    cost = None

    def deny(reason):
        rid = write_run(**record, title=f"{name}: denied", did=[], outcome=f"denied: {reason}", state="stopped", cost=cost)
        raise Refused(reason, rid)

    broken = [f for f in checks_now() if f["domain"] == domain["name"] and f["part"] == name]
    if broken:
        deny(f"{name} has a failed check: {broken[0]['what']}")
    if skill.get("fresh") and values.get("now") != "yes":  # Fresh data first (owner, 2026-10-31): a refresh less than
        last = last_refresh(domain["name"], name)          # `fresh` minutes ago is still good; nothing is asked again
        if last and last["state"] == "done" and started - last["started"] < int(skill["fresh"]) * 60:
            ago = max(1, round((started - last["started"]) / 60))
            said = f"Up to date: refreshed {time.strftime('%I:%M %p', time.localtime(last['started'])).lstrip('0')}, {ago} min ago (run #{last['id']}); nothing asked again"
            return write_run(**record, title=said.split(";")[0], did=[], outcome=said, state="done", cost=None), {}
    sources = {s["name"]: s for s in load_sources(domain)}
    readable = readable_sources(domain, skill, sources, values)
    try:
        if skill.get("steps") == "model":
            reply, cost = ask_model(domain, skill, values, readable, sources, deny, ctl)
            if reply.get("over_budget"):
                deny(f"used {cost['tokens']:,} tokens, over its {skill['budget']['tokens']} budget; nothing was written")
        else:
            script = domain["folder"] / ".claude" / "skills" / name / "run.py"
            if not script.exists():
                deny(f"{name} has no run.py")
            reply = ask_script(script, values, readable, deny, ctl, min(int(skill.get("timeout") or 30), BACKGROUND_MAX if skill.get("background") else 1800),
                               guides_for(skill), {"session": session, "by": who(domain, started_by)} if session else None)
    except StoppedRun:
        write_run(**record, title=f"{name}: stopped", did=[], outcome="denied: stopped by you; nothing was written",
                  state="stopped", cost=cost)
        raise
    if reply.get("errors"):
        return None, reply["errors"]

    # Check every action before doing any: all or nothing.
    planned, acts, mem, made = [], [], [], []
    for action in reply.get("actions") or []:
        if "made" in action:  # 3d: a file to show the person, only from a visuals toolkit skill (hq/made.py)
            if not str(skill.get("from") or "").startswith("visuals/"):
                deny(f"{name} made a file, but only the visuals toolkit's skills make files")
            from hq import made as made_files
            made.append(made_files.check(action.get("made"), name, deny))
            continue
        if "memory" in action:
            m = action.get("memory") or {}
            sname = m.get("source")
            src, home = sources.get(sname), domain
            if src is None and sname in (others := other_memories(domain, skill)):
                home, src = others[sname]  # another domain's memory: its data line gives only read, so only bump (C5)
            if src is None or not memory.is_memory(src):
                deny(f"{name} sent a memory action to {sname}, which isn't a memory source in {domain['name']}")
            need = memory.NEEDS.get(m.get("do"), "write")
            if need not in levels_on(skill, domain["name"], sname):
                deny(f"{name} may not {m.get('do')} in {sname}: its data line doesn't give it {need}")
            mem.append(memory.check(m, name, sname, deny) | {"path": str(memory.memory_path(home, src))})
            continue
        if "act" in action:
            acts.append(plan_act(domain, skill, sources, action.get("act") or {}, deny))
            continue
        add = action.get("add_row")
        if not add:
            deny(f"{name} asked for {list(action)}, which HQ doesn't do yet")
        sname, row = add.get("source"), add.get("row") or {}
        src = sources.get(sname)
        if src is None:
            deny(f"{name} wrote to {sname}, which isn't a source in {domain['name']}")
        if "write" not in levels_on(skill, domain["name"], sname):
            deny(f"{name} may not write to {sname}: its data line doesn't give it write")
        fields = (src.get("shape") or {}).get("row") if isinstance(src.get("shape"), dict) else None
        extra = [k for k in row if fields is not None and k not in fields]
        if extra:
            deny(f"{', '.join(extra)} isn't in {sname}'s shape ({', '.join(fields)})")
        path = source_path(domain, src)
        if path is None or path.suffix != ".json":
            deny(f"{sname} isn't a local JSON source; HQ can only add rows to those so far")
        planned.append((sname, path, {k: row.get(k) for k in fields} if fields else row))

    plan = {"planned": [[sname, row] for sname, _, row in planned], "memory": mem,
            "acts": [{"source": a["source"], "act": a["act"], "row": a["row"], "gate": a["gate"]["name"]} for a in acts],
            "result": reply.get("result"), "summary": reply.get("summary"), "cost": cost, "session": session,
            "review": bool(reply.get("review")), "made": made}
    return settle(domain, name, record, plan, rid, parent, started_by, values, ctl)


def settle(domain: dict, name: str, record: dict, plan: dict, rid: int | None, parent: int | None, started_by: str,
           values: dict, ctl: Ctl | None, since: float | None = None) -> tuple[int | None, dict]:
    """From a checked plan to done: every act gets its OK (covered by a step gate in the run, pre-approved by the agent,
    or decided by you now), then HQ does every action and records the run. Also where a run waiting at an action gate
    picks up after a restart (since: when it first waited)."""
    from hq.parts import load_sources
    cost = plan.get("cost")
    own = False  # a workflow's skill step has no current-run row of its own: it gets one while it waits
    try:
        for a in plan["acts"]:
            if a.get("allowed_by"):
                continue
            if os.environ.get("HQ_TRIAL"):  # a try (hq/trial.py): no one is asked and the act isn't done
                a["allowed_by"], a["trial"] = "nothing: a try never acts", True
                continue
            a["allowed_by"] = (covered_by(parent, domain, a["source"], a["act"]) or pre_approved(domain, started_by, a["source"], a["act"], a["row"])
                               or job_covered(who(domain, started_by), plan.get("session"), a))
            if a["allowed_by"]:
                continue
            if rid is None:
                rid, own = reserve_id(), True
                record["id"] = rid
                lead = first_line(values)
                add_current(id=rid, domain=domain["name"], kind="skill", what=name, title=f"{name} · {lead}" if lead else name,
                            started_by=started_by, input=values, state="running", started=record["started"])
            gate = next((g for g in gates_of(domain) if g["name"] == a["gate"]), {"name": a["gate"]})
            choice, comment = wait_at_gate(rid, gate, a, ctl, plan | {"parent": parent}, since)
            since = None
            said = f": {comment}" if comment else ""
            if choice == "change" and gate["name"] == "small-change":  # HQ has the change made, not your session (18b)
                if own:
                    end_current(rid)
                    own = False
                return revise_small(domain, name, record, values, comment, rid, started_by, plan, ctl, cost)
            if choice != "ok":
                said = f"you chose {choice.capitalize()} at {gate['name']}{said}"
                write_run(**record, title=f"{name}: {said}"[:90],
                          did=[{"act": a["act"], "source": a["source"], "decided": choice, "by": "you", "comment": comment,
                                "gate": gate["name"], "session": plan.get("session")}],
                          outcome=f"denied: {said}; {a['act']} didn't happen and nothing was written",
                          state="stopped", cost=cost)
                return rid, {}
            a["allowed_by"] = f"your OK at {gate['name']}" + (f" ({comment})" if comment else "")
            a["decided"] = True
    except StoppedRun:
        write_run(**record, title=f"{name}: stopped", did=[], outcome="denied: stopped by you; nothing was written",
                  state="stopped", cost=cost)
        raise
    finally:
        if own:
            end_current(rid)

    sources = {s["name"]: s for s in load_sources(domain)}
    if plan["acts"]:  # mark it first: a restart from here on asks you rather than doing the act again
        a = plan["acts"][0]
        mark = rid if rid is not None and get_current(rid) else parent
        if mark is not None:
            update_current(mark, saved=((get_current(mark) or {}).get("saved") or {}) | {"acting": {
                "act": a["act"], "source": f"{domain['name']}/{a['source']}", "case": act_case(a["row"])}})
        slow = os.environ.get("HQ_TEST_SLOW_ACT")  # test only (T20): seconds an act takes, so HQ can be restarted mid-act
        if slow:
            time.sleep(float(slow))
    for sname, row in plan["planned"] + [[a["source"], a["row"]] for a in plan["acts"] if not a.get("trial")]:
        if is_definitions(sources[sname]):  # a definition change you OK'd (step 17): HQ writes the draft's files
            from hq.drafts import write
            write(row.get("files") or "")
            continue
        add_row(source_path(domain, sources[sname]), row)
    did = [{"add_row": sname, "row": row, "allowed_by": f"{name}'s data line: {domain['name']}/{sname}: write"}
           for sname, row in plan["planned"]]
    for m in plan.get("memory") or []:
        done = memory.do(Path(m["path"]), m)
        ref = m["source"] if "/" in m["source"] else f"{domain['name']}/{m['source']}"
        did.append(done | {"source": m["source"], "allowed_by": f"{name}'s data line: {ref}: {memory.NEEDS[m['do']]}"})
    did += [{"act": a["act"], "source": a["source"], "row": a["row"], "allowed_by": a["allowed_by"]}
            | ({"decided": "ok", "by": "you", "gate": a["gate"], "session": plan.get("session")} if a.get("decided") else {}) for a in plan["acts"]]
    if plan.get("made"):  # 3d: the files it made, in <domain>/made/<run>/, each a file block in the chat
        from hq import made as made_files
        if rid is None:
            rid = reserve_id()
            record["id"] = rid
        did += [{"made": f["name"], "kind": f["kind"], "note": f["note"], "size": f["size"], "where": f"made/{rid}/{f['name']}"}
                for f in made_files.write(domain, rid, plan["made"], plan.get("session") or "")]
    result = plan.get("result")
    summary = plan.get("summary") or summary_of(result) or f"{name} done"
    rid = write_run(**record, title=summary, did=did, outcome=summary, state="done", result=result, cost=cost,
                    **({"look": "waiting"} if plan.get("review") else {}))  # you look at it, then OK (23b slice 11)
    return rid, {}


# One writer at a time (owner, 2026-11-21: two chats ran update-accounts at once; both wrote transactions.json together
# and left the end of one on the other, so every finance skill failed). Skills run in HQ's own threads, so a lock keeps
# each read-add-write whole; the new file goes in whole too (a temp file, then swapped in), never half-written.
ROWS_LOCK = threading.Lock()


def add_row(path: Path, row: dict) -> None:
    with ROWS_LOCK:
        rows = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        rows.append(row)
        tmp = path.with_name(path.name + ".writing")
        tmp.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, path)


REVISE = """The person asked for this change to HQ's parts: {change}
You sent this draft, and at small-change they chose Change, with this comment: {comment}
{problem}Make the change they ask, keeping it small: only wording, a personality, a number or the model (nothing about
what a part can reach, start or accept). Read the files you need. Don't run skills or write anything: HQ checks your
draft and shows it to them again. Reply with JSON only, no other text:
{{"draft": "<the whole draft again, every block, in the same format>", "summary": "<one plain sentence: what you changed>"}}

The draft:
{draft}"""


def revise_small(domain: dict, name: str, record: dict, values: dict, comment: str, rid: int, started_by: str, plan: dict,
                 ctl: Ctl | None, cost) -> tuple[int | None, dict]:
    """Change at small-change (owner, 2026-10-22, step 18b): the run goes back into Running while the agent that sent it
    (part-manager) makes your change, in the background, not in your session. Its new draft is checked again and comes
    back to small-change. Two tries; if neither is small and passes every check, the run ends not done, saying why."""
    from hq.access import agent_env, agent_flags, card, step_tools
    from hq.drafts import DraftError, parse, speed
    from hq.parts import load_agents, load_skills
    agent = next((a for a in load_agents(domain) if f"agent:{a['name']}" == started_by), None)
    skill = next((k for k in load_skills(domain) if k["name"] == name), None)
    problem, draft = "", values.get("draft") or ""
    for _ in range(2):
        if agent is None or skill is None:
            problem = f"{started_by.split(':')[-1]} or {name} no longer exists"
            break
        update_current(rid, state="running", step="revising", saved={"revising": comment})
        prompt = REVISE.format(change=values.get("change") or "", comment=comment, draft=draft,
                               problem=f"Your last try didn't work: {problem}\n" if problem else "")
        c = card(domain, agent)
        cmd = ["claude", "-p", "--agent", agent["name"], "--output-format", "json", *step_tools(c), *agent_flags()]
        if agent.get("model"):
            cmd += ["--model", str(agent["model"])]
        started = time.time()
        try:
            out = run_proc(cmd, prompt, 600, ctl, cwd=domain["folder"], env=agent_env(c))
            res = json.loads(out.stdout)
            text = (res.get("result") or "").strip()
            reply = json.loads(text[text.index("{"):text.rindex("}") + 1])
        except StoppedRun:
            write_run(**record, title=f"{name}: stopped", did=[], outcome="denied: stopped by you; nothing was written",
                      state="stopped", cost=cost)
            raise
        except (FileNotFoundError, ValueError) as e:
            problem = f"{agent['name']} didn't reply in HQ's format ({type(e).__name__})"
            continue
        u = res.get("usage") or {}
        used = sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"))
        summary = str(reply.get("summary") or "made your change")
        write_run(domain=domain["name"], kind="agent", what=agent["name"], title=summary[:90], started_by="rule:small-change",
                  parent=rid, input={"comment": comment}, did=[], outcome="done", state="done", started=started,
                  cost={"tokens": used, "model": agent.get("model")}, result=f"## Summary\n{summary}\n")
        draft = str(reply.get("draft") or "")
        try:
            how, why = speed(parse(draft))
        except DraftError as e:
            problem = f"the draft can't be read: {e}"
            continue
        if how != "small":
            problem = f"it's no longer small: {why}"
            continue
        update_current(rid, saved=None)
        new = values | {"draft": draft}
        done, errors = run_skill(domain, skill, new, started_by, rid=rid, session=plan.get("session"))
        if not errors:
            return done, {}
        problem = "; ".join(errors.values())
    why = f"{agent['name'] if agent else 'the agent'} couldn't make your change in two tries ({problem}); nothing was written"
    write_run(**record, title=f"{name}: couldn't make your change"[:90],
              did=[{"act": "change", "source": "definitions", "decided": "change", "by": "you", "comment": comment,
                    "gate": "small-change", "session": plan.get("session"), "failed": why}],
              outcome=f"denied: {why}", state="stopped", cost=cost)
    return rid, {}


def act_case(row) -> str:
    """ (to Dana): the act's first field, so you can tell which one it was."""
    first = next((str(v) for v in (row or {}).values() if v not in (None, "")), "")
    return f" ({next(iter(row))} {first})" if first and len(first) <= 60 else ""


def first_line(values: dict) -> str:
    from hq.live import first_value
    return first_value(values)


def plan_act(domain: dict, skill: dict, sources: dict, act: dict, deny) -> dict:
    """Check an act a skill returned: the source has it, the skill's data line gives it, it has an action gate (C6),
    and its row fits the source's shape. The gate is what it waits at if nothing else allows it."""
    name, sname, verb, row = skill["name"], act.get("source"), str(act.get("act") or ""), act.get("row") or {}
    src = sources.get(sname)
    if src is None:
        deny(f"{name} acted on {sname}, which isn't a source in {domain['name']}")
    if verb not in acts_of(src):
        deny(f"{sname} has no act {verb}")
    if verb not in levels_on(skill, domain["name"], sname):
        deny(f"{name} may not {verb} on {sname}: its data line doesn't give it {verb}")
    gate = action_gate(domain, sname, verb)
    if is_definitions(src) and verb == "change":  # a small change waits at the small-change rule gate (step 18a)
        from hq.drafts import DraftError, parse, speed
        try:
            small = speed(parse(str(row.get("files") or "")))[0] == "small"
        except DraftError:
            small = False
        gate = next((g for g in gates_of(domain) if g["name"] == "small-change"), None) if small else gate
    if gate is None:
        deny(f"{verb} on {sname} has no action gate, so it's refused (C6)")
    fields = (src.get("shape") or {}).get("row") if isinstance(src.get("shape"), dict) else None
    extra = [k for k in row if fields is not None and k not in fields]
    if extra:
        deny(f"{', '.join(extra)} isn't in {sname}'s shape ({', '.join(fields)})")
    path = source_path(domain, src)
    if not is_definitions(src) and (path is None or path.suffix != ".json"):
        deny(f"{sname} isn't a local JSON source; HQ can only act on those so far")
    return {"source": sname, "act": verb, "row": {k: row.get(k) for k in fields} if fields else row, "path": path, "gate": gate}


def summary_of(result: str | None) -> str | None:
    """The first line under ## Summary: the run's one line in History."""
    if not result:
        return None
    lines = result.splitlines()
    for i, line in enumerate(lines):
        if line.strip().lower() == "## summary":
            rest = [l.strip() for l in lines[i + 1:] if l.strip()]
            if rest and not rest[0].startswith("##"):
                first = rest[0]
                return first if len(first) <= 90 else first[:87] + "…"
    return None
