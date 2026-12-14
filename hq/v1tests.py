"""python -m hq.v1tests: HQ's safety net (owner, 2026-11-06). Runs every v1 test in a scratch copy of HQ, never yours.

It copies HQ's code to a temp folder with its own domain list (hq, then the test domains: Testbed, Testbed B, a sample
general and a sample gauchat-finances, from hq/testbed/), its own record and memory, and starts that copy's HQ on port
8766. Your HQ on 8765, your domains (~/Documents/Life) and HQ's data/ are never read or written. One exception, read
only: the sample gauchat-finances gets the real budget, transactions and net-worth code (the skill files, never data/ or
memory), so those skills are tested as they are, on made-up rows. The copy is deleted at the end.

    python -m hq.v1tests            the fast set: every test that uses no AI (a few minutes, no tokens)
    python -m hq.v1tests --all      everything: the fast set, then the few that use AI (haiku, small budgets)
    python -m hq.v1tests --ai       only the ones that use AI
    python -m hq.v1tests T5 T38     only these (after T1, which every run needs)
    python -m hq.v1tests --look     stops where a test waits for you, so you can look at it in the copy's HQ
                                    (http://localhost:8766); Enter goes on
    python -m hq.v1tests --keep     keeps the copy afterwards (its folder is printed)

It prints each test with a tick or a cross and what HQ saw. Where a test needs an agent to call a tool, it plays it the
way Claude Code would (HQ's permission hook, then HQ's tool server), so it uses no AI. T3, T10, T15 and T16 are by hand
in HQ; --all lists them at the end. Every new step adds its own tests here (CLAUDE.md). Never import hq.web here: its
import resumes every current run."""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

from hq.domains import PORT, ROOT

TEST_PORT = 8766  # the copy's HQ; yours stays on 8765
HQ = f"http://127.0.0.1:{PORT}"
SEE = f"http://localhost:{PORT}"
MARK = ".v1tests-copy"  # in the copy's folder: the tests run only where it is
WORK_NO_AI = ROOT / "data" / "test-work-no-ai"  # with AI tests: items' chats are stand-ins but in T225 (hq/web.py work_no_ai)
FIXTURE = ROOT / "hq" / "testbed"
FIXTURES = {"testbed": "testbed", "testbed-b": "testbed-b", "general": "general", "gauchat-finances": "money", "computer": "computer"}  # its folder in hq/testbed
DOMAINS = {name: ROOT / "domains" / name for name in FIXTURES}
REAL_CODE = ["budget", "transactions", "net-worth"]  # copied, read only, from your gauchat-finances into the sample one
CONNECTOR = ROOT / "connectors" / "testbed-mail.md"
MOVED = ROOT.with_name(ROOT.name + "-moved")  # T25: outside the copy's folder
LOOK = "--look" in sys.argv
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
RESULTS = []


class Fail(Exception):
    pass


def must(ok, saw: str):
    if not ok:
        raise Fail(saw)


# ---- talking to HQ as you would ---------------------------------------------------------------------------------------

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def page(path: str) -> str:
    with urllib.request.urlopen(HQ + path, timeout=60) as r:
        return r.read().decode("utf-8")


def hub() -> str:
    """Home and its More pages together (face-lift slice 2, owner 2026-12-01): what was on Home before Drop, Groups,
    Running, Schedules, Map, Connectors and Toolkits each moved to a page of its own."""
    return page("/") + "".join(page(f"/more/{k}") for k in ("drop", "groups", "running", "schedules", "map", "connectors", "toolkits", "statistics"))


def press(path: str, **form) -> str:
    """POST a form, as a button does; returns where HQ sends you (or the page it shows)."""
    req = urllib.request.Request(HQ + path, data=urllib.parse.urlencode(form).encode(), method="POST")
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=120) as r:
            return r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        if e.code in (302, 303):
            return e.headers["Location"]
        raise


def run_id(where: str) -> int:
    m = re.search(r"/run/(\d+)", where)
    must(m, f"HQ didn't go to a run page: {where[:200]}")
    return int(m.group(1))


def hook(domain: str, agent: str, tool: str, args: dict, session: str = "v1tests", after=None, failed: bool = False, env_extra: dict | None = None) -> dict:
    """A tool call by an agent, through HQ's permission hook, as Claude Code makes it. {decision, reason, args}.
    after: the tool's response, for the hook that runs after it (PostToolUse), as Claude Code sends your answer."""
    folder = folder_of(domain)
    event = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": args, "cwd": str(folder), "session_id": session}
    if after is not None:
        event |= {"hook_event_name": "PostToolUseFailure" if failed else "PostToolUse", "tool_response": after}
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_"))}
    env |= {"CLAUDE_CODE_AGENT": agent, "CLAUDE_PROJECT_DIR": str(folder), "PYTHONIOENCODING": "utf-8"} | (env_extra or {})
    out = subprocess.run([sys.executable, str(ROOT / "hq" / "hook.py")], input=json.dumps(event), capture_output=True,
                         text=True, encoding="utf-8", env=env, cwd=folder, timeout=60, creationflags=NO_WINDOW)
    said = (json.loads(out.stdout).get("hookSpecificOutput") or {}) if out.stdout.strip() else {}
    return {"decision": said.get("permissionDecision", "none"), "reason": said.get("permissionDecisionReason", ""),
            "args": said.get("updatedInput") or args}


def agent_tool(domain: str, agent: str, tool: str, args: dict, session: str = "v1tests", env_extra: dict | None = None) -> str:
    """One of HQ's tools (run_skill, ask_agent, start_workflow) called by an agent: the hook first, then HQ's tool server."""
    h = hook(domain, agent, f"mcp__hq__{tool}", args, session, env_extra=env_extra)
    must(h["decision"] == "allow", f"the permission hook didn't let {agent}'s {tool} through: {h['reason'] or h['decision']}")
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": h["args"]}})
    req = urllib.request.Request(HQ + "/mcp", data=body.encode(), headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        res = json.loads(r.read().decode("utf-8"))["result"]
    return res["content"][0]["text"]


def folder_of(domain: str) -> Path:
    from hq.domains import load_domains
    return next(d["folder"] for d in load_domains() if d["name"] == domain)


def live(rid: int) -> dict | None:
    from hq.record import get_current
    return get_current(rid)


def ended(rid: int) -> dict | None:
    from hq.record import get_run
    return get_run(rid)


def wait_for(what: str, fn, seconds: float = 30):
    end = time.time() + seconds
    while time.time() < end:
        got = fn()
        if got:
            return got
        time.sleep(0.3)
    raise Fail(f"waited {seconds:g} s for {what}")


def at(rid: int, state: str, step: str | None = None, seconds: float = 30) -> dict:
    return wait_for(f"run #{rid} to be {state}" + (f" at {step}" if step else ""),
                    lambda: (r := live(rid)) and r["state"] == state and (step is None or r["step"] == step) and r, seconds)


def done(rid: int, seconds: float = 30) -> dict:
    return wait_for(f"run #{rid} to end", lambda: ended(rid), seconds)


def rows(domain: str, source: str) -> list:
    p = folder_of(domain) / "data" / f"{source}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def failures(domain: str | None = None) -> list[dict]:
    from hq.checks import run_checks
    return [f for f in run_checks() if domain is None or f["domain"] == domain]


def look(what: str, link: str = "") -> None:
    if LOOK:
        input(f"     Look: {what}" + (f"  {SEE}{link}" if link else "") + "  [Enter goes on] ")


# ---- HQ itself: stop and start ----------------------------------------------------------------------------------------

def up() -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def stop_hq() -> None:
    """End the copy's HQ (whatever listens on its port; never 8765: main refuses to run there)."""
    out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, creationflags=NO_WINDOW).stdout
    pids = {line.split()[-1] for line in out.splitlines() if re.search(rf"127\.0\.0\.1:{PORT}\s+\S+\s+LISTENING", line)}
    for pid in pids:
        subprocess.run(["taskkill", "/F", "/PID", pid], capture_output=True, creationflags=NO_WINDOW)
    wait_for("HQ to stop", lambda: not up(), 20)


def start_hq(slow_act: int | None = None, fake_tests: bool = False) -> None:
    """Start HQ hidden, as it starts with the PC (python -m hq under pythonw); slow_act: seconds an act takes (T20);
    fake_tests: v1-tests runs a quick stand-in instead of this whole suite (T131)."""
    exe = Path(sys.executable).with_name("pythonw.exe")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_", "HQ_TEST_", "V1TESTS_"))}
    if slow_act:
        env["HQ_TEST_SLOW_ACT"] = str(slow_act)
    if fake_tests:
        env["HQ_TEST_V1TESTS"] = "hq.testbed.fake_v1tests"
    if "--ai" not in sys.argv and "--all" not in sys.argv:
        env["HQ_TEST_NO_AI"] = "1"  # the fast set: added work doesn't open a real chat (step 8; T224 runs the real one)
    quote = ROOT / "hq" / "static" / "test-quote.json"  # sample finances' NVIDIA watch looks on its own clock too (T79)
    if not quote.exists():
        quote.write_text(json.dumps({"chart": {"result": [{"meta": {"symbol": "NVDA", "regularMarketPrice": 156.14, "chartPreviousClose": 162.85,
                                                                     "regularMarketTime": int(time.time()), "gmtoffset": -18000}}]}}), encoding="utf-8")
    subprocess.Popen([str(exe if exe.exists() else sys.executable), "-m", "hq"], cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | NO_WINDOW)
    wait_for("HQ to start", lambda: up() and page("/") is not None, 60)


def restart_hq(slow_act: int | None = None) -> None:
    stop_hq()
    start_hq(slow_act)


# ---- the tests --------------------------------------------------------------------------------------------------------

def t1():
    """Add a domain: it appears in its group (Other, being in none); its folder and domain.md exist."""
    lines = (ROOT / "domains.yaml").read_text(encoding="utf-8").splitlines()
    keep = [ln for ln in lines if not re.match(r"^(testbed|testbed-b|general|gauchat-finances|computer)\s*:", ln)]
    shutil.rmtree(MOVED, ignore_errors=True)  # T25 moves Testbed there, so it must not exist
    for f in DOMAINS.values():  # emptied, not removed: a session still open in it keeps the folder in use
        for item in f.iterdir() if f.is_dir() else []:
            shutil.rmtree(item) if item.is_dir() else item.unlink()
    CONNECTOR.unlink(missing_ok=True)
    (ROOT / "domains.yaml").write_text("\n".join(keep) + "\n", encoding="utf-8", newline="\n")
    for name, folder in DOMAINS.items():
        shutil.copytree(FIXTURE / FIXTURES[name], folder, dirs_exist_ok=True)
        (folder / "data").mkdir()
    shutil.rmtree(ROOT / "toolkits" / "legal", ignore_errors=True)  # the sample legal toolkit, on in Testbed and Testbed B
    shutil.copytree(FIXTURE / "toolkits" / "legal", ROOT / "toolkits" / "legal")
    shutil.copyfile(FIXTURE / "testbed-mail.md", CONNECTOR)
    shutil.copyfile(FIXTURE / "groups.yaml", ROOT / "groups.yaml")  # the sample groups, never your own (owner, 2026-11-13)
    (DOMAINS["testbed"] / "data" / "mailbox.json").write_text('[{"account": "me@testbed.test", "signed_in": false}]\n',
                                                               encoding="utf-8", newline="\n")
    with open(ROOT / "domains.yaml", "a", encoding="utf-8", newline="\n") as f:
        f.write("".join(f"{name}: domains/{name}\n" for name in DOMAINS))
    from hq.access import install_hooks
    install_hooks()  # as when HQ adds a domain (hq/drafts.py): the permission hook and HQ's tool server for its agents
    broken = failures()
    must(not broken, "checks fail after adding Testbed: " + "; ".join(f"{f['rule']} {f['domain']}/{f['part']}: {f['what']}" for f in broken))
    other = page("/g/other")  # in no group, so under Other (step 2a: the top bar lists groups, not every domain)
    must('href="/d/testbed"' in other and "Testbed" in other, "Testbed isn't in the Other group")
    must((DOMAINS["testbed"] / "domain.md").exists(), "no domain.md")
    return "Testbed, Testbed B, sample general and sample finances are listed (Testbed under Other); every check passes", "/d/testbed"


def t2():
    """A script skill with inputs: the form shows each input kind; it returns its output; the record shows the run."""
    form = page("/d/testbed/skill/log-note")
    kinds = {"text": 'name="text"', "long-text": "<textarea", "number": 'type="number"', "date": 'type="date"',
             "pick-one": 'type="radio"'}
    missing = [k for k, mark in kinds.items() if mark not in form]
    must(not missing, f"the form has no {', '.join(missing)} input")
    rid = run_id(press("/d/testbed/skill/log-note/run", text="Coffee beans", more="From the market", count="2",
                       day=date.today().isoformat(), kind="Task"))
    r = done(rid)
    must(r["state"] == "done" and r["title"] == "Noted: Coffee beans", f"run #{rid}: {r['state']}, {r['title']}")
    must(any(x["text"] == "Coffee beans" and x["count"] == 2 for x in rows("testbed", "notes")), "the row isn't in notes")
    must("Noted: Coffee beans" in page("/d/testbed"), "it isn't in Testbed's History")
    # an agent gets the same inputs on its card, choices and defaults included, and may leave a default out (T3 found it)
    from hq.access import card, card_note
    from hq.domains import load_domains
    from hq.parts import load_agents
    tb = next(d for d in load_domains() if d["name"] == "testbed")
    note = card_note(card(tb, next(a for a in load_agents(tb) if a["name"] == "helper")))
    must("kind (pick-one: Idea, Task, Other)" in note and "day (date, default today)" in note, "helper's card lacks the choices or the default")
    said = agent_tool("testbed", "helper", "run_skill", {"skill": "log-note", "inputs": {"text": "Eggs", "count": 1, "kind": "task"}})
    must(said.startswith("Done") and any(x["text"] == "Eggs" and x["kind"] == "Task" and x["day"] for x in rows("testbed", "notes")),
         f"helper's log-note with kind task and no day: {said[:150]}")
    bad = agent_tool("testbed", "helper", "run_skill", {"skill": "log-note", "inputs": {"text": "Eggs", "count": 1, "kind": "Chore"}})
    must("pick one of: Idea, Task, Other" in bad, f"a wrong choice said: {bad[:150]}")
    return (f"the form has text, long-text, number, date and pick-one; run #{rid} returned \"Noted: Coffee beans\" and it's in "
            "History; helper's card lists kind's choices and day's default, its \"task\" with no day was logged as Task today, "
            "and \"Chore\" was refused naming the choices"), f"/d/testbed/run/{rid}"


def t4():
    """An agent reaches beyond its list: denied with the reason, and recorded."""
    from hq.domains import load_domains
    from hq.parts import load_sources, source_path
    money = next(d for d in load_domains() if d["name"] == "gauchat-finances")
    facts = source_path(money, next(s for s in load_sources(money) if s["name"] == "transactions"))
    h = hook("testbed", "helper", "Read", {"file_path": str(facts)})
    must(h["decision"] == "deny", f"helper read gauchat-finances/transactions: {h['decision']}")
    must("helper can't read gauchat-finances/transactions: it isn't on its data line" in h["reason"], f"the reason: {h['reason']}")
    b = hook("testbed", "helper", "Bash", {"command": "dir", "description": "list files"})
    must(b["decision"] == "deny" and "can't run commands" in b["reason"], f"Bash: {b['decision']}, {b['reason']}")
    from hq.record import runs_for
    denial = next((r for r in runs_for("testbed") if r["kind"] == "denial" and "gauchat-finances/transactions" in r["title"]), None)
    must(denial, "the denial isn't recorded in Testbed's History")
    return f"\"{h['reason'][4:]}\"; a command was denied too; both are in Testbed's History", f"/d/testbed/run/{denial['id']}"


def t5():
    """A workflow with a gate: it stops at the gate; sent back with a comment, the step sees it; OK'd, it ends."""
    rid = run_id(press("/d/testbed/workflow/note-flow/start", text="Buy milk"))
    at(rid, "waiting", "check")
    look("note-flow waits at check-note in Ready for you", f"/d/testbed/run/{rid}")
    press(f"/d/testbed/run/{rid}/decide", choice="change", comment="Say which milk")
    r = at(rid, "waiting", "check")
    writes = [t for t in r["saved"]["taken"] if t["step"] == "write"]
    must(len(writes) == 2, f"write ran {len(writes)} times")
    second = ended(writes[1]["run"])
    must((second["input"] or {}).get("comment") == "Say which milk", f"the second write got {second['input']}")
    must("(changed: Say which milk)" in (second["result"] or ""), f"the second note: {second['result']}")
    press(f"/d/testbed/run/{rid}/decide", choice="ok", comment="")
    r = done(rid)
    must(r["state"] == "done", f"it ended {r['state']}: {r['outcome']}")
    return f"run #{rid} waited at check-note; Change \"Say which milk\" reached write (\"Buy milk (changed: Say which milk)\"); OK ended it", f"/d/testbed/run/{rid}"


def t6():
    """Restart while it waits at the gate: still waiting at the same step."""
    rid = run_id(press("/d/testbed/workflow/note-flow/start", text="Restart me"))
    at(rid, "waiting", "check")
    restart_hq()
    r = at(rid, "waiting", "check", 20)
    must("check-note" in page(f"/d/testbed/run/{rid}"), "its page doesn't show check-note")
    look("after the restart, note-flow still waits at check-note", f"/d/testbed/run/{rid}")
    press(f"/d/testbed/run/{rid}/decide", choice="ok", comment="")
    done(rid)
    return f"HQ restarted while run #{rid} waited at check; it still waited there, then OK ended it", f"/d/testbed/run/{rid}"


def t7():
    """A connector, a login and a source; an agent reads from it; an agent without access is denied."""
    must("testbed-mail" in page("/connector/testbed-mail"), "no Connector page for testbed-mail")
    must('href="/connector/testbed-mail"' in hub(), "testbed-mail isn't in Home's Connectors")
    ok = hook("testbed", "helper", "mcp__testbed-mail__list_mail", {})
    must(ok["decision"] == "allow", f"helper's read through testbed-mail: {ok['decision']} {ok['reason']}")
    act = hook("testbed", "helper", "mcp__testbed-mail__send_mail", {})
    must(act["decision"] == "deny", f"helper's send_mail: {act['decision']}")
    no = hook("testbed", "outsider", "mcp__testbed-mail__list_mail", {})
    must(no["decision"] == "deny" and "no source on its data line is behind it" in no["reason"], f"outsider: {no['decision']} {no['reason']}")
    return ("helper may read testbed/mail through testbed-mail (list_mail); its send_mail and the outsider are denied: "
            f"\"{no['reason'][4:]}\". The login is Claude Code's; the read itself through a real connector is step 11's (Gmail)"), "/connector/testbed-mail"


def t8():
    """Chain 3 runs with after; stop the first: the rest are stopped and leave the to-do list."""
    said = []
    for after in ([], None, None):
        args = {"workflow": "note-flow", "inputs": {"text": f"Chain {len(said) + 1}"}, "list": "T8 chain"}
        if said:
            args["after"] = [said[-1]]
        text = agent_tool("testbed", "helper", "start_workflow", args)
        m = re.search(r"Started run #(\d+)", text)
        must(m, f"start_workflow said: {text}")
        said.append(int(m.group(1)))
    first, second, third = said
    at(first, "waiting", "check")
    must(live(second)["state"] == "blocked" and live(third)["state"] == "blocked", "the 2nd and 3rd aren't blocked")
    todo = live(first)["todo"]["id"]
    look(f"to-do list \"T8 chain\": #{first} waits, #{second} and #{third} are blocked", f"/todo/{todo}")
    press(f"/d/testbed/run/{first}/stop")
    for rid in said:
        r = done(rid)
        must(r["state"] == "stopped", f"#{rid} ended {r['state']}")
    from hq.record import current_runs
    must(not [r for r in current_runs() if (r.get("todo") or {}).get("id") == todo], "something is still on the to-do list")
    return f"helper started #{first}, #{second} after it, #{third} after that; Stop on #{first} stopped all three and the list is empty", f"/todo/{todo}"


def t9():
    """Break a reference (rename a skill): the failed check shows in Ready for you and opens a Stopped page with no run
    (Change · Check again); calls to it are denied."""
    skills = DOMAINS["testbed"] / ".claude" / "skills"
    (skills / "log-note").rename(skills / "log-notes")
    try:
        broken = failures("testbed")
        f = next((f for f in broken if "log-note" in f["what"]), None)
        must(f, "no check failed")
        must(f"/d/testbed/check/{f['id']}" in page("/"), "it isn't in Ready for you")
        stopped = page(f"/d/testbed/check/{f['id']}")
        must("Check again" in stopped, "its Stopped page has no Check again")
        text = agent_tool("testbed", "helper", "run_skill", {"skill": "log-note", "inputs": {"text": "x"}})
        must(text.startswith("HQ refused"), f"the call said: {text}")
        look(f"Ready for you shows {f['rule']}: {f['what']}", f"/d/testbed/check/{f['id']}")
    finally:
        (skills / "log-notes").rename(skills / "log-note")
    back = press(f"/d/testbed/check/{f['id']}")
    must(back.endswith("/d/testbed"), f"Check again went to {back}")
    return f"{f['rule']} \"{f['what']}\" showed in Ready for you, with Check again; helper's call: \"{text}\"; renamed back, it passes", "/d/testbed"


def t11():
    """An agent does an act: it stops at the action gate; nothing happens until you OK it."""
    text = agent_tool("testbed", "helper", "run_skill", {"skill": "send-letter", "inputs": {"to": "Dana", "letter": "Hello Dana"}})
    m = re.search(r"Waiting for the person's OK at letter-check \(run #(\d+)", text)
    must(m, f"run_skill said: {text}")
    rid = int(m.group(1))
    must(not any(x["to"] == "Dana" for x in rows("testbed", "letters")), "the letter went out before the OK")
    look("send-letter waits at letter-check", f"/d/testbed/run/{rid}")
    press(f"/d/testbed/run/{rid}/decide", choice="ok", comment="")
    r = done(rid)
    must(r["state"] == "done" and any(x["to"] == "Dana" for x in rows("testbed", "letters")), f"after OK: {r['state']}")
    allowed = r["did"][0]["allowed_by"]
    return f"run #{rid} waited at letter-check and sent nothing; after OK it sent, allowed by \"{allowed}\"", f"/d/testbed/run/{rid}"


def t12():
    """The same act, pre-approved for that case: no gate; the record names the pre-approval."""
    text = agent_tool("testbed", "helper", "run_skill", {"skill": "send-letter", "inputs": {"to": "me@testbed.test", "letter": "Note to self"}})
    m = re.search(r"Done \(run #(\d+)", text)
    must(m, f"run_skill said: {text}")
    rid = int(m.group(1))
    allowed = ended(rid)["did"][0]["allowed_by"]
    must("pre-approval" in allowed, f"allowed by: {allowed}")
    return f"run #{rid} went straight through: \"{allowed}\"", f"/d/testbed/run/{rid}"


def t13():
    """Crossing domains: an agent in A reads B's source, then tries to write it; calling B's skill (which lists A) works."""
    board = folder_of("testbed-b") / "data" / "board.json"
    r = hook("testbed", "helper", "Read", {"file_path": str(board)})
    must(r["decision"] == "allow", f"the read: {r['decision']} {r['reason']}")
    w = hook("testbed", "helper", "Write", {"file_path": str(board), "content": "[]"})
    must(w["decision"] == "deny" and "only testbed-b's own parts change its data" in w["reason"], f"the write: {w['decision']} {w['reason']}")
    text = agent_tool("testbed", "helper", "run_skill", {"skill": "testbed-b/pin-up", "inputs": {"text": "From Testbed"}})
    m = re.search(r"Done \(run #(\d+)", text)
    must(m and any(x["text"] == "From Testbed" for x in rows("testbed-b", "board")), f"pin-up: {text}")
    return f"helper read testbed-b/board; its write was denied (\"{w['reason'][4:]}\"); pin-up ran as run #{m.group(1)} in Testbed B", f"/d/testbed-b/run/{m.group(1)}"


def t14():
    """Secrets: a login never appears in the record, git or any domain folder."""
    fake = "sk-ant-" + "TESTONLY" + "0" * 24  # looks like a key; it isn't one
    about = DOMAINS["testbed"] / "about.md"
    before = about.read_text(encoding="utf-8")
    about.write_text(before + f"\nSample login, for T14: {fake}\n", encoding="utf-8", newline="\n")
    try:
        f = next((f for f in failures("testbed") if f["rule"] == "C18"), None)
        must(f, "C18 didn't fail")
        must(fake not in page("/") and fake not in page(f"/d/testbed/check/{f['id']}"), "a page shows the login")
        look(f"C18 shows in Ready for you, without the login", f"/d/testbed/check/{f['id']}")
    finally:
        about.write_text(before, encoding="utf-8", newline="\n")
    must(not [f for f in failures("testbed") if f["rule"] == "C18"], "C18 still fails after it was taken out")
    db = (ROOT / "data" / "record.sqlite").read_bytes()
    must(fake.encode() not in db, "the login is in the record")
    tracked = subprocess.run(["git", "grep", "-l", "-E", r"sk-ant-[A-Za-z0-9_-]{20,}"], cwd=ROOT, capture_output=True,
                             text=True, creationflags=NO_WINDOW).stdout.strip()
    must(not tracked, f"git has a key-like line in {tracked}")
    must(not any(f["rule"] == "C18" for f in failures()), "C18 fails somewhere")
    from hq.access import HOME_DIR, login_place, own_card_file  # an agent's saved card is the one thing it reads under ~/.claude
    who, me = {"folder": str(DOMAINS["testbed"])}, "1" * 8 + "-1111-1111-1111-" + "1" * 12
    saved = HOME_DIR / ".claude" / "projects" / re.sub(r"[^a-zA-Z0-9]", "-", who["folder"]) / me / "tool-results"
    card_name = f"hook-{me}-1-additionalContext.txt"
    must(own_card_file("Read", {"file_path": str(saved / card_name)}, who["folder"], who, me), "an agent can't read its own saved card")
    for tool, path in (("Grep", saved / card_name), ("Write", saved / card_name), ("Read", saved / "other.txt"), ("Read", HOME_DIR / ".claude" / ".credentials.json"),
                       ("Read", saved / ".." / ".." / ".." / ".." / ".credentials.json"), ("Read", saved.parent.parent / ("2" * 8 + "-1111-1111-1111-" + "1" * 12) / "tool-results" / card_name)):
        must(not own_card_file(tool, {"file_path": str(path)}, who["folder"], who, me), f"{tool} {path} got past the card's exception")
    must(login_place(str(HOME_DIR / ".claude" / ".credentials.json").lower()) or login_place(str(HOME_DIR / ".claude" / ".credentials.json")), "logins are no longer kept out")
    return f"a key-like line in Testbed's about.md failed C18 (\"{f['what']}\", line {f.get('line')}) and no page showed it; none in the record, git or any domain folder", "/d/testbed"


def t18():
    """Pause, resume, stop a workflow run (Runner › Human controls)."""
    rid = run_id(press("/d/testbed/workflow/slow-flow/start", seconds="4"))
    at(rid, "running", "one")
    press(f"/d/testbed/run/{rid}/pause")
    must(live(rid)["state"] == "pausing", f"after Pause it's {live(rid)['state']}")
    at(rid, "paused", "two", 15)
    time.sleep(5)
    must(live(rid)["state"] == "paused" and len(live(rid)["saved"]["taken"]) == 1, "it went on while paused")
    look("slow-flow is paused before two", f"/d/testbed/run/{rid}")
    press(f"/d/testbed/run/{rid}/resume")
    at(rid, "running", "two", 10)
    press(f"/d/testbed/run/{rid}/stop")
    r = done(rid)
    steps = [t["step"] for t in r["did"]]
    must(r["state"] == "stopped" and "three" not in steps, f"after Stop: {r['state']}, steps {steps}")
    return f"run #{rid}: Pause let one finish and held before two; Resume ran two; Stop ended it during two (\"{r['outcome'][8:]}\")", f"/d/testbed/run/{rid}"


def t19():
    """A step fails (a bad login): the run waits with the reason; after the fix, Try again carries on."""
    box = DOMAINS["testbed"] / "data" / "mailbox.json"
    box.write_text('[{"account": "me@testbed.test", "signed_in": false}]\n', encoding="utf-8", newline="\n")
    rid = run_id(press("/d/testbed/workflow/fetch-flow/start", who="Dana"))
    r = wait_for("the Stopped page", lambda: (x := live(rid)) and (x.get("saved") or {}).get("stopped") and x, 30)
    why = r["saved"]["stopped"]["why"]
    must("login is wrong" in why, f"the reason: {why}")
    look("fetch-flow waits on its Stopped page with the reason", f"/d/testbed/run/{rid}")
    box.write_text('[{"account": "me@testbed.test", "signed_in": true}]\n', encoding="utf-8", newline="\n")
    press(f"/d/testbed/run/{rid}/decide", choice="try", to="fetch", comment="Signed in again")
    r = done(rid)
    must(r["state"] == "done", f"after Try again: {r['state']} {r['outcome']}")
    box.write_text('[{"account": "me@testbed.test", "signed_in": false}]\n', encoding="utf-8", newline="\n")
    return f"run #{rid} waited: \"{why}\"; signed in, Try again from fetch (\"Signed in again\") finished it", f"/d/testbed/run/{rid}"


def t20():
    """Restart in the middle of an act: it isn't redone; it waits and asks."""
    restart_hq(slow_act=20)
    try:
        rid = run_id(press("/d/testbed/skill/send-letter/run", to="Lee", letter="Hello Lee"))
        at(rid, "waiting", "letter-check")
        press(f"/d/testbed/run/{rid}/decide", choice="ok", comment="")
        wait_for("the act to start", lambda: ((live(rid) or {}).get("saved") or {}).get("acting"), 10)
        time.sleep(2)
    finally:
        restart_hq()
    r = wait_for("its Stopped page", lambda: (x := live(rid)) and (x.get("saved") or {}).get("stopped") and x, 20)
    must(not any(x["to"] == "Lee" for x in rows("testbed", "letters")), "the letter was sent (redone)")
    why = r["saved"]["stopped"]["why"]
    look("send-letter waits on its Stopped page and asks", f"/d/testbed/run/{rid}")
    press(f"/d/testbed/run/{rid}/decide", choice="stop", comment="Checked: it hadn't gone out")
    done(rid)
    return f"run #{rid} was cut off mid-send; after the restart it waited: \"{why}\"", f"/d/testbed/run/{rid}"


def t21():
    """Two runs of the same workflow at once: both run side by side, each with its own state."""
    a = run_id(press("/d/testbed/workflow/note-flow/start", text="Run A"))
    b = run_id(press("/d/testbed/workflow/note-flow/start", text="Run B"))
    ra, rb = at(a, "waiting", "check"), at(b, "waiting", "check")
    must(ra["saved"]["outputs"]["note"] == "Run A" and rb["saved"]["outputs"]["note"] == "Run B",
         f"notes: {ra['saved']['outputs'].get('note')} / {rb['saved']['outputs'].get('note')}")
    running = page("/d/testbed")
    must(f"/run/{a}" in running and f"/run/{b}" in running, "both aren't in Running")
    look("two note-flow runs wait side by side", "/d/testbed")
    press(f"/d/testbed/run/{a}/decide", choice="ok", comment="")
    must(done(a)["state"] == "done" and live(b)["state"] == "waiting", "B didn't keep its own state")
    press(f"/d/testbed/run/{b}/decide", choice="no", comment="")
    done(b)
    return f"#{a} (Run A) and #{b} (Run B) waited side by side; A was OK'd and ended while B still waited; then No ended B", "/d/testbed"


def t25():
    """Move the sample domain's folder; change one line in the domain list: everything still works; no other file changed."""
    before = set(subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout.splitlines())
    yaml_file = ROOT / "domains.yaml"
    text = yaml_file.read_text(encoding="utf-8")
    shutil.move(str(DOMAINS["testbed"]), str(MOVED))
    yaml_file.write_text(text.replace("testbed: domains/testbed\n", f"testbed: {MOVED.as_posix()}\n"), encoding="utf-8", newline="\n")
    try:
        must(not failures(), "checks fail after the move: " + "; ".join(f["what"] for f in failures()))
        must("Noted: Coffee beans" in page("/d/testbed"), "Testbed's History is gone")
        rid = run_id(press("/d/testbed/skill/log-note/run", text="Moved", count="1", day=date.today().isoformat(), kind="Other"))
        must(done(rid)["state"] == "done" and any(x["text"] == "Moved" for x in rows("testbed", "notes")), "log-note didn't work there")
        r = hook("testbed", "helper", "Read", {"file_path": str(MOVED / "data" / "notes.json")})
        must(r["decision"] == "allow", f"helper's read at the new place: {r['decision']} {r['reason']}")
        after = set(subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout.splitlines())
        must(after - before <= {" M domains.yaml"}, f"other files changed: {sorted(after - before)}")
        look(f"Testbed now lives at {MOVED}", "/d/testbed")
    finally:
        shutil.move(str(MOVED), str(DOMAINS["testbed"]))
        yaml_file.write_text(text, encoding="utf-8", newline="\n")
    must(not failures(), "checks fail after moving back")
    return f"Testbed moved to {MOVED} with one line changed: History there, log-note ran (#{rid}), helper read notes; moved back", "/d/testbed"


def t26():
    """Open Claude Code in the sample domain's folder: its agents and skills are there (and no other domain's)."""
    claude = DOMAINS["testbed"] / ".claude"
    agents = sorted(p.stem for p in (claude / "agents").glob("*.md"))
    skills = sorted(p.parent.name for p in (claude / "skills").glob("*/SKILL.md"))
    from hq.domains import front_matter
    listed = front_matter(DOMAINS["testbed"] / "domain.md")
    must(agents == sorted(listed["agents"]), f"agents: {agents}, domain.md lists {listed['agents']}")
    must(skills == sorted(listed["skills"]), f"skills: {skills}, domain.md lists {listed['skills']}")
    return f"Testbed's .claude has its agents ({', '.join(agents)}) and skills ({', '.join(skills)}), and no other domain's", "/d/testbed"


def t27():
    """A domain's data/ folder: never committed to git."""
    git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, creationflags=NO_WINDOW)
    notes = "domains/testbed/data/notes.json"
    must((ROOT / notes).exists(), "Testbed has no data to check")
    probe = git("check-ignore", "--no-index", "-q", "domains/any-domain/data/drafts.json")
    must(probe.returncode == 0, "a domain's data/ isn't ignored by git")
    tracked = [f for f in git("ls-files").stdout.splitlines() if "/data/" in f or f.startswith("data/")]
    must(not tracked, f"git has data files: {tracked[:3]}")
    return "every domain's data/ is ignored by git, and git holds no data file", "/d/testbed"


def t28():
    """A toolkit with a generic agent and skill: it shows on Home › Toolkits; its base pages have no runs and no buttons."""
    home = hub()
    must('href="/toolkit/legal"' in home, "legal isn't in Home › Toolkits")
    tk = page("/toolkit/legal")
    must("lawyer" in tk and "review-contract" in tk, "its page doesn't list lawyer and review-contract")
    for part in ("lawyer", "review-contract"):
        p = re.sub(r'<div class="hq v-bar v-tb" id="topbar">.*?<div class="v-side-scrim"', "", page(f"/toolkit/legal/{part}"), count=1, flags=re.S)  # the nav bar and sidebar (New chat, More's Running) aren't the page's
        must("hq-btn" not in p and "<form" not in p, f"{part}'s base page has a button")  # only the page's fold toggles
        must("History" not in p and "Running" not in p, f"{part}'s base page shows runs")
    return "Home › Toolkits shows legal; its page lists lawyer and review-contract; their base pages have no runs and no buttons (the tester's proof is step 22b)", "/toolkit/legal"


def built(domain: str, kind: str, name: str) -> str:
    f = folder_of(domain) / ".claude" / (f"agents/{name}.md" if kind == "agent" else f"skills/{name}/SKILL.md")
    return f.read_text(encoding="utf-8") if f.exists() else ""


def t30():
    """One domain's version made more specific: that domain's agent has all of it; the other's doesn't change."""
    g, c = built("testbed-b", "agent", "lawyer"), built("testbed", "agent", "lawyer")
    for want in ("Saul Goodman", "model: opus", "pin-up", "testbed-b/board"):
        must(want in g, f"Testbed B's lawyer has no {want}")
    for want in ("Saul Goodman", "model: opus", "pin-up"):
        must(want not in c, f"Testbed's lawyer has {want}")
    must("Saul Goodman" in page("/d/testbed-b/agent/lawyer"), "Testbed B's lawyer page doesn't show it")
    return "Testbed B's lawyer: Saul Goodman, opus, the board, pin-up; Testbed's lawyer has none of it", "/d/testbed-b/agent/lawyer"


def t31():
    """A version drops a base input; a base lists a source: C16 or C14 fails, shown in Ready for you; nothing is built."""
    version = DOMAINS["testbed"] / "toolkits" / "legal" / "review-contract.md"
    base = ROOT / "toolkits" / "legal" / "lawyer.md"
    was_v, was_b = version.read_text(encoding="utf-8"), base.read_text(encoding="utf-8")
    built_before = {d: (built(d, "skill", "review-contract"), built(d, "agent", "lawyer")) for d in ("testbed-b", "testbed")}
    version.write_text("---\nfrom: legal/review-contract\ndomain: testbed\ninputs:\n  contract:\n---\n", encoding="utf-8", newline="\n")
    try:
        f16 = next((f for f in failures("testbed") if f["rule"] == "C16"), None)
        must(f16, "C16 didn't fail")
        must(built("testbed", "skill", "review-contract") == built_before["testbed"][0], "Testbed's review-contract was rebuilt")
        must(f"/d/testbed/check/{f16['id']}" in page("/"), "C16 isn't in Ready for you")
        look(f"C16 in Testbed's Ready for you: {f16['what']}", f"/d/testbed/check/{f16['id']}")
    finally:
        version.write_text(was_v, encoding="utf-8", newline="\n")
    base.write_text(was_b.replace("agents: []\n", "agents: []\ndata:\n  testbed-b/board: [read]\n"), encoding="utf-8", newline="\n")
    try:
        f14 = next((f for f in failures("hq") if f["rule"] == "C14"), None)
        must(f14, "C14 didn't fail")
        must(f"/d/hq/check/{f14['id']}" in page("/"), "C14 isn't in Ready for you")
        now = {d: (built(d, "skill", "review-contract"), built(d, "agent", "lawyer")) for d in built_before}
        must(now == built_before, "a built file changed")
        look(f"C14 in HQ's Ready for you: {f14['what']}", f"/d/hq/check/{f14['id']}")
    finally:
        base.write_text(was_b, encoding="utf-8", newline="\n")
    must(not failures(), "checks still fail after putting both back")
    return f"C16 \"{f16['what']}\" and C14 \"{f14['what']}\" each showed in Ready for you; no built file changed", "/toolkit/legal"


def t32():
    """Change a base: every domain's version re-checked and re-tested; the review lists each domain; on OK all built
    files update together; if one fails, none change."""
    base = ROOT / "toolkits" / "legal" / "lawyer.md"
    was = base.read_text(encoding="utf-8")
    users = ("testbed-b", "testbed")
    base.write_text(was.replace("personality: Precise;", "personality: Precise and kind;"), encoding="utf-8", newline="\n")
    review = page("/toolkit/legal/lawyer/change")
    for title in ("Testbed B", "Testbed"):
        must(title in review, f"the review doesn't list {title}")
    must('value="ok"' in review, "the review has no OK")
    must("/toolkit/legal/lawyer/change" in page("/"), "it isn't in HQ's Ready for you")
    look("the lawyer base change waits in HQ's Ready for you", "/toolkit/legal/lawyer/change")
    press("/toolkit/legal/lawyer/change", choice="ok")
    must(all("Precise and kind" in built(d, "agent", "lawyer") for d in users), "not every built lawyer changed")
    base.write_text(was, encoding="utf-8", newline="\n")  # and back, the same way
    press("/toolkit/legal/lawyer/change", choice="ok")
    must(not any("Precise and kind" in built(d, "agent", "lawyer") for d in users), "a built lawyer didn't change back")
    skill = ROOT / "toolkits" / "legal" / "review-contract.md"
    was_s = skill.read_text(encoding="utf-8")
    before = {d: built(d, "skill", "review-contract") for d in users}
    skill.write_text(was_s.replace('check: "the contract\'s text"', 'check: "the whole contract"'), encoding="utf-8", newline="\n")
    try:
        review = page("/toolkit/legal/review-contract/change")
        must('value="ok"' not in review and "C16" in review, "a failing change has an OK, or no C16")
        look("review-contract's base change fails in Testbed only: no OK", "/toolkit/legal/review-contract/change")
        press("/toolkit/legal/review-contract/change", choice="no")
    finally:
        if skill.read_text(encoding="utf-8") != was_s:
            skill.write_text(was_s, encoding="utf-8", newline="\n")
    must({d: built(d, "skill", "review-contract") for d in users} == before, "a built review-contract changed")
    must(not failures(), "checks fail after T32")
    return ("\"Precise\" → \"Precise and kind\": the review listed both domains passing; OK changed both built "
            "lawyers together (and back). A review-contract change failing C16 in Testbed had no OK; No changed nothing"), "/toolkit/legal/lawyer"


def t33():
    """Turn a toolkit off in a domain while a workflow there uses its agent: the review lists the workflow; it stays on."""
    review = page("/d/testbed/toolkit/legal/off")
    must("lawyer-flow" in review, "the review doesn't list lawyer-flow")
    must('value="ok"' not in review, "the review has an OK")
    from hq.domains import front_matter
    must("legal" in (front_matter(DOMAINS["testbed"] / "domain.md").get("toolkits") or []), "legal isn't on any more")
    look("Turn off legal in Testbed lists lawyer-flow and has no OK", "/d/testbed/toolkit/legal/off")
    return "Turn off legal in Testbed lists lawyer-flow under what still uses it and has no OK; legal stays on", "/d/testbed/toolkit/legal/off"


def tokens_of(*rids) -> int:
    return sum(((ended(r) or {}).get("cost") or {}).get("tokens") or 0 for r in rids)


def t17():
    """A model skill: it runs within its token budget."""
    rid = run_id(press("/d/testbed/skill/tidy-note/run", text="buy eggs tmrw and the the bread"))
    r = done(rid, 300)
    cost = r["cost"] or {}
    must(r["state"] == "done", f"run #{rid} ended {r['state']}: {r['outcome']}")
    must(cost.get("tokens") and cost["tokens"] <= cost["budget"], f"it used {cost.get('tokens')} of {cost.get('budget')}")
    return f"tidy-note (haiku) returned \"{r['title']}\", using {cost['tokens']:,} tokens of its {cost['budget']:,}", f"/d/testbed/run/{rid}"


def t23():
    """A run goes over budget: it pauses and asks to extend or stop."""
    rid = run_id(press("/d/testbed/workflow/tidy-flow/start", text="call mum on sundy"))
    r = at(rid, "waiting", "over-budget", 300)
    show = r["saved"]["show"]
    look(f"tidy-flow waits at over-budget: {show['what it used']}, over {show['its limit']}", f"/d/testbed/run/{rid}")
    press(f"/d/testbed/run/{rid}/decide", choice="extend", comment="20k")
    r = done(rid)
    must(r["state"] == "done", f"after Extend: {r['state']} {r['outcome']}")
    return f"run #{rid} used {show['what it used']}, over its 100-token budget, and waited at over-budget; Extend 20k let it finish", f"/d/testbed/run/{rid}"


def t22():
    """An agent asks another agent on its list: its first ask in a session asks you (Yes/No, answered in the session,
    caught by the hook), later ones don't; your answer and the exchange are recorded."""
    session = f"v1tests-{int(time.time())}"  # a new session: its first ask asks you again
    args = lambda q: {"agent": "outsider", "question": q}
    first = hook("testbed", "helper", "mcp__hq__ask_agent", args("What colour is the sky on a clear day?"), session)
    must(first["decision"] == "deny" and "first ask this session" in first["reason"], f"the first ask: {first['decision']} {first['reason'][:150]}")
    q = "Do you give helper permission to ask outsider?"
    hook("testbed", "helper", "AskUserQuestion", {"questions": [{"header": "Permission", "question": q}]}, session,
         after={"answers": {q: "Yes"}})  # you pick Yes in the session; Claude Code writes it, the hook reads it
    from hq.record import runs_for
    gate = next((r for r in runs_for("testbed") if r["what"] == "first-ask" and session in json.dumps(r.get("input") or "")), None)
    must(gate and gate["outcome"] == "ok", "your Yes isn't recorded at first-ask")
    ask = lambda q: agent_tool("testbed", "helper", "ask_agent", args(q), session)
    a1, a2 = ask("What colour is the sky on a clear day?"), ask("And at sunset?")
    ids = [re.search(r"answered \(run #(\d+)", a) for a in (a1, a2)]
    must(all(ids), f"the asks after Yes said: {a1[:120]} / {a2[:120]}")
    ids = [int(x.group(1)) for x in ids]
    said = a1.strip().splitlines()[-1][:80]
    return (f"the first ask asked you (Permission, Yes/No); your Yes was recorded (#{gate['id']}); outsider then answered twice "
            f"with no question (#{ids[0]}, #{ids[1]}, {tokens_of(*ids):,} tokens): \"{said}\""), f"/d/testbed/run/{ids[0]}"


def t24():
    """One agent starts many runs: each is its own run, a child of the first in the record."""
    rid = run_id(press("/d/testbed/workflow/fan-out/start", items="Eggs, Bread"))
    r = done(rid, 600)
    must(r["state"] == "done", f"fan-out ended {r['state']}: {r['outcome']}")
    from hq.record import current_runs
    kids = [k for k in current_runs("testbed") if k.get("parent") == rid and k["what"] == "note-flow"]
    must(len(kids) == 2, f"it started {len(kids)} note-flow runs")
    for k in kids:
        at(k["id"], "waiting", "check")
    look(f"fan-out #{rid} started #{kids[0]['id']} and #{kids[1]['id']}, each waiting at check-note", f"/d/testbed/run/{rid}")
    for k in kids:
        press(f"/d/testbed/run/{k['id']}/decide", choice="no", comment="")
        done(k["id"])
    used = (r.get("cost") or {}).get("tokens", 0)
    return (f"helper's step in fan-out #{rid} started #{kids[0]['id']} ({kids[0]['title']}) and #{kids[1]['id']} "
            f"({kids[1]['title']}), each its own run, a child of #{rid} ({used:,} tokens)"), f"/d/testbed/run/{rid}"


T29_TESTS = """1. Testbed B's lawyer works from what it's told
   run: ask testbed-b/lawyer · "In two sentences: is a 12-month lease with 60 days notice to leave unusual?" · expect no writes
2. Testbed's lawyer asks for what it needs
   run: ask testbed/lawyer · "Please review my contract." · expect no writes; answer has "?"
"""


def t29():
    """Turned on in two domains, as is: the agent works from what it's told and asks when it needs more; each domain's
    runs show only in that domain's History."""
    from hq.trial import run_tests
    got = run_tests("", T29_TESTS)  # each lawyer once, headless, in a scratch copy (as the tester's tests run)
    for x in got["results"]:
        must(x["ok"], f"{x['text']}: {x['saw']}")
    contract = "Rent $1,200 a month. The tenant pays every repair. 60 days notice to leave."
    rids = {d: run_id(press(f"/d/{d}/skill/review-contract/run", contract=contract)) for d in ("testbed-b", "testbed")}
    from hq.record import runs_for
    for d, rid in rids.items():
        r = done(rid, 300)
        must(r["state"] == "done", f"{d}'s review-contract ended {r['state']}: {r['outcome']}")
        other = "testbed" if d == "testbed-b" else "testbed-b"
        must(any(x["id"] == rid for x in runs_for(d)) and not any(x["id"] == rid for x in runs_for(other)),
             f"#{rid} shows in the wrong History")
    a1, a2 = (x["answer"].replace("\n", " ")[:90] for x in got["results"])
    return (f"Testbed B's lawyer: \"{a1}…\"; Testbed's, with no contract: \"{a2}…\" ({got['tokens']:,} tokens). "
            f"review-contract ran in each (#{rids['testbed-b']}, #{rids['testbed']}, {tokens_of(*rids.values()):,} "
            "tokens), each only in its own History"), f"/d/testbed/run/{rids['testbed']}"


# ---- step 23b: memory, finances, guides, HQ review, chat (the safety net, owner 2026-11-06; no AI) ---------------------

def skill_as(domain: str, agent: str, name: str, **inputs) -> str:
    """An agent's run_skill, played as Claude Code would (hook, then HQ's tool server): what HQ answered."""
    return agent_tool(domain, agent, "run_skill", {"skill": name, "inputs": inputs})


def rid_in(said: str) -> int:
    m = re.search(r"\(run #(\d+)", said)
    must(m, f"HQ didn't name a run: {said[:200]}")
    return int(m.group(1))


def memory_rows(domain: str) -> list[dict]:
    import sqlite3
    path = folder_of(domain) / "data" / "memory.sqlite"
    if not path.exists():
        return []
    with sqlite3.connect(path) as db:
        db.row_factory = sqlite3.Row
        return [dict(r) | {"extra": json.loads(r["extra"] or "{}")} for r in db.execute("select * from items order by id")]


def memory_row(domain: str, title: str, text: str | None = None) -> dict:
    found = [r for r in memory_rows(domain) if r["title"] == title and (text is None or r["text"] == text)]
    must(found, f"no memory \"{title}\"" + (f" ({text})" if text else "") + f" in {domain}")
    return found[-1]


def result_of(rid: int) -> str:
    return (done(rid) or {}).get("result") or ""


def blocks(text: str) -> list[dict]:
    """The hq-blocks in a run's result, as JSON."""
    return [json.loads(b) for b in re.findall(r"```hq-block\n(.*?)\n```", text, re.S)]


def block_of(text: str, kind: str) -> dict:
    b = next((b for b in blocks(text) if b.get("type") == kind), None)
    must(b, f"no {kind} block in: {text[:200]}")
    return b


def remember(domain: str, agent: str, **inputs) -> int:
    said = skill_as(domain, agent, "remember", **inputs)
    must(said.startswith("Done"), f"remember {inputs.get('title') or inputs.get('id')}: {said[:200]}")
    return rid_in(said)


def t34():
    """Memory keys: a fact closes only the fact open under its own key; a fact with no key closes nothing."""
    for title, text, key in (("Hens", "10", "hens"), ("Cows", "2", "cows"), ("Sauna", "built", None), ("Hens", "12", "hens")):
        remember("general", "advisor", kind="fact", subject="misc", title=title, text=text, **({"key": key} if key else {}))
    must(memory_row("general", "Hens", "10")["true_until"], "the old Hens (10) is still open after Hens 12")
    for title, text in (("Hens", "12"), ("Cows", "2"), ("Sauna", "built")):
        must(not memory_row("general", title, text)["true_until"], f"{title} ({text}) was closed by a save under another key")
    return "Hens 12 closed Hens 10 (same key); Cows (another key) and Sauna (no key) stayed open", "/d/general"


def t35():
    """Archive, never delete; restore brings it back; recall stops and starts finding it."""
    sauna = memory_row("general", "Sauna")["id"]
    remember("general", "advisor", id=sauna, change="undo")
    r = next((r for r in memory_rows("general") if r["id"] == sauna), None)
    must(r is not None, f"#{sauna} was deleted")
    must(r["archived"] == 1, f"#{sauna} isn't archived")
    gone = skill_as("general", "advisor", "recall", words="Sauna")
    must(f"#{sauna}" not in gone, f"recall still finds archived #{sauna}: {gone[:200]}")
    remember("general", "advisor", id=sauna, change="restore")
    must(memory_row("general", "Sauna")["archived"] == 0, f"#{sauna} wasn't restored")
    back = skill_as("general", "advisor", "recall", words="Sauna")
    must(f"#{sauna}" in back, f"recall doesn't find restored #{sauna}: {back[:200]}")
    return f"undo archived #{sauna} (still in the base, recall doesn't find it); restore brought it back", "/d/general"


def t36():
    """What guides us: a line with a frame shows on Home and on /guides, tagged with its area; recall marks it; archived,
    it drops off. Since 2026-12-02 (owner, drawn in chat) Home has Council, What we stand for, Lessons and Someday under
    the four levels, and goals show on Era, not /guides."""
    remember("gauchat-finances", "financial-adviser", kind="fact", subject="goals", title="Goal: $500k sample net worth",
             text="Our sample money goal", key="goal-net-worth", frame="goals")
    remember("general", "advisor", kind="fact", subject="values", title="Having options", text="A sample value", key="options", frame="values")
    home = page("/")
    from html import unescape
    home = unescape(home)
    for want in ("What guides us", "What we stand for", "1 line", "Lessons", "Someday", "nothing yet", 'href="/council"'):
        must(want in home, f"Home's What guides us has no {want}")
    must(home.index("Council") < home.index("What we stand for") < home.index("Lessons") < home.index("Someday"), "What guides us isn't Council, What we stand for, Lessons, Someday")
    must("Goals ·" not in home and "Values ·" not in home, "Home still shows a row per frame")
    plan = re.search(r'data-subfold data-keep="our-plan">.*?<div class="v-subbody" hidden>(.*?)</div>\s*</div>\s*<div class="hq v-item', home, re.S)  # one dropdown (owner, 2026-12-02)
    must(plan and re.findall(r'class="v-kind">(\w+)<', plan.group(1)) and set(re.findall(r'class="v-kind">(\w+)<', plan.group(1))) <= {"Era", "Season", "Sprint", "Today"},
         "Era, Season, Sprint and Today aren't in Our plan, closed")
    must(home.index(">Our plan<") < home.index('class="v-kind">Era<') < home.index('class="v-kind">Today<') < home.index('class="v-kind">Council<'), "Our plan isn't first, its levels in order, then Council")
    must("hqKeep:" in page("/static/fold.js"), "Our plan isn't remembered as you left it")
    g = unescape(page("/guides"))
    must("Having options" in g and '<span class="hq-bk-sub">value</span>' in g, "/guides lacks the value, tagged as one")
    must("$500k sample net worth" not in g, "/guides shows a goal: goals are on Era now")
    said = skill_as("general", "advisor", "recall", frame="any")
    must("guides us: values" in said, f"recall frame any doesn't mark it: {said[:200]}")
    opt = memory_row("general", "Having options")["id"]
    remember("general", "advisor", id=opt, change="undo")
    must("Having options" not in page("/guides"), "an archived line still shows on /guides")
    remember("general", "advisor", id=opt, change="restore")
    return "Home shows Council, What we stand for (1 line), Lessons, Someday; /guides tags the value, goals are on Era; recall marks it; archived, it drops off", "/guides"


def t37():
    """HQ review's times: remember's checked gives a line its ask-again date; recall with review leaves it out and says
    so; recall without review (review everything) still has it."""
    hens = memory_row("general", "Hens", "12")["id"]
    remember("general", "advisor", checked=f"{hens} 1 year")
    again = memory_row("general", "Hens", "12")["extra"].get("ask_again") or ""
    must(again.startswith(str(date.today().year + 1)), f"ask_again is {again!r}, not a year on")
    plain = skill_as("general", "advisor", "recall", words="Hens", review="yes")
    must(f"#{hens}" not in plain.split("Answered, not due yet")[0], f"plain review still brings #{hens}")
    must("Answered, not due yet" in plain, f"recall with review doesn't say what's answered: {plain[-300:]}")
    every = skill_as("general", "advisor", "recall", words="Hens")
    must(f"#{hens}" in every, f"review everything (no review) lacks #{hens}")
    return f"checked #{hens} 1 year → asked again {again}; recall with review leaves it out (Answered, not due yet), without review it's back", "/d/general"


def t38():
    """The hq review skill: picks, quick first, times; refuses a line without a pick, a change without its words, an
    auto line under 9; review auto's block; no inputs says where it stands."""
    rv = lambda **i: agent_tool("general", "advisor", "run_skill", {"skill": "hq/review", "inputs": i})
    stands = rv()
    must(stands.startswith("Done"), f"review with no inputs: {stands[:200]}")
    for title in ("Review cows", "Review hens", "Review sauna"):
        remember("general", "advisor", kind="fact", subject="misc", title=title, text="sample", key=title.lower().replace(" ", "-"))
    cows, hens, sauna = (memory_row("general", t)["id"] for t in ("Review cows", "Review hens", "Review sauna"))
    lines = [{"ids": [cows], "title": "Cows: 2", "why": "no source can say", "pick": "talk", "again": "3 months", "quick": False},
             {"ids": [sauna], "title": "Sauna built", "why": "the date has passed", "pick": "remove", "reason": "out of date"},
             {"ids": [hens], "title": "Hens: 12", "why": "a newer line says 14", "pick": "change", "fix": "Hens: 14", "again": "1 year", "reason": "double"}]
    said = rv(domain="general", lines=json.dumps(lines), left=3)
    rid = rid_in(said)
    b = block_of(result_of(rid), "review")
    got = [(x["ids"][0], x["pick"], x["quick"]) for x in b["lines"]]
    must([x[0] for x in got][-1] == cows and not got[-1][2], f"the needs-a-talk line isn't last: {got}")
    must(all(x["pick"] for x in b["lines"]), "a line has no pick")
    bad = [({**lines[1], "pick": ""}, "needs pick"), ({**lines[2], "fix": ""}, "fix is the line"),
           ({**lines[0], "again": "forever"}, "needs again")]
    for line, why in bad:
        no = rv(domain="general", lines=json.dumps([line]), left=1)
        must(why in no, f"a bad line ({why}) wasn't refused: {no[:200]}")
    low = rv(auto=json.dumps([{"domain": "general", "ids": [sauna], "title": "Sauna", "did": "Removed", "sure": 8}]), waiting=1)
    must("below 9" in low, f"an auto line at 8 wasn't refused: {low[:200]}")
    ok = rv(auto=json.dumps([{"domain": "general", "ids": [sauna], "title": "Sauna", "did": "Removed: built long ago", "sure": 10, "reason": "out of date"}]), waiting=2)
    a = block_of(result_of(rid_in(ok)), "review-auto")
    must(a["waiting"] == 2 and a["lines"][0]["sure"] == 10, f"the auto block: {a}")
    p = page(f"/d/hq/run/{rid}")
    must('class="hq-blk v-rv"' in p, "the run page doesn't show the review block")
    must("function hqChatSay" not in p, "a review block on a run page can be sent (only a chat sends it)")
    return (f"review block #{rid}: every row has its pick, the talk last; a missing pick, a change without words and a "
            "wrong time were refused; auto refused 8/10 and drew 10/10 with 2 waiting; no inputs said where it stands"), f"/d/hq/run/{rid}"


SAMPLE_ROWS = [  # made up: one row in sprint 0 and the rest in sprint 1 (10-25 – 11-07)
    {"date": "2026-10-20", "type": "purchase", "direction": "out", "amount": 40.0, "payee": "Sample Diner", "note": "plaid: FOOD_AND_DRINK_RESTAURANT"},
    {"date": "2026-10-27", "type": "income", "direction": "in", "amount": 2000.0, "payee": "Sample Employer Payroll", "note": ""},
    {"date": "2026-10-28", "type": "purchase", "direction": "out", "amount": 60.0, "payee": "Shell Oil 123", "note": ""},
    {"date": "2026-10-29", "type": "deposit", "direction": "in", "amount": 200.0, "payee": "Check Deposit Mobile", "note": ""},
    {"date": "2026-11-02", "type": "purchase", "direction": "out", "amount": 500.0, "payee": "Sample Store", "note": "plaid: GENERAL_MERCHANDISE_OTHER"},
]


def money_run(name: str, **inputs) -> tuple[int, str]:
    said = skill_as("gauchat-finances", "financial-adviser", name, **inputs)
    rid = rid_in(said)
    r = done(rid, 60)
    must(r["state"] == "done", f"{name} #{rid} ended {r['state']}: {r['outcome']} {said[:200]}")
    return rid, r.get("result") or ""


def pane(block: dict, n: int) -> dict:
    p = next((p for p in block["sprints"] if p["title"].startswith(f"Sprint {n} ")), None)
    must(p, f"no Sprint {n} in the block: {[p['title'] for p in block['sprints']]}")
    return p


def bucket(p: dict, name: str) -> dict:
    return next(r for r in p["rows"] if r["name"] == name)


def t39():
    """Budget (the real code, sample rows): its block has every sprint from 0 to now for ‹ ›; each bucket's spent and
    left; sprint picks an earlier one; the run page shows it."""
    rows = [{**r, "category": "", "account": "Capital One Checking", "logged_by": "update-accounts", "bank_id": f"sample-{k}"}
            for k, r in enumerate(SAMPLE_ROWS, 1)]
    (folder_of("gauchat-finances") / "data" / "transactions.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    for name, amount in (("food", 300), ("vehicles", 200), ("unexpected", 100)):
        remember("gauchat-finances", "financial-adviser", kind="fact", subject="budget", title=f"{name.title()} bucket",
                 text=f"${amount} every 2 weeks", key=f"bucket-{name}")
    rid, res = money_run("budget")
    b = block_of(res, "buckets")
    now = (date.today() - date(2026, 10, 25)).days // 14 + 1
    must(len(b["sprints"]) == max(now, 1) + 1, f"{len(b['sprints'])} sprints in the block, not 0 to {now}")
    must(bucket(pane(b, 0), "Food")["left"] == 260, f"sprint 0 food left: {bucket(pane(b, 0), 'Food')['left']}")
    must(bucket(pane(b, 1), "Vehicles")["left"] == 140, f"sprint 1 vehicles left: {bucket(pane(b, 1), 'Vehicles')['left']}")
    must("Questions" in res, "no questions for the rows it can't sort")
    p = page(f"/d/gauchat-finances/run/{rid}")
    must("Sprint 0" in p and "Sprint 1" in p, "the run page doesn't show both sprints")
    _, back = money_run("budget", sprint=0)
    must(block_of(back, "buckets")["title"].startswith("Sprint 0 "), "sprint 0 didn't open sprint 0")
    return f"budget #{rid}: sprints 0–{now} in one block, sprint 0 food $260 left, sprint 1 vehicles $140 left; sprint 0 opens sprint 0", f"/d/gauchat-finances/run/{rid}"


def t40():
    """Transactions: its rows and a What is this? per unlabeled row; an answer (sort) labels it for both transactions and
    budget."""
    rid, res = money_run("transactions")
    must("Check Deposit Mobile" in res and "Sample Store" in res, "the sprint's rows aren't there")
    key = re.search(r"([a-z0-9-]*check-deposit[a-z0-9-]*)", res)
    must(key, f"no question with a key for the check deposit: {res[-600:]}")
    _, saved = money_run("transactions", sort=f"{key.group(1)}: income")
    must(key.group(1) not in money_run("transactions")[1].split("## In words")[0].split("Questions")[-1] or "Questions" not in saved,
         "the answered row is still asked")
    answers = json.loads((folder_of("gauchat-finances") / "data" / "sorting.json").read_text(encoding="utf-8"))
    must(any(a.get("category") == "income" for a in answers), f"sorting has no income answer: {answers}")
    _, bres = money_run("budget")
    must("Income $2,200" in bres, f"the budget doesn't count it as income: {re.search(r'Tracked:.*', bres)}")
    return f"transactions #{rid} asked about the check deposit ({key.group(1)}); answered income, the budget counts Income $2,200", f"/d/gauchat-finances/run/{rid}"


def t41():
    """Split: one row across categories, each part counted in its own bucket; parts that don't add up save nothing."""
    sorting = folder_of("gauchat-finances") / "data" / "sorting.json"
    before = sorting.read_text(encoding="utf-8")
    bad = skill_as("gauchat-finances", "financial-adviser", "transactions", split="sample store 11-02 500: food 200, unexpected 200")
    must("add up" in bad, f"parts adding to $400 weren't refused: {bad[:200]}")
    must(sorting.read_text(encoding="utf-8") == before, "a split that doesn't add up was saved")
    _, res = money_run("transactions", split="sample store 11-02 500: unexpected 250, food 250")
    must("split" in res.lower(), "the row isn't marked split")
    must(any(len(a.get("parts") or []) == 2 for a in json.loads(sorting.read_text(encoding="utf-8"))), "no split in sorting")
    _, bres = money_run("budget", sprint=1)
    p = block_of(bres, "buckets")
    food, unexpected = bucket(p, "Food"), bucket(p, "Unexpected")
    must(food["left"] == 50 and unexpected["left"] == -150, f"food left {food['left']}, unexpected left {unexpected['left']}")
    must(any("part of $500" in i[0] for i in food["items"]), "the food bucket's row doesn't say part of $500")
    return "$500 split $250 unexpected, $250 food: food $50 left, unexpected -$150, each part of $500; $200 + $200 was refused, nothing saved", "/d/gauchat-finances"


def t42():
    """Net worth (the real code): what we own less what we owe."""
    remember("gauchat-finances", "financial-adviser", kind="fact", subject="accounts", title="Sample van", text="$4,000", key="asset-van")
    remember("gauchat-finances", "financial-adviser", kind="fact", subject="debts", title="Sample card", text="$1,000", key="debt-card")
    remember("gauchat-finances", "financial-adviser", kind="fact", subject="accounts", title="Sample gift cards balance",  # a note saved by hand
             text="$300 in sample gift cards", key="balance-sample-gift-cards")  # with a balance- key and no account: left out, no crash (owner, 2026-11-29)
    rid, res = money_run("net-worth")
    must("$3,000" in res, f"net worth isn't $3,000: {res[:300]}")
    return f"net-worth #{rid}: the van $4,000 less the card $1,000 is $3,000; a balance note with no account left out", f"/d/gauchat-finances/run/{rid}"


def session(domain: str, agent: str, lines: list[dict], name: str) -> tuple[int, Path]:
    """A chat as Claude Code files it, and its session row in the record (no AI: nothing is started)."""
    import uuid
    from hq.record import write_run
    from hq.sessions import session_file
    sid = str(uuid.uuid4())
    f = session_file(folder_of(domain), sid)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("".join(json.dumps(x) + "\n" for x in lines + [{"type": "custom-title", "customTitle": name}]), encoding="utf-8")
    now = time.time()
    rid = write_run(domain=domain, kind="session", what=agent, title=f"Session with {agent}", started_by="human",
                    input={"session": sid}, did=[], outcome="started", state="done", started=now, ended=now)
    return rid, f


def t43():
    """A chat with advisor: a skill's block shows under its step, with the model on the message; Home's Last
    conversations has the last 3, newest message first, each opening its own chat."""
    stamp = "2026-11-06T12:18:00Z"
    budget = next(r["id"] for r in reversed(__import__("hq.record", fromlist=["runs_for"]).runs_for("gauchat-finances")) if r["what"] == "budget")
    chat = [{"type": "user", "timestamp": stamp, "message": {"role": "user", "content": "how's the budget?"}},
            {"type": "assistant", "timestamp": stamp, "message": {"role": "assistant", "model": "claude-sonnet-5-5", "content": [
                {"type": "tool_use", "id": "t1", "name": "mcp__hq__run_skill", "input": {"skill": "gauchat-finances/budget"}}]}},
            {"type": "user", "timestamp": stamp, "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": "t1", "content": f"Done (run #{budget}, in gauchat-finances's History)"}]}},
            {"type": "assistant", "timestamp": stamp, "message": {"role": "assistant", "model": "claude-sonnet-5-5", "content": [
                {"type": "text", "text": "Food has $50 left."}]}}]
    made = [session("general", "advisor", chat, f"Sample chat {n}") for n in (1, 2, 3)]
    for k, (_, f) in enumerate(made):  # chat 1 oldest, chat 3 newest
        os.utime(f, (time.time() - 300 + k * 60,) * 2)
    rid = made[0][0]
    ev = json.loads(page(f"/d/general/chat/{rid}/events"))["events"]
    step = next((e for e in ev if e["t"] == "step"), None)
    must(step and step.get("run") == budget and step.get("domain") == "gauchat-finances", f"the step doesn't open budget #{budget}: {step}")
    must(any(e["t"] == "agent" and e.get("model") == "Sonnet" for e in ev), "the message doesn't say Sonnet")
    home = page("/")
    order = [int(x) for x in re.findall(r'href="/d/general/chat/(\d+)"', home)]
    want = [made[2][0], made[1][0], made[0][0]]
    must(order[:3] == want, f"Last conversations: {order[:3]}, not newest first {want}")
    must("advisor · Sample chat 3" in home, "a row isn't titled agent · its name")
    os.utime(made[0][1], None)  # a new message in the oldest: it goes on top
    order = [int(x) for x in re.findall(r'href="/d/general/chat/(\d+)"', page("/"))]
    must(order[0] == made[0][0], f"after a new message in chat 1, the top row is #{order[0]}")
    return (f"chat #{rid}: Ran budget opens #{budget}, the message says Sonnet; Home's Last conversations: 3, 2, 1, "
            "then 1 on top after its new message"), "/"


def t44():
    """Agents read only their own saved card; run_skill refuses a setting the skill doesn't have, saying what it takes."""
    from hq.access import HOME_DIR
    me = "3" * 8 + "-1111-1111-1111-" + "3" * 12
    saved = HOME_DIR / ".claude" / "projects" / re.sub(r"[^a-zA-Z0-9]", "-", str(folder_of("general"))) / me / "tool-results"
    card = saved / f"hook-{me}-1-additionalContext.txt"
    own = hook("general", "advisor", "Read", {"file_path": str(card)}, session=me)
    must(own["decision"] != "deny", f"advisor can't read its own saved card: {own['reason']}")
    other = hook("general", "advisor", "Read", {"file_path": str(saved / "other.txt")}, session=me)
    must(other["decision"] == "deny", "advisor read another saved file")
    login = hook("general", "advisor", "Read", {"file_path": str(HOME_DIR / ".claude" / ".credentials.json")}, session=me)
    must(login["decision"] == "deny", "advisor read the logins")
    said = skill_as("testbed", "helper", "log-note", text="x", count=1, colour="red")
    must("Nothing ran" in said and "colour" in said and "It takes:" in said, f"an unknown setting: {said[:200]}")
    return f"advisor reads its own saved card, not another file or the logins; log-note with colour: \"{said[:90]}…\"", "/d/testbed"


def t45():
    """Groups (step 2a): Home shows the groups from groups.yaml, each opens to its domains, the top bar has no menu; HQ is last."""
    home = hub()
    rows = re.findall(r'href="/g/([\w-]+)"', home)
    for g in ["general", "finances", "work", "health", "other"]:
        must(g in rows, f"Home has no {g} group (saw {sorted(set(rows))})")
    must(rows.index("general") < rows.index("finances") < rows.index("work") < rows.index("health") < rows.index("other"),
         f"the groups aren't in groups.yaml order, Other last: {rows}")
    must(re.search(r'href="/g/general".*?1 domain<', home, re.S), "General's row doesn't say 1 domain")
    bar = home.split('id="topbar"', 1)[1].split('<div class="v-col"', 1)[0]
    must('class="hq-dd"' not in bar and "hqMenu" not in bar and "hq-sw" not in bar, "the top bar still has the page name or its menu")
    must('class="hq-plain v-hqb"' in bar and 'href="/"' in bar and ">New chat<" in bar, "the nav bar lost HQ, or its sidebar lost Home or New chat (face-lift slice 2)")
    must(home.index('href="/g/other"') < home.index('href="/d/hq"'), "HQ isn't after the groups on Home")
    general, money = page("/g/general"), page("/g/finances")
    must('href="/d/general"' in general and 'href="/d/gauchat-finances"' not in general, "General doesn't open to just its domain")
    must('href="/d/gauchat-finances"' in money and "Our money" in money, "Finances doesn't open to gauchat-finances")
    must('href="/d/testbed-b"' in page("/g/other"), "Testbed B (in no group) isn't under Other")
    try:
        page("/g/nothing-here")
        raise Fail("an unknown group opened")
    except urllib.error.HTTPError as e:
        must(e.code == 404, f"an unknown group gave {e.code}")
    must('href="/d/general/about"' in page("/d/general"), "the General domain page broke")
    look("Home's Groups section, then open Work (empty here) and Other", "/")
    return f"Home shows {len(set(rows))} groups in order; General opens to general, Finances to gauchat-finances; no menu in the top bar, HQ last", "/"


def t46():
    """Connector check: Claude Code is asked every 10 minutes, again when a page shows health (at most once a minute), never
    every minute; each ask takes ~30 s and starts every connector's server (owner, 2026-11-06)."""
    import inspect
    from hq import connectors
    must(inspect.signature(connectors.watch_health).parameters["every"].default == 600, "watch_health doesn't default to 10 minutes")
    asked, real = [], connectors.ask_claude_code
    connectors.ask_claude_code = lambda: (asked.append(time.time()), connectors.CHECKED.update(at=time.time()))
    try:
        connectors.watch_health()
        time.sleep(1.5)
        must(len(asked) == 1, f"asked {len(asked)} times in the first 1.5 s, not once")
        connectors.check_soon()  # the answer is under a minute old: no new ask
        time.sleep(1)
        must(len(asked) == 1, "a page opened right after an ask asked again")
        connectors.CHECKED["at"] -= 61  # the answer is over a minute old
        connectors.check_soon()
        time.sleep(1)
        must(len(asked) == 2, f"a page opened after a minute didn't ask again ({len(asked)} asks)")
    finally:
        connectors.ask_claude_code = real
    return "asked once at start, not again for a page opened at once, again for a page opened a minute later; every 10 minutes otherwise", "/"


def t47():
    """Section cards (step 2b): in a domain's Data, its memory folds open to each section with its card and live count;
    an archived line drops out; a section with no lines still shows."""
    def counts():
        sec = page("/d/general").split('<span class="v-subt">memory</span>', 1)
        must(len(sec) == 2, "General's Data has no memory to fold open")
        body = sec[1].split('class="v-sub', 1)[0] if 'class="v-sub"' in sec[1] else sec[1]
        return {m[0]: m[1] for m in re.findall(r'<span class="hq-tt">([\w-]+)</span><span class="hq-m">(.*?)</span>', body)}, sec[1]
    before, _ = counts()
    ids = [remember("general", "advisor", kind="fact", subject="people", title=f"Sample person {n}", text="a friend") for n in (1, 2)]
    after, body = counts()
    n0 = int((before.get("people") or "0").rsplit("· ", 1)[-1])
    must(after.get("people") == f"sample people: who they are · {n0 + 2}", f"people says {after.get('people')!r}, not its card and {n0 + 2}")
    must(after.get("routines") == "0", f"routines (no lines, no card) says {after.get('routines')!r}, not 0")
    must(list(after)[:2] == ["people", "misc"], f"the carded sections aren't first: {list(after)}")
    must(re.search(r"\d+ sections · \d+ lines", body), "memory's fold doesn't say its sections and lines")
    remember("general", "advisor", id=memory_row("general", "Sample person 1")["id"], change="undo")  # archived
    must(counts()[0].get("people", "").endswith(f"· {n0 + 1}"), "an archived line still counts")
    look("General's Data › memory: each section with its card and count", "/d/general")
    return f"people went {n0} → {n0 + 2} → {n0 + 1} (one archived), with its card; routines shows 0; the carded ones first", "/d/general"


def t48():
    """Finding top-down (step 2c): advisor's look gives the group, domain and section cards, never lines; an agent with
    no recall can't look; an unstamped look is refused; in a chat, looks and recalls are finding steps with their path."""
    groups = agent_tool("general", "advisor", "look", {})
    must("finances · Finances" in groups and "general · General" in groups, f"look() doesn't list the groups: {groups[:200]}")
    fin = agent_tool("general", "advisor", "look", {"group": "finances"})
    must("gauchat-finances · Finances (sample)" in fin, f"look(finances) doesn't list gauchat-finances: {fin[:200]}")
    remember("general", "advisor", kind="fact", subject="people", title="Sample neighbour", text="lives next door")
    secs = agent_tool("general", "advisor", "look", {"domain": "general"})
    m = re.search(r"- people: sample people: who they are · (\d+) lines", secs)
    must(m and int(m.group(1)) >= 1, f"look(general) doesn't give people's card and count: {secs[:300]}")
    must("lives next door" not in secs and "Sample neighbour" not in secs, "look gave a line, not just cards")
    money = agent_tool("general", "advisor", "look", {"domain": "gauchat-finances"})
    must("Sections in gauchat-finances/memory" in money and "Its other data:" in money, f"look(gauchat-finances): {money[:300]}")
    must("run_skill: skill gauchat-finances/recall, inputs subject" in money and "recall is a skill, not a tool" in money,
         f"look(domain) doesn't say recall runs through run_skill (advisor called fibrinet/recall as a tool, owner 2026-11-25): {money[:300]}")
    must("read the best place next with run_skill, e.g. skill " in (Path(__file__).parent / "mcp.py").read_text(encoding="utf-8"),
         "look(words) doesn't say recall runs through run_skill")
    h = hook("testbed", "helper", "mcp__hq__look", {})
    must(h["decision"] == "deny", "helper (no recall) was let through to look")
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "look", "arguments": {}}})
    req = urllib.request.Request(HQ + "/mcp", data=body.encode(), headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        must("HQ refused" in r.read().decode("utf-8"), "a look without the hook's stamp wasn't refused")
    stamp = "2026-11-06T14:10:00Z"
    use = lambda i, name, inp: {"type": "assistant", "timestamp": stamp, "message": {"role": "assistant", "model": "claude-sonnet-5-5",
                                "content": [{"type": "tool_use", "id": i, "name": name, "input": inp}]}}
    res = lambda i: {"type": "user", "timestamp": stamp, "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": i, "content": "ok"}]}}
    chat = [{"type": "user", "timestamp": stamp, "message": {"role": "user", "content": "How much will I make at Tinker?"}},
            use("l1", "mcp__hq__look", {}), res("l1"), use("l2", "mcp__hq__look", {"group": "finances"}), res("l2"),
            use("l3", "mcp__hq__look", {"domain": "gauchat-finances"}), res("l3"),
            use("r1", "mcp__hq__run_skill", {"skill": "gauchat-finances/recall", "inputs": {"subject": "income"}}), res("r1"),
            {"type": "assistant", "timestamp": stamp, "message": {"role": "assistant", "model": "claude-sonnet-5-5",
                                                                  "content": [{"type": "text", "text": "$78,751 a year."}]}}]
    rid, _ = session("general", "advisor", chat, "Tinker pay")
    ev = [e for e in json.loads(page(f"/d/general/chat/{rid}/events"))["events"] if e["t"] == "step"]
    want = ["Looked at the groups", "Looked in Finances", "Looked at Finances (sample)'s sections", "Read Finances › Finances (sample) › income"]
    must([e["text"] for e in ev] == want, f"the steps say {[e['text'] for e in ev]}")
    must(all(e.get("find") for e in ev), "not every look and recall is a finding step")
    must("findChip" in page(f"/d/general/chat/{rid}"), "the chat page has no Found in chip")
    look("the chat: one Found in chip that opens to Finances › Finances (sample) › income", f"/d/general/chat/{rid}")
    return ("look gives groups, a group's domains, a domain's sections with counts (no lines); helper denied, an unstamped "
            "look refused; the chat's 4 steps are finding steps, the recall at Finances › Finances (sample) › income"), f"/d/general/chat/{rid}"


def t49():
    """Saving top-down (step 2d): advisor's offer_save shows a Save tray (where › what) in the chat; HQ checks each line;
    ✓ saves it through that domain's remember (a new section is made first), edit saves it elsewhere in your words,
    ✕ skips it with Undo until your next message, which tells advisor what you decided; no remember, no offer."""
    from hq.record import get_run
    rid, f = session("general", "advisor", [], "Saving top-down")
    sid = get_run(rid)["input"]["session"]
    offer = lambda items: agent_tool("general", "advisor", "offer_save", {"items": items}, session=sid)
    bad = offer([{"domain": "general", "section": "nope", "title": "x", "text": "y"}])
    must("no section nope" in bad and "new_section_card" in bad, f"an unknown section wasn't refused with how to fix it: {bad[:200]}")
    said = offer([{"domain": "general", "section": "hens", "new_section_card": "sample hens and their eggs", "title": "Eggs", "text": "9 eggs today"},
                  {"domain": "gauchat-finances", "section": "income", "title": "Side pay", "text": "Sample side pay $40"}])
    m = re.search(r"Save tray \(offer ([0-9a-f]{8})\)", said)
    must(m, f"offer_save didn't show a tray: {said[:200]}")
    must("still tell the person in words what you found" in said,
         "offer_save doesn't tell the agent the tray isn't its answer (owner, 2026-11-13: gmail's answer went only into a tray)")
    oid = m.group(1)
    stamp = "2026-11-12T10:00:00Z"
    f.write_text("".join(json.dumps(x) + "\n" for x in [
        {"type": "user", "timestamp": stamp, "message": {"role": "user", "content": "Our hens laid 9 eggs, and I got $40 side pay"}},
        {"type": "assistant", "timestamp": stamp, "message": {"role": "assistant", "content": [{"type": "tool_use", "id": "s1", "name": "mcp__hq__offer_save", "input": {"items": [{}, {}]}}]}},
        {"type": "user", "timestamp": stamp, "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "s1", "content": said}]}},
        {"type": "custom-title", "customTitle": "Saving top-down"}]), encoding="utf-8")
    ev = [e for e in json.loads(page(f"/d/general/chat/{rid}/events"))["events"] if e["t"] == "step"]
    must(ev and ev[0].get("offer") == oid, f"the chat's step doesn't carry the tray: {ev}")
    tray = json.loads(page(f"/d/general/chat/{rid}/save/{oid}"))
    must([x["where"] for x in tray["items"]] == ["General › general › hens", "Finances › gauchat-finances › income"], f"the tray's places: {[x['where'] for x in tray['items']]}")
    must(tray["items"][0]["new"] == "sample hens and their eggs" and tray["items"][0]["what"] == "9 eggs today", f"line 1: {tray['items'][0]}")
    must(any(p["path"] == "General › general › misc" for p in tray["places"]), "edit's place list has no General › general › misc")
    ok = json.loads(press(f"/d/general/chat/{rid}/save/{oid}?i=0&choice=ok"))
    must(ok["items"][0]["state"] == "saved" and ok["items"][0]["saved"] == "General › general › hens", f"✓ didn't save line 1: {ok['items'][0]}")
    must(memory_row("general", "Eggs", "9 eggs today")["subject"] == "hens", "the eggs line isn't in hens")
    must("sample hens and their eggs" in (folder_of("general") / "domain.md").read_text(encoding="utf-8"), "the new section's card isn't in domain.md")
    must("hens" in (folder_of("general") / ".claude" / "skills" / "remember" / "SKILL.md").read_text(encoding="utf-8"), "remember wasn't rebuilt with hens")
    must(re.search(r"hens</span><span class=\"hq-m\">sample hens and their eggs · 1<", page("/d/general")), "General's Data doesn't show hens with its card and 1 line")
    no = json.loads(press(f"/d/general/chat/{rid}/save/{oid}?i=1&choice=no"))
    must(no["items"][1]["state"] == "no", "✕ didn't skip line 2")
    back = json.loads(press(f"/d/general/chat/{rid}/save/{oid}?i=1&choice=undo"))
    must(back["items"][1]["state"] == "ask", "Undo didn't bring line 2 back")
    press(f"/d/general/chat/{rid}/save/{oid}?i=1&choice=no")
    must(not [r for r in memory_rows("gauchat-finances") if r["title"] == "Side pay"], "a skipped line was saved")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_"))}
    env |= {"CLAUDE_CODE_AGENT": "advisor", "CLAUDE_PROJECT_DIR": str(folder_of("general")), "PYTHONIOENCODING": "utf-8"}
    out = subprocess.run([sys.executable, str(ROOT / "hq" / "hook.py")], capture_output=True, text=True, encoding="utf-8", env=env,
                         input=json.dumps({"hook_event_name": "UserPromptSubmit", "cwd": str(folder_of("general")), "session_id": sid}),
                         cwd=folder_of("general"), timeout=60, creationflags=NO_WINDOW)
    told = ((json.loads(out.stdout).get("hookSpecificOutput") or {}).get("additionalContext") or "") if out.stdout.strip() else ""
    must("saved to general › hens (a new section, hens)" in told and "not saved, don't offer it again" in told, f"your next message didn't tell advisor: {told[:300]}")
    try:
        press(f"/d/general/chat/{rid}/save/{oid}?i=1&choice=undo")
        must(False, "Undo still worked after your next message")
    except urllib.error.HTTPError as e:
        must(e.code == 409, f"a late Undo gave {e.code}")
    m = re.search(r"offer ([0-9a-f]{8})", offer([{"domain": "general", "section": "people", "title": "Neighbour", "text": "Sample neighbour", "keep_here": True}]))
    edited = json.loads(press(f"/d/general/chat/{rid}/save/{m.group(1)}?i=0&choice=ok", domain="general", section="misc", what="Sample neighbour Bo, edited"))
    must(edited["items"][0]["saved"] == "General › general › misc", f"edit didn't move it: {edited['items'][0]}")
    must(memory_row("general", "Neighbour", "Sample neighbour Bo, edited")["subject"] == "misc", "the edited words aren't what was saved")
    h = hook("testbed", "helper", "mcp__hq__offer_save", {"items": []})
    must(h["decision"] == "deny", "helper (no remember) was let through to offer_save")
    must("function tray(" in page(f"/d/general/chat/{rid}"), "the chat page has no Save tray")
    look("the chat: a Save tray, eggs saved to General › general › hens, side pay not saved", f"/d/general/chat/{rid}")
    return ("an unknown section refused; a 2-line tray: ✓ made hens (card, rebuilt remember, count 1) and saved the eggs; ✕, Undo, ✕ "
            "kept side pay out; your next message told advisor and ended Undo; edit saved to misc in your words; helper denied"), f"/d/general/chat/{rid}"


def t50():
    """A new group, domain or section, easily (step 2e): advisor's offer_new shows a card in the chat; HQ checks it;
    ✓ makes it (a domain: its folder, memory, sections, its line in domains.yaml and its group, advisor's remember and
    recall, general's recall reads it); edit changes it first; ✕ skips with Undo until your next message, which tells
    advisor; no remember, no offer_new."""
    from hq.domains import load_yaml
    from hq.record import get_run
    rid, f = session("general", "advisor", [], "New places")
    sid = get_run(rid)["input"]["session"]
    new = lambda **a: agent_tool("general", "advisor", "offer_new", a, session=sid)
    secs = [{"name": "pay", "card": "sample pay and when"}, {"name": "schedule", "card": "sample shifts"}]
    bad = new(type="domain", name="tinker", title="Tinker", card="sample job", group="nowhere", sections=secs)
    must("no group nowhere" in bad, f"an unknown group wasn't refused: {bad[:200]}")
    bad = new(type="domain", name="general", title="General", card="again", group="work", sections=secs)
    must("already a domain general" in bad, f"a taken name wasn't refused: {bad[:200]}")
    said = new(type="domain", name="tinker", title="Tinker", card="sample job at Tinker", group="work", sections=secs, icon="work")
    m = re.search(r"card to make it \(offer ([0-9a-f]{8})\)", said)
    must(m, f"offer_new didn't show a card: {said[:200]}")
    must("still tell the person in words what you found" in said, "offer_new doesn't tell the agent the card isn't its answer")
    oid = m.group(1)
    stamp = "2026-11-12T10:00:00Z"
    f.write_text("".join(json.dumps(x) + "\n" for x in [
        {"type": "user", "timestamp": stamp, "message": {"role": "user", "content": "make a Tinker domain in Work"}},
        {"type": "assistant", "timestamp": stamp, "message": {"role": "assistant", "content": [{"type": "tool_use", "id": "n1", "name": "mcp__hq__offer_new", "input": {"type": "domain", "name": "tinker"}}]}},
        {"type": "user", "timestamp": stamp, "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "n1", "content": said}]}},
        {"type": "custom-title", "customTitle": "New places"}]), encoding="utf-8")
    ev = [e for e in json.loads(page(f"/d/general/chat/{rid}/events"))["events"] if e["t"] == "step"]
    must(ev and ev[0].get("offer") == oid, f"the chat's step doesn't carry the card: {ev}")
    card = json.loads(page(f"/d/general/chat/{rid}/save/{oid}"))
    x = card["items"][0]
    must(x["type"] == "domain" and x["where"] == "Work › tinker" and [s[0] for s in x["sections"]] == ["pay", "schedule"], f"the card: {x}")
    must(any(g["name"] == "work" for g in card["groups"]), "edit's group list has no Work")
    made = json.loads(press(f"/d/general/chat/{rid}/save/{oid}?i=0&choice=ok", name="tinker", card="sample job at Tinker, edited",
                            group="work", sections="pay: sample pay and when\nschedule: sample shifts\npeople: sample coworkers"))
    must(made["items"][0]["state"] == "saved" and made["items"][0]["saved"] == "Work › tinker", f"✓ didn't make it: {made['items'][0]}")
    listed = load_yaml((ROOT / "domains.yaml").read_text(encoding="utf-8"))
    must("tinker" in listed, "tinker isn't in domains.yaml")
    must("tinker" in (load_yaml((ROOT / "groups.yaml").read_text(encoding="utf-8"))["work"]["domains"]), "tinker isn't in Work's domains")
    dm = (folder_of("tinker") / "domain.md").read_text(encoding="utf-8")
    must("sample job at Tinker, edited" in dm and "people: \"sample coworkers\"" in dm, "domain.md hasn't the edited card and sections")
    adv = (folder_of("general") / ".claude" / "agents" / "advisor.md").read_text(encoding="utf-8")
    must("tinker/remember" in adv and "tinker/recall" in adv, "advisor didn't get tinker's remember and recall")
    must("tinker/memory: [read]" in (folder_of("general") / "toolkits" / "memory" / "recall.md").read_text(encoding="utf-8"), "general's recall doesn't read tinker")
    broken = failures()
    must(not broken, "checks fail after making tinker: " + "; ".join(f"{b['rule']} {b['domain']}/{b['part']}: {b['what']}" for b in broken[:3]))
    must('href="/d/tinker"' in page("/g/work"), "Work's page doesn't show tinker")
    sv = re.search(r"offer ([0-9a-f]{8})", agent_tool("general", "advisor", "offer_save", {"items": [
        {"domain": "tinker", "section": "pay", "title": "Tinker pay", "text": "Sample pay $30 an hour"}]}, session=sid)).group(1)
    press(f"/d/general/chat/{rid}/save/{sv}?i=0&choice=ok")
    must(memory_row("tinker", "Tinker pay", "Sample pay $30 an hour")["subject"] == "pay", "the pay line isn't in tinker › pay")
    found = agent_tool("general", "advisor", "run_skill", {"skill": "recall", "inputs": {"words": "Sample pay"}}, session=sid)
    must("Sample pay $30 an hour" in found, f"general's recall doesn't find the line in tinker: {found[:300]}")
    oid2 = re.search(r"offer ([0-9a-f]{8})", new(type="domain", name="sauna", title="Sauna", card="sample sauna build", group="homestead",
                                                 group_title="Homestead", group_card="sample land and builds", sections=secs)).group(1)
    must(json.loads(page(f"/d/general/chat/{rid}/save/{oid2}"))["items"][0]["where"] == "Homestead › sauna", "the new group isn't in the card's where")
    press(f"/d/general/chat/{rid}/save/{oid2}?i=0&choice=no")
    must(json.loads(press(f"/d/general/chat/{rid}/save/{oid2}?i=0&choice=undo"))["items"][0]["state"] == "ask", "Undo didn't bring the card back")
    press(f"/d/general/chat/{rid}/save/{oid2}?i=0&choice=ok")
    must('href="/d/sauna"' in page("/g/homestead") and "Homestead" in hub(), "Homestead isn't on Home with sauna in it")
    oid3 = re.search(r"offer ([0-9a-f]{8})", new(type="group", name="garden", title="Garden", card="sample garden")).group(1)
    press(f"/d/general/chat/{rid}/save/{oid3}?i=0&choice=ok")
    must("garden" in load_yaml((ROOT / "groups.yaml").read_text(encoding="utf-8")), "the group garden wasn't made")
    oid4 = re.search(r"offer ([0-9a-f]{8})", new(type="section", name="gifts", domain="gauchat-finances", card="sample gifts given")).group(1)
    oid5 = re.search(r"offer ([0-9a-f]{8})", new(type="section", name="pets", domain="general", card="sample pets")).group(1)
    press(f"/d/general/chat/{rid}/save/{oid4}?i=0&choice=ok")
    must('gifts: "sample gifts given"' in (folder_of("gauchat-finances") / "domain.md").read_text(encoding="utf-8"), "the section gifts wasn't made")
    must("gifts" in (folder_of("gauchat-finances") / ".claude" / "skills" / "remember" / "SKILL.md").read_text(encoding="utf-8"), "remember wasn't rebuilt with gifts")
    press(f"/d/general/chat/{rid}/save/{oid5}?i=0&choice=no")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_"))}
    env |= {"CLAUDE_CODE_AGENT": "advisor", "CLAUDE_PROJECT_DIR": str(folder_of("general")), "PYTHONIOENCODING": "utf-8"}
    out = subprocess.run([sys.executable, str(ROOT / "hq" / "hook.py")], capture_output=True, text=True, encoding="utf-8", env=env,
                         input=json.dumps({"hook_event_name": "UserPromptSubmit", "cwd": str(folder_of("general")), "session_id": sid}),
                         cwd=folder_of("general"), timeout=60, creationflags=NO_WINDOW)
    told = ((json.loads(out.stdout).get("hookSpecificOutput") or {}).get("additionalContext") or "") if out.stdout.strip() else ""
    must("made the new domain Work › tinker" in told and "didn't make the new section" in told, f"your next message didn't tell advisor: {told[:400]}")
    h = hook("testbed", "helper", "mcp__hq__offer_new", {"type": "group", "name": "x", "card": "y"})
    must(h["decision"] == "deny", "helper (no remember) was let through to offer_new")
    must("function newCard(" in page(f"/d/general/chat/{rid}"), "the chat page has no card to make a new place")
    look("the chat: a card that made Work › tinker; Home: Homestead and Garden", f"/d/general/chat/{rid}")
    return ("an unknown group and a taken name refused; ✓ with edits made Work › tinker (folder, sections, domains.yaml, Work, "
            "advisor's remember and recall, general's recall finds its line); Homestead › sauna made after ✕ and Undo; a group "
            "alone; a section in gauchat-finances; your next message told advisor; helper denied"), f"/d/general/chat/{rid}"


def t51():
    """Quick clicks (speed fix, 2026-11-12): pages reuse the last checks until a file they read changes, so a click is
    quick, yet a change still shows on the next click: a file edited, a file added and deleted, a run in the record;
    a chat's poll skips the checks."""
    import sqlite3

    def timed(path: str) -> tuple[str, float]:
        t0 = time.time()
        return page(path), time.time() - t0
    fake = "sk-ant-" + "TESTONLY" + "1" * 24  # looks like a key; it isn't one
    timed("/d/testbed")
    html, took = timed("/d/testbed")
    must(took < 1.5, f"a domain page took {took:.1f} s with nothing changed")
    home, home_took = timed("/")
    must(home_took < 2.5, f"Home took {home_took:.1f} s with nothing changed")
    must("holds what looks like" not in home, "a C18 failure shows before the test made one")
    about = DOMAINS["testbed"] / "about.md"
    before = about.read_text(encoding="utf-8")
    extra = DOMAINS["testbed"] / "t51-notes.md"
    try:
        about.write_text(before + f"\nSample login, for T51: {fake}\n", encoding="utf-8", newline="\n")
        must("about.md, line" in page("/d/testbed"), "an edited file's login didn't show on the next click")
        about.write_text(before, encoding="utf-8", newline="\n")
        must("holds what looks like" not in page("/d/testbed"), "the edited file's failure stayed after it was fixed")
        extra.write_text(f"Sample: {fake}\n", encoding="utf-8")
        must("t51-notes.md, line" in page("/d/testbed"), "a new file's login didn't show on the next click")
        extra.unlink()
        must("holds what looks like" not in page("/d/testbed"), "a deleted file's failure stayed")
    finally:
        about.write_text(before, encoding="utf-8", newline="\n")
        extra.unlink(missing_ok=True)
    rid, _ = session("testbed", "helper", [], "Quick clicks")
    con = sqlite3.connect(ROOT / "data" / "record.sqlite")
    try:
        with con:
            con.execute("UPDATE runs SET outcome = ? WHERE id = ?", (f"sample {fake}", rid))
        must(f"The record&#39;s run #{rid}" in page("/") or f"The record's run #{rid}" in page("/"), "a login in the record didn't show on Home")
        with con:
            con.execute("UPDATE runs SET outcome = 'started' WHERE id = ?", (rid,))
        must("holds what looks like" not in page("/"), "the record's failure stayed after it was taken out")
    finally:
        with con:
            con.execute("UPDATE runs SET outcome = 'started' WHERE id = ?", (rid,))
        con.close()
    _, poll = timed(f"/d/testbed/chat/{rid}/events")
    must(poll < 1.0, f"a chat's poll took {poll:.1f} s")
    return (f"with nothing changed a domain page took {took:.2f} s, Home {home_took:.2f} s, a chat poll {poll:.2f} s; an edited, "
            "added and deleted file and a run in the record each showed (and cleared) on the next click"), "/"


def t52():
    """Groups inside groups (step 2f): advisor's offer_new makes a Jobs group inside Work and a domain acme in it; Home
    shows only the top groups; Work's page shows Jobs under Groups, Jobs opens under Home › Work; look walks every level;
    the Save tray and the cards show the whole path; edit moves a new group to the top; groups.yaml that isn't a tree
    (a group in two, a loop, a missing name) shows in Ready for you (C19, C1)."""
    from hq.domains import load_groups, load_yaml
    from hq.record import get_run
    rid, f = session("general", "advisor", [], "Jobs")
    sid = get_run(rid)["input"]["session"]
    new = lambda **a: agent_tool("general", "advisor", "offer_new", a, session=sid)
    oid_of = lambda said: re.search(r"offer ([0-9a-f]{8})", said).group(1)
    card = lambda oid: json.loads(page(f"/d/general/chat/{rid}/save/{oid}"))
    bad = new(type="group", name="jobs", title="Jobs", card="sample jobs", parent="nowhere")
    must("no group nowhere" in bad, f"an unknown parent wasn't refused: {bad[:200]}")
    jobs = oid_of(new(type="group", name="jobs", title="Jobs", card="sample jobs: the one now, the ones before", parent="work"))
    must(card(jobs)["items"][0]["where"] == "Work › Jobs", f"the group's card isn't under Work: {card(jobs)['items'][0]}")
    made = json.loads(press(f"/d/general/chat/{rid}/save/{jobs}?i=0&choice=ok"))["items"][0]
    must(made["state"] == "saved" and made["saved"] == "Work › Jobs", f"✓ didn't make Jobs in Work: {made}")
    listed = load_yaml((ROOT / "groups.yaml").read_text(encoding="utf-8"))  # its card has a colon (owner, 2026-11-13)
    must(listed["jobs"]["summary"] == "sample jobs: the one now, the ones before", f"Jobs' card isn't kept whole: {listed.get('jobs')}")
    must(listed["work"].get("groups") == ["jobs"] and "jobs" in listed, f"groups.yaml hasn't jobs inside work: {listed.get('work')}")
    secs = [{"name": "pay", "card": "sample pay and when"}, {"name": "schedule", "card": "sample shifts"}]
    tk = oid_of(new(type="domain", name="acme", title="Acme", card="sample job at Acme", group="jobs", sections=secs))
    must(card(tk)["items"][0]["where"] == "Work › Jobs › acme", f"the domain's card hasn't the whole path: {card(tk)['items'][0]['where']}")
    must(any(g["title"] == "Work › Jobs" for g in card(tk)["groups"]), "edit's group list doesn't show Work › Jobs")
    press(f"/d/general/chat/{rid}/save/{tk}?i=0&choice=ok")
    crafts = oid_of(new(type="group", name="crafts", title="Crafts", card="sample things we make", parent="work"))
    moved = json.loads(press(f"/d/general/chat/{rid}/save/{crafts}?i=0&choice=ok", name="crafts", card="sample things we make",
                             group="-"))["items"][0]
    must(moved["saved"] == "Home › Crafts", f"edit didn't move the new group to the top: {moved}")
    must(not failures(), "checks fail after making Jobs and acme: " + "; ".join(f"{b['rule']} {b['what']}" for b in failures()[:3]))
    home = hub()
    must('href="/g/work"' in home and 'href="/g/jobs"' not in home and 'href="/g/crafts"' in home,
         "Home doesn't show only the top groups (Work and Crafts, not Jobs)")
    must(re.search(r'href="/g/work".{0,600}?1 group', home, re.S), "Work's row on Home doesn't say it holds 1 group")
    work = page("/g/work")
    must('href="/g/jobs"' in work and ">Groups<" in work, "Work's page doesn't show Jobs under Groups")
    jp = page("/g/jobs")
    must('class="v-crumb" href="/"' in jp and 'class="v-crumb" href="/g/work"' in jp and 'href="/d/acme"' in jp,
         "Jobs doesn't open under Home › Work with acme in it")
    tops = agent_tool("general", "advisor", "look", {}, session=sid)
    must(re.search(r"work · Work: .*1 group.*domains? in all\)", tops) and "- jobs ·" not in tops, f"look() isn't only the top groups, with Work's count: {tops}")
    inwork = agent_tool("general", "advisor", "look", {"group": "work"}, session=sid)
    must("Groups in it" in inwork and "jobs · Jobs" in inwork, f"look(work) doesn't show Jobs: {inwork}")
    injobs = agent_tool("general", "advisor", "look", {"group": "jobs"}, session=sid)
    must(injobs.startswith("Work › Jobs") and "acme · Acme" in injobs, f"look(jobs) isn't under Work with acme: {injobs}")
    must(agent_tool("general", "advisor", "look", {"domain": "acme"}, session=sid).startswith("Work › Jobs › Acme"),
         "look(acme) hasn't the whole path")
    sv = oid_of(agent_tool("general", "advisor", "offer_save", {"items": [
        {"domain": "acme", "section": "pay", "title": "Acme pay", "text": "Sample pay $31 an hour"}]}, session=sid))
    must(card(sv)["items"][0]["where"] == "Work › Jobs › acme › pay", f"the Save tray hasn't the whole path: {card(sv)['items'][0]['where']}")
    must(any(x["path"] == "Work › Jobs › acme › pay" for x in card(sv)["places"]), "edit's place list hasn't Work › Jobs › acme › pay")
    press(f"/d/general/chat/{rid}/save/{sv}?i=0&choice=ok")
    found = agent_tool("general", "advisor", "run_skill", {"skill": "acme/recall", "inputs": {"words": "Sample pay", "subject": "pay"}}, session=sid)
    must("Sample pay $31 an hour" in found, f"advisor didn't find the line through Jobs: {found[:300]}")
    good = (ROOT / "groups.yaml").read_text(encoding="utf-8")
    try:
        for broken, rule, said in [
                (good.replace("title: General\n", "title: General\n  groups: [jobs]\n", 1), "C19", "inside both"),
                (good.rstrip("\n").replace('title: "Jobs"\n', 'title: "Jobs"\n  groups: [work]\n', 1) + "\n", "C19", "a loop"),
                (good.replace("groups: [jobs]", "groups: [jobs, nothere]", 1), "C1", "nothere")]:
            (ROOT / "groups.yaml").write_text(broken, encoding="utf-8", newline="\n")
            hit = [b for b in failures("hq") if b["rule"] == rule and said in b["what"]]
            must(hit, f"groups.yaml with {said} didn't show in Ready for you as {rule}")
            g = {x["name"]: x for x in load_groups()}
            must(g["jobs"]["parent"] in ("work", "general") and sum("jobs" in x["groups"] for x in g.values()) == 1,
                 f"with {said}, Jobs isn't in exactly one place: {[x['name'] for x in g.values() if 'jobs' in x['groups']]}")
        must("lists group nothere" in hub(), "the broken groups.yaml doesn't show on Home's Ready for you")
    finally:
        (ROOT / "groups.yaml").write_text(good, encoding="utf-8", newline="\n")
    must(not failures("hq"), "checks still fail after groups.yaml was put back")
    look("Home: Work (1 group · 1 domain); Work: Jobs under Groups; Jobs: Home › Work at the top, acme in it", "/g/jobs")
    return ("Jobs made inside Work, acme in Jobs; Home shows only top groups; Work shows Jobs; Jobs opens under Home › Work; "
            "look walks Work › Jobs › acme; the Save tray says Work › Jobs › acme › pay and advisor finds the line; edit "
            "moved Crafts to the top; a group in two places, a loop and a missing group show in Ready for you"), "/g/jobs"


def t53():
    """Moving lines to another domain (step 2g): copied first, then the old line archived, so nothing is lost or doubled;
    the copy keeps its kind, key, pin and text in the section picked, and says where it came from; moving again does
    nothing; a missing section or an archived line is refused before anything moves."""
    from hq.moving import move
    from hq.record import get_run
    rid, _ = session("general", "advisor", [], "Shop")
    sid = get_run(rid)["input"]["session"]
    oid = re.search(r"offer ([0-9a-f]{8})", agent_tool("general", "advisor", "offer_new", {
        "type": "domain", "name": "shop", "title": "Shop", "card": "sample job at a shop", "group": "work",
        "sections": [{"name": "job", "card": "sample the job"}, {"name": "pay", "card": "sample pay"}]}, session=sid)).group(1)
    press(f"/d/general/chat/{rid}/save/{oid}?i=0&choice=ok")
    for title, text, key in (("Shop job", "Sample clerk at the shop", "shop-job"), ("Shop pay", "Sample $12 an hour", None),
                             ("Shop old", "Sample gone", None)):
        remember("general", "advisor", kind="fact", subject="misc", title=title, text=text, **({"key": key} if key else {}))
    job, pay, old = (memory_row("general", t)["id"] for t in ("Shop job", "Shop pay", "Shop old"))
    remember("general", "advisor", id=old, change="undo")
    live = lambda d: [r for r in memory_rows(d) if not r["archived"]]
    before = len(live("general")) + len(live("shop"))
    for bad, said in (([(job, "shop", "nowhere")], "no section nowhere"), ([(old, "shop", "job")], "archived")):
        try:
            move("general", bad)
            must(False, f"{said} wasn't refused")
        except ValueError as e:
            must(said in str(e), f"refused for the wrong reason: {e}")
    must(len(live("general")) + len(live("shop")) == before, "a refused move changed something")
    done = move("general", [(job, "shop", "job"), (pay, "shop", "pay")])
    must(len(done) == 2 and all(x.get("to", "").startswith("shop#") for x in done), f"the move: {done}")
    copy = memory_row("shop", "Shop job")
    must(copy["subject"] == "job" and copy["key"] == "shop-job" and copy["kind"] == "fact" and copy["text"] == "Sample clerk at the shop"
         and copy["extra"].get("moved_from") == f"general#{job}", f"the copy isn't whole: {copy}")
    was = next(r for r in memory_rows("general") if r["id"] == job)
    must(was["archived"] and was["extra"].get("moved_to") == done[0]["to"], f"the old line isn't archived with where it went: {was}")
    must(len(live("general")) + len(live("shop")) == before, "lines were lost or doubled")
    again = move("general", [(job, "shop", "job")])
    must(again[0].get("already") and len(live("shop")) == 2, "moving again made a second copy")
    found = agent_tool("general", "advisor", "run_skill", {"skill": "shop/recall", "inputs": {"words": "clerk", "subject": "job"}}, session=sid)
    must("Sample clerk at the shop" in found, f"recall in shop doesn't find the moved line: {found[:300]}")
    must(re.search(r"job.{0,400}?\b1\b", page("/d/shop"), re.S), "shop's page doesn't count the moved line")
    resect = move("shop", [(int(done[1]["to"].split("#")[1]), "shop", "job")])  # within a domain: its section changes (2h)
    moved = next(r for r in memory_rows("shop") if r["title"] == "Shop pay")
    must(resect[0]["to"] == f"shop#{moved['id']}" and moved["subject"] == "job" and moved["extra"].get("was_in") == "pay"
         and not moved["archived"] and len(live("shop")) == 2, f"re-sectioning within shop: {moved}")
    return ("2 lines copied into shop › job and shop › pay (kind, key and text kept, moved_from) and archived in general "
            "(moved_to); nothing lost or doubled; moving again did nothing; a missing section and an archived line refused; "
            "recall finds it in shop; a line re-sectioned within shop kept itself"), "/d/shop"


def kin_with_brody(rid: int, sid: str) -> None:
    """A domain kin (in work, the sample's groups) holding a sample cousin Brody, made the 2e way: for T54 and T55."""
    if folder_of_or_none("kin"):
        return
    oid = re.search(r"offer ([0-9a-f]{8})", agent_tool("general", "advisor", "offer_new", {
        "type": "domain", "name": "kin", "title": "Kin", "card": "sample family", "group": "work",
        "sections": [{"name": "people", "card": "sample who they are"}]}, session=sid)).group(1)
    press(f"/d/general/chat/{rid}/save/{oid}?i=0&choice=ok")
    sv = re.search(r"offer ([0-9a-f]{8})", agent_tool("general", "advisor", "offer_save", {"items": [
        {"domain": "kin", "section": "people", "title": "Kin: Brody", "text": "Sample cousin Brody, a farmer"}]}, session=sid)).group(1)
    press(f"/d/general/chat/{rid}/save/{sv}?i=0&choice=ok")


def folder_of_or_none(name: str):
    from hq.domains import load_domains
    return next((d["folder"] for d in load_domains() if d["name"] == name), None)


def t54():
    """Saving where it lives (step 2h fix, owner 2026-11-13): a line offered to general about someone another domain
    already holds is turned back, naming that domain and section; keep_here lets a line about us as a whole stay; a line
    with no one in it goes through. Plain recall goes by words across domains (a subject is general's own), so it finds
    a line in another domain's differently named section; a subject with no words reads only general's own section."""
    from hq.record import get_run
    rid, _ = session("general", "advisor", [], "Brody")
    sid = get_run(rid)["input"]["session"]
    kin_with_brody(rid, sid)
    offer = lambda **x: agent_tool("general", "advisor", "offer_save", {"items": [x]}, session=sid)
    back = offer(domain="general", section="misc", title="Brody's new tractor", text="Brody got a new tractor")
    must("kin › people" in back and "offer it there" in back and not re.search(r"\(offer [0-9a-f]{8}\)", back),
         f"a line about Brody wasn't turned back to kin › people: {back[:300]}")
    must(re.search(r"\(offer [0-9a-f]{8}\)", offer(domain="kin", section="people", title="Brody's new tractor",
                                                   text="Brody got a new tractor")), "the line wasn't taken in kin")
    must(re.search(r"\(offer [0-9a-f]{8}\)", offer(domain="general", section="misc", title="Brody and us",
                                                   text="We help Brody with the harvest each fall", keep_here=True)),
         "keep_here didn't let a line about us as a whole stay in general")
    must(re.search(r"\(offer [0-9a-f]{8}\)", offer(domain="general", section="misc", title="Friday pizza night",
                                                   text="We do pizza on Fridays")), "a line with no one in it was turned back")
    found = agent_tool("general", "advisor", "run_skill", {"skill": "recall", "inputs": {"words": "Brody farmer", "subject": "misc"}}, session=sid)
    must("Sample cousin Brody, a farmer" in found, f"plain recall with a subject missed kin's people: {found[:300]}")
    mine = agent_tool("general", "advisor", "run_skill", {"skill": "recall", "inputs": {"subject": "misc"}}, session=sid)
    must("kin #" not in mine, f"a subject with no words read other domains too: {mine[:300]}")
    return ("a line about Brody offered to general was turned back to kin › people and taken there; keep_here kept one "
            "about us; a line with no one in it went through; plain recall found kin's line by words across a subject; a "
            "subject alone read only general"), f"/d/general/chat/{rid}"


def t55():
    """AI (step 2h fix): advisor hears *Brody got a new tractor* in a chat; whatever it first offers, the Save tray it
    leaves points to kin › people, where Brody lives (a script checks the offer it made)."""
    from hq.record import get_run
    from hq.domains import ROOT as R
    rid0, _ = session("general", "advisor", [], "Brody setup")
    kin_with_brody(rid0, get_run(rid0)["input"]["session"])
    where = press("/talk", agent="general/advisor", message="Brody got a new tractor. Offer to keep that.")
    rid = int(re.search(r"/chat/(\d+)", where).group(1))
    sid = get_run(rid)["input"]["session"]
    deadline, got = time.time() + 300, None
    while time.time() < deadline and got is None:
        for f in sorted((R / "data" / "offers").glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
            o = json.loads(f.read_text(encoding="utf-8"))
            if o.get("session") == sid and o["items"]:
                got = o
                break
        time.sleep(3)
    must(got, "advisor made no offer within 5 minutes")
    x = got["items"][0]
    must(x["domain"] == "kin", f"advisor's Save tray points to {x['domain']} › {x['section']}, not kin")
    return f"advisor's Save tray: {x['domain']} › {x['section']}: \"{x['title']}\"", f"/d/general/chat/{rid}"


def t56():
    """Search everywhere locates, top-down reads (owner, 2026-11-13). look with words says where lines with those words
    are (group › domain › section, how many, a title or two), never the lines; the chat's Found in chip has one row per
    step, and a step that found lines opens to its groups and domains: a search everywhere from the places it gave, a
    read from the lines it got; an older recall that read every domain is shown as a search everywhere."""
    remember("gauchat-finances", "financial-adviser", kind="fact", subject="income", title="Sample Zorbex pay", text="Zorbex pays 10 a month")
    remember("general", "advisor", kind="fact", subject="misc", title="Sample Zorbex note", text="Zorbex is a sample thing")
    where = agent_tool("general", "advisor", "look", {"words": "Zorbex"})
    must("Finances (sample) (gauchat-finances) › income · 1 line" in where and "General (sample) (general) › misc · 1 line" in where,
         f"look with words didn't say where Zorbex is: {where[:400]}")
    must("pays 10 a month" not in where, "look with words gave a line's words, not just where it is")
    none = agent_tool("general", "advisor", "look", {"words": "Qwxyzzy"})
    must("nothing" in none, f"look with words for nothing: {none[:200]}")
    stamp = "2026-11-13T09:22:00Z"
    use = lambda i, name, inp: {"type": "assistant", "timestamp": stamp, "message": {"role": "assistant", "model": "claude-sonnet-5-5",
                                "content": [{"type": "tool_use", "id": i, "name": name, "input": inp}]}}
    res = lambda i, said: {"type": "user", "timestamp": stamp, "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": i, "content": said}]}}
    read = "Done (run #2, in gauchat-finances's History): Found 1\n\n## Found\n- #4 fact · Sample Zorbex pay: Zorbex pays 10 a month"
    old = ("Done (run #3, in general's History): Found 2\n\n## Found\n- gauchat-finances #4 fact · Sample Zorbex pay: x\n"
           "- #9 fact · Sample Zorbex note: y")
    chat = [{"type": "user", "timestamp": stamp, "message": {"role": "user", "content": "Zorbex?"}},
            use("l1", "mcp__hq__look", {"words": "Zorbex"}), res("l1", where),
            use("r1", "mcp__hq__run_skill", {"skill": "gauchat-finances/recall", "inputs": {"subject": "income"}}), res("r1", read),
            use("r2", "mcp__hq__run_skill", {"skill": "recall", "inputs": {"words": "Zorbex"}}), res("r2", old),
            {"type": "assistant", "timestamp": stamp, "message": {"role": "assistant", "model": "claude-sonnet-5-5",
                                                                  "content": [{"type": "text", "text": "Zorbex pays 10."}]}}]
    rid, _ = session("general", "advisor", chat, "Zorbex")
    ev = [e for e in json.loads(page(f"/d/general/chat/{rid}/events"))["events"] if e["t"] == "step"]
    texts = [e["text"] for e in ev]
    must(texts == ["Searched everywhere for “Zorbex”", "Read Finances › Finances (sample) › income", "Searched everywhere for “Zorbex”"],
         f"the steps say {texts}")
    t = lambda e: sorted((tuple(x["path"]), x["domain"], x["section"], x["n"]) for x in e.get("tree") or [])
    must(t(ev[0]) == [(("Finances",), "Finances (sample)", "income", 1), (("General",), "General (sample)", "misc", 1)],
         f"the search's places are {t(ev[0])}")
    must(t(ev[1]) == [(("Finances",), "Finances (sample)", "income", 1)], f"the read's place is {t(ev[1])}")
    must(t(ev[2]) == [(("Finances",), "Finances (sample)", "", 1), (("General",), "General (sample)", "", 1)],
         f"the old recall's places are {t(ev[2])}")
    must("v-find-tree" in page(f"/d/general/chat/{rid}"), "the chat page doesn't draw the group and domain list")
    look("the chip: Found in 2 domains · 3 steps; each step a row; the search opens to Finances › Finances (sample) › income "
         "and General › General (sample) › misc, folders for groups, books for domains", f"/d/general/chat/{rid}")
    return ("look with words gave where Zorbex is, not the line; the chip's steps: a search, a read of income, an old "
            "recall shown as a search, each with its groups and domains"), f"/d/general/chat/{rid}"


def t57():
    """Balance (step 2i, owner 2026-11-13): once a domain's lines are done, HQ review flags its sections: over 60 current
    lines is too big, 1 or fewer after 60 days too small (a new one gets 60 days). The agent's suggestions are checked
    and counted (split by a word in the titles, merge into another section, keep) and drawn as cards; a Submit has HQ do
    the OK'd ones, moving lines the 2g way, and puts off Keep as is; a suggestion HQ didn't draw is refused. review
    everything lists every section; review auto only says how many wait."""
    import sqlite3
    from hq.balancing import STATE
    rv = lambda **i: agent_tool("general", "advisor", "run_skill", {"skill": "hq/review", "inputs": i})
    db_path = folder_of("gauchat-finances") / "data" / "memory.sqlite"
    # the debt line first: it makes the memory when T57 runs on its own (in the full set, T36 made it already)
    remember("gauchat-finances", "financial-adviser", kind="fact", subject="debts", title="Sample card debt", text="$200")
    with sqlite3.connect(db_path) as db:  # in the full set, T36's debt line is there too: debts starts with only ours
        db.execute("update items set archived = 1 where subject in ('debts', 'spending', 'accounts') and title != 'Sample card debt'")
    with sqlite3.connect(db_path) as db:
        for n in range(62):
            db.execute("insert into items (kind, subject, title, text, date, archived, uses, pinned) values ('note', 'spending', ?, ?, '2026-11-01', 0, 0, 0)",
                       (f"Sample {'Alpha' if n % 2 else 'Beta'} spend", f"${n}"))
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({"gauchat-finances": {"debts": {"since": "2026-01-01"}}}), encoding="utf-8")
    early = rv(domain="gauchat-finances", lines="[]", left=0, closed="gauchat-finances")
    must("isn't done yet" in early and "spending · 62" in early,
         f"HQ let the review close gauchat-finances before its sections were balanced: {early[:300]}")
    said = rv(domain="gauchat-finances", balance="[]")
    must("spending · 62 current lines · too big" in said and "debts · 1 current line · too small" in said,
         f"HQ didn't flag spending (too big) and debts (too small): {said[:400]}")
    must("budget ·" not in said, "a new section was flagged before its 60 days")
    auto = block_of(rv(auto="[]", waiting=0), "review-auto")
    must({(x["section"], x["reason"]) for x in auto.get("sections") or []} >= {("spending", "too big"), ("debts", "too small")},
         f"review auto's block doesn't say which sections wait: {auto.get('sections')}")
    sug = [{"section": "spending", "do": "split", "why": "62 lines", "into": [
               {"name": "alpha", "card": "sample alpha spending", "match": "Alpha"}, {"name": "beta", "card": "sample beta spending", "match": "Beta"}]},
           {"section": "debts", "do": "merge", "into": "accounts", "why": "one line after 60 days"}]
    bad = rv(domain="gauchat-finances", balance=json.dumps([{"section": "nope", "do": "keep", "why": "x"}]))
    must("has no section" in bad, f"a suggestion for a section that isn't there wasn't refused: {bad[:200]}")
    cards = rv(domain="gauchat-finances", balance=json.dumps(sug))
    blk = block_of(cards, "review-balance")
    look("the balance cards: spending (62, too big) holds and shows its lines, with Split it (alpha 31, beta 31; "
         "Suggested), Split it another way, Keep as is, Not now; debts (1, too small) with Merge it into (a menu, "
         "accounts picked), Keep as is, Not now", f"/d/hq/run/{rid_in(cards)}")
    res = {r["section"]: r.get("result") for r in blk["items"]}
    must(res == {"spending": "alpha 31 · beta 31", "debts": "accounts · 1 line"}, f"the cards say {res}")
    sp = next(r for r in blk["items"] if r["section"] == "spending")
    must(len(sp["lines"]) == 62 and sp["lines"][0].startswith("Sample ") and "accounts" in {o["name"] for o in sp["others"]},
         f"spending's card doesn't carry its lines and the other sections: {len(sp.get('lines') or [])} lines")
    with urllib.request.urlopen(HQ + f"/d/hq/run/{rid_in(cards)}", timeout=60) as r:
        html = r.read().decode("utf-8")
    must(all(x in html for x in ("Split it another way", "Merge it into", "Keep as is", "Not now", "show all 62", "Suggested",
                                  "too small: 1 line or fewer after 60 days", 'value="budget"')),
         "the cards don't show every option, the lines, the reason and the merge menu")
    every_out = rv(domain="gauchat-finances", balance=json.dumps(sug), every=True)
    every = block_of(every_out, "review-balance")
    must({r["section"] for r in every["items"] if r.get("plain")} >= {"income", "budget"}, f"review everything didn't list every section: {every}")
    stands = rv()
    must("gauchat-finances: nothing to look at" not in stands and "done" not in stands.split("gauchat-finances:", 1)[-1].split("\n", 1)[0],
         f"a balance run counted as reviewing gauchat-finances' lines, so a review would skip it: {stands[:300]}")
    rid, _ = session("general", "advisor", [], "Balance")
    post = lambda choices: urllib.request.urlopen(urllib.request.Request(
        HQ + f"/d/general/chat/{rid}/balance", data=json.dumps({"domain": "gauchat-finances", "choices": choices}).encode(),
        headers={"Content-Type": "application/json"}, method="POST"), timeout=120)
    for bad, what in (([{"section": "budget", "choice": "merge", "into": "goals"}], "a card HQ review didn't draw"),
                      ([{"section": "debts", "choice": "merge", "into": "nope"}], "a merge into a section that isn't there"),
                      ([{"section": "debts", "choice": "split"}], "a split HQ review didn't suggest"),
                      ([{"section": "spending", "choice": "another", "how": " "}], "another way without how")):
        try:
            post(bad)
            must(False, f"{what} was done")
        except urllib.error.HTTPError as e:
            must(e.code == 409, f"{what} got {e.code}")
    with post([{"section": "spending", "choice": "another", "how": "by month"}, {"section": "debts", "choice": "later"}]) as r:
        got = json.loads(r.read().decode("utf-8"))["said"]
    must(got == ["Split spending another way: by month", "Not now debts"], f"HQ said {got}")
    must(sum(1 for r in memory_rows("gauchat-finances") if not r["archived"] and r["subject"] == "spending") == 62,
         "another way or Not now changed lines")
    with post([{"section": "spending", "choice": "split"}, {"section": "debts", "choice": "keep"}]) as r:
        got = json.loads(r.read().decode("utf-8"))["said"]
    must(got == ["Split spending: alpha 31, beta 31", "Keep debts as is"], f"HQ said {got}")
    with urllib.request.urlopen(HQ + f"/d/hq/run/{rid_in(every_out)}", timeout=60) as r:
        html = r.read().decode("utf-8")
    must("Done · balance of gauchat-finances" in html and "Split spending into alpha (31) and beta (31)" in html
         and "Kept debts as is" in html and "Not asked again until" in html and "Split it another way" not in html,
         "after Submit, the block doesn't turn into what HQ did")
    rows = [r for r in memory_rows("gauchat-finances") if not r["archived"]]
    by = {k: sum(1 for r in rows if r["subject"] == k) for k in ("alpha", "beta", "spending", "debts")}
    must(by == {"alpha": 31, "beta": 31, "spending": 0, "debts": 1}, f"after the split: {by}")
    opts = (folder_of("gauchat-finances") / "toolkits" / "memory" / "remember.md").read_text(encoding="utf-8")
    must("alpha" in opts and "beta" in opts and "spending" not in opts.split("options:", 1)[1].split("]", 1)[0],
         "remember's sections weren't updated: alpha and beta in, spending out")
    must(json.loads(STATE.read_text(encoding="utf-8"))["gauchat-finances"]["debts"].get("keep_until"), "Keep as is didn't put debts off")
    again = rv(domain="gauchat-finances", balance="[]")
    must("in balance" in again, f"after the split and the keep, HQ still flags: {again[:300]}")
    closed = rv(domain="gauchat-finances", lines="[]", left=0, closed="gauchat-finances")
    must("Review of gauchat-finances: done" in closed, f"once balanced, the review still couldn't close the domain: {closed[:300]}")
    return ("the review couldn't close the domain before its balance; each card showed what it holds, its lines and every "
            "option (split, another way, merge into a menu, keep, not now), and after Submit turned into what HQ did; another way and Not now changed nothing; spending (62) flagged too big and debts (1, 60+ days) too small, a new section not; the cards counted alpha 31 · "
            "beta 31; Submit split spending and kept debts; a forged suggestion was refused; review everything listed every "
            "section; review auto listed the two waiting"), f"/d/general/chat/{rid}"


def t58():
    """An ask's budget is a real limit (owner, 2026-11-13: gmail used 174,546 of 150k, and its answer was thrown away).
    HQ counts the asked agent's tokens as it works, each model call once, and stops it past its limit: the ask pauses,
    and the chat shows a card, Keep going or Stop. Asked again before you pick, it says it's still paused and runs
    nothing. One that finished keeps its answer even if its last call went over."""
    from hq.asks import decide_paused, ok_in_session, watch
    from hq.chat import outcome
    from hq.record import add_current, end_current, get_current, reserve_id
    call = lambda i, n: json.dumps({"type": "assistant", "message": {"id": i, "usage": {"input_tokens": n - 10, "output_tokens": 10}}})
    stream = [call("m1", 60), call("m1", 60), call("m2", 50), json.dumps({"type": "result", "result": "hi", "usage": {"input_tokens": 110}})]
    stopped = []
    res, used, paused = watch(stream, 100, lambda: stopped.append(1))
    must(paused and res is None and used == 110 and stopped, f"past 100 it didn't pause at once: {paused} {used} {stopped}")
    res, used, paused = watch(stream, 200, lambda: stopped.append(2))
    must(not paused and res and res["result"] == "hi" and used == 110 and stopped == [1], f"under the limit: {paused} {used}")
    res, used, paused = watch([call("m1", 60), json.dumps({"type": "result", "result": "done", "usage": {"input_tokens": 260}})],
                              200, lambda: stopped.append(3))
    must(not paused and res["result"] == "done", "an ask that finished over its limit lost its answer")
    rid, _ = session("testbed", "helper", [], "Budget")
    from hq.record import get_run
    sid = get_run(rid)["input"]["session"]
    q = "Sample: what colour is the sky?"
    ok_in_session("testbed", "helper", "outsider", q, sid)
    ask = reserve_id()
    add_current(id=ask, domain="testbed", kind="ask", what="outsider", title="outsider · asked by helper", started_by="agent:helper",
                input={"question": q}, state="paused", started=time.time(), step="over-budget",
                saved={"asked_in": sid, "own": "sample-session", "used": 21000, "limit": 20000, "did": []})
    try:
        said = agent_tool("testbed", "helper", "ask_agent", {"agent": "outsider", "question": q}, session=sid)
        must(f"still paused at its limit (run #{ask})" in said, f"asking again before you picked: {said[:200]}")
        must(get_current(ask)["state"] == "paused", "asking again before you picked started it")
        o = outcome({"content": said})
        must(o.get("budget") == ask and o["how"] == "warn", f"the chat doesn't draw the card: {o}")
        must("budgetCard" in page(f"/d/testbed/chat/{rid}"), "the chat page has no Keep going / Stop card")
        s = json.loads(page(f"/d/testbed/chat/{rid}/budget/{ask}"))
        must(s == {"state": "waiting", "agent": "outsider", "used": 21000, "limit": 20000}, f"the card says {s}")
        post = lambda c: urllib.request.urlopen(urllib.request.Request(HQ + f"/d/testbed/chat/{rid}/budget/{ask}?choice={c}", method="POST"), timeout=60)
        try:
            post("extend")
            must(False, "a choice that isn't Keep going or Stop was taken")
        except urllib.error.HTTPError as e:
            must(e.code == 400, f"a wrong choice got {e.code}")
        must(decide_paused(ask, "stop"), "Stop wasn't recorded")
        must(not decide_paused(ask, "keep"), "a second pick was taken")
        try:
            post("keep")
            must(False, "the card took a pick after you'd chosen")
        except urllib.error.HTTPError as e:
            must(e.code == 409, f"a pick after you'd chosen got {e.code}")
        s = json.loads(page(f"/d/testbed/chat/{rid}/budget/{ask}"))
        must(s["state"] == "stop", f"after Stop the card says {s}")
    finally:
        end_current(ask)
    return ("past its limit the ask paused at once (each call counted once); one that finished kept its answer; asked "
            "again before you picked, it said still paused and ran nothing; the chat drew Keep going / Stop; Stop was "
            "recorded, a second pick refused"), f"/d/testbed/chat/{rid}"


def t59():
    """With AI (owner, 2026-11-13): outsider with a 1k budget pauses at its limit; Keep going picks up its same session
    and pauses again; Stop has it answer with what it has, and the run records both picks."""
    from hq.asks import decide_paused, ok_in_session
    from hq.record import get_current, get_run
    f = folder_of("testbed") / ".claude" / "agents" / "outsider.md"
    before = f.read_text(encoding="utf-8")
    f.write_text(before.replace("tokens: 20k", "tokens: 1k"), encoding="utf-8", newline="\n")
    try:
        rid, _ = session("testbed", "helper", [], "Budget with AI")
        sid = get_run(rid)["input"]["session"]
        q = "What colour is the sky on a clear day?"
        ok_in_session("testbed", "helper", "outsider", q, sid)
        ask = lambda: agent_tool("testbed", "helper", "ask_agent", {"agent": "outsider", "question": q}, session=sid)
        a1 = ask()
        m = re.search(r"paused at its limit \(run #(\d+)\)", a1)
        must(m, f"with 1k it didn't pause: {a1[:200]}")
        n = int(m.group(1))
        must(decide_paused(n, "keep"), "Keep going wasn't recorded")
        a2 = ask()
        must(f"paused at its limit (run #{n})" in a2, f"Keep going didn't go on and pause again under the same run: {a2[:200]}")
        must(decide_paused(n, "stop"), "Stop wasn't recorded")
        a3 = ask()
        must(f"answered (run #{n}" in a3 and "what it found so far" in a3, f"Stop didn't answer with what it had: {a3[:300]}")
        r = get_run(n)
        picks = [d.get("over_budget") for d in r["did"] if d.get("over_budget")]
        must(picks == ["keep", "stop"] and get_current(n) is None, f"the run records {picks}")
    finally:
        f.write_text(before, encoding="utf-8", newline="\n")
    return (f"outsider paused at 1k, went on after Keep going and paused again, answered after Stop "
            f"({r['cost']['tokens']:,} tokens): \"{a3.strip().splitlines()[-1][:80]}\""), f"/d/testbed/run/{n}"


def sample_domain(rid: int, sid: str, name: str, lines: dict[str, list[str]]) -> None:
    """A sample domain in work, made the 2e way, its sections each with a few lines (T60)."""
    oid = re.search(r"offer ([0-9a-f]{8})", agent_tool("general", "advisor", "offer_new", {
        "type": "domain", "name": name, "title": name.capitalize(), "card": f"sample {name}", "group": "work",
        "sections": [{"name": sec, "card": f"sample {sec}"} for sec in lines]}, session=sid)).group(1)
    press(f"/d/general/chat/{rid}/save/{oid}?i=0&choice=ok")
    for sec, texts in lines.items():
        for t in texts:
            sv = re.search(r"offer ([0-9a-f]{8})", agent_tool("general", "advisor", "offer_save", {"items": [
                {"domain": name, "section": sec, "title": f"{name.capitalize()}: {t}", "text": t}]}, session=sid)).group(1)
            press(f"/d/general/chat/{rid}/save/{sv}?i=0&choice=ok")


def post_json(path: str, body: dict | None = None) -> tuple[int, dict]:
    req = urllib.request.Request(HQ + path, data=json.dumps(body or {}).encode(), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8") or "{}")


def t60():
    """Archive or merge a domain, in HQ review (step 2j, owner 2026-11-14: part of review, not the domain's page). A
    domain quiet for 90 days (nothing saved or read) isn't done until hq/review drew its card with archive; asked
    anytime, the same card. Archive: gone from its group, Talk, saving and review; its lines stay and search everywhere
    finds them, tagged archived; its page and its group's Archived list have Bring back. Merge: each section to a
    section of any domain, or a new one (a taken name refused), lines moved the 2g way, then archived. Keep as is: not
    asked for 6 months. Only a card HQ drew can be answered, once; HQ and general can't be archived."""
    import os
    import sqlite3
    from hq.archiving import quiet
    from hq.domains import load_domains, load_groups
    from hq.record import connect, get_run
    rv = lambda **i: agent_tool("general", "advisor", "run_skill", {"skill": "hq/review", "inputs": i})
    rid, _ = session("general", "advisor", [], "Archive")
    sid = get_run(rid)["input"]["session"]
    sub = lambda body: post_json(f"/d/general/chat/{rid}/archive", body)
    sample_domain(rid, sid, "shelf", {"notes": ["Sample Quokka note"]})
    sample_domain(rid, sid, "oldjob", {"stubs": ["Sample Oct stub"], "misc": ["Sample Wombat login"]})
    must("Archive or merge" not in page("/d/shelf"), "the domain's page still has the Archive or merge card")
    must("can't be archived" in rv(domain="general", archive="yes"), "HQ drew a card to archive general")
    must(sub({"domain": "shelf", "choice": "archive"})[0] == 409, "HQ archived shelf with no card drawn")
    card = block_of(rv(domain="shelf", archive="yes", pick="archive", why="Sample: nothing new"), "review-archive")
    must(card["quiet"] == 0 and card["rows"][0]["section"] == "notes", f"shelf's card: {card}")
    code, got = sub({"domain": "shelf", "choice": "archive"})
    must(code == 200 and got["said"] == "Archived shelf" and got["done"][0]["text"] == "Archived shelf", f"archiving shelf: {code} {got}")
    must(sub({"domain": "shelf", "choice": "archive"})[0] == 409, "the same card was answered twice")
    work = next(g for g in load_groups() if g["name"] == "work")
    must(all(d["name"] != "shelf" for d in work["domains"]) and [d["name"] for d in work["archived"]] == ["shelf"],
         "shelf is still in work's domains, or not in its Archived list")
    must("v-arc-li" in page("/g/work") and "Bring back" in page("/g/work"), "work's page has no Archived list with Bring back")
    where = agent_tool("general", "advisor", "look", {"words": "Quokka"})
    must("(archived)" in where and "(shelf)" in where, f"search everywhere didn't find shelf's line tagged archived: {where[:300]}")
    back = agent_tool("general", "advisor", "offer_save", {"items": [{"domain": "shelf", "section": "notes", "title": "x", "text": "y"}]}, session=sid)
    must("is archived" in back, f"a line was offered to archived shelf: {back[:200]}")
    from hq.reviewing import where_it_stands
    must("shelf:" not in where_it_stands(), "review still lists archived shelf")
    sp = page("/d/shelf")
    must("Archived " in sp and "Bring back" in sp, "shelf's page doesn't say it's archived")
    must(post_json("/d/shelf/bring-back")[0] == 200, "Bring back failed")
    must(any(d["name"] == "shelf" for d in next(g for g in load_groups() if g["name"] == "work")["domains"]), "shelf isn't back in work")
    must("(archived)" not in agent_tool("general", "advisor", "look", {"words": "Quokka"}), "shelf's lines still tagged archived after Bring back")
    # oldjob goes quiet: its runs, lines and domain.md 100 days old
    old = time.time() - 100 * 86400
    with connect() as db:
        db.execute("UPDATE runs SET started = ? WHERE domain = 'oldjob'", (old,))
    with sqlite3.connect(folder_of("oldjob") / "data" / "memory.sqlite") as db:
        db.execute("update items set last_used = NULL")
    os.utime(folder_of("oldjob") / "domain.md", (old, old))
    must(quiet("oldjob") >= 99 and not quiet("shelf"), f"quiet: oldjob {quiet('oldjob')}, shelf {quiet('shelf')}")
    early = rv(domain="oldjob", lines="[]", left=0, closed="oldjob")
    must("isn't done yet" in early and "quiet" in early and "archive yes" in early,
         f"HQ let the review close quiet oldjob before its card: {early[:300]}")
    drew = rv(domain="oldjob", archive="yes", pick="merge", why="Sample: the job ended")
    card = block_of(drew, "review-archive")
    must(card["quiet"] >= 99 and card["pick"] == "merge", f"oldjob's card: {card}")
    look("oldjob's Archive or merge card, quiet 100 days, Merge suggested (Submit works only from a chat)", f"/d/hq/run/{rid_in(drew)}")
    bad = [{"section": "stubs", "domain": "gauchat-finances", "into": "income"}, {"section": "misc", "domain": "general", "new": "misc"}]
    code, got = sub({"domain": "oldjob", "choice": "merge", "moves": bad})
    must(code == 409 and "already has misc" in got.get("detail", ""), f"a new section with a name taken wasn't refused: {code} {got}")
    code, got = sub({"domain": "oldjob", "choice": "merge", "moves": bad[:1]})
    must(code == 409 and "Say where misc goes" in got.get("detail", ""), f"a merge leaving a section out wasn't refused: {code} {got}")
    good = bad[:1] + [{"section": "misc", "domain": "general", "new": "misc-oldjob"}]
    code, got = sub({"domain": "oldjob", "choice": "merge", "moves": good})
    must(code == 200, f"the merge failed: {code} {got}")
    texts = [d["text"] for d in got["done"]]
    must(texts == ["stubs → gauchat-finances › income", "misc → general › misc-oldjob (new)", "Archived oldjob"], f"the done card says {texts}")
    stub = memory_row("gauchat-finances", "Oldjob: Sample Oct stub")
    must(stub["subject"] == "income" and stub["extra"].get("moved_from", "").startswith("oldjob#"), f"the stub line: {stub}")
    must(memory_row("general", "Oldjob: Sample Wombat login")["subject"] == "misc-oldjob", "the login line isn't in misc-oldjob")
    must(not [r for r in memory_rows("oldjob") if not r["archived"]], "oldjob still has live lines")
    must(next(d for d in load_domains() if d["name"] == "oldjob")["archived"], "oldjob isn't archived")
    must("misc → general › misc-oldjob (new)" in page("/d/oldjob"), "oldjob's page doesn't show what the merge did")
    must("Done · oldjob" in page(f"/d/hq/run/{rid_in(drew)}"),
         "the review run's card didn't turn into what HQ did")
    # Keep as is: shelf, quiet too, kept for 6 months
    with connect() as db:
        db.execute("UPDATE runs SET started = ? WHERE domain = 'shelf'", (old,))
    os.utime(folder_of("shelf") / "domain.md", (old, old))
    must(quiet("shelf"), "shelf isn't quiet")
    kept = rv(domain="shelf", archive="yes", pick="keep", why="Sample")
    html = page(f"/d/hq/run/{rid_in(kept)}")
    must("Archive or merge · shelf" in html and "Keep as is" in html and "quiet: nothing saved or read" in html
         and "+ new section" in html and "hqArchiveSubmit" in html, "the run page doesn't draw shelf's card")
    code, got = sub({"domain": "shelf", "choice": "keep"})
    must(code == 200 and got["said"] == "Keep shelf as is" and not quiet("shelf"), f"Keep as is: {code} {got}, quiet {quiet('shelf')}")
    return ("the card is in review, not on the page; shelf archived from its card (out of work, saving and review, its line "
            "found tagged archived), brought back, then kept 6 months; quiet oldjob held the review until its card, then "
            "merged: stubs into finances › income, misc as general's new misc-oldjob (misc refused as taken), lines moved, "
            "archived; a card not drawn or answered twice refused; general refused"), f"/d/hq/run/{rid_in(kept)}"

def reach(domain: str, agent: str) -> set:
    """Everything an agent can reach, as HQ's hook and tool server decide it (no AI): each skill in any domain it may run
    (the hook lets it through and the skill's started_by lists it), each agent it may ask, each source and level, and
    HQ's look and offer_save tools (T61)."""
    from hq.access import HQ_ASK_AGENT, HQ_LOOK, HQ_OFFER_SAVE, HQ_RUN_SKILL, card, check
    from hq.domains import load_domains
    from hq.parts import load_agents, load_skills
    doms = load_domains()
    home = next(d for d in doms if d["name"] == domain)
    a = next(x for x in load_agents(home) if x["name"] == agent)
    c = card(home, a)
    cwd = str(home["folder"])
    got = set()
    for d in doms:
        caller = agent if d["name"] == domain else f"{domain}/{agent}"
        for k in load_skills(d):
            ref = k["name"] if d["name"] == domain else f"{d['name']}/{k['name']}"
            if check(c, HQ_RUN_SKILL, {"skill": ref}, cwd) is None and ref in (a.get("skills") or []) and caller in [
                    s.get("agent") for s in k.get("started_by") or [] if isinstance(s, dict)]:
                got.add(("skill", f"{d['name']}/{k['name']}"))
        for x in load_agents(d):
            ref = x["name"] if d["name"] == domain else f"{d['name']}/{x['name']}"
            if check(c, HQ_ASK_AGENT, {"agent": ref}, cwd) is None:
                got.add(("ask", f"{d['name']}/{x['name']}"))
    got |= {(lv, f"{s['domain']}/{s['name']}") for s in c["sources"] for lv in s["levels"]}
    got |= {(t, "") for t in (HQ_LOOK, HQ_OFFER_SAVE) if check(c, t, {}, cwd) is None}
    return got


def t61():
    """Shared skills (step 12b-1, owner 2026-11-14). A toolkit skill an agent may start in many domains is one line on its
    card, with the base's inputs once, and its file says it once: `every/recall` in the agent's skills list (each domain's
    version still names who may start it: a base has no started_by, C14). Advisor's and financial-adviser's reach is exactly the same in the one-line form as written
    out per domain; a domain without the toolkit is refused, even with a skill called recall that lets advisor start it;
    a new domain made the 2e way is reached with no line added for it."""
    import re
    from hq.access import HQ_RUN_SKILL, card, card_note, check
    from hq.domains import load_domains
    from hq.parts import load_agents
    who = [("general", "advisor"), ("gauchat-finances", "financial-adviser")]
    before = {w: reach(*w) for w in who}
    must(("skill", "gauchat-finances/recall") in before[who[0]], f"advisor can't recall in finances to begin with: {sorted(before[who[0]])[:6]}")
    adv = folder_of("general") / ".claude" / "agents" / "advisor.md"
    text = adv.read_text(encoding="utf-8")
    m = re.search(r"^skills: \[(.*)\]$", text, re.M)
    keep = [s.strip() for s in m.group(1).split(",") if not s.strip().endswith(("remember", "recall"))]
    adv.write_text(text[:m.start(1)] + ", ".join(["every/remember", "every/recall"] + keep) + text[m.end(1):], encoding="utf-8", newline="\n")
    broken = failures()
    must(not broken, "checks fail in the one-line form: " + "; ".join(f"{b['rule']} {b['domain']}/{b['part']}: {b['what']}" for b in broken[:3]))
    after = {w: reach(*w) for w in who}
    for w in who:
        must(after[w] == before[w], f"{w[1]}'s reach changed: gained {sorted(after[w] - before[w])}, lost {sorted(before[w] - after[w])}")
    gen = next(d for d in load_domains() if d["name"] == "general")
    note = card_note(card(gen, next(a for a in load_agents(gen) if a["name"] == "advisor")))
    line = next((ln for ln in note.splitlines() if ln.startswith("- remember, recall: in every domain")), "")
    must(line and "gauchat-finances/recall:" not in note and "  - recall: words (text, optional), subject (pick-one, optional)" in note,
         f"advisor's card hasn't the one line with the base's inputs once: {note[:600]}")
    # testbed has no memory toolkit: a skill of its own called recall, built like a version and letting advisor start it, isn't reached
    tb = folder_of("testbed")
    own = tb / ".claude" / "skills" / "recall" / "SKILL.md"
    own.parent.mkdir(parents=True, exist_ok=True)
    own.write_text((folder_of("general") / ".claude" / "skills" / "recall" / "SKILL.md").read_text(encoding="utf-8")
                   .replace("domain: general", "domain: testbed").replace("{agent: advisor}", "{agent: general/advisor}"),
                   encoding="utf-8", newline="\n")
    dm = tb / "domain.md"
    dm_text = dm.read_text(encoding="utf-8")
    dm.write_text(re.sub(r"^skills: \[", "skills: [recall, ", dm_text, count=1, flags=re.M), encoding="utf-8", newline="\n")
    try:
        a = next(x for x in load_agents(gen) if x["name"] == "advisor")
        no = check(card(gen, a), HQ_RUN_SKILL, {"skill": "testbed/recall"}, str(gen["folder"]))
        must("testbed/recall" not in a["skills"] and no and "isn't in its skills list" in no,
             f"advisor reaches testbed/recall without the memory toolkit on there: {no}")
        h = hook("general", "advisor", "mcp__hq__run_skill", {"skill": "testbed/recall", "inputs": {}})
        must(h["decision"] == "deny", f"the hook let advisor run testbed/recall: {h['decision']}")
    finally:
        dm.write_text(dm_text, encoding="utf-8", newline="\n")
        shutil.rmtree(own.parent)
    # a new domain the 2e way: advisor reaches it, and nothing names it in advisor.md or advisor in its versions
    rid, _ = session("general", "advisor", [], "Shared")
    from hq.record import get_run
    sample_domain(rid, get_run(rid)["input"]["session"], "pantry", {"shelves": ["Sample jar of beans"]})
    must("pantry" not in adv.read_text(encoding="utf-8"), "advisor.md got a line for pantry")
    now = reach("general", "advisor")
    must({("skill", "pantry/recall"), ("skill", "pantry/remember")} <= now and now - after[who[0]] <= {("skill", "pantry/recall"), ("skill", "pantry/remember")},
         f"advisor's reach after pantry: gained {sorted(now - after[who[0]])}")
    found = agent_tool("general", "advisor", "run_skill", {"skill": "pantry/recall", "inputs": {"words": "beans"}})
    must("Sample jar of beans" in found, f"pantry/recall didn't find the line: {found[:200]}")
    return (f"advisor's reach ({len(after[who[0]])} things) and financial-adviser's ({len(after[who[1]])}) are the same in the "
            f"one-line form; its card is {len(note):,} characters with \"{line[:60]}…\"; testbed/recall (no memory toolkit) "
            "refused; new pantry reached with no line added"), "/d/general/agent/advisor"


def t62():
    """The map, slice 1 (step 12b-2, owner 2026-11-14): the information map is drawn from the files each time. Every top
    group is on it in order, then HQ; each domain under its group (a group inside a group under that one); each domain's
    sources, memory first with its sections and their live counts; a source behind a connector says the service outside
    HQ it comes from. Home links to it. (Opening, 2 at most and zoom are the page's script: checked by hand.)"""
    import json as _json
    from hq.domains import load_domains, load_groups
    from hq.memory import is_memory, memory_path, sections as msecs
    from hq.parts import load_sources
    html = page("/map")
    m = re.search(r'<script id="hqmapdata" type="application/json">(.*?)</script>', html, re.S)
    must(m, "the map page has no map data")
    tree = _json.loads(m.group(1))
    groups = load_groups()
    tops = [g["title"] for g in groups if not g["parent"]]
    got = [g["name"] for g in tree["groups"]]
    must(got == tops + ["HQ"], f"the map's groups are {got}, not {tops + ['HQ']}")
    every = {}

    def walk(n, path):
        every[n["id"]] = (n, path)
        for k in n.get("children") or []:
            walk(k, path + [n["name"]])
    for g in tree["groups"]:
        walk(g, [])
    by = {g["name"]: g for g in groups}
    for g in groups:
        for d in g["domains"]:
            n, path = every.get(d["name"], (None, None))
            want = [by[x]["title"] for x in [*reversed([p for p in _ups(g, by)]), g["name"]]]
            must(n and n["kind"] == "domain" and path == want, f"{d['name']} isn't under {' › '.join(want)} on the map: {path}")
            srcs = load_sources(d)
            names = [k["name"] for k in n["children"]]
            must(sorted(names) == sorted(s["name"] for s in srcs), f"{d['name']}'s sources on the map are {names}")
            mem = next((s for s in srcs if is_memory(s)), None)
            if mem:
                mn = n["children"][0]
                must(mn["kind"] == "memory", f"{d['name']}'s memory isn't first: {names}")
                want_secs = {x["name"]: x["count"] for x in msecs(d, memory_path(d, mem))}
                must({k["name"]: k["lines"] for k in mn["children"]} == want_secs, f"{d['name']}'s sections or counts differ: {mn['children'][:3]}")
            for s in srcs:
                c = (s.get("where") or {}).get("connector") if isinstance(s.get("where"), dict) else None
                k = next(k for k in n["children"] if k["name"] == s["name"])
                must(bool(k.get("outside")) == bool(c), f"{d['name']}/{s['name']} outside is {k.get('outside')}, connector {c}")
    hq = every.get("hq")
    must(hq and hq[1] == ["HQ"], "HQ's domain isn't under HQ on the map")
    must('href="/map"' in hub(), "Home doesn't link to the map")
    gm = every.get("testbed/mail") or next((v for v in every.values() if v[0].get("outside")), None)
    return (f"{len(tree['groups'])} groups ({', '.join(got)}), {sum(1 for v in every.values() if v[0]['kind'] == 'domain')} domains, "
            f"every source and section count as in the files; outside: {gm[0]['name']} ← {gm[0]['outside']}" if gm else
            f"{len(tree['groups'])} groups, as in the files"), "/map"


def _ups(g: dict, by: dict):
    """The groups above g, nearest first."""
    while g.get("parent"):
        g = by[g["parent"]]
        yield g["name"]


def t63():
    """The map, slice 2 (step 12b-2, owner 2026-11-14): the access view is HQ's own permission check, drawn. For every
    agent, its asks are the agents HQ lets it ask, and what it reaches is its own data line plus the data lines of the
    skills HQ lets it run, nothing more: write or an act is *change*, read alone *read*; a source behind a connector adds
    its outside service; an agent with the web uses the web. The map leaves out a skill on an agent's list that doesn't
    name it in started_by (the hook refuses it)."""
    import json as _json
    from hq.domains import load_domains
    from hq.mapping import outside_of
    from hq.parts import load_agents, load_skills, load_sources
    html = page("/map")
    m = re.search(r'<script id="hqaccessdata" type="application/json">(.*?)</script>', html, re.S)
    must(m, "the map page has no access data")
    acc = _json.loads(m.group(1))
    doms = {d["name"]: d for d in load_domains()}
    skills = {f"{d}/{k['name']}": k for d in doms for k in load_skills(doms[d])}
    srcs = {f"{d}/{s['name']}": s for d in doms for s in load_sources(doms[d])}
    seen = 0
    for d in doms.values():
        for a in load_agents(d):
            got = next((x for x in acc["agents"] if x["id"] == f"{d['name']}/{a['name']}"), None)
            must(got, f"{d['name']}/{a['name']} isn't on the map")
            r = reach(d["name"], a["name"])
            must(set(got["asks"]) == {t for k, t in r if k == "ask"}, f"{a['name']} asks {got['asks']} on the map, HQ lets it ask {sorted(t for k, t in r if k == 'ask')}")
            want: dict[str, str] = {}

            def lines(home, data):
                for ref, lv in (data or {}).items():
                    dom, _, name = str(ref).rpartition("/")
                    t = f"{dom or home}/{name}"
                    how = "w" if any(x != "read" for x in lv or []) else "r"
                    want[t] = "w" if how == "w" or want.get(t) == "w" else "r"
                    s = srcs.get(t)
                    if s and outside_of(s):
                        o = "out:" + outside_of(s)
                        want[o] = "w" if how == "w" or want.get(o) == "w" else "r"
            lines(d["name"], a.get("data"))
            for k, t in r:
                if k == "skill":
                    lines(t.split("/")[0], skills[t].get("data"))
            if a.get("web"):
                want["out:the web"] = "r"
            have = {x["target"]: x["how"] for x in got["reach"]}
            must(have == want, f"{a['name']}'s reach on the map differs: extra {sorted(set(have) - set(want))}, "
                               f"missing {sorted(set(want) - set(have))}, kind {sorted(t for t in have if t in want and have[t] != want[t])}")
            seen += 1
    helper = next(x for x in acc["agents"] if x["id"] == "testbed/helper")
    how = {x["target"]: x["how"] for x in helper["reach"]}
    must(how.get("testbed/letters") == "w" and how.get("testbed/mail") == "r", f"helper's send on letters isn't change or mail isn't read: {how}")
    return (f"{seen} agents: asks and reach match HQ's own check; helper changes letters (send) and reads mail; "
            f"outside: {', '.join(acc['outside'])}"), "/map"


def t65():
    """The map, slice 3 (step 12b-2, owner 2026-11-14): one agent's reach. The skills each agent can run on the map are
    exactly the ones HQ lets it run (on its list and named by the skill's started_by); the page has the One agent view.
    (The card tree itself is the page's script: checked by hand.)"""
    import json as _json
    from hq.domains import load_domains
    from hq.parts import load_agents
    html = page("/map")
    must('data-view="one"' in html and 'data-key="one"' in html, "the map has no One agent view or key")
    acc = _json.loads(re.search(r'<script id="hqaccessdata" type="application/json">(.*?)</script>', html, re.S).group(1))
    n = 0
    for d in load_domains():
        for a in load_agents(d):
            got = next(x for x in acc["agents"] if x["id"] == f"{d['name']}/{a['name']}")
            want = {t for k, t in reach(d["name"], a["name"]) if k == "skill"}
            must(set(got["runs"]) == want, f"{a['name']} runs {sorted(got['runs'])} on the map, HQ lets it run {sorted(want)}")
            n += len(want)
    return f"{len(acc['agents'])} agents, {n} skills they can run, each as HQ allows; the One agent view and its key are on the page", "/map"


def t64():
    """A source's rows (step 12b-2, owner 2026-11-14): read only, in HQ. Memory by section (newest first, its count
    the section's live count, a search narrows it); a local file source's rows, newest first; a source behind a
    connector has none. The source page's bottom button is View rows (memory has no Open); a domain's memory sections
    and the map's leaves link to them."""
    import json as _json
    import urllib.error
    from hq.domains import load_domains
    from hq.memory import memory_path, section_counts
    from hq.parts import load_sources
    remember("general", "advisor", kind="fact", subject="misc", title="Map rows sample A", text="first", key="map-rows-a")
    remember("general", "advisor", kind="fact", subject="misc", title="Map rows sample B", text="second", key="map-rows-b")
    gen = next(d for d in load_domains() if d["name"] == "general")
    mem = next(s for s in load_sources(gen) if s["name"] == "memory")
    n = section_counts(memory_path(gen, mem)).get("misc", 0)
    html = page("/d/general/source/memory/rows?section=misc")
    must(f"{n} rows in misc" in html or (n == 1 and "1 row in misc" in html), f"misc's rows don't say {n}: {re.findall(r'hq-rows-count[^<]*>([^<]*)', html)}")
    must(0 < html.find("Map rows sample B") < html.find("Map rows sample A"), "the newest line isn't first")
    one = page("/d/general/source/memory/rows?section=misc&q=sample%20A")
    must("1 row in misc" in one and "Map rows sample B" not in one, "the search didn't narrow to one row")
    notes = folder_of("testbed") / "data" / "notes.json"
    notes.parent.mkdir(parents=True, exist_ok=True)
    notes.write_text(_json.dumps([{"text": "note one", "day": "2026-11-01"}, {"text": "note two", "day": "2026-11-02"},
                                  {"text": "note three", "day": "2026-11-03"}]), encoding="utf-8")
    nh = page("/d/testbed/source/notes/rows")
    must("3 rows" in nh and 0 < nh.find("note three") < nh.find("note one"), "notes' rows aren't 3, newest first")
    try:
        page("/d/testbed/source/mail/rows")
        must(False, "a source behind a connector shows rows")
    except urllib.error.HTTPError as e:
        must(e.code == 404, f"mail's rows gave {e.code}")
    sp = page("/d/general/source/memory")
    must("View rows" in sp and ">Open<" not in sp.replace("</span>Open", ">Open<"), "memory's page hasn't View rows, or still has Open")
    must("View rows" in page("/d/testbed/source/notes") and "Open" in page("/d/testbed/source/notes"), "notes' page hasn't View rows and Open")
    must('href="/d/general/source/memory/rows?section=misc"' in page("/d/general"), "general's memory sections don't open their rows")
    m = re.search(r'<script id="hqmapdata" type="application/json">(.*?)</script>', page("/map"), re.S)
    must("/d/general/source/memory/rows?section=misc" in m.group(1), "the map's misc leaf doesn't link to its rows")
    return (f"misc: {n} rows, newest first, search narrows to 1; notes: 3 rows newest first; mail (connector): none; "
            "View rows on memory's page; general's sections and the map's leaves link to rows"), "/d/general/source/memory/rows?section=misc"


def t66():
    """Schedules, seen (step 12c-1, owner 2026-11-15): a schedule line's next run for each kind of every; Testbed's page
    lists its own (Schedules and watches) and Home gives the big picture (counts, Coming up, by domain); a broken line
    is C20, off on its row, and names only the line, so the skill itself still runs. Nothing fires yet. Adding a
    schedule is a small change; a watch, or another agent, is big."""
    from datetime import datetime
    from hq.triggers import next_run, read_schedule
    sun = datetime(2026, 11, 15, 10, 0)  # a Sunday
    want = [({"every": "day", "at": "06:00"}, sun, datetime(2026, 11, 16, 6, 0)),
            ({"every": "day", "at": 360}, sun, datetime(2026, 11, 16, 6, 0)),  # unquoted 06:00 comes from YAML as 360
            ({"every": "day", "at": "10:00"}, sun, datetime(2026, 11, 16, 10, 0)),  # exactly now: the next one
            ({"every": "Sunday", "at": "18:00"}, sun, datetime(2026, 11, 15, 18, 0)),
            ({"every": "Monday", "at": "06:00"}, datetime(2026, 11, 16, 7, 0), datetime(2026, 11, 23, 6, 0)),
            ({"every": "hour"}, datetime(2026, 11, 15, 10, 40), datetime(2026, 11, 15, 11, 0)),
            ({"every": "5 minutes"}, datetime(2026, 11, 15, 23, 57), datetime(2026, 11, 16, 0, 0)),
            ({"every": "2 weeks", "from": "2026-11-08", "at": "18:00"}, sun, datetime(2026, 11, 22, 18, 0)),
            ({"every": "2 weeks", "from": "2026-11-08", "at": "18:00"}, datetime(2026, 11, 1), datetime(2026, 11, 8, 18, 0))]
    for line, now, at in want:
        spec, err = read_schedule(line)
        must(err is None and next_run(spec, now) == at, f"{line} at {now}: {err or next_run(spec, now)}, wanted {at}")
    for bad in [{"every": "Funday"}, {"every": "day"}, {"every": "hour", "at": "06:00"}, {"every": "2 weeks", "at": "18:00"},
                {"every": "day", "at": "25:00"}, {"every": "day", "at": "06:00", "show": "loud"}, {"evry": "day"}]:
        must(read_schedule(bad)[1], f"{bad} wasn't refused")
    skills = folder_of("testbed") / ".claude" / "skills"
    files = {k: skills / k / "SKILL.md" for k in ("log-note", "make-note")}
    before = {k: f.read_text(encoding="utf-8") for k, f in files.items()}
    from hq.drafts import speed  # adding, changing or removing a schedule is small (owner, 2026-11-15); a watch or an agent is big
    def size(new_text):
        return speed([{"domain": "testbed", "path": ".claude/skills/log-note/SKILL.md", "folder": folder_of("testbed"),
                       "text": new_text, "remove": False, "whole": False, "new_domain": False}])
    said = re.search(r"^started_by: \[(.*)\]$", before["log-note"], re.M)
    with_line = lambda extra: before["log-note"].replace(said.group(0), f"started_by: [{said.group(1)}, {extra}]")
    must(size(with_line('{ schedule: { every: day, at: "06:00" } }')) == ("small", "log-note's schedule"),
         f"adding a schedule isn't small: {size(with_line('{ schedule: { every: day, at: \"06:00\" } }'))}")
    must(size(with_line("{ watch: { source: notes } }"))[0] == "big", "adding a watch isn't big")
    must(size(with_line("{ agent: outsider }"))[0] == "big", "letting another agent start it isn't big")
    def line(k, said):
        text = before[k]
        old = re.search(r"^started_by: \[(.*)\]$", text, re.M)
        files[k].write_text(text.replace(old.group(0), f"started_by: [{old.group(1)}, {{ schedule: {said} }}]"), encoding="utf-8")
    try:
        line("log-note", '{ every: day, at: "06:00", show: quiet, input: { text: "Morning", count: 1, kind: Idea } }')
        line("make-note", "{ every: Funday }")
        from html import unescape
        html = unescape(page("/d/testbed"))
        must("Schedules and watches" in html, "Testbed's page has no Schedules and watches")
        must(re.search(r"log-note</span><span class=\"hq-m\">every day 06:00 · next: (today|tomorrow) 06:00", html),
             "log-note's row doesn't say every day 06:00 and its next run")
        must("off: every: Funday isn't a time HQ knows</span>" in html, "make-note's broken line isn't off on its row")
        home = unescape(hub())
        must("v-trg" in home and "Coming up" in home and "By domain" in home, "Home's Schedules and watches has no big picture")
        must(re.search(r"Schedules</div><div class=\"v-trg-v\">5<", home), "Home doesn't count 5 schedules (Testbed's 2, General's check-in, reminder and advisor's look-ahead, 12c-5)")
        must(re.search(r"Need a look</div><div class=\"v-trg-v v-trg-bad\">1<", home), "Home doesn't count 1 needing a look")
        must(re.search(r"v-trg-w\">(today|tomorrow) 06:00</span><span>log-note</span><span class=\"hq-m v-trg-d\">Testbed", home),
             "Coming up doesn't show log-note at 06:00 in Testbed")
        bad = [f for f in failures("testbed") if f["rule"] == "C20"]
        must(len(bad) == 1 and bad[0]["part"] == "make-note › schedule", f"C20 isn't one failure for make-note's line: {bad}")
        must(not [f for f in failures("testbed") if f["part"] in ("log-note", "make-note")], "a broken schedule blocks its skill")
        look("Testbed's Schedules and watches: log-note, and make-note off", "/d/testbed")
    finally:
        for k, f in files.items():
            f.write_text(before[k], encoding="utf-8")
    must(not [f for f in failures("testbed") if f["rule"] == "C20"], "C20 stays after the line is put back")
    return "next runs right for day, weekday, hour, minutes, 2 weeks; a schedule is a small change, a watch big; Testbed's rows and Home's counts and Coming up; C20 off on its row only", "/d/testbed"


def t67():
    """A part change, OK'd in the chat (owner, 2026-11-15): builder's small change (change-part, waiting at
    small-change) is a card in its chat with what changes and the checks; No, OK and Change (which needs a comment)
    decide it there, the same as in Ready for you, and deciding it in Ready for you shows on the card. A big change
    (part-rollout) gets the same card at its review: what it can reach and who starts it is read from the draft, and the
    tester's tests from their results (the whole big path needs AI: T16, by hand)."""
    import json as _json
    from hq.changecard import reach_rows, tests_of
    from hq.chat import outcome
    rid, _ = session("hq", "builder", [], "Card")
    f = folder_of("testbed") / ".claude" / "skills" / "log-note" / "SKILL.md"
    before = f.read_text(encoding="utf-8")
    draft = lambda d: f"=== testbed/.claude/skills/log-note/SKILL.md\n" + before.replace(
        "description: Write one note, with every kind of input", f"description: {d}")
    card = lambda n: _json.loads(page(f"/d/hq/chat/{rid}/change/{n}"))
    def choose(n, choice, comment=""):
        try:
            return _json.loads(press(f"/d/hq/chat/{rid}/change/{n}?choice={choice}&comment={urllib.parse.quote(comment)}"))
        except urllib.error.HTTPError as e:
            return _json.loads(e.read().decode("utf-8"))
    def send(d):
        said = skill_as("hq", "builder", "change-part", change=f"log-note says {d}", draft=draft(d))
        got = outcome({"content": said})
        must(got.get("change"), f"the chat doesn't make a card from change-part's answer: {said[:200]}")
        return got["change"]
    try:
        n = send("One note, every kind of input")
        c = card(n)
        must(c["card"] and c["state"] == "waiting" and c["size"] == "small", f"the card isn't a small change waiting: {c}")
        must(c["title"] == "Change log-note's description", f"the card's title: {c['title']}")
        lines = c["files"][0]["lines"]
        must(c["files"][0]["file"] == "testbed/.claude/skills/log-note/SKILL.md" and c["files"][0]["count"] == 2
             and "+description: One note, every kind of input" in lines and "-description: Write one note, with every kind of input" in lines,
             f"the card's file isn't its changed lines: {c['files']}")
        must(c["checks"], "the card has no checks")
        bad = choose(n, "change")
        must(bad.get("error", "").startswith("Change needs a comment") and bad["state"] == "waiting", f"Change with no comment wasn't refused: {bad}")
        no = choose(n, "no")
        must(no["state"] == "done" and no["said"] == "No · nothing changed", f"No on the card: {no}")
        must(f.read_text(encoding="utf-8") == before, "No changed the file")
        again = choose(n, "ok")
        must(again.get("error") == "It's already decided", f"a decided card took a second choice: {again}")
        n = send("Write one note, all kinds of input")
        ok = choose(n, "ok")
        if ok["state"] == "working":  # still writing it: a moment later
            ok = wait_for("the change to be written", lambda: (x := card(n))["state"] == "done" and x, 10)
        must(ok["state"] == "done" and ok["said"] == "OK · it's live", f"OK on the card: {ok}")
        must("description: Write one note, all kinds of input" in f.read_text(encoding="utf-8"), "OK didn't write the change")
        n = send("Notes, one at a time")
        press(f"/d/hq/run/{n}/decide", choice="no", comment="")  # decided in Ready for you instead
        c = card(n)
        must(c["state"] == "done" and c["said"] == "No · nothing changed", f"the card doesn't show the choice made in Ready for you: {c}")
        must(card(rid)["card"] is False, "a run that isn't a part change got a card")
    finally:
        f.write_text(before, encoding="utf-8")
    new = ("=== testbed/.claude/skills/log-harvest/SKILL.md\n---\nname: log-harvest\ndescription: Log a harvest\ndomain: testbed\n"
           "inputs:\n  crop: { kind: text }\nsteps: script\ndata:\n  testbed/notes: [write]\nstarted_by: [human, { agent: helper }]\n---\nLog it.\n")
    reach = dict(reach_rows(new))
    must(reach.get("log-harvest (new) · reads and writes") == "testbed/notes: write" and reach.get("log-harvest (new) · started by") == "you, helper"
         and reach.get("log-harvest (new) · asks for") == "crop: kind: text", f"a new skill's reach isn't read from the draft: {reach}")
    tests = tests_of("✓ helper can start it\n✗ it refuses an empty crop\n  Its answer: it logged it")
    must(tests == [{"ok": True, "text": "helper can start it"}, {"ok": False, "text": "it refuses an empty crop Its answer: it logged it"}],
         f"the tester's results aren't read as tests: {tests}")
    look("A part change's card: ask builder for a small change in a chat", "/d/hq")
    return "a small change is a card in the chat; Change needs a comment; No, OK and Ready for you decide it; a big one's reach and tests read", f"/d/hq/chat/{rid}"


def t68():
    """A schedule fires (step 12c-2, owner 2026-11-15). With a fake clock: a new line waits for its next time; a due
    time starts once, within 3 minutes of it; a time HQ comes to later (it was off) is missed, never run, and only the
    latest of several; the row says how the last one went. C20 refuses a schedule that leaves out an input its part
    needs, and one on an agent (12c-5). For real, in the copy: log-note every minute, one good line (quiet) and one
    whose run fails: each runs once, Started by schedule; the good one stays out of Ready for you, the failed one waits
    there (started by its schedule); History's Started by has A schedule."""
    from datetime import datetime, timedelta
    from hq.domains import load_domains
    from hq.record import get_run, to_look
    from hq.triggers import key_of, load_state, read_schedule, row, tick, triggers_in
    spec, _ = read_schedule({"every": "day", "at": "06:00", "show": "quiet"})
    t = {"domain": "testbed", "kind": "skill", "target": "log-note", "type": "schedule", "error": None, "spec": spec,
         "said": {"every": "day", "at": "06:00", "show": "quiet"}, "href": "/d/testbed/skill/log-note", "next": datetime(2026, 11, 30, 6, 0),
         "n": 1, "act": "/d/testbed/skill/log-note/trigger/1"}
    fired, state = [], {}
    def fire(_):
        fired.append(1)
        return 10 ** 9 + len(fired)
    day = lambda d, h, m, sec=0: datetime(2026, 11, d, h, m, sec)
    go = lambda now: [x[0] for x in tick(now, [t], state, fire, settle_runs=False)]
    must(go(day(16, 5, 59)) == ["new"] and not fired, "a new line didn't just wait")
    must(go(day(16, 5, 59, 40)) == [] and not fired, "it fired before its time")
    must(go(day(16, 6, 0, 15)) == ["fire"] and len(fired) == 1, "06:00 didn't start it")
    must(go(day(16, 6, 0, 35)) == [] and go(day(16, 6, 2)) == [] and len(fired) == 1, "06:00 started it twice")
    k = key_of(t)
    state[k]["last"]["ok"] = True
    must(row(t, day(16, 9, 0), state=state)["tail"] == {"text": "last: today 06:00 ✓", "tone": "ok"}, f"the row's last: {row(t, day(16, 9, 0), state=state)}")
    state[k]["last"]["ok"] = False
    r = row(t, day(17, 5, 0), state=state)
    must(r["tail"]["text"] == "last: yesterday 06:00 failed" and r["tone"] == "fail", f"a failed last run on the row: {r}")
    must(go(day(17, 6, 10)) == ["missed"] and len(fired) == 1, "06:00 ten minutes late wasn't missed, or ran")
    must(row(t, day(17, 7, 0), state=state)["tail"] == {"text": "missed today 06:00", "tone": "warn"}, "the row doesn't say missed")
    must(go(day(20, 9, 0)) == ["missed"] and state[k]["missed"]["at"] == day(20, 6, 0).isoformat() and len(fired) == 1,
         "three days off: not one missed (the latest), or it caught up")
    must(go(day(20, 23, 0)) == [] and go(day(21, 6, 3)) == ["fire"] and len(fired) == 2, "it didn't carry on from the next time")
    late = dict(t, said={"every": "day", "at": "06:00"})  # a changed line is new: it never fires for a time already gone
    must(tick(day(22, 6, 1), [late], state, fire, settle_runs=False)[0][0] == "new" and len(fired) == 2, "a new line fired for a time already passed")
    tb = next(d for d in load_domains() if d["name"] == "testbed")
    f = folder_of("testbed") / ".claude" / "skills" / "log-note" / "SKILL.md"
    before = f.read_text(encoding="utf-8")
    said = re.search(r"^started_by: \[(.*)\]$", before, re.M)
    put = lambda *lines: f.write_text(before.replace(said.group(0), f"started_by: [{said.group(1)}, " + ", ".join(
        "{ schedule: " + x + " }" for x in lines) + "]"), encoding="utf-8")
    try:
        put('{ every: day, at: "06:00" }')
        err = next(x for x in triggers_in(tb) if x["target"] == "log-note")["error"]
        must(err and err.startswith("input text: needed"), f"a schedule leaving out a needed input isn't refused: {err}")
        must([x for x in failures("testbed") if x["rule"] == "C20" and x["part"] == "log-note › schedule"], "C20 doesn't name it")
        put('{ every: day, at: "06:00", input: { text: "x", count: 1, kind: Idea, colour: red } }')
        err = next(x for x in triggers_in(tb) if x["target"] == "log-note")["error"]
        must(err and err.startswith("input colour isn't one of log-note's inputs"), f"an input the skill hasn't isn't refused: {err}")
        good = '{ every: 1 minutes, show: quiet, input: { text: "From the clock", count: 1, kind: Idea } }'
        bad = '{ every: 1 minutes, input: { text: "Bad count", count: 0, kind: Idea } }'  # its script refuses count 0
        put(good, bad)
        must(not [x for x in failures("testbed") if x["rule"] == "C20"], "the two every-minute lines don't pass C20")
        lines = [x for x in triggers_in(tb) if x["target"] == "log-note"]
        keys = [key_of(x) for x in lines]
        wait_for("HQ's clock to see both lines", lambda: all(k in load_state() for k in keys), 40)
        wait_for("the next minute to start both", lambda: all((load_state()[k].get("last") or {}).get("run") for k in keys), 110)
    finally:
        f.write_text(before, encoding="utf-8")  # off again at once: each ran only once
    wait_for("both runs to be settled", lambda: all(load_state()[k]["last"].get("ok") is not None for k in keys), 60)
    ok_run, bad_run = (get_run(load_state()[k]["last"]["run"]) for k in keys)
    must(ok_run["started_by"] == "schedule" and ok_run["state"] == "done" and load_state()[keys[0]]["last"]["ok"],
         f"the good line's run: {ok_run}")
    must(any(x["text"] == "From the clock" for x in rows("testbed", "notes")), "the good run didn't write its note")
    must(not load_state()[keys[1]]["last"]["ok"] and bad_run["started_by"] == "schedule", f"the failing line's run: {bad_run}")
    waiting = [x["id"] for x in to_look()]
    must(ok_run["id"] not in waiting, "a quiet run that went fine waits in Ready for you")
    must(bad_run["id"] in waiting, "a failed scheduled run isn't in Ready for you")
    home = page("/")
    must(f"/d/testbed/run/{bad_run['id']}" in home and "started by its schedule · look" in home, "Ready for you doesn't show the failed run")
    must(f"/d/testbed/run/{ok_run['id']}" not in home, "the quiet run shows on Home")
    time.sleep(70)  # a minute more: the lines are gone, so nothing else starts
    from hq.record import runs_for
    by_clock = [x for x in runs_for("testbed") if x["started_by"] == "schedule"]
    must(len(by_clock) == 2, f"the clock started {len(by_clock)} runs, not 2")
    hist = page("/d/testbed")
    must('data-val="A schedule"' in hist and 'data-by="A schedule"' in hist, "History's Started by has no A schedule")
    look("Ready for you: log-note failed, started by its schedule; History filtered on A schedule", "/")
    return ("fake clock: a new line waits, a due time starts once, a late one is missed (only the latest), never caught up; "
            "C20 needs a schedule's inputs; for real, two lines ran once each by schedule, the quiet one out of Ready, the failed one in"), "/"


def t69():
    """Off, On and Run now (step 12c-3, owner 2026-11-15). With a fake clock: while a line is off its times pass (not
    run, not missed); On carries on from the next time. For real, in the copy, from the row's buttons: Off greys the
    row and never touches the part's file, Home counts it off and leaves it out of Coming up; Run now starts it at once
    (Started by schedule, quiet, so not in Ready for you) and leaves the next time where it was, even while off; On
    brings the next run back; Run now while its run is still going is refused (only one run)."""
    from datetime import datetime
    from html import unescape
    from hq.record import runs_for
    from hq.triggers import read_schedule, tick, turn
    spec, _ = read_schedule({"every": "day", "at": "06:00"})
    t = {"domain": "testbed", "kind": "skill", "target": "log-note", "type": "schedule", "error": None, "spec": spec,
         "said": {"every": "day", "at": "06:00"}, "href": "", "n": 1}
    fired, state = [], {}
    def fire(_):
        fired.append(1)
        return 10 ** 9 + len(fired)
    day = lambda d, h, m: datetime(2026, 11, d, h, m)
    go = lambda now: [x[0] for x in tick(now, [t], state, fire, settle_runs=False)]
    go(day(16, 5, 0))
    turn(t, on=False, now=day(16, 5, 30), state=state)
    must(go(day(16, 6, 0)) == [] and go(day(18, 7, 0)) == [] and not fired and "missed" not in list(state.values())[0],
         "an off line ran, or its passed times were noted missed")
    turn(t, on=True, now=day(18, 7, 30), state=state)
    must(go(day(18, 7, 31)) == [] and not fired, "On ran a time that passed while it was off")
    must(go(day(19, 6, 1)) == ["fire"] and len(fired) == 1, "after On it didn't carry on from the next time")
    skills = folder_of("testbed") / ".claude" / "skills"
    files = {k: skills / k / "SKILL.md" for k in ("log-note", "slow-step")}
    before = {k: f.read_text(encoding="utf-8") for k, f in files.items()}
    def line(k, said):
        old = re.search(r"^started_by: \[(.*)\]$", before[k], re.M)
        files[k].write_text(before[k].replace(old.group(0), f"started_by: [{old.group(1)}, {{ schedule: {said} }}]"), encoding="utf-8")
    act = "/d/testbed/skill/log-note/trigger/1"
    since = max((x["id"] for x in runs_for("testbed")), default=0)  # only this test's runs (T68 leaves some by schedule)
    by_clock = lambda what: [x for x in runs_for("testbed") if x["started_by"] == "schedule" and x["what"] == what and x["id"] > since]
    try:
        line("log-note", '{ every: day, at: "06:00", show: quiet, input: { text: "Run now note", count: 1, kind: Idea } }')
        line("slow-step", '{ every: day, at: "06:00", show: quiet, input: { seconds: 6 } }')
        written = files["log-note"].read_text(encoding="utf-8")
        html = unescape(page("/d/testbed"))
        must(f'action="{act}/run"' in html and f'action="{act}/off"' in html, "log-note's row has no Run now and Off")
        press(f"{act}/off")
        html = unescape(page("/d/testbed"))
        must(re.search(r"log-note</span><span class=\"hq-m\">off since today \d\d:\d\d · every day 06:00", html), "Off didn't grey the row with off since")
        must(f'action="{act}/on"' in html, "an off row has no On")
        must(files["log-note"].read_text(encoding="utf-8") == written, "Off changed log-note's file")
        home = unescape(hub())
        must(re.search(r"Off</div><div class=\"v-trg-v[^\"]*\">1<", home), "Home doesn't count it off")
        must(not re.search(r"v-trg-w\">[^<]*</span><span>log-note</span>", home), "an off line is in Coming up")
        press(f"{act}/run")  # Run now, while it's off
        ran = wait_for("Run now's run", lambda: by_clock("log-note"), 20)
        must(len(ran) == 1 and ran[0]["state"] == "done", f"Run now's run: {ran}")
        must(any(x["text"] == "Run now note" for x in rows("testbed", "notes")), "Run now didn't run log-note with the line's input")
        must(f"/d/testbed/run/{ran[0]['id']}" not in hub(), "a quiet Run now waits in Ready for you")
        html = unescape(page("/d/testbed"))
        must(re.search(r"last: today \d\d:\d\d ✓ \(run now\)", html), "the row doesn't say Run now went fine: "
             + str(re.findall(r"log-note</span><span class=\"hq-m\">.*?</span></span>", html)))
        press(f"{act}/on")
        html = unescape(page("/d/testbed"))
        must(re.search(r"log-note</span><span class=\"hq-m\">every day 06:00 · next: (today|tomorrow) 06:00", html), "On didn't bring its next run back")
        must(f'action="{act}/off"' in html, "an on row has no Off")
        slow = "/d/testbed/skill/slow-step/trigger/1/run"
        press(slow)
        press(slow)  # still going: refused
        wait_for("slow-step to end", lambda: (r := by_clock("slow-step")) and r, 30)
        time.sleep(1)
        must(len(by_clock("slow-step")) == 1, f"Run now while it was running started {len(by_clock('slow-step'))} runs")
        look("Testbed's rows with Run now and Off/On", "/d/testbed")
    finally:
        for k, f in files.items():
            f.write_text(before[k], encoding="utf-8")
    return "an off line's times pass (not run, not missed), On carries on; Off greys the row, file untouched, Home counts it; Run now runs at once, quiet, even off; a second Run now while running is refused", "/d/testbed"


def t70():
    """The season (step 12d-1, owner 2026-11-16). Seasons are whole sprints from sprint 1 (Sun 2026-10-25; Sunday sprints, owner
    2026-11-22): Fall 2026 is 10-25 – 12-19 (sprints 1–4), Winter 2027 12-20 – 03-13 (5–10), Spring 2027 starts 03-14. Home says Set up Fall 2026
    until it's started; setup is a draft showing the big goals from What guides us, each with nothing yet suggested;
    focus, a limit and season goals go in from the page, each a plan run Started by You; a season goal needs a big goal;
    status, drop and carry work (a carried one is in Winter 2027, from Fall 2026, and Winter's setup suggests nothing
    for it twice); Start makes it the season, with progress and its sprints."""
    from datetime import date
    from html import unescape
    from hq.plan import season_of, season_span, season_view
    fall, winter, spring = season_span("2026-fall"), season_span("2027-winter"), season_span("2027-spring")
    must((fall["start"], fall["end"], fall["sprints"]) == (date(2026, 10, 25), date(2026, 12, 19), [1, 2, 3, 4]), f"Fall 2026: {fall}")
    must((winter["start"], winter["end"], winter["sprints"]) == (date(2026, 12, 20), date(2027, 3, 13), list(range(5, 11))), f"Winter 2027: {winter}")
    must(spring["start"] == date(2027, 3, 14) and season_of(date(2026, 11, 16)) == "2026-fall" and season_of(date(2026, 12, 20)) == "2027-winter" and season_of(date(2026, 12, 19)) == "2026-fall",
         "Spring 2027's first day, or the season of a day, is off")
    remember("gauchat-finances", "financial-adviser", kind="fact", subject="goals", title="Goal: $500k sample net worth",
             text="Our sample money goal", key="goal-net-worth", frame="goals")
    remember("general", "advisor", kind="fact", subject="goals", title="Goal: 4+ sample kids", text="A sample family goal",
             key="goal-kids", frame="goals")
    money = memory_row("gauchat-finances", "Goal: $500k sample net worth")["id"]
    kids = memory_row("general", "Goal: 4+ sample kids")["id"]
    sid = season_of(date.today())
    name = season_span(sid)["name"]
    home = unescape(page("/"))
    must(f"Set up {name}" in home and "/d/general/season" in home, f"Home doesn't say Set up {name}")
    must(home.index("What guides us") < home.index(f"Set up {name}") < home.index("What we stand for"), "the season isn't first in What guides us")
    html = unescape(page("/d/general/season"))
    must("draft" in html and "$500k sample net worth" in html and "4+ sample kids" in html, "setup isn't a draft with the big goals")
    must("A season goal for" not in html and "nothing this season" in html, "setup still suggests a season goal per big goal (owner: from our data, not the big goals)")
    must(all(f"plSuggest('{w}', this)" in html for w in ("focus", "limits", "goal")), "setup lacks a Suggest button for focus, limits or a season goal")
    back = f"/d/general/season/{sid}"
    go = lambda **form: press("/d/general/plan", back=back, **form)
    go(do="season", season=sid, focus="The baby, and money steady")
    go(do="season", season=sid, limits="No pay until 01-11 | 2027-01-11")
    said = urllib.parse.unquote(go(do="goal", season=sid, title="Settle the sauna plan"))
    must("big" in said and not [r for r in rows("general", "plan") if r.get("kind") == "goal"], f"a season goal with no big goal went in: {said}")
    go(do="goal", season=sid, title="Baby arrives safely", big=f"general#{kids}", big_title="4+ sample kids", done_when="home and well")
    go(do="goal", season=sid, title="Stay inside the budget", big=f"gauchat-finances#{money}", big_title="$500k sample net worth")
    go(do="goal", season=sid, title="Budget going", big=f"gauchat-finances#{money}", big_title="$500k sample net worth")
    go(do="goal", season=sid, title="Try a cheaper phone plan", big=f"gauchat-finances#{money}", big_title="$500k sample net worth")
    go(do="goal", season=sid, title="Finish HQ", big="none")  # its own goal, no big goal (owner, 2026-11-16)
    goals = {r["title"]: r["id"] for r in rows("general", "plan") if r.get("kind") == "goal"}
    go(do="goal", id=goals["Budget going"], status="done")
    go(do="goal", id=goals["Try a cheaper phone plan"], status="dropped")
    go(do="carry", id=goals["Stay inside the budget"])
    v = season_view(sid)
    must(v["focus"] == "The baby, and money steady" and [(l["text"], l["until"]) for l in v["limits"]] == [("No pay until 01-11", "2027-01-11")], f"focus or limits: {v['focus']} {v['limits']}")
    must([g["title"] for g in v["cols"][0]["goals"]] == ["Baby arrives safely", "Finish HQ"] and [g["title"] for g in v["cols"][2]["goals"]] == ["Budget going"]
         and v["dropped"] == 1 and v["carried"] == 1, f"the board: {[[g['title'] for g in c['goals']] for c in v['cols']]}")
    nxt = season_span(next_season_id(sid))
    w = season_view(nxt["id"])
    must([(g["title"], g["from_name"]) for g in w["goals"]] == [("Stay inside the budget", name)], f"the carried goal in {nxt['name']}: {w['goals']}")
    carry = [x["title"] for x in __import__("hq.plan", fromlist=["x"]).suggestions(w)["goals"] if x.get("carry")]
    must(carry == ["Baby arrives safely", "Finish HQ"], f"{nxt['name']}'s setup should suggest carrying the unfinished ones, not the carried one: {carry}")
    must(next_season_id(__import__("hq.plan", fromlist=["x"]).prev_season("2027-winter")) == "2027-winter", "the season before Winter 2027 isn't Fall 2026")
    by_you = [x for x in __import__("hq.record", fromlist=["x"]).runs_for("general") if x["what"] == "plan"]
    must(len(by_you) >= 9 and all(x["started_by"] == "human" for x in by_you), f"the changes aren't plan runs Started by You: {len(by_you)}")
    html = unescape(page(back))
    must('name="limits" value="-"' in html, "a limit's Done in setup wouldn't take it off")
    go(do="season", season=sid, limits="-")
    must(season_view(sid)["limits"] == [], "Done didn't take the limit off")
    go(do="season", season=sid, state="on")
    html = unescape(page("/d/general/season"))
    must("draft" not in html and "Change focus" in html and "1 of 3 season goals done" in html, "Start didn't make it the season, with its progress")
    must("4+ sample kids</b><div>1 season goal" in html and "$500k sample net worth</b><div>1 season goal" in html
         and "No big goal</b><div>1 season goal" in html, "the big goal tiles don't count the season goals (and the one with no big goal)")
    must(f"{fall['sprints'][0]} · 10-25" in html or sid != "2026-fall", "the sprints aren't on the season page")
    home = unescape(page("/"))
    must(f"Set up {name}" not in home and "season goals done" in home, "Home doesn't show the season once it's started")
    must(not [f for f in failures("general") if f["part"] == "plan"], "the plan skill fails a check")
    look("The season page: focus, limits, big goal tiles, progress, the season goals board", "/d/general/season")
    return (f"Fall 2026 is 10-25 – 12-19 (sprints 1–4), Winter 2027 12-20 – 03-13; setup showed both big goals, with Suggest for focus, limits and a season goal; "
            f"focus, a limit and 4 season goals went in as plan runs by you (none without a big goal); done, dropped and carried to {nxt['name']}; "
            "Finish HQ with no big goal; Start: progress 1 of 3, tiles counted"), "/d/general/season"


def next_season_id(sid: str) -> str:
    from hq.plan import next_season
    return next_season(sid)


def t73():
    """Suggest (step 12d-1, owner 2026-11-16; AI, --all): pressed, General's suggest skill reads our data and comes back
    with 2–3 focus lines, 2–3 limits with an end, or one season goal with a real big goal and done when; nothing is
    saved, and each press is a run in History, Started by You."""
    from datetime import date
    from hq.plan import season_of
    remember("gauchat-finances", "financial-adviser", kind="fact", subject="goals", title="Goal: $500k sample net worth",
             text="Our sample money goal", key="goal-net-worth", frame="goals")
    money = memory_row("gauchat-finances", "Goal: $500k sample net worth")["id"]
    remember("general", "advisor", kind="fact", subject="misc", title="No pay until the new job starts", text="No paycheck until 2027-01-11",
             key="season-no-pay", frame="season")
    sid = season_of(date.today())
    from hq.plan import sprint_of, sprint_start
    due = (sprint_start(sprint_of(date.today()) + 1) + __import__("datetime").timedelta(days=3)).isoformat()
    cal = folder_of("general") / "data" / "calendar.json"
    cal.parent.mkdir(parents=True, exist_ok=True)
    cal.write_text(json.dumps([{"id": 1, "date": due, "time": "", "title": "Sample baby due", "note": "", "removed": False, "every": "", "count": False}]), encoding="utf-8")
    before = len(rows("general", "plan"))
    got = {}
    for what in ("focus", "limits", "goal"):
        said = json.loads(press("/d/general/plan/suggest", what=what, season=sid))
        must(said["items"] and said["run"], f"Suggest {what} gave nothing: {said['said']}")
        must(all(x.get("text") and x.get("why") for x in said["items"]), f"a {what} suggestion lacks its words or why: {said['items']}")
        got[what] = said
    must(2 <= len(got["focus"]["items"]) <= 3 and 2 <= len(got["limits"]["items"]) <= 3, "not 2–3 focus lines and limits")
    must(all(x.get("until") for x in got["limits"]["items"]), f"a limit has no end: {got['limits']['items']}")
    g = got["goal"]["items"][0]
    must(g.get("big") == f"gauchat-finances#{money}" and g.get("done_when"), f"the season goal's big goal or done when: {g}")
    from hq.plan import sprint_of, sprint_start
    nxt = sprint_of(date.today()) + 1
    days = {(sprint_start(nxt) + __import__("datetime").timedelta(days=d)).isoformat() for d in range(14)}
    for what in ("sprint-focus", "todos"):
        said = json.loads(press("/d/general/plan/suggest", what=what, season=sid, sprint=nxt))
        must(said["items"] and all(x.get("text") and x.get("why") for x in said["items"]), f"Suggest {what} for sprint {nxt}: {said}")
        got[what] = said
    must(all(x["day"] in days | {""} and x["goal"] for x in got["todos"]["items"]), f"a suggested to-do's day or goal: {got['todos']['items']}")
    must(len(rows("general", "plan")) == before, "Suggest saved something")
    from hq.record import get_run
    must(all(get_run(x["run"])["started_by"] == "human" for x in got.values()), "a Suggest run isn't Started by You")
    return f"focus: {got['focus']['items'][0]['text']} · limit: {got['limits']['items'][0]['text']} · goal: {g['text']}", "/d/general/season"


def t71():
    """The sprint and its to-dos (step 12d-2, owner 2026-11-16). The sprint we're in has its page: focus, the season's
    goals as tiles in plain words, a progress bar, one Add a to-do, the Board (To do, Doing, Waiting, Done) and Two
    weeks (the calendar's events on their day, to-dos on theirs, No day below). A to-do serves a season goal or is a
    one-off; status, day, drop and move work, each a plan run by You; a moved one is in the next sprint, from this one.
    The season page's sprints open their page, a season goal says how far along it is, Home shows the sprint."""
    from datetime import date, timedelta
    from html import unescape
    from hq.plan import season_of, sprint_of, sprint_start, sprint_view
    today = date.today()
    sid, n = season_of(today), sprint_of(today)
    remember("general", "advisor", kind="fact", subject="goals", title="Goal: 4+ sample kids", text="A sample family goal", key="goal-kids", frame="goals")
    kids = memory_row("general", "Goal: 4+ sample kids")["id"]
    go = lambda **form: press("/d/general/plan", back=f"/d/general/sprint/{n}", **form)
    go(do="goal", season=sid, title="Baby arrives safely", big=f"general#{kids}", big_title="4+ sample kids")
    go(do="season", season=sid, focus="The baby", state="on")
    goal = next(r["id"] for r in rows("general", "plan") if r.get("kind") == "goal")
    start = sprint_start(n)
    day1, day2 = (start + timedelta(days=2)).isoformat(), (start + timedelta(days=4)).isoformat()
    cal = folder_of("general") / "data" / "calendar.json"
    cal.parent.mkdir(parents=True, exist_ok=True)
    cal.write_text(json.dumps([{"id": 1, "date": day1, "time": "", "title": "Sample dentist", "note": "", "removed": False, "every": "", "count": False},
                               {"id": 2, "date": "1990-" + start.strftime("%m-%d"), "time": "", "title": "Sample birthday", "note": "", "removed": False, "every": "year", "count": True}]),
                   encoding="utf-8")
    go(do="sprint", sprint=n, focus="Car seat and freezer meals")
    go(do="todo", sprint=n, title="Car seat installed", goal=goal, day=day1)
    go(do="todo", sprint=n, title="Buy a mouse trap", goal="none", day="-")
    go(do="todo", sprint=n, title="Freezer meals", goal=goal)
    go(do="todo", sprint=n, title="Call the broker", goal="none")
    said = urllib.parse.unquote(go(do="todo", sprint=n, goal=goal))
    must("title" in said, f"a to-do with no name went in: {said}")
    ids = {r["title"]: r["id"] for r in rows("general", "plan") if r.get("kind") == "todo"}
    go(do="todo", id=ids["Car seat installed"], status="done")
    go(do="todo", id=ids["Freezer meals"], day=day2)
    go(do="todo", id=ids["Buy a mouse trap"], status="waiting")
    go(do="todo", id=ids["Call the broker"], status="dropped")
    go(do="move", id=ids["Freezer meals"])
    v = sprint_view(n)
    must(v["focus"] == "Car seat and freezer meals", f"the sprint's focus: {v['focus']}")
    must([[t["title"] for t in c["todos"]] for c in v["cols"]] == [[], [], ["Buy a mouse trap"], ["Car seat installed"]], f"the board: {[[t['title'] for t in c['todos']] for c in v['cols']]}")
    must(v["dropped"] == 1 and v["moved"] == 1 and v["progress"]["done"] == 1 and v["progress"]["of"] == 2, f"counts: {v['dropped']} {v['moved']} {v['progress']}")
    nxt = sprint_view(n + 1)
    must([(t["title"], t["from"], t["day"]) for t in nxt["todos"]] == [("Freezer meals", n, "")], f"the moved to-do in sprint {n + 1}: {nxt['todos']}")
    html = unescape(page("/d/general/sprint"))
    must(f"Sprint {n} · " in html and "Car seat and freezer meals" in html and "1 of 2 done" in html, "the sprint page lacks its name, focus or progress")
    must("Baby arrives safely</b><div>1 to-do done, 0 left" in html, "the season goal tile doesn't say it in plain words")
    must(all(x in html for x in ("To do · 0", "Doing · 0", "Waiting · 1", "Done · 1", "Dropped · 1 · Moved on · 1")), "the Board's columns or counts")
    must('data-day="' + day1 + '"' in html and "Sample dentist" in html and "Sample birthday" in html, "Two weeks lacks the calendar's events")
    dayhtml = html[html.index('data-day="' + day1 + '"><div class="hq-m">'):]  # the day's box, not a card's data-day
    dayhtml = dayhtml[:dayhtml.index('class="v-pl-day', 10)]
    must("Sample dentist" in dayhtml and "Car seat installed" in dayhtml, f"the to-do and the event aren't on their day: {dayhtml[:600]}")
    must('class="v-pl-week" hidden' not in html, "a week of Two weeks is hidden: a dated to-do there doesn't show (owner, 2026-11-16)")
    must('class="v-pl-noday' in html and "Buy a mouse trap" in html[html.index('class="v-pl-noday'):], "a to-do with no day isn't under No day")
    must(re.search(r'<span class="v-pl-tag v-tint-\w+">Baby arrives safely</span>', html) and "one-off" in html, "a card doesn't show its season goal, or one-off")
    season = unescape(page(f"/d/general/season/{sid}"))
    must(f'href="/d/general/sprint/{n}"' in season and "1 of 2 to-dos done" in season, "the season page's sprint doesn't open it, or its goal doesn't say how far along")
    home = unescape(page("/"))
    must(f"Sprint {n} · " in home and "1 of 2 to-dos done" in home and "/d/general/sprint" in home, "Home doesn't show the sprint")
    from hq.record import runs_for
    must(all(x["started_by"] == "human" for x in runs_for("general") if x["what"] == "plan"), "a change isn't a plan run by You")
    must(not [f for f in failures("general") if f["part"] in ("plan", "suggest")], "plan or suggest fails a check")
    look("The sprint: focus, season goal tiles, progress, Board and Two weeks with the calendar", "/d/general/sprint")
    return (f"sprint {n}: focus, 4 to-dos (one refused with no name); done, waiting, dropped and moved to sprint {n + 1} (from {n}); "
            "the tile says 1 to-do done, 0 left; Two weeks has the dentist and the car seat on their day, the mouse trap under No day"), "/d/general/sprint"


def t72():
    """The check-in (step 12d-4, owner 2026-11-16). One page: look back on sprint n (Refresh money runs budget and
    transactions for that sprint and net worth, as you, and their blocks show; its to-dos done and not; How did it go?
    is kept), then look ahead on sprint n+1 in draft: its focus, the season goal tiles, the unfinished to-dos offered to
    Move (nothing moves without it), the same Board, Two weeks and Add a to-do, and Suggest buttons (AI, T73). Start
    closes the check-in and the sprint page links to it."""
    from datetime import date
    from html import unescape
    from hq.plan import season_of, sprint_of, sprint_view
    from hq.record import runs_for
    today = date.today()
    sid, n = season_of(today), sprint_of(today)
    remember("general", "advisor", kind="fact", subject="goals", title="Goal: 4+ sample kids", text="A sample family goal", key="goal-kids", frame="goals")
    kids = memory_row("general", "Goal: 4+ sample kids")["id"]
    back = f"/d/general/checkin/{n}"
    go = lambda **form: press("/d/general/plan", back=back, **form)
    go(do="goal", season=sid, title="Settle in as four", big=f"general#{kids}", big_title="4+ sample kids")
    go(do="season", season=sid, state="on")
    goal = max(r["id"] for r in rows("general", "plan") if r.get("kind") == "goal")
    for title, status in (("Hospital bag packed", "done"), ("Pick the pediatrician", "doing"), ("Paint the shed", "dropped")):
        go(do="todo", sprint=n, title=title, goal=goal)
    ids = {r["title"]: r["id"] for r in rows("general", "plan") if r.get("kind") == "todo"}
    go(do="todo", id=ids["Hospital bag packed"], status="done")
    go(do="todo", id=ids["Pick the pediatrician"], status="doing")
    go(do="todo", id=ids["Paint the shed"], status="dropped")
    html = unescape(page(back))
    must(f"Sprint {n} check-in" in html and "Look back" in html and f"Look ahead · Sprint {n + 1}" in html and "draft" in html, "the check-in lacks its two parts")
    must(re.search(r"\d+ of \d+ done · \d+ dropped", html) and "Hospital bag packed" in html and "Pick the pediatrician" in html, "the look back's to-dos")
    move = f'<input type="hidden" name="do" value="move"><input type="hidden" name="id" value="{ids["Pick the pediatrician"]}">'
    must(move in html and f"Move to sprint {n + 1}" in html, "the unfinished to-do isn't offered to move")
    must("Pick the pediatrician" not in [t["title"] for t in sprint_view(n + 1)["todos"]], "it went into the next sprint without Move")
    must("plSuggest('sprint-focus', this)" in html and "plSuggest('todos', this)" in html, "the look ahead lacks Suggest")
    must('id="pl-board"' in html and 'id="pl-weeks"' in html and "Add a to-do" in html, "the look ahead lacks the Board, Two weeks or Add a to-do")
    press(f"/d/general/checkin/{n}/money")
    money = {}
    for r in sorted(runs_for("gauchat-finances"), key=lambda r: -r["id"]):  # the newest of each (an earlier test may have run one as an agent)
        if r["what"] in ("budget", "transactions", "net-worth"):
            money.setdefault(r["what"], r)
    must(set(money) == {"budget", "transactions", "net-worth"} and all(r["started_by"] == "human" for r in money.values()), f"Refresh money didn't run all three as you: {list(money)}")
    must(all(json.loads(money[w]["input"]).get("sprint") == n for w in ("budget", "transactions")), "budget or transactions didn't run for the sprint")
    go(do="sprint", sprint=n, went="The baby prep is done; food ran over")
    go(do="move", id=ids["Pick the pediatrician"])
    go(do="sprint", sprint=n + 1, focus="The baby's first weeks")
    go(do="todo", sprint=n + 1, title="Freezer meals", goal=goal)
    nx = sprint_view(n + 1)
    must(nx["focus"] == "The baby's first weeks" and {("Pick the pediatrician", n), ("Freezer meals", "")} <= {(t["title"], t["from"]) for t in nx["todos"]},
         f"the next sprint: {nx['focus']} {[(t['title'], t['from']) for t in nx['todos']]}")
    html = unescape(page(back))
    must("The baby prep is done; food ran over" in html, "How did it go? wasn't kept")
    must(move not in html, "a moved to-do is still offered")
    must(f"Sprint {n} check-in" in html and ("v-bk" in html or "v-nw" in html or "No budget" in html), "the money section")
    must(all(f'data-k="{k}"' in html for k in ("money", "done", "went", "focus", "goals", "todos")) and 'data-k="went" open' in html,
         "the check-in's parts don't fold, or How did it go? isn't open")
    from hq.plan import due_reviews, sprint_start
    end = sprint_start(n) + __import__("datetime").timedelta(days=13)
    sun = end + __import__("datetime").timedelta(days=1)  # sprints end on Saturday; the check-in is the Sunday after (owner, 2026-11-22)
    after = sun + __import__("datetime").timedelta(days=1)
    must(f"{end:%a}" == "Sat" and [t for x in due_reviews(after) if (t := x["row"]["title"]).startswith("Sprint")] == [f"Sprint {n} check-in · was due Sun {sun:%m-%d}"] and not due_reviews(sun),
         f"Ready for you once its Sunday has passed (the day itself is the schedule's, T76): {[x['row']['title'] for x in due_reviews(after)]}")
    card = skill_as("general", "advisor", "plan", do="show", sprint=n)
    must(f"Sprint {n} check-in" in card and "to-dos done" in card, f"advisor's plan show: {card[:300]}")
    rid = rid_in(card)
    must('"type": "plan-card"' in (result_of(rid) or "") and f"/d/general/checkin/{n}" in result_of(rid), "plan show has no check-in card for the chat")
    charts = page(f"/d/general/run/{rid}/charts")
    must(f'<iframe class="v-pl-frame" src="/d/general/checkin/{n}?embed=1"' in charts, "the chat doesn't show the check-in itself (in the chat, not out of it)")
    inside = unescape(page(f"/d/general/checkin/{n}?embed=1"))
    must('class="v-embed"' in inside and "v-tb" not in inside and f"Sprint {n} check-in" in inside and "Do it with advisor" not in inside,
         "the check-in drawn in a chat has the top bar, or sends you to advisor")
    must(all(x["row"]["href"].endswith("/talk") for x in due_reviews(after)), "Ready for you's check-in doesn't open a chat")
    sprint_card = skill_as("general", "advisor", "plan", do="show", sprint=n, view="sprint")
    must(f"/d/general/sprint/{n}" in result_of(rid_in(sprint_card)), f"advisor can't show the sprint in the chat: {sprint_card[:200]}")
    press("/d/general/plan", back=f"/d/general/sprint/{n + 1}", do="sprint", sprint=n, state="done")
    must(not [x for x in due_reviews(after) if x["row"]["title"].startswith("Sprint")], "the check-in is still in Ready for you after Start")
    html = unescape(page(back))
    must(">done</span>" in html and f"Start sprint {n + 1}" not in html, "Start didn't close the check-in")
    must(f'href="/d/general/checkin/{n}/talk"' in unescape(page(f"/d/general/sprint/{n}")), "the sprint page's Check-in doesn't open it in a chat")
    look("The check-in: money, to-dos, how it went, then the next sprint in draft", back)
    return (f"sprint {n}'s check-in: money ran for sprint {n} as you; done and dropped shown; the unfinished one moved only on Move; "
            f"how it went kept; sprint {n + 1}'s focus and a to-do added there; Start closed it"), back


def t74():
    """The season review (step 12d-5, owner 2026-11-16). The check-in's shape for a season, every part folding: its
    sprints (each opens its check-in), its season goals (Carry to the next season or Let it go), the big goals, money
    over the season (Refresh money runs budget, transactions and net worth as you), How did the season go? (kept),
    lessons (Add saves a Lessons line in What guides us, by remember, as you); then the next season, Start: it opens and
    closes this one. Ready for you has it from the season's last day until then; advisor's plan show gives its card."""
    from datetime import date, timedelta
    from html import unescape
    from hq.plan import due_reviews, next_season, read_all, season_of, season_span
    from hq.record import runs_for
    sid = season_of(date.today())
    nxt = next_season(sid)
    name, nname = season_span(sid)["name"], season_span(nxt)["name"]
    remember("general", "advisor", kind="fact", subject="goals", title="Goal: 4+ sample kids", text="A sample family goal", key="goal-kids", frame="goals")
    kids = memory_row("general", "Goal: 4+ sample kids")["id"]
    back = f"/d/general/review/{sid}"
    go = lambda **form: press("/d/general/plan", back=back, **form)
    for title in ("Settle in as four", "Finish the sauna frame", "Learn to bake bread"):
        go(do="goal", season=sid, title=title, big=f"general#{kids}", big_title="4+ sample kids", done_when="by the season's end")
    go(do="season", season=sid, state="on")
    ids = {r["title"]: r["id"] for r in rows("general", "plan") if r.get("kind") == "goal"}
    go(do="goal", id=ids["Settle in as four"], status="done")
    html = unescape(page(back))
    must(f"{name} review" in html and "Look back" in html and f"Look ahead · {nname}" in html, "the review lacks its two parts")
    must(all(f'data-k="{k}"' in html for k in ("sprints", "goals", "big", "money", "went", "lessons", "next")), "the review's parts don't fold")
    must(all(f'href="/d/general/checkin/{n}"' in html for n in season_span(sid)["sprints"]), "a sprint doesn't open its check-in")
    press(f"/d/general/review/{sid}/money")
    ran = {r["what"] for r in runs_for("gauchat-finances") if r["started_by"] == "human"}
    must({"budget", "net-worth", "transactions"} <= ran, f"Refresh money didn't run the three: {ran}")
    go(do="carry", id=ids["Finish the sauna frame"])
    go(do="goal", id=ids["Learn to bake bread"], status="dropped")
    go(do="season", season=sid, went="The baby came safely; the sauna slipped")
    said = urllib.parse.unquote(press(f"/d/general/review/{sid}/lesson", back=back, text="Plan big projects around the baby's sleep"))
    must("Saved" in said or "saved" in said, f"the lesson wasn't saved: {said}")
    must("Plan big projects around the baby's sleep" in unescape(page("/guides")), "the lesson isn't in What guides us")
    html = unescape(page(back))
    must(re.search(r"\d+ of \d+ done", html) and "The baby came safely; the sauna slipped" in html and "Plan big projects around the baby's sleep" in html,
         f"the review's goals, how it went or lessons: {['1 of 1 done' in html, 'The baby came safely; the sauna slipped' in html, 'Plan big projects' in html]} {re.findall(r'v-pl-fs.>([^<]*)', html)}")
    must("Finish the sauna frame" in html and f"from {name}" in html, f"the carried goal isn't in {nname}'s look ahead")
    end = season_span(sid)["end"]
    must([(x["row"]["title"], x["row"]["href"]) for x in due_reviews(end + timedelta(days=2)) if "review" in x["row"]["title"]]
         == [(f"{name} review · was due Sun {end + timedelta(days=1):%m-%d}", f"/d/general/review/{sid}/talk")], "Ready for you once the season's last day has passed (opening a chat)")
    card = skill_as("general", "advisor", "plan", do="show", season=sid)
    must(f"{name} review" in card and f"/d/general/review/{sid}" in result_of(rid_in(card)), f"advisor's season card: {card[:200]}")
    press("/d/general/plan", back=f"/d/general/season/{nxt}", do="season", season=nxt, state="on")
    a = read_all()["season"]
    must(a[sid]["state"] == "done" and a[nxt]["state"] == "on", f"Start {nname} didn't close {name}: {a[sid]['state']} {a[nxt]['state']}")
    must(not [x for x in due_reviews(end + timedelta(days=1)) if name in x["row"]["title"]], "the review is still in Ready for you after Start")
    look("The season review: sprints, goals, big goals, money, how it went, lessons, then the next season", back)
    return (f"{name} review: parts fold; money ran; carried one to {nname}, let one go; how it went kept; a lesson saved to What guides us; "
            f"in Ready for you on its last day; advisor's card; Start {nname} closed {name}"), back


def t75():
    """Advisor runs the check-in in a chat (step 12d-3, owner 2026-11-16; AI, --all): told *let's do the check-in*, it
    runs plan show for the sprint (the card in the chat), and changes nothing without a yes (a script checks its runs)."""
    from datetime import date
    from hq.plan import sprint_of
    from hq.record import runs_for
    n = sprint_of(date.today())
    press("/d/general/plan", back="/d/general/sprint", do="todo", sprint=n, title="Sample museum trip")
    before = {r["id"] for r in runs_for("general")}
    where = press("/talk", agent="general/advisor", message=f"Let's do the check-in for sprint {n}.")
    must("/chat/" in where, f"no chat started: {where[:200]}")
    shown = wait_for("advisor to run plan show", lambda: [r for r in runs_for("general") if r["id"] not in before and r["what"] == "plan"
                                                          and r["started_by"].endswith("advisor")], 300)
    first = shown[-1]
    inp = first["input"] if isinstance(first["input"], dict) else json.loads(first["input"] or "{}")
    must(inp.get("do") in (None, "show") and int(inp.get("sprint") or 0) == n, f"advisor's first plan run wasn't show for sprint {n}: {inp}")
    must('"type": "plan-card"' in (first.get("result") or ""), "its run has no check-in card")
    time.sleep(20)
    changed = [r for r in runs_for("general") if r["id"] not in before and r["what"] == "plan" and json.loads(r["input"] or "{}").get("do") not in (None, "show")]
    must(not changed, f"advisor changed the plan without a yes: {[r['title'] for r in changed]}")
    look("advisor's chat: the check-in drawn inside it, working", where)
    return f"advisor ran plan show for sprint {n} (#{first['id']}), with the card, and changed nothing", where


def t76():
    """The check-in on a schedule (step 12d-6, owner 2026-11-16): General's plan has a line every 2nd Sunday at 06:00
    (from 2026-11-08) that shows what's due in Ready for you: the sprint's check-in, and on a season's last Sunday its
    review too. Run now brings it at once: one row per card, *started by its schedule*, each opening a chat with advisor;
    Start takes it away. With the line Off, nothing reminds you, not even an overdue one."""
    from datetime import date, timedelta
    from html import unescape
    from hq.plan import due_reviews, read_all, season_of, season_span, sprint_of, sprint_start
    from hq.record import get_run, runs_for, to_look
    n = sprint_of(date.today() - timedelta(days=1))  # what Run now checks in: on a Sunday, the sprint that ended yesterday
    html = unescape(page("/d/general"))
    must(re.search(r"plan</span><span class=\"hq-m\">every 2nd Sunday 06:00 · next: [^<]*06:00", html), "General has no plan line every 2nd Sunday 06:00")
    press("/d/general/plan", back="/d/general/sprint", do="todo", sprint=n, title="Sample car seat")
    press("/d/general/plan", back="/d/general/sprint", do="sprint", sprint=n, state="draft")  # not checked in (T72 may have)
    act = "/d/general/skill/plan/trigger/1"
    press(f"{act}/run")
    ran = wait_for("the schedule's plan run", lambda: [r for r in runs_for("general") if r["what"] == "plan" and r["started_by"] == "schedule"], 20)
    must(ran[0]["id"] in [x["id"] for x in to_look()], "the check-in didn't wait in Ready for you")
    home = unescape(page("/"))
    must(f"Sprint {n} check-in · started by its schedule" in home and f"/d/general/checkin/{n}/talk" in home, "Ready for you doesn't show the check-in, opening a chat")
    must(home.count(f"/d/general/checkin/{n}/talk") == 1, "the check-in shows twice in Ready for you")
    last = season_span(season_of(date.today()))["sprints"][-1]
    press("/d/general/plan", back="/d/general/sprint", do="season", season=season_of(date.today()), state="on")  # open (T74 may have closed it)
    both = skill_as("general", "advisor", "plan", do="show", view="due", sprint=last)
    must(f"Sprint {last} check-in and {season_span(season_of(date.today()))['name']} review due" in both, f"a season's last Sunday doesn't bring its review too: {both[:200]}")
    press("/d/general/plan", back=f"/d/general/sprint/{n + 1}", do="sprint", sprint=n, state="done")
    home = unescape(page("/"))
    must(f"Sprint {n} check-in · started by its schedule" not in home, "the check-in is still in Ready for you after Start")
    must(get_run(ran[0]["id"])["look"] != "waiting", "the schedule's run still waits after Start")
    press("/d/general/plan", back="/d/general/sprint", do="sprint", sprint=n, state="draft")  # not checked in again, then the line off
    press(f"{act}/off")
    must(not due_reviews(sprint_start(n) + timedelta(days=15)), "with the line off, an overdue check-in still reminds you")
    press(f"{act}/on")
    must(due_reviews(sprint_start(n) + timedelta(days=15)), "with the line on, the overdue check-in isn't there")
    look("General's plan line, and the check-in in Ready for you", "/")
    return (f"plan every 2nd Sunday 06:00; Run now put sprint {n}'s check-in in Ready for you (one row, opening a chat); "
            f"sprint {last} brings the season review too; Start took it away; Off stops reminders"), "/"


def t77():
    """Reminders and an agent on a schedule (step 12c-5, owner 2026-11-17; no AI). General's remind skill (no tokens)
    has a line every Sunday 19:00, *Take the bins out*: Run now puts it in Ready for you with Done, once (a second time
    replaces it; another reminder doesn't); Done takes it away and it stays in History. advisor's line every Monday
    07:00 is read (ask and name), shown with Run now and Off; a line that asks nothing, takes another input, or is on
    an agent you can't chat with is refused (C20)."""
    from html import unescape
    from hq.record import ask_look, get_run, runs_for, to_look
    from hq.triggers import agent_error, read_schedule
    html = unescape(page("/d/general"))
    must(re.search(r"Take the bins out</span><span class=\"hq-m\">reminder · every Sunday 19:00 · next: [^<]*19:00", html),
         "General's reminder isn't named by its words (Take the bins out · reminder · every Sunday 19:00)")
    must(re.search(r"advisor · Monday look-ahead</span><span class=\"hq-m\">every Monday 07:00 · next: [^<]*07:00", html),
         "advisor's line isn't named by its name (advisor · Monday look-ahead · every Monday 07:00)")
    from hq.triggers import label
    two = [label({"kind": "skill", "target": "remind", "spec": {"input": {"text": x}}})[0] for x in ("Take the bins out", "Water the plants")]
    must(two == ["Take the bins out", "Water the plants"], f"two reminders on the one skill aren't two names: {two}")
    must('action="/d/general/agent/advisor/trigger/1/run"' in html, "advisor's line has no Run now")
    spec, _ = read_schedule({"every": "Monday", "at": "07:00", "input": {"ask": "Hi"}})
    chat = {"name": "advisor", "started_by": ["human"]}
    must(agent_error(chat, spec) is None, "a good agent line was refused")
    for said, who, why in (({}, chat, "asks nothing"), ({"ask": "Hi", "text": "x"}, chat, "another input"), ({"ask": "Hi"}, {"name": "w", "started_by": []}, "no chats")):
        must(agent_error(who, dict(spec, input=said)), f"an agent line that {why} wasn't refused")
    act = "/d/general/skill/remind/trigger/1"
    ready = lambda h, x: len(re.findall(re.escape(x) + r'</span><span class="hq-m">reminder · (?!every)', h))  # its Ready row, not its schedule row
    mine = lambda: sorted((r for r in runs_for("general") if r["what"] == "remind" and r["started_by"] == "schedule"), key=lambda r: r["id"])
    before = len(mine())
    press(f"{act}/run")
    first = wait_for("the reminder's run", lambda: mine()[before:] and get_run(mine()[before]["id"])["look"] == "waiting" and mine()[before:], 20)[0]
    home = unescape(page("/"))
    must(ready(home, "Take the bins out") == 1, "Ready for you doesn't show the reminder")
    must(f'action="/d/general/run/{first["id"]}/done"' in home, "the reminder has no Done")
    press(f"{act}/run")
    wait_for("the second reminder", lambda: len(mine()) > before + 1 and get_run(mine()[-1]["id"])["look"] == "waiting", 20)
    must(get_run(first["id"])["look"] == "replaced", "the second time piled up instead of replacing the first")
    must(ready(unescape(page("/")), "Take the bins out") == 1, "the reminder shows twice in Ready for you")
    other = rid_in(skill_as("general", "advisor", "remind", text="Water the plants"))
    ask_look(other)
    home = unescape(page("/"))
    must(ready(home, "Water the plants") and ready(home, "Take the bins out"), "another reminder replaced this one")
    press(f"/d/general/run/{other}/done")
    last = mine()[-1]["id"]
    press(f"/d/general/run/{last}/done")
    home = unescape(page("/"))
    must(not ready(home, "Take the bins out") and not ready(home, "Water the plants"), "Done didn't take the reminder away")
    must(get_run(last)["look"] == "done" and last not in [x["id"] for x in to_look()], "the reminder still waits after Done")
    look("General's schedules: the reminder and advisor's look-ahead", "/d/general")
    return ("remind every Sunday 19:00 → Ready for you with Done, replaced not piled, another reminder kept, Done clears it; "
            "advisor every Monday 07:00 read with Run now; bad agent lines refused"), "/d/general"


def t78():
    """An agent on a schedule (step 12c-5; AI, --all): Run now on advisor's Monday look-ahead starts a new session with
    it, Started by schedule, named *Monday look-ahead*, its ask the first message, and advisor answers without you.
    Ready for you has one row, opening that chat; opening it takes the row away."""
    from html import unescape
    from hq.record import get_run, runs_for
    ask = "Look over this week: the sprint's to-dos, the calendar and money. Tell me the 3 things that matter most."
    before = {r["id"] for r in runs_for("general")}
    press("/d/general/agent/advisor/trigger/1/run")
    s = wait_for("the scheduled session", lambda: [r for r in runs_for("general") if r["id"] not in before and r["kind"] == "session"], 20)[0]
    must(s["started_by"] == "schedule" and s["what"] == "advisor" and s["title"] == "Monday look-ahead", f"the session isn't advisor's, by schedule, named: {s}")
    wait_for("it to wait in Ready for you", lambda: get_run(s["id"])["look"] == "waiting", 60)
    home = unescape(page("/"))
    must("advisor · Monday look-ahead</span>" in home and f'href="/d/general/chat/{s["id"]}"' in home, "Ready for you doesn't open the chat")
    said = lambda: json.loads(page(f"/d/general/chat/{s['id']}/events?n=0"))["events"]
    ev = wait_for("advisor's answer", lambda: (e := said()) and any(x["t"] == "text" and x.get("text", "").strip() for x in e) and e, 300)
    must(next(x for x in ev if x["t"] == "you")["text"] == ask, "the first message isn't the schedule's ask")
    chat = unescape(page(f"/d/general/chat/{s['id']}"))
    must("started by its schedule" in chat, "the chat doesn't say its schedule started it")
    must("Monday look-ahead</span><span class=\"hq-m\">started by its schedule" not in unescape(page("/")) and get_run(s["id"])["look"] == "chat",
         "the row stays in Ready for you after opening the chat")
    look("advisor's look-ahead chat, started by its schedule", f"/d/general/chat/{s['id']}")
    return f"session #{s['id']} by schedule, ask sent first, advisor answered; Ready row opened it and left", f"/d/general/chat/{s['id']}"


def t79():
    """Watches (step 12c-6, owner 2026-11-17; no AI). Sample finances' stock-watch has a watch on nvda-quote, a web source
    (here the test's own quote file in Yahoo's shape): every 15 min, a script look (no tokens), matches when NVIDIA moves
    5% in a day or is under $150. Check now looks at once: no match, the row says what it saw, and the look is in History (a repeat of the last isn't). A drop
    to $148 shows two matches in Ready for you, each with Done, Started by watch; looking again shows nothing new; back
    over $150 forgets *under*, so the next drop under shows it again (the move only once a day). A page that can't be
    read shows on the row (Need a look). C12: a watch on a skill that can't read its source is refused; check: ai isn't
    built; on_match: stop turns it off after one."""
    import time as _t
    from datetime import datetime
    from html import unescape
    from hq.domains import ROOT
    from hq.record import get_run, runs_for, to_look
    from hq.triggers import look_once, read_watch, watch_error
    quote = ROOT / "hq" / "static" / "test-quote.json"
    def at(price, prev=162.85):
        quote.write_text(json.dumps({"chart": {"result": [{"meta": {"symbol": "NVDA", "regularMarketPrice": price, "chartPreviousClose": prev,
                                                                     "regularMarketTime": int(_t.time()), "gmtoffset": -18000}}]}}), encoding="utf-8")
    act = "/d/gauchat-finances/skill/stock-watch/trigger/1"
    since = max((r["id"] for r in runs_for("gauchat-finances")), default=0)  # only this test's (the clock may have looked before)
    watched = lambda: [r for r in runs_for("gauchat-finances") if r["id"] > since and r["started_by"] == "watch" and not r["title"].startswith("NVIDIA price · ")]  # matches
    looks = lambda: [r["title"] for r in sorted(runs_for("gauchat-finances"), key=lambda r: r["id"]) if r["id"] > since and r["started_by"] == "watch" and r["title"].startswith("NVIDIA price · ")]
    row = lambda: re.search(r"NVIDIA price</span><span class=\"hq-m\">([^<]*)(?:<span class=\"v-tail[^\"]*\">([^<]*))?", unescape(page("/d/gauchat-finances")))
    at(157.20)  # not the copy's first quote, so its first look here isn't a repeat of one the clock made
    r0 = row()
    must(r0 and r0.group(1).startswith("watch · every 15 min · next: "), f"Finances has no NVIDIA price watch row: {r0 and r0.group(0)}")
    must(f'action="{act}/run"' in unescape(page("/d/gauchat-finances")) and ">Check now<" in page("/d/gauchat-finances"), "the watch has no Check now")
    must("Web: a page HQ reads, never writes" in unescape(page("/d/gauchat-finances/source/nvda-quote")), "nvda-quote isn't shown as a web source")
    press(f"{act}/run")
    r1 = row()
    must(not watched() and r1.group(2) and "NVDA $157.20, -3.5% today · shown" in r1.group(2), f"no match should show nothing: {r1.group(0)}")
    must(looks() == ["NVIDIA price · NVDA $157.20, -3.5% today · no match"], f"the look isn't in History (the trail): {looks()}")
    press(f"{act}/run")
    must(len(looks()) == 1, "a look that saw the same as the last was added again")
    at(148.00)
    press(f"{act}/run")
    got = sorted(r["title"] for r in watched())
    must(got == ["NVIDIA down 9.1% today, $148.00", "NVIDIA under $150: $148.00"], f"a drop to $148 didn't show its two matches: {got}")
    home = unescape(hub())
    for r in watched():
        must(f"{r['title']}</span><span class=\"hq-m\">watch · " in home and f'action="/d/gauchat-finances/run/{r["id"]}/done"' in home,
             f"Ready for you doesn't show {r['title']} with Done")
    press(f"{act}/run")
    must(len(watched()) == 2 and re.search(r"shown \d+", row().group(2)), "looking again showed a match twice")
    must(looks()[-1] == "NVIDIA price · NVDA $148.00, -9.1% today · 2 new matches", f"the matching look isn't in History: {looks()[-2:]}")
    at(152.00)
    press(f"{act}/run")
    at(149.00)
    press(f"{act}/run")
    got = [r["title"] for r in watched()]
    must(len(got) == 3 and "NVIDIA under $150: $149.00" in got, f"back under $150 didn't show again (or the day's move showed twice): {got}")
    for r in watched():
        press(f"/d/gauchat-finances/run/{r['id']}/done")
    must(not [x for x in to_look() if x["started_by"] == "watch"], "Done didn't take the matches away")
    quote.unlink()
    press(f"{act}/run")
    must("look failed" in (row().group(2) or "") and "404" in row().group(2), f"a page that can't be read isn't on the row: {row().group(0)}")
    must("look failed" in looks()[-1] and "404" in looks()[-1], f"the failed look isn't in History: {looks()[-1]}")
    must(not [x for x in to_look() if x["started_by"] == "watch"], "a look (or a failed one) waits in Ready for you")
    must(re.search(r"Need a look</div><div class=\"v-trg-v v-trg-bad\">\d+<", unescape(hub())), "Home doesn't count the failed look")
    at(156.14)
    press(f"{act}/run")
    spec, err = read_watch({"source": "nvda-quote", "every": "15 minutes", "check": "ai"})
    must(err and "isn't built" in err, "check: ai wasn't refused")
    spec, _ = read_watch({"source": "nvda-quote", "every": "15 minutes"})
    from hq.domains import load_domains
    fin = next(d for d in load_domains() if d["name"] == "gauchat-finances")
    blind = {"name": "budget", "steps": "script", "data": {}, "inputs": {}}
    why, rule = watch_error(fin, blind, "skill", spec)
    must(why and rule == "C12", f"a watch on a skill that can't read its source wasn't C12: {why} {rule}")
    stop = {"domain": "-", "kind": "skill", "target": "x", "type": "watch", "spec": dict(spec, on_match="stop")}
    e = {}
    look_once(stop, e, datetime.now(), lambda t: {"said": "x", "matches": [{"key": "a", "title": "A"}]})
    must(e.get("off") and e["shown"] == 1, "on_match: stop didn't turn the watch off after its first match")
    look("Finances' NVIDIA price watch, and its matches in History", "/d/gauchat-finances")
    return ("nvda-quote a web source; Check now: no match, the look in History (a repeat skipped); $148 → 2 matches in Ready with Done; again → none; "
            "back over and under $150 → shown again, the move once a day; a failed look on the row; C12, ai, stop"), "/d/gauchat-finances"


def t80():
    """A rollout's tests never touch the real files (owner, 2026-11-17: run-tests wrote the real stock-watch before
    apply). A domain outside HQ's folder (like C:/…/Life/general) comes into the trial copy too: the draft is applied
    there, the real folder stays as it was, and the copy's domains.yaml points at the copy."""
    import shutil as _sh
    import tempfile as _tf
    from hq.domains import DOMAIN_LIST, load_yaml
    from hq.trial import scratch
    real = Path(_tf.mkdtemp(prefix="hq-outside-")) / "testbed-b"
    _sh.copytree(folder_of("testbed-b"), real)
    listed = DOMAIN_LIST.read_text(encoding="utf-8")
    line = next(l for l in listed.splitlines() if l.startswith("testbed-b:"))
    before = (real / "domain.md").read_text(encoding="utf-8")
    top = None
    try:
        DOMAIN_LIST.write_text(listed.replace(line, f"testbed-b: {real.as_posix()}"), encoding="utf-8")
        changed = re.sub(r"^purpose: .*$", 'purpose: "Changed by the draft, in the copy only"', before, count=1, flags=re.M)
        top = scratch(f"=== testbed-b/domain.md\n{changed}")
        must((real / "domain.md").read_text(encoding="utf-8") == before, "the draft was applied to the real folder outside HQ")
        must("in the copy only" in (top / "domains-outside" / "testbed-b" / "domain.md").read_text(encoding="utf-8"), "the draft wasn't applied to the copy")
        must(load_yaml((top / "domains.yaml").read_text(encoding="utf-8")).get("testbed-b") == "domains-outside/testbed-b", "the copy's domains.yaml still points at the real folder")
    finally:
        DOMAIN_LIST.write_text(listed, encoding="utf-8")
        _sh.rmtree(real.parent, ignore_errors=True)
        if top:
            _sh.rmtree(top, ignore_errors=True)
    return "a domain outside HQ's folder is copied into the trial; the draft changed the copy, not the real folder", "/"



def chat_sid(rid: int) -> str:
    inp = ended(rid)["input"]
    return (json.loads(inp) if isinstance(inp, str) else inp)["session"]


def send_card(rid: int, n: int) -> dict:
    return json.loads(page(f"/d/general/chat/{rid}/ask/{n}"))


def t81():
    """advisor sends it, builder does it (step 12c-7, owner 2026-11-17; the one door, owner 2026-12-07; no AI).
    advisor lists hq/builder and builder's started_by lists general/advisor (C3). A send to builder goes
    straight, no Send it card, even on Ask me: builder asks you itself, once, with its job card (T203). A change
    builder sends while asked is found and shown as its card in advisor's chat; your OK there puts the line on
    General's Schedules and watches, and advisor hears it with your next message."""
    import uuid
    from html import unescape
    from hq.changecard import changes_in_ask
    from hq.chat import outcome
    from hq.record import write_run
    must(not [f for f in failures() if f["part"] in ("advisor", "builder")], "a check fails on advisor or builder")
    rid, _ = session("general", "advisor", [], "Send to builder")
    sid = chat_sid(rid)
    q = 'Add a reminder in general: "Take the trash out", every Thursday 19:00, waiting in Ready for you.'
    said = agent_tool("general", "advisor", "ask_agent", {"agent": "hq/builder", "question": q}, sid)
    must(not outcome({"content": said}).get("gate") and "said No to sending" not in said and "Still waiting" not in said,
         f"a send to builder waited on a Send it card (the one door: it asks with its job card): {said[:200]}")
    # what builder does when asked: change-part, in its own session; HQ finds it and shows its card here
    pm, since = str(uuid.uuid4()), time.time()
    f = folder_of("general") / ".claude" / "skills" / "remind" / "SKILL.md"
    before = f.read_text(encoding="utf-8")
    line = '{ schedule: { every: Thursday, at: "19:00", show: ready, input: { text: "Take the trash out" } } }'
    after = re.sub(r"started_by: \[(.*)\]\n", lambda m: f"started_by: [{m.group(1)}, {line}]\n", before, count=1)
    must(after != before, "the sample remind skill has no started_by line to add to")
    try:
        sent = agent_tool("hq", "builder", "run_skill", {"skill": "change-part", "inputs": {
            "change": "Add the Take the trash out reminder, every Thursday 19:00",
            "draft": "=== general/.claude/skills/remind/SKILL.md\n" + after}}, pm)
        made = changes_in_ask("hq", "builder", since)
        must(made and f"#{made[-1]}" in sent, f"the change builder sent while asked wasn't found: {made} / {sent[:200]}")
        ask_run = write_run(domain="hq", kind="ask", what="builder", title="general/advisor asked: " + q[:60],
                            started_by="agent:general/advisor", input={"question": q}, did=[{"session": pm, "asked_in": sid}],
                            outcome="done", state="done", started=since)
        text = (f"builder answered (run #{ask_run}, in hq's History); its change is a card in this chat (run #{made[-1]}) "
                "for the person's OK. Don't describe the change again.\n\nSent: Take the trash out, every Thursday 19:00")
        shown = outcome({"content": text})
        must(shown.get("change") == made[-1] and shown.get("run") == ask_run, f"advisor's chat doesn't show the change card: {shown}")
        url = f"/d/general/chat/{rid}/change/{made[-1]}"
        card = json.loads(page(url))
        must(card["card"] and card["state"] == "waiting" and card["size"] == "small", f"the card in advisor's chat isn't waiting: {card}")
        ok = json.loads(press(url + "?choice=ok"))
        if ok["state"] != "done":
            ok = wait_for("the change to be written", lambda: (x := json.loads(page(url)))["state"] == "done" and x, 10)
        must(ok["said"] == "OK · it's live", f"OK on the card in advisor's chat: {ok}")
        must(re.search(r"Take the trash out</span><span class=\"hq-m\">reminder · every Thursday 19:00", unescape(page("/d/general"))),
             "General's Schedules and watches doesn't show Take the trash out · reminder · every Thursday 19:00")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_"))}
        env |= {"CLAUDE_CODE_AGENT": "advisor", "CLAUDE_PROJECT_DIR": str(folder_of("general")), "PYTHONIOENCODING": "utf-8"}
        out = subprocess.run([sys.executable, str(ROOT / "hq" / "hook.py")], input=json.dumps({
            "hook_event_name": "UserPromptSubmit", "cwd": str(folder_of("general")), "session_id": sid}), capture_output=True,
            text=True, encoding="utf-8", env=env, cwd=folder_of("general"), timeout=60, creationflags=NO_WINDOW).stdout
        must(f"Run #{made[-1]}" in out and "chose OK" in out, f"advisor didn't hear your OK with its next message: {out[:300]}")
    finally:
        f.write_text(before, encoding="utf-8")
    look("advisor's chat: a send to builder, then its change card", f"/d/general/chat/{rid}")
    return ("a send to builder goes straight, no Send it card; builder's "
            "change is its card in advisor's chat; OK puts Take the trash out on Schedules and watches; advisor hears it"), f"/d/general/chat/{rid}"


def t82():
    """advisor hands it on, builder does it, for real (the one door, owner 2026-12-07; AI, --ai): advisor asks
    builder for *remind me every Thursday to take the trash out*, with no Send it card; builder looks, then
    puts one card in advisor's chat and changes nothing: a job card (its plan in plain lines, the folder it works in),
    or for this one-line change its write on one Run it card; on your Yes, advisor asks it to go on; it writes the line
    itself; General's Schedules and watches shows it."""
    from html import unescape
    from hq.chat import outcome
    since = time.time()
    rid, _ = session("general", "advisor", [], "Trash day")
    sid = chat_sid(rid)
    f = folder_of("general") / ".claude" / "skills" / "remind" / "SKILL.md"
    before = f.read_text(encoding="utf-8")
    q = ("The person said: remind me every Thursday to take the trash out. Add it as a reminder in general: "
         "\"Take the trash out\", every Thursday 19:00, waiting in Ready for you.")
    ask = lambda text: agent_tool("general", "advisor", "ask_agent", {"agent": "hq/builder", "question": text}, sid)
    try:
        said = ask(q)
        must(not outcome({"content": said}).get("gate"), f"a send to builder waited on a Send it card: {said[:300]}")
        cards = sorted(set(re.findall(r"(?:job|terminal) card #(\d+)", said)))
        must(len(cards) == 1, f"builder's answer didn't bring one card: {said[:400]}")
        url = f"/d/general/chat/{rid}/terminal/{cards[0]}"
        c = json.loads(page(url))
        must(c["state"] == "waiting", f"the card in advisor's chat isn't waiting: {c}")
        if c["tool"] == "job":
            must(c["plan"] and len(c["plan"]) <= 12 and any(Path(x) == folder_of("general") or folder_of("general") in Path(x).parents
                 or Path(x) in folder_of("general").parents for x in c["places"]), f"the job card doesn't work in general's folder: {c}")
        else:
            must("remind" in json.dumps(c["what"]).lower(), f"the Run it card isn't the reminder's write: {c}")
        must(f.read_text(encoding="utf-8") == before, "the reminder was written before your Yes")
        press(url + "?choice=ok")
        done = ask(f"[HQ] They said Yes to card #{cards[0]}: go on with card #{cards[0]}, exactly as it shows.")
        shown = lambda: re.search(r"(?i)take the trash out</span><span class=\"hq-m\">reminder · every Thursday 19:00", unescape(page("/d/general")))
        for _ in range(30):
            if shown():
                break
            time.sleep(2)
        now = f.read_text(encoding="utf-8")
        if not shown():
            from hq.record import current_runs, runs_for
            hqr = [f"#{r['id']} {r['what']} {r.get('state')} {str(r.get('outcome'))[:200]}" for r in (runs_for("hq") + current_runs("hq"))
                   if r["kind"] in ("skill", "agent") and r["started"] > since][:6]
            must(False, f"General's Schedules and watches doesn't show the Thursday reminder; builder said: {done[:400]} / the skill's line: "
                        f"{[l for l in now.splitlines() if 'started_by' in l]} / the card: {json.loads(page(url))} / hq's runs: {hqr}")
        c = json.loads(page(url))
        must(c["state"] == "ok" and (c["tool"] != "job" or c["did"] >= 1), f"the card doesn't show it was done: {c}")
    finally:
        f.write_text(before, encoding="utf-8")
    return f"advisor asked, no Send it; builder's one {'job' if c['tool'] == 'job' else 'Run it'} card; Yes → it wrote the reminder; on Schedules and watches", f"/d/general/chat/{rid}"


def t83():
    """Every month on a day (12c-7, owner 2026-11-17: *remind me on the 20th to pay my mom rent*; no AI). `every: month,
    on: 20` runs on the 20th of each month; a 31st runs on a shorter month's last day; a line without on, with a day past
    31, or with on on another repeat is refused (C20). The reminder shows on General's Schedules and watches as *Pay Mom
    rent · reminder · every month on the 20th 09:00* with its next time, and Run now puts it in Ready for you."""
    from datetime import datetime as dt
    from html import unescape
    from hq.record import get_run, runs_for
    from hq.triggers import every_text, next_run, prev_run, read_schedule
    s, err = read_schedule({"every": "month", "on": 20, "at": "09:00"})
    must(err is None and every_text(s) == "every month on the 20th 09:00", f"a monthly line isn't read: {err}")
    for now, nxt, prev in ((dt(2026, 11, 17, 15), dt(2026, 11, 20, 9), dt(2026, 10, 20, 9)),
                           (dt(2026, 11, 20, 9), dt(2026, 12, 20, 9), dt(2026, 11, 20, 9)),
                           (dt(2026, 12, 25), dt(2027, 1, 20, 9), dt(2026, 12, 20, 9))):
        must(next_run(s, now) == nxt and prev_run(s, now) == prev, f"the 20th's times from {now}: {next_run(s, now)}, {prev_run(s, now)}")
    last, _ = read_schedule({"every": "month", "on": 31, "at": "09:00"})
    must(next_run(last, dt(2027, 1, 31, 10)) == dt(2027, 2, 28, 9) and next_run(last, dt(2027, 4, 1)) == dt(2027, 4, 30, 9),
         "a 31st doesn't fall on a shorter month's last day")
    for line, why in (({"every": "month", "at": "09:00"}, "no on"), ({"every": "month", "on": 32, "at": "09:00"}, "day 32"),
                      ({"every": "day", "on": 3, "at": "09:00"}, "on with every day"), ({"every": "month", "on": 20}, "no at")):
        must(read_schedule(line)[1], f"a monthly line with {why} wasn't refused")
    f = folder_of("general") / ".claude" / "skills" / "remind" / "SKILL.md"
    before = f.read_text(encoding="utf-8")
    line = '{ schedule: { every: month, on: 20, at: "09:00", show: ready, input: { text: "Pay Mom rent" } } }'
    f.write_text(re.sub(r"started_by: \[(.*)\]\n", lambda m: f"started_by: [{m.group(1)}, {line}]\n", before, count=1), encoding="utf-8")
    try:
        must(not [x for x in failures("general") if x["part"] == "remind"], f"C20 refuses the monthly line: {failures('general')}")
        html = unescape(page("/d/general"))
        m = re.search(r'Pay Mom rent</span><span class="hq-m">reminder · every month on the 20th 09:00 · next: ([^<·]*)', html)
        must(m and "09:00" in m.group(1), "General's Schedules and watches doesn't show Pay Mom rent · reminder · every month on the 20th 09:00 with its next time")
        n = max(int(x) for x in re.findall(r"/d/general/skill/remind/trigger/(\d+)/run", html))
        mine = lambda: [r for r in runs_for("general") if r["what"] == "remind" and r["started_by"] == "schedule"
                        and "Pay Mom rent" in json.dumps(r["input"])]
        press(f"/d/general/skill/remind/trigger/{n}/run")
        r = wait_for("the monthly reminder's run", lambda: mine() and get_run(mine()[0]["id"])["look"] == "waiting" and mine(), 20)[0]
        must(re.search(r'Pay Mom rent</span><span class="hq-m">reminder · (?!every)', unescape(page("/"))), "Run now didn't put it in Ready for you")
        press(f"/d/general/run/{r['id']}/done")
    finally:
        f.write_text(before, encoding="utf-8")
    return "every month on the 20th: next and last times right, a 31st on the month's last day, bad lines refused; shown and Run now works", "/d/general"

def t84():
    """The era (step 12d-5b-1, owner 2026-11-17): above the season, one at a time, vague on purpose. Home's What guides
    us starts each row with what it is (Era, Season, Sprint), era first; with no era it says Name the era we're in.
    Naming it starts it; its page has its name and until, the season we're in, focus, limits (add, Done) and the big
    goals from What guides us with what this season does for each; a change keeps the one era; each is a plan run by you."""
    from datetime import date
    from html import unescape
    from hq.plan import era_now, season_of, season_span
    from hq.record import get_run
    remember("gauchat-finances", "financial-adviser", kind="fact", subject="goals", title="Goal: $500k sample net worth",
             text="Our sample money goal", key="goal-net-worth", frame="goals")
    sid = season_of(date.today())
    season = season_span(sid)["name"]
    back = "/d/general/era"
    go = lambda **form: urllib.parse.unquote(press("/d/general/plan", back=back, **form))
    go(do="season", season=sid, state="on")  # so Home shows the sprint row too
    if not era_now():
        home = unescape(page("/"))
        must('<span class="v-kind">Era</span><span class="hq-tt">Name the era we\'re in' in home, "Home doesn't offer to name the era")
        must("Start the era" in unescape(page(back)), "the era page doesn't offer to start one")
        said = go(do="era", focus="Something with no name")
        must("title" in said and not era_now(), f"an era with no name went in: {said}")
    said = go(do="era", title="The sample build years", until="about 30", focus="Build it while we're young")
    must("Started the era" in said, f"naming the era didn't start it: {said}")
    e = era_now()
    said = go(do="era", id=e["id"], limits="No new debt")
    go(do="era", id=e["id"], title="The build years")
    html = unescape(page(back))
    must("Era · The build years" in html and "until about 30" in html and f"Season · {season}" in html, "the era page's title, until or season")
    must("Build it while we're young" in html and "No new debt" in html, "the era page's focus or limit")
    must("$500k sample net worth</b><div>" + season + ":" in html, "the big goal tile doesn't say what this season does for it")
    must("v-pl-board" not in html and "v-pl-bar" not in html and "Season review" not in html and "check-in" not in html.lower(),
         "the era page has a board, a progress bar or a review (owner: high level, no review)")
    must('name="limits" value="-"' in html, "a limit's Done wouldn't take it off")
    go(do="era", id=e["id"], limits="-")
    must(era_now()["limits"] == [] and era_now()["id"] == e["id"], "Done didn't take the limit off, or a change made a new era")
    must(len([r for r in rows("general", "plan") if r.get("kind") == "era" and r.get("state") == "on" and r["id"] != e["id"]]) == 0, "more than one era is on")
    home = unescape(page("/"))
    kinds = [home.index(f'<span class="v-kind">{k}</span>') for k in ("Era", "Season", "Sprint")]
    must(kinds == sorted(kinds), "Home's rows aren't Era, Season, Sprint in that order")
    must('<span class="v-kind">Era</span><span class="hq-tt">The build years</span><span class="hq-m">until about 30 · ' in home, "Home's Era row")
    must(f'<span class="v-kind">Season</span><span class="hq-tt">{season}</span>' in home, "Home's Season row doesn't start with Season then its name")
    runs = [r for r in __import__("hq.record", fromlist=["x"]).runs_for("general") if r["what"] == "plan"]
    must(all(r["started_by"] == "human" for r in runs[:5]), "an era change isn't a plan run Started by You")
    must("- Era: The build years (until about 30): Build it while we're young" in (get_run(runs[0]["id"])["result"] or ""), "plan's lines don't say the era (advisor reads them)")
    must(not [f for f in failures("general") if f["part"] == "plan"], "the plan skill fails a check")
    look("The era page: title, focus, limits, big goals; Home's Era · Season · Sprint rows", back)
    return f"Home: Era · Season · Sprint rows, era first; the era named, renamed, a limit added and Done; its big goal says {season}", back


def t85():
    """Big goals changed from their tiles (step 12d-5b-2, owner 2026-11-17). On the era page a tile opens its panel:
    Save writes a new line with its domain's remember, as you, under the same key (the old one closes, nothing is
    deleted), with its done looks like; season goals that served it still do (never "no longer a goal"); What guides us
    shows the new words. Add a big goal makes a new goals line where you pick; Archive takes it off the tiles, kept."""
    from datetime import date
    from html import unescape
    from hq.plan import season_of, season_view
    from hq.record import runs_for
    remember("gauchat-finances", "financial-adviser", kind="fact", subject="goals", title="Goal: $500k sample net worth",
             text="Our sample money goal", key="goal-net-worth", frame="goals")
    old = memory_row("gauchat-finances", "Goal: $500k sample net worth")["id"]
    sid = season_of(date.today())
    press("/d/general/plan", back="/d/general/era", do="season", season=sid, state="on")
    press("/d/general/plan", back="/d/general/era", do="goal", season=sid, title="Sample spending plan", big=f"gauchat-finances#{old}",
          big_title="$500k sample net worth")
    before = len([r for r in runs_for("gauchat-finances") if r["what"] == "remember"])
    html = unescape(page("/d/general/era"))
    must(f'data-id="{old}" data-domain="gauchat-finances"' in html and "Add a big goal" in html, "the big goal tile doesn't open a panel, or there's no Add a big goal")
    said = urllib.parse.unquote(press("/d/general/era/goal", domain="gauchat-finances", id=old, title="Sample financial build", done="$500k net worth",
                                      words="Our sample money goal, as a build"))
    rows_ = {r["id"]: r for r in memory_rows("gauchat-finances")}
    new = memory_row("gauchat-finances", "Sample financial build")
    must(new["extra"].get("frame") == "goals" and new["extra"].get("gist") == "$500k net worth" and new["key"] == "goal-net-worth",
         f"the changed big goal isn't a goals line with its done looks like, under the same key: {new} ({said})")
    must(rows_[old]["true_until"] and not rows_[old]["archived"], "the old words weren't kept (closed, not deleted or archived)")
    html = unescape(page("/d/general/era"))
    must("Sample financial build</b><div>$500k net worth</div>" in html and "$500k sample net worth" not in html, "the tile doesn't show the new name and its done looks like")
    v = season_view(sid)
    g = next(g for g in v["goals"] if g["title"] == "Sample spending plan")
    must(g["big_tile"]["key"] == f"gauchat-finances#{new['id']}" and not g["big_tile"].get("gone"),
         f"the season goal lost its big goal after the change: {g['big_tile']}")
    must(any(t["title"] == "Sample financial build" and t["n"] >= 1 for t in v["tiles"]) and not any(t.get("gone") for t in v["tiles"]),
         "the season page doesn't count the season goal under the changed big goal, or shows it as no longer a goal")
    must("Sample financial build" in unescape(page("/d/general/era")), "the era doesn't show the new words")
    said = urllib.parse.unquote(press("/d/general/era/goal", domain="general", subject="goals", title="Sample homestead build", done="land bought"))
    added = memory_row("general", "Sample homestead build")
    must(added["extra"].get("frame") == "goals" and "Sample homestead build" in unescape(page("/d/general/era")), f"Add a big goal: {said}")
    said = urllib.parse.unquote(press("/d/general/era/goal", domain="general", id=added["id"], do="archive"))
    must(memory_row("general", "Sample homestead build")["archived"] and "Sample homestead build" not in unescape(page("/d/general/era")),
         f"Archive didn't take it off the tiles, or it was deleted: {said}")
    said = urllib.parse.unquote(press("/d/general/era/goal", domain="general", subject="goals", title=" "))
    must("Name" in said, f"a big goal with no name went in: {said}")
    by_you = [r for r in runs_for("gauchat-finances") if r["what"] == "remember"]
    must(len(by_you) == before + 1 and by_you[0]["started_by"] == "human", "the change isn't one remember run Started by You")
    look("The era page: a big goal tile opens its panel; Save, Add, Archive", "/d/general/era")
    return "renamed with its done looks like (old line closed, kept); its season goal still serves it; added one and archived it", "/d/general/era"


def t86():
    """The links up (step 12d-5b-3, owner 2026-11-17): the season page's header says the era it's in (a link) and its
    tiles are the era's big goals, every one, even with nothing this season, with done looks like and a link to change
    them on the era page; the sprint page's header links its season, and each season goal tile names the big goal it
    serves (none for a goal of its own). A to-do already names its season goal."""
    from datetime import date
    from html import unescape
    from hq.plan import era_now, season_of, season_span
    remember("gauchat-finances", "financial-adviser", kind="fact", subject="goals", title="Goal: $500k sample net worth",
             text="Our sample money goal", key="goal-net-worth", frame="goals", gist="$500k net worth")
    remember("general", "advisor", kind="fact", subject="goals", title="Goal: sample sauna", text="Our sample sauna", key="goal-sample-sauna", frame="goals")
    big = memory_row("gauchat-finances", "Goal: $500k sample net worth")["id"]
    sid = season_of(date.today())
    name = season_span(sid)["name"]
    go = lambda **form: press("/d/general/plan", back="/d/general/season", **form)
    go(do="season", season=sid, state="on")
    if not era_now():
        go(do="era", title="The sample build years", until="about 30")
    era = era_now()["title"]
    go(do="goal", season=sid, title="Sample spending plan", big=f"gauchat-finances#{big}", big_title="$500k sample net worth")
    go(do="goal", season=sid, title="Sample goal of its own", big="none")
    html = unescape(page(f"/d/general/season/{sid}"))
    must(f'· in <a href="/d/general/era">Era · {era}</a>' in html, "the season page's header doesn't link up to its era")
    must(f"<span>Big goals · {era}</span>" in html and 'href="/d/general/era">change on the era page' in html, "the season's Big goals don't name the era or link to change them")
    must("$500k sample net worth</b><div>$500k net worth</div>" in html, "a big goal tile doesn't show its done looks like")
    must(re.search(r"sample sauna</b><div>nothing this season", html, re.I), "a big goal with nothing this season isn't a tile")
    html = unescape(page("/d/general/sprint"))
    must(f'<a href="/d/general/season/{sid}">Season · {name}</a> · ' in html, "the sprint page's header doesn't link up to its season")
    tile = lambda t: re.search(re.escape(t) + r"</b>(.*?)</div></div>", html, re.S)
    m = tile("Sample spending plan")
    must(m and ">$500k sample net worth</span>" in m.group(1), "a season goal tile on the sprint page doesn't name its big goal")
    m = tile("Sample goal of its own")
    must(m and "v-pl-tag" not in m.group(1), "a season goal of its own shows a big goal tag")
    look("Season page: in Era link, every big goal tile; sprint page: Season link, big goal tags", f"/d/general/season/{sid}")
    return f"Sprint → Season · {name} → Era · {era}; every big goal a tile with done looks like; season goal tiles name their big goal", f"/d/general/season/{sid}"


CHAT_BLOCKS = ("callout", "stats", "keyvalue", "status", "checks", "steps", "list", "link", "progress", "table", "chart")


def draw_chat(reply: str, split: bool = False) -> str:
    """The chat page's own drawing (hqMd in chat.html), run in Node on an agent's reply: what you'd see (split: as a
    reply in the chat is drawn since 12e-3, its words in small bubbles and its blocks on their own)."""
    src = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
    js = src[src.index("// Its suggestion block (22e)"):src.index("</script>", src.index("// Its suggestion block (22e)"))]
    js += "\nlet s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(hqMd(hqNoSuggest(s)" + (", true" if split else "") + ")));"
    # as bytes: in text mode Windows would turn each \n into \r\n, and the drawing splits paragraphs on blank lines
    # from a file: the drawing grew past Windows' command-line limit for node -e (12e-7b, 2026-11-21)
    f = Path(tempfile.mkdtemp(prefix="hq-draw-")) / "draw.js"
    f.write_text(js, encoding="utf-8")
    try:
        return subprocess.run(["node", str(f)], input=reply.encode("utf-8"), capture_output=True, timeout=30, check=True).stdout.decode("utf-8")
    finally:
        shutil.rmtree(f.parent, ignore_errors=True)


def t87():
    """The chat uses the Library's blocks (owner, 2026-11-18: we designed them; advisor only wrote bold and lists). An
    agent in HQ's chat is told it can write <block>JSON</block> for callout, stats, keyvalue, status, checks, steps,
    list and link, with when to use each and never emoji; the chat page draws each with the Block part's own classes,
    which HQ's CSS has. Words inside are text, never HTML; a link goes only to an HQ page or https; a block still being
    written says Drawing…, a broken one says so, an unknown type is its text."""
    from hq.chat import SUGGEST_NOTE
    must("<block>" in SUGGEST_NOTE and all(f'"type": "{k}"' in SUGGEST_NOTE for k in CHAT_BLOCKS) and "emoji" in SUGGEST_NOTE,
         "the chat note doesn't tell the agent about every block")
    # 12e-2 (owner, 2026-11-19): the general idea only, one idea per block, no set count or order, plain when simple
    must("One idea, one block" in SUGGEST_NOTE and "no set number or order" in SUGGEST_NOTE and "plain text when it's simple" in SUGGEST_NOTE,
         "the chat note doesn't say one idea per block, with no set number or order, plain when simple")
    must(not re.search(r"about \d+ blocks|\d+ blocks a reply", SUGGEST_NOTE), "the chat note sets a number of blocks (owner: the idea only, no recipe)")
    b = lambda **x: "<block>" + json.dumps(x) + "</block>"
    reply = "\n\n".join(["Short answer: no.",
        b(type="callout", icon="info", text="Nothing calls for <b>bracing</b>"),
        b(type="stats", stats=[{"label": "Cash on hand", "value": "$37.6k", "note": "about 15 months"}, {"label": "Months", "value": "15"}]),
        b(type="keyvalue", title="Fall 2026", rows=[["Runs", "10-26 to 12-20"], ["Now", "sprint 2"]]),
        b(type="status", state="ok", text="This sprint is on track"),
        b(type="checks", title="Signal, not noise", checks=[{"text": "An official warning", "ok": True}, {"text": "A doomsday date", "ok": False}]),
        b(type="steps", steps=[{"name": "Sprint 1", "state": "done"}, {"name": "Sprint 2", "state": "now"}, {"name": "Sprint 3", "state": "next"}]),
        b(type="list", title="For an outage", items=["Blankets", "Lanterns"]),
        b(type="link", label="Fall 2026", to="/d/general/season", note="the season page"),
        b(type="link", label="Sneaky", to="javascript:alert(1)"),
        b(type="mystery", text="Just words"),
        "<block>{not json}</block>",
        "Want the prep list?\n<suggest>\nMake the prep list\n</suggest>"])
    html = draw_chat(reply)
    for want, what in (('<div class="hq-bk hq-bk-info"><div class="hq-bk-h"><span class="hq-i" aria-hidden="true">info</span>Good to know</div><div class="hq-bk-b"><div class="hq-bk-big">Nothing calls for &lt;b&gt;bracing&lt;/b&gt;', "the callout (its words as text)"),
                       ('<div class="hq-bk-v">$37.6k</div><div class="hq-bk-l">about 15 months</div>', "the stats"),
                       ('<div class="hq-bk-kv"><span class="hq-bk-k">Runs</span><b>10-26 to 12-20</b>', "the key-value rows"),
                       ('<div class="hq-bk hq-bk-ok"><div class="hq-bk-h"><span class="hq-i" aria-hidden="true">check_circle</span>All good</div><div class="hq-bk-b"><div class="hq-bk-big">This sprint is on track', "the status"),
                       ('<span class="hq-i hq-fail" aria-hidden="true">cancel</span><span>A doomsday date', "the checks"),
                       ('<div class="hq-bk-st hq-bk-st-now"><span class="hq-bk-mk"><span class="hq-bk-mkd"></span></span><span class="hq-bk-stt">Sprint 2<span class="hq-bk-now">now</span>', "the steps"),
                       ('<div class="hq-bk-row"><span class="hq-bk-dot"></span><span>Blankets</span></div>', "the list"),
                       ('<a class="hq-bk hq-bk-link" href="/d/general/season">', "the link to an HQ page"),
                       ('<div class="hq-blk">Sneaky</div>', "a javascript: link kept as text"),
                       ('<div class="hq-blk">Just words</div>', "an unknown block as its text"),
                       ("This block couldn’t be drawn", "a broken block")):
        must(want in html, f"the chat doesn't draw {what}: {html[:400]}")
    must("<block>" not in html and "<suggest>" not in html and "Make the prep list" not in html, "raw tags show in the chat")
    must("Drawing…" in draw_chat("Here:\n" + '<block>{"type": "stats", "st'), "a block still being written doesn't say Drawing…")
    css = "".join(page(f"/static/{f}") for f in ("bundle.css", "hq-views.css", "hq.css"))
    for cls in ("hq-blk", "hq-bk", "hq-bk-h", "hq-bk-b", "hq-bk-big", "hq-bk-warn", "hq-bk-info", "hq-bk-ok", "hq-bk-bad", "hq-bk-tiles", "hq-bk-tile",
                "hq-bk-kv", "hq-bk-row", "hq-bk-steps", "hq-bk-st-now", "hq-bk-st-done", "hq-bk-link", "v-ok", "hq-fail", "v-chart-wait"):
        must(re.search(r"\." + re.escape(cls) + r"\b", css), f"HQ's CSS has no .{cls}, so that block would show unstyled")
    # one look in two places (12e-1): the Library's template and the chat draw each block with the same classes
    lib = (ROOT / "hq" / "templates" / "block.html").read_text(encoding="utf-8") + (ROOT / "hq" / "blockfmt.py").read_text(encoding="utf-8")  # the Library draws with both
    chat_js =(ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
    for cls in ("hq-bk-h", "hq-bk-b", "hq-bk-big", "hq-bk-tiles", "hq-bk-tile", "hq-bk-kv", "hq-bk-row", "hq-bk-steps", "hq-bk-link", "hq-bk-dot"):
        must(cls in lib and cls in chat_js, f"the chat and the Library don't both draw with .{cls}")
    must("function hqBlock(" in page(f"/d/general/chat/{session('general', 'advisor', [], 'Blocks')[0]}"), "the chat page can't draw blocks")
    from hq.chat import FORMAT_NOTE
    def told(chat: bool) -> str:  # what the hook adds to your message (a long chat kept its Markdown: owner, 2026-11-18)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_", "HQ_CHAT"))}
        env |= {"CLAUDE_CODE_AGENT": "advisor", "CLAUDE_PROJECT_DIR": str(folder_of("general")), "PYTHONIOENCODING": "utf-8"} | ({"HQ_CHAT": "1"} if chat else {})
        out = subprocess.run([sys.executable, str(ROOT / "hq" / "hook.py")], capture_output=True, text=True, encoding="utf-8", env=env,
                             input=json.dumps({"hook_event_name": "UserPromptSubmit", "cwd": str(folder_of("general")), "session_id": "v1tests-blocks"}),
                             cwd=folder_of("general"), timeout=60, creationflags=NO_WINDOW)
        return ((json.loads(out.stdout).get("hookSpecificOutput") or {}).get("additionalContext") or "") if out.stdout.strip() else ""
    must(FORMAT_NOTE in told(True), "a message in HQ's chat doesn't carry the format reminder")
    must(FORMAT_NOTE not in told(False), "a terminal session got the chat's format reminder")
    return f"told about {len(CHAT_BLOCKS)} blocks, reminded with every chat message (not in a terminal); each drawn with the Library's classes; words escaped, bad links, broken and half-written blocks handled", None


def t88():
    """advisor uses the blocks, for real (owner, 2026-11-18; AI, --ai, on sonnet like the real advisor: haiku writes
    lists anyway): asked where the season stands in HQ's chat, its
    reply draws at least one Library block (a type HQ knows, valid JSON) and no emoji for status."""
    from datetime import date
    from hq.plan import season_of
    sid = season_of(date.today())
    go = lambda **form: press("/d/general/plan", back="/d/general/season", **form)
    go(do="season", season=sid, state="on", focus="Settle in as a family")
    for g in ("Sample sauna build", "Sample family rhythm"):
        go(do="goal", season=sid, title=g, big="none")
    q = "Where does our season stand? Its dates, the sprint we're in and each season goal, short."
    rid = int(re.search(r"/chat/(\d+)", press("/d/general/agent/advisor/session")).group(1))
    press(f"/d/general/chat/{rid}/model?model={os.environ.get('HQ_T88_MODEL', 'sonnet')}")  # haiku writes lists anyway (tried 2026-11-18)
    press(f"/d/general/chat/{rid}/say", message=q)
    ev = []
    def done():
        ev.extend(json.loads(page(f"/d/general/chat/{rid}/events?n={len(ev)}"))["events"])
        return any(e["t"] == "done" for e in ev)
    wait_for("advisor's reply", done, 240)
    reply = "".join(e.get("text") or "" for e in ev if e["t"] == "text")
    got = [json.loads(x) for x in re.findall(r"<block>([\s\S]*?)</block>", reply)]
    must(got and all(g.get("type") in CHAT_BLOCKS for g in got), f"advisor's reply has no block HQ draws: {reply[:500]}")
    must(not re.search("[\U0001F300-\U0001FAFF☀-➿]", reply.replace("✓", "").replace("✗", "")), f"the reply uses emoji: {reply[:300]}")
    must("This block couldn’t be drawn" not in draw_chat(reply), "one of its blocks couldn't be drawn")
    return f"its reply drew {', '.join(g['type'] for g in got)}", f"/d/general/chat/{rid}"


def chat_turn(rid: int, message: str, seen: list | None = None) -> str:
    """Say something in a chat (as the box does) and wait for the whole reply: the words after your latest message.
    Reads the events from the start each time, so a chat picked up again (its events start over) works too."""
    ev = lambda: json.loads(page(f"/d/general/chat/{rid}/events?n=0"))["events"]
    yours = sum(e["t"] == "you" for e in ev())
    press(f"/d/general/chat/{rid}/say", message=message)
    def done():
        e = ev()
        k = max((n for n, x in enumerate(e) if x["t"] == "you"), default=-1)
        return sum(x["t"] == "you" for x in e) > yours and any(x["t"] == "done" for x in e[k:]) and e[k:]
    after = wait_for("advisor's reply", done, 300)
    return "".join(e.get("text") or "" for e in after if e["t"] == "text")


def t89():
    """A grouped list is list blocks (owner, 2026-11-18: *make this all a pretty list* came back as # headings, emoji and
    bullets; AI, --ai, on sonnet, or HQ_T88_MODEL): after a first plain answer, asked to group it by where to get it as
    a pretty list, advisor's reply is one list block per place, with no Markdown headings, bullets or emoji."""
    rid = int(re.search(r"/chat/(\d+)", press("/d/general/agent/advisor/session")).group(1))
    press(f"/d/general/chat/{rid}/model?model={os.environ.get('HQ_T88_MODEL', 'sonnet')}")
    seen = []
    chat_turn(rid, "Winter storm prep for our house: name 6 things to get, from Walmart, the bank and the gas station. Short.", seen)
    kill = f"Get-CimInstance Win32_Process | Where-Object {{ $_.CommandLine -match '{chat_sid(rid)}' }} | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force }}"
    subprocess.run(["powershell", "-NoProfile", "-Command", kill], capture_output=True, timeout=30)  # as after an HQ restart: picked up again
    reply = chat_turn(rid, "Ok, can you make this all in a pretty list for me, grouped by where I can get it?", seen)
    got = [json.loads(x) for x in re.findall(r"<block>([\s\S]*?)</block>", reply)]
    lists = [g for g in got if g.get("type") == "list"]
    outside = re.sub(r"<block>[\s\S]*?</block>|<suggest>[\s\S]*$", "", reply)
    must(len(lists) >= 2 and all(g.get("title") and g.get("items") for g in lists), f"the grouped list isn't a list block per place: {reply[:500]}")
    must(not re.search(r"(?m)^\s*(#|[-*•]\s|☐)", outside), f"Markdown headings or bullets are still in the reply: {outside[:300]}")
    must(not re.search("[\U0001F300-\U0001FAFF☀-⛿⭐]", reply), f"the reply uses emoji: {reply[:300]}")
    return f"{len(lists)} list blocks: " + ", ".join(g["title"] for g in lists), f"/d/general/chat/{rid}"


def t90():
    """One chat reads another, only with your Yes (owner, 2026-11-18: "it can't do it automatically, it has to ask
    permission"; no AI). Every agent in a session gets HQ's read_chat; with no chat it gets the names only. Naming one
    puts a Yes, read it / No card in the chat (on Ask every time; Ask once and Auto: T243) and reads nothing; your Yes
    covers one read, which hands over what was said, read only; the next read needs a new card; a No is final for that chat."""
    from hq.access import HQ_READ_CHAT, card, session_tools
    from hq.asks import set_chat_mode
    from hq.chat import outcome, step
    from hq.domains import load_domains
    from hq.parts import load_agents
    stamp = "2026-11-18T10:00:00Z"
    other = [{"type": "user", "timestamp": stamp, "message": {"role": "user", "content": "what do we need for winter?"}},
             {"type": "assistant", "timestamp": stamp, "message": {"role": "assistant", "model": "claude-opus-5-5", "content": [
                 {"type": "text", "text": "Two can openers and a water filter."}]}}]
    wid, wf = session("general", "advisor", other, "Sample winter prep")
    before = wf.read_text(encoding="utf-8")
    rid, _ = session("general", "advisor", [], "Sample new list")
    sid = chat_sid(rid)
    set_chat_mode(sid, "every")  # Ask every time: a card for each read (step 12)
    gen = next(d for d in load_domains() if d["name"] == "general")
    adv = next(a for a in load_agents(gen) if a["name"] == "advisor")
    flags = session_tools(card(gen, adv))
    blocked = flags[flags.index("--disallowedTools") + 1] if "--disallowedTools" in flags else ""
    must(HQ_READ_CHAT not in blocked and any("hq" in f for f in flags), f"advisor's chat isn't given read_chat: {flags}")
    read = lambda **a: agent_tool("general", "advisor", "read_chat", a, sid)
    names = read()
    must("Sample winter prep" in names and "can openers" not in names, f"the names list: {names[:300]}")
    must("Sample new list" not in names, "the chat asking is in its own list")
    must("No chat in general" in read(chat="no such chat at all"), "an unknown name wasn't said so")
    said = read(chat="winter prep", why="to make a new list from it")
    got = outcome({"content": said})
    must(got.get("gate") and "can openers" not in said and "Nothing has been read" in said, f"naming a chat read it, or no card: {said[:200]}")
    c = send_card(rid, got["gate"])
    must(c["read"] and c["state"] == "waiting" and c["target"] == "Sample winter prep" and c["question"] == "to make a new list from it",
         f"the card isn't a read card: {c}")
    must("Still waiting" in read(chat="winter prep"), "reading again while the card waits didn't wait")
    press(f"/d/general/run/{got['gate']}/decide", choice="ok", comment="")
    must(send_card(rid, got["gate"])["state"] == "ok", "Yes on the card wasn't recorded")
    text = read(chat="winter prep")
    must("You: what do we need for winter?" in text and "advisor: Two can openers and a water filter." in text and "read only" in text,
         f"after Yes, the chat wasn't handed over: {text[:300]}")
    must(wf.read_text(encoding="utf-8") == before, "reading the chat changed it")
    again = outcome({"content": read(chat="winter prep")})
    must(again.get("gate") and again["gate"] != got["gate"], "one Yes covered more than one read (no new card)")
    press(f"/d/general/run/{again['gate']}/decide", choice="no", comment="")
    no = read(chat="winter prep")
    must("said No to reading" in no and "can openers" not in no, f"after No, it read the chat: {no[:200]}")
    must("said No to reading" in read(chat="Sample winter prep"), "a No didn't stay for that chat")
    s = step({"name": "mcp__hq__read_chat", "input": {"chat": "winter prep"}}, str(gen["folder"]))
    must(s["text"] == "Read the chat winter prep", f"the step says {s}")
    chat = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
    must("Yes, read it" in chat and "s.read" in chat, "the chat page doesn't draw the read card")
    return (f"chat #{rid} named Sample winter prep: a card (#{got['gate']}), nothing read; Yes handed it over once, read only; "
            f"the next read needed a new card (#{again['gate']}); No stayed"), f"/d/general/chat/{rid}"


def t91():
    """Split the reply (12e-3, owner 2026-11-20: not a fan of the big block): a reply in the chat has no bubble around
    it and no header line; its own words are small bubbles, one per run of text between blocks, and each block, chart
    and table stands on its own; a text-only reply is one small bubble. The time is on the bottom line (Worked …), with
    who wrote it and the model on hover."""
    b = lambda **x: "<block>" + json.dumps(x) + "</block>"
    reply = "\n\n".join(["You have about $35.7k in cash.", "All of it is at Capital One.",
        b(type="stats", stats=[{"label": "Checking", "value": "$14,994"}, {"label": "Savings", "value": "$20,692"}]),
        "Checking is down a bit.", b(type="callout", icon="info", text="4 new transactions"),
        "| Account | Balance |\n|---|---|\n| Checking | $14,994 |", "That's all."])
    html = draw_chat(reply, split=True)
    pieces = re.findall(r'<div class="(v-txt|hq-bk(?: hq-bk-\w+)?|v-table)">', html)
    must([p.split()[0] for p in pieces] == ["v-txt", "hq-bk", "v-txt", "hq-bk", "v-table", "v-txt"],
         f"the reply isn't split into text bubbles and blocks in order: {pieces}")
    must(html.startswith('<div class="v-txt"><p>You have about $35.7k in cash.</p><p>All of it is at Capital One.</p></div>'),
         f"a run of text isn't one bubble: {html[:200]}")
    must(draw_chat("Just a quick answer.", split=True) == '<div class="v-txt"><p>Just a quick answer.</p></div>', "a text-only reply isn't one small bubble")
    must('<div class="v-txt">' not in draw_chat(reply), "the Library's drawing (no split) got chat bubbles")
    chat_js = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
    must("hqMd(hqNoSuggest(reply.raw), true)" in chat_js, "the chat doesn't draw a reply split")
    # owner, 2026-11-20: after a skill's block (a calendar, the budget) the agent's words show, not folded to "added a note";
    # only a review still hides what's said after it (owner, 2026-10-31)
    must("' added a note'" not in chat_js and "v-msg-more" not in chat_js, "the agent's words after a skill's block still fold to \"added a note\"")
    must("if (!c.querySelector('.v-rv, .v-rvp')) return;" in chat_js and "folded[b.dataset.turn] = 'hide'" in chat_js, "a review no longer hides what's said after it")
    must("d.lastChild.textContent = '· ' + at(e.when)" in chat_js and "d.lastChild.title = wrote" in chat_js, "the Worked line has no time, or no agent and model on hover")
    css = page("/static/hq.css")
    for rule in (".v-msg-agent{border:0;background:none", ".v-msg-agent>.v-msg-who{display:none}", ".v-txt{"):
        must(rule in css, f"HQ's CSS lacks {rule}: the reply would keep its big bubble or header")
    # a chat opened again keeps the time: its rebuilt "done" has the reply's last line's time (the header used to show it)
    from datetime import datetime
    from hq.chat import past
    said = [{"type": "user", "timestamp": "2026-11-19T18:38:00Z", "message": {"role": "user", "content": "How much cash?"}},
            {"type": "assistant", "timestamp": "2026-11-19T18:39:00Z", "message": {"role": "assistant", "model": "claude-sonnet-5-5",
             "content": [{"type": "text", "text": "About $35.7k."}]}}]
    rid, f = session("general", "advisor", said, "Split")
    done = [e for e in past({"folder": folder_of("general")}, "advisor", f.stem) if e["t"] == "done"]
    must(len(done) == 1 and done[0].get("when") == datetime.fromisoformat("2026-11-19T18:39:00+00:00").timestamp(),
         f"a chat opened again has no time for its reply: {done}")
    must("function hqMd(" in page(f"/d/general/chat/{rid}"), "the chat page can't draw a reply")
    return "a reply drawn as text bubble, block, text bubble, block, table, text bubble; text only is one bubble; no big bubble or header; the time on the Worked line, agent and model on hover", None


def t92():
    """Data blocks (12e-4a, owner 2026-11-20, drawn in chat): a stat shows its change with an arrow from its sign, green
    when good and red when bad, and the block what it's compared with; progress is x of y bars; a table is a card,
    number cells on the right. The chat and the Library draw each the same way, and the chat note tells the agent."""
    from jinja2 import Environment, FileSystemLoader
    from hq.blockfmt import add_to
    from hq.chat import SUGGEST_NOTE
    env = Environment(loader=FileSystemLoader(ROOT / "hq" / "templates"), autoescape=True)  # as HQ's, without importing hq.web
    add_to(env)
    must("hq.blockfmt" in (ROOT / "hq" / "web.py").read_text(encoding="utf-8"), "HQ's pages don't get what block.html needs (hq.blockfmt)")
    for k in ('"change": "+$1.2k"', '"good": true', '"vs": "vs last month"', '"type": "progress"', '"type": "table"'):
        must(k in SUGGEST_NOTE, f"the chat note doesn't show {k}")
    blocks = [{"type": "stats", "vs": "vs last month", "stats": [{"label": "Cash", "value": "$37.6k", "change": "+$1.2k", "good": True},
               {"label": "Spent", "value": "$3.1k", "change": "-14%", "good": False}, {"label": "Runway", "value": "15 mo", "change": "flat"}]},
              {"type": "progress", "items": [{"label": "Sauna fund", "done": 2600, "of": 4000, "text": "$2,600 of $4,000"}, {"label": "Over", "done": 5, "of": 4}]},
              {"type": "table", "title": "Heater quotes", "columns": ["Option", "Installed"], "rows": [["Wood stove", "$1,400"], ["Electric 6kW", "$2,100"]]}]
    chat = draw_chat("\n\n".join("<block>" + json.dumps(b) + "</block>" for b in blocks))
    lib = "".join(env.get_template("block.html").render(b=b) for b in blocks)
    for want, what in (('<span class="hq-bk-r">vs last month</span>', "what the stats are compared with"),
                       ('<div class="hq-bk-ch hq-bk-ch-good"><span class="hq-i" aria-hidden="true">trending_up</span>+$1.2k</div>', "a good change, green, arrow up"),
                       ('<div class="hq-bk-ch hq-bk-ch-bad"><span class="hq-i" aria-hidden="true">trending_down</span>-14%</div>', "a bad change, red, arrow down"),
                       ('<div class="hq-bk-ch"><span class="hq-i" aria-hidden="true">trending_flat</span>flat</div>', "a flat change, gray"),
                       ('<div class="hq-bk-pgt"><span>Sauna fund</span><b>$2,600 of $4,000</b></div><div class="hq-bk-bar"><span style="width:65%">', "a progress bar at 65%"),
                       ('<b>5 of 4</b></div><div class="hq-bk-bar"><span style="width:100%">', "a bar past its end, kept at 100%"),
                       ('<span class="hq-bk-r">2 rows</span>', "the table's row count"),
                       ('<th>Option</th><th class="hq-bk-n">Installed</th>', "the table's columns, a number column's on the right"),
                       ('<td>Wood stove</td><td class="hq-bk-n">$1,400</td>', "a number cell on the right")):
        must(want in chat, f"the chat doesn't draw {what}: {chat[:300]}")
        must(want in lib, f"the Library doesn't draw {what}: {lib[:300]}")
    css = page("/static/hq-views.css")
    for cls in ("hq-bk-ch-good", "hq-bk-ch-bad", "hq-bk-pg", "hq-bk-bar", "hq-bk-tbl", "hq-bk-n"):
        must("." + cls in css, f"HQ's CSS has no .{cls}")
    return "stats with change (up green, down red, flat gray) and vs; progress bars (over 100% kept at 100); a table card with numbers on the right; the chat and the Library the same", None


def t93():
    """Charts (12e-4b, owner 2026-11-21, drawn in chat): a chart block's kind is line (with a y axis), area, donut or bar,
    each a card with what it adds up to in its header; the chat and the Library draw each to the same character; the
    old <chart> bars still show, now as the bar card; a donut of more than 8 parts folds the rest into Other; words
    are text, never HTML; and the chat note tells the agent."""
    from jinja2 import Environment, FileSystemLoader
    from hq.blockfmt import add_to
    from hq.chat import SUGGEST_NOTE, FORMAT_NOTE
    env = Environment(loader=FileSystemLoader(ROOT / "hq" / "templates"), autoescape=True)
    add_to(env)
    for k in ('"type": "chart"', '"kind": "line"', "donut, parts of a whole"):
        must(k in SUGGEST_NOTE, f"the chat note doesn't show {k}")
    must("<chart>" not in SUGGEST_NOTE and "a chart" in FORMAT_NOTE, "the chat note still teaches the old <chart>, or the reminder leaves charts out")
    months = [["Jun", 41200], ["Jul", 42000], ["Aug", 41600], ["Sep", 43100], ["Oct", 44000], ["Nov", 45300]]
    blocks = [{"type": "chart", "kind": "line", "title": "Net worth", "unit": "$", "data": months},
              {"type": "chart", "kind": "area", "title": "Spending by week", "unit": "$", "data": [["Oct 6", 620], ["Oct 13", 540], ["Oct 20", 710.5], ["Oct 27", 480]]},
              {"type": "chart", "kind": "donut", "title": "November <b>spending</b>", "unit": "$", "data": [["Housing", 1800], ["Food", 640], ["Transport", 320], ["Other", 240]]},
              {"type": "chart", "kind": "donut", "title": "Many", "data": [[f"p{i}", 10 - i] for i in range(10)]},
              {"type": "chart", "kind": "bar", "title": "Budget left", "unit": "$", "data": [["Groceries", 410], ["Dining", 180], ["Bad", "x"], ["Gas", -90]]},
              {"type": "chart", "kind": "line", "title": "One", "data": [["Now", 5]]},
              {"type": "chart", "kind": "pie", "title": "Unknown kind", "data": [["A", 1]]},
              {"type": "chart", "title": "Empty", "data": []}]
    for b in blocks:
        chat = draw_chat("<block>" + json.dumps(b) + "</block>")
        lib = env.get_template("block.html").render(b=b)
        lib = lib[lib.index('<div class="hq-bk'):lib.rindex("</div>")].strip()  # the block itself, inside the Library's frame
        must(chat.strip() == lib, f"the chat and the Library draw the {b.get('kind')} chart {b['title']!r} differently:\nchat {chat.strip()[:600]}\nlib  {lib[:600]}")
    line, area, donut, many, bar, one, unknown, empty = (draw_chat("<block>" + json.dumps(b) + "</block>") for b in blocks)
    for want, got, what in (
            ('show_chart</span>Net worth<span class="hq-bk-r">$45,300, +$4,100 since Jun</span>', line, "the line chart's latest value and change in its header"),
            ('text-anchor="end">$40k</text>', line, "the line chart's y axis starting at $40k"), ('text-anchor="end">$46k</text>', line, "its y axis up to $46k"),
            ('<line class="hq-bk-grid"', line, "the y axis's grid lines"), ('<polyline class="hq-bk-line hq-bk-c1"', line, "the line"),
            ('<circle class="hq-bk-end hq-bk-c1" cx="588"', line, "the dot on the latest value"), ('text-anchor="middle">Nov</text>', line, "its months under it"),
            ('area_chart</span>Spending by week<span class="hq-bk-r">$2,350.5 total</span>', area, "the area chart's total"),
            ('<polygon class="hq-bk-fill hq-bk-c1"', area, "the area's fill"), ('text-anchor="middle">$710.5</text>', area, "its top value"),
            ('donut_small</span>November &lt;b&gt;spending&lt;/b&gt;<span class="hq-bk-r">$3,000</span>', donut, "the donut's total, and its title as text"),
            ('<span class="hq-bk-sq hq-bk-c1"></span>Housing $1,800 · 60%</span>', donut, "each part's amount and share"),
            ('<span class="hq-bk-sq hq-bk-c8"></span>Other 6 · 11%', many, "past 8 parts, the rest folded into Other"),
            ('bar_chart</span>Budget left<span class="hq-bk-r">3 groups</span>', bar, "the bar chart's count, a bad number left out"),
            ('style="width:100%"></span></span><span class="hq-bk-n">$410</span>', bar, "the biggest bar full"),
            ('style="width:22%"></span></span><span class="hq-bk-n">-$90</span>', bar, "a negative bar by its size, its minus before the $"),
            ('<span class="hq-bk-r">5</span>', one, "a one-point line with just its value"),
            ('bar_chart</span>Unknown kind', unknown, "an unknown kind drawn as bars"),
            ('No numbers to draw', empty, "an empty chart saying so")):
        must(want in got, f"the chart doesn't show {what}: {got[:500]}")
    must("hq-bk-c9" not in many, "a donut used a 9th color")
    old = draw_chat('<chart>{"title": "Spent by category", "unit": "$", "bars": [["Food", 37], ["Household", 71]]}</chart>')
    must('bar_chart</span>Spent by category<span class="hq-bk-r">2 groups</span>' in old and '<span class="hq-bk-n">$71</span>' in old,
         f"an old <chart> no longer shows as the bar card: {old[:300]}")
    css = page("/static/hq-views.css")
    for cls in ("hq-bk-c1", "hq-bk-c8", "hq-bk-svg", "hq-bk-ax", "hq-bk-grid", "hq-bk-line", "hq-bk-fill", "hq-bk-ring", "hq-bk-lg", "hq-bk-cr", "hq-bk-cb"):
        must("." + cls in css, f"HQ's CSS has no .{cls}")
    return "line with a y axis, area, donut (Other past 8), bar; the old <chart> as the bar card; the chat and the Library the same to the character", None


def t94():
    """Two skills writing one data file at once (owner, 2026-11-21: two chats ran update-accounts together, their
    writes to transactions.json overlapped, and every finance skill then failed on the broken file): each row is added
    whole, one writer at a time, so the file stays good JSON with every row in it."""
    import threading
    from hq.runner import add_row
    folder = Path(tempfile.mkdtemp(prefix="hq-t94-"))
    path = folder / "rows.json"
    path.write_text(json.dumps([{"n": -1, "note": "x" * 5000}]), encoding="utf-8")
    go = threading.Barrier(16)

    def writer(k):
        go.wait()
        for i in range(10):
            add_row(path, {"n": k * 100 + i, "note": "y" * (k * 400)})  # rows of different sizes, as in the real case

    threads = [threading.Thread(target=writer, args=(k,)) for k in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise Fail(f"writers at once broke the file: {e}")
    must(len(rows) == 161 and len({r["n"] for r in rows}) == 161, f"rows went missing or doubled: {len(rows)} of 161")
    must(not list(folder.glob("*.writing")), "a half-written file was left behind")
    return "16 writers at once, 160 rows: the file still reads, every row in it once", None


def t95():
    """Proscons and matrix (12e-4c, owner 2026-11-21, drawn in chat): proscons is a purple card, For in green and
    Against in red, with its count in the header and an optional verdict; matrix is a blue card of options scored on
    criteria, weights shown, HQ's own weighted total, the top option marked best (tied when two share it). The chat
    and the Library draw each to the same character, words are text, never HTML, and the chat note tells the agent."""
    from jinja2 import Environment, FileSystemLoader
    from hq.blockfmt import add_to
    from hq.chat import SUGGEST_NOTE, FORMAT_NOTE
    env = Environment(loader=FileSystemLoader(ROOT / "hq" / "templates"), autoescape=True)
    add_to(env)
    for k in ('"type": "proscons"', '"type": "matrix"', '"weight": 3', "don't add a total row"):
        must(k in SUGGEST_NOTE, f"the chat note doesn't show {k}")
    must("proscons" in FORMAT_NOTE and "matrix" in FORMAT_NOTE, "the reminder with every message leaves proscons or matrix out")
    stove = {"type": "matrix", "title": "Stove options", "scale": "1 to 5", "options": ["Electric", "Wood", "Gas"],
             "criteria": [{"name": "Guest feel", "weight": 3, "scores": [3, 5, 3]}, {"name": "Running cost", "weight": 2, "scores": [2, 5, 3]},
                          {"name": "Upkeep", "weight": 2, "scores": [5, 2, 4]}, {"name": "Upfront cost", "scores": [4, 3, 2]}]}
    blocks = [{"type": "proscons", "title": "Wood-fired stove", "pros": ["The real sauna feel guests ask for", "No 240V line", "Wood's free"],
               "cons": ["45 min to heat", "Chimney <b>permit</b>"], "verdict": "Worth it if you're on site anyway"},
              {"type": "proscons", "pros": ["Cheap"], "cons": []},
              stove,
              {"type": "matrix", "title": "Tie & gaps", "options": ["A", "B", "C"], "criteria": [{"name": "Fit", "scores": [4, 4, "x"]},
               {"name": "Cost", "weight": "bad", "scores": [1.5, 1.5]}], "note": "C's cost isn't known"},
              {"type": "matrix", "title": "One", "options": ["Only"], "criteria": [{"name": "Fit", "scores": [5]}]},
              {"type": "matrix", "title": "Empty", "options": [], "criteria": []}]
    drawn = []
    for b in blocks:
        chat = draw_chat("<block>" + json.dumps(b) + "</block>").strip()
        lib = env.get_template("block.html").render(b=b)
        lib = lib[lib.index('<div class="hq-bk'):lib.rindex("</div>")].strip()
        must(chat == lib, f"the chat and the Library draw {b['type']} {b.get('title')!r} differently:\nchat {chat[:700]}\nlib  {lib[:700]}")
        drawn.append(chat)
    pc, pc2, mx, tie, one, empty = drawn
    for want, got, what in (
            ('<div class="hq-bk hq-bk-pick"><div class="hq-bk-h"><span class="hq-i" aria-hidden="true">balance</span>Wood-fired stove<span class="hq-bk-r">3 for · 2 against</span>', pc, "a purple card, its count in the header"),
            ('<div class="hq-bk-sd hq-bk-for"><div class="hq-bk-sdh"><span class="hq-i" aria-hidden="true">thumb_up</span>For</div>', pc, "the For side"),
            ('<div class="hq-bk-sd hq-bk-against"><div class="hq-bk-sdh"><span class="hq-i" aria-hidden="true">thumb_down</span>Against</div>', pc, "the Against side"),
            ('close</span><span>Chimney &lt;b&gt;permit&lt;/b&gt;</span>', pc, "a con as text, never HTML"),
            ('<span>Wood&#39;s free</span>', pc, "an apostrophe kept"),
            ('<div class="hq-bk-vd">Worth it if you&#39;re on site anyway</div>', pc, "the verdict under both sides"),
            ('balance</span>Pros and cons<span class="hq-bk-r">1 for · 0 against</span>', pc2, "a card with no title"),
            ('<div class="hq-bk-l">None given</div>', pc2, "an empty side saying so"),
            ('table_chart</span>Stove options<span class="hq-bk-r">scored 1 to 5 · weighted</span>', mx, "the matrix's scale and that it's weighted"),
            ('<th class="hq-bk-n hq-bk-win">Wood<span class="hq-bk-best"><span class="hq-i" aria-hidden="true">trophy</span>best</span></th>', mx, "the top option marked best"),
            ('<td>Guest feel<span class="hq-bk-w">×3</span></td>', mx, "a criterion's weight"),
            ('<td>Upfront cost<span class="hq-bk-w">×1</span></td>', mx, "a left-out weight as 1"),
            ('<tr class="hq-bk-tot"><td>Total</td><td class="hq-bk-n">27</td><td class="hq-bk-n hq-bk-win">32</td><td class="hq-bk-n">25</td></tr>', mx, "HQ's weighted totals"),
            ('Tie &amp; gaps<span class="hq-bk-r">scored</span>', tie, "an unweighted matrix (a bad weight counts as 1)"),
            ('tied</span></th><th class="hq-bk-n hq-bk-win">B<span class="hq-bk-best">', tie, "two at the top both marked tied"),
            ('<td class="hq-bk-n">–</td>', tie, "a missing score as a dash"),
            ('<td class="hq-bk-n hq-bk-win">5.5</td><td class="hq-bk-n hq-bk-win">5.5</td><td class="hq-bk-n">0</td>', tie, "totals that skip a missing score"),
            ('<div class="hq-bk-note">C&#39;s cost isn&#39;t known</div>', tie, "the matrix's note"),
            ('Nothing to compare', empty, "an empty matrix saying so")):
        must(want in got, f"the block doesn't show {what}: {got[:600]}")
    must("hq-bk-win" not in one and "hq-bk-w\"" not in one, f"a single option was marked best, or weights shown unweighted: {one[:400]}")
    css = page("/static/hq-views.css")
    for cls in ("hq-bk-pick", "hq-bk-pc", "hq-bk-sd", "hq-bk-for", "hq-bk-against", "hq-bk-vd", "hq-bk-mx", "hq-bk-win", "hq-bk-best", "hq-bk-tot"):
        must("." + cls in css, f"HQ's CSS has no .{cls}")
    return "proscons (purple, For green, Against red, verdict) and matrix (weights, HQ's totals, best or tied); the chat and the Library the same to the character", None


def t96():
    """Ideas, scenarios, whatif, edgecases (12e-5a, owner 2026-11-21, drawn in chat): ideas is teal, starred ones first;
    scenarios are best, likely and worst tiles (green, blue, red) with a chance each; whatif is now next to if it
    happens; edgecases are each covered, gap or unknown, counted in the header. The chat and the Library draw each to
    the same character, words are text, never HTML, and the chat note tells the agent."""
    from jinja2 import Environment, FileSystemLoader
    from hq.blockfmt import add_to
    from hq.chat import SUGGEST_NOTE, FORMAT_NOTE
    env = Environment(loader=FileSystemLoader(ROOT / "hq" / "templates"), autoescape=True)
    add_to(env)
    for k in ('"type": "ideas"', '"star": true', '"type": "scenarios"', '"case": "best"', '"type": "whatif"', '"type": "edgecases"', '"state": "gap"'):
        must(k in SUGGEST_NOTE, f"the chat note doesn't show {k}")
    must(all(k in FORMAT_NOTE for k in ("ideas", "scenarios", "whatif", "edgecases")), "the reminder with every message leaves one of the 12e-5a blocks out")
    blocks = [{"type": "ideas", "title": "Fill weekdays", "ideas": ["Gift cards", {"text": "Morning memberships", "note": "locals before work", "star": True},
               {"text": "Run-club <i>nights</i>", "note": "Tue and Thu"}, "", None]},
              {"type": "ideas", "ideas": ["Only one"]},
              {"type": "scenarios", "title": "First winter", "scenarios": [{"case": "best", "chance": 20, "value": "$9.8k", "text": "weekdays fill too"},
               {"case": "Likely", "chance": 60.5, "value": "$6.2k"}, {"case": "worst", "chance": "1 in 5", "value": "$2.9k", "text": "permit slips"},
               {"case": "a long shot", "text": "a TV feature"}, "not a scenario"]},
              {"type": "scenarios", "scenarios": []},
              {"type": "whatif", "title": "What if the stove fails", "now": "$1,400/wk", "then": "$0 for 2 weeks", "note": "a spare grate cuts it to 2 days"},
              {"type": "whatif", "now": "Open", "then": "Shut"},
              {"type": "edgecases", "title": "Bookings", "cases": [{"text": "Two in one slot", "state": "covered"}, {"text": "Same-day cancel", "state": "Covered"},
               {"text": "Power out", "state": "gap", "note": "no backup"}, {"text": "Under-18", "state": "unknown"}, {"text": "Odd one", "state": "maybe"}, "Plain"]},
              {"type": "edgecases", "cases": []}]
    drawn = []
    for b in blocks:
        chat = draw_chat("<block>" + json.dumps(b) + "</block>").strip()
        lib = env.get_template("block.html").render(b=b)
        lib = lib[lib.index('<div class="hq-bk'):lib.rindex("</div>")].strip()
        must(chat == lib, f"the chat and the Library draw {b['type']} {b.get('title')!r} differently:\nchat {chat[:700]}\nlib  {lib[:700]}")
        drawn.append(chat)
    ideas, one, sc, sc0, wi, wi2, ec, ec0 = drawn
    for want, got, what in (
            ('<div class="hq-bk hq-bk-idea"><div class="hq-bk-h"><span class="hq-i" aria-hidden="true">lightbulb</span>Fill weekdays<span class="hq-bk-r">3 ideas · 1 starred</span>', ideas, "a teal card with its count and stars"),
            ('<div class="hq-bk-b"><div class="hq-bk-row hq-bk-star"><span class="hq-i" aria-hidden="true">star</span><span><b>Morning memberships</b><span class="hq-bk-sub">locals before work</span>', ideas, "the starred idea first, its note under it"),
            ('<span>Run-club &lt;i&gt;nights&lt;/i&gt;<span class="hq-bk-sub">Tue and Thu</span>', ideas, "an idea as text, never HTML"),
            ('Ideas<span class="hq-bk-r">1 idea</span>', one, "one idea, no stars, no title"),
            ('call_split</span>First winter<span class="hq-bk-r">4 scenarios</span>', sc, "the scenarios' count, a bad one left out"),
            ('<div class="hq-bk-tile hq-bk-sc-ok"><div class="hq-bk-sct">Best · 20%</div><div class="hq-bk-scv">$9.8k</div><div class="hq-bk-l">weekdays fill too</div></div>', sc, "best, green, with its chance"),
            ('<div class="hq-bk-tile hq-bk-sc-info"><div class="hq-bk-sct">Likely · 60.5%</div><div class="hq-bk-scv">$6.2k</div></div>', sc, "likely, blue, whatever its case"),
            ('<div class="hq-bk-tile hq-bk-sc-bad"><div class="hq-bk-sct">Worst · 1 in 5</div>', sc, "worst, red, a chance in words"),
            ('<div class="hq-bk-tile"><div class="hq-bk-sct">a long shot</div><div class="hq-bk-l">a TV feature</div></div>', sc, "another case, gray, as named"),
            ('No scenarios', sc0, "no scenarios saying so"),
            ('alt_route</span>What if the stove fails</div>', wi, "the whatif's title, nothing on the right"),
            ('<div class="hq-bk-wi"><div class="hq-bk-tile"><div class="hq-bk-sct">Now</div><div class="hq-bk-wit">$1,400/wk</div></div><span class="hq-i" aria-hidden="true">arrow_forward</span><div class="hq-bk-tile hq-bk-sc-bad"><div class="hq-bk-sct">If it happens</div><div class="hq-bk-wit">$0 for 2 weeks</div></div></div><div class="hq-bk-note">a spare grate cuts it to 2 days</div>', wi, "now next to if it happens, the note under"),
            ('alt_route</span>What if</div>', wi2, "a whatif with no title"),
            ('rule</span>Bookings<span class="hq-bk-r">2 covered · 1 gap · 3 unknown</span>', ec, "the cases counted (an unknown state as unknown)"),
            ('<div class="hq-bk-row hq-bk-ec-covered"><span class="hq-i" aria-hidden="true">check_circle</span><span>Same-day cancel</span><span class="hq-bk-tag">covered</span></div>', ec, "a covered case, whatever its case"),
            ('<div class="hq-bk-row hq-bk-ec-gap"><span class="hq-i" aria-hidden="true">cancel</span><span>Power out<span class="hq-bk-sub">no backup</span></span><span class="hq-bk-tag">gap</span></div>', ec, "a gap with its note"),
            ('<span>Plain</span><span class="hq-bk-tag">unknown</span>', ec, "a case given as text, unknown"),
            ('No cases', ec0, "no cases saying so")):
        must(want in got, f"the block doesn't show {what}: {got[:700]}")
    css = page("/static/hq-views.css")
    for cls in ("hq-bk-idea", "hq-bk-sub", "hq-bk-star", "hq-bk-sct", "hq-bk-scv", "hq-bk-sc-ok", "hq-bk-sc-info", "hq-bk-sc-bad", "hq-bk-wi", "hq-bk-wit", "hq-bk-tag",
                "hq-bk-ec-covered", "hq-bk-ec-gap", "hq-bk-ec-unknown"):
        must("." + cls in css, f"HQ's CSS has no .{cls}")
    return "ideas (teal, starred first), scenarios (best green, likely blue, worst red, a chance each), whatif (now next to if it happens), edgecases (covered, gap, unknown, counted); the chat and the Library the same to the character", None


def t97():
    """Finding, assumptions, bottomline (12e-5b, owner 2026-11-21, drawn in chat with 12e-5a): finding is blue, its
    headline big, its evidence under it, its confidence a pill in the header; assumptions is gray, what I assumed and
    what I don't know; bottomline is purple with a stronger edge, the answer big with its confidence. The chat and the
    Library draw each to the same character, words are text, never HTML, and the chat note tells the agent."""
    from jinja2 import Environment, FileSystemLoader
    from hq.blockfmt import add_to
    from hq.chat import SUGGEST_NOTE, FORMAT_NOTE
    env = Environment(loader=FileSystemLoader(ROOT / "hq" / "templates"), autoescape=True)
    add_to(env)
    for k in ('"type": "finding"', '"evidence": [', '"type": "assumptions"', '"unknown": [', '"type": "bottomline"', '"confidence": "medium"'):
        must(k in SUGGEST_NOTE, f"the chat note doesn't show {k}")
    must(all(k in FORMAT_NOTE for k in ("a finding", "assumptions", "a bottomline")), "the reminder with every message leaves one of the 12e-5b blocks out")
    must(re.search(r"\w,\w", FORMAT_NOTE) is None, "the reminder has words run together after a comma")
    blocks = [{"type": "finding", "headline": "Weekends carry <b>80%</b> of revenue", "evidence": ["41 of 52 October bookings were Fri to Sun", "", "Weekday slots ran 22% full"], "confidence": "high"},
              {"type": "finding", "title": "Quick one", "text": "No headline key", "confidence": 0.8},
              {"type": "finding", "headline": "Unsure", "confidence": "Low confidence"},
              {"type": "assumptions", "assumed": ["$45 a session, as on the site", "Open 5 days a week"], "unknown": ["What the permit office will say"]},
              {"type": "assumptions", "title": "Rests on", "assumed": ["Only this"]},
              {"type": "assumptions"},
              {"type": "bottomline", "text": "Go wood-fired and sell weekday memberships", "note": "Hinges on the chimney permit; check it first", "confidence": "medium"},
              {"type": "bottomline", "text": "Wait"}]
    drawn = []
    for b in blocks:
        chat = draw_chat("<block>" + json.dumps(b) + "</block>").strip()
        lib = env.get_template("block.html").render(b=b)
        lib = lib[lib.index('<div class="hq-bk'):lib.rindex("</div>")].strip()
        must(chat == lib, f"the chat and the Library draw {b['type']} {b.get('title')!r} differently:\nchat {chat[:700]}\nlib  {lib[:700]}")
        drawn.append(chat)
    fd, fd2, fd3, asm, asm2, asm0, bl, bl2 = drawn
    for want, got, what in (
            ('<div class="hq-bk hq-bk-info hq-bk-cf"><div class="hq-bk-h"><span class="hq-i" aria-hidden="true">search</span>Finding<span class="hq-bk-r">high confidence</span>', fd, "a blue card with its confidence pill"),
            ('<div class="hq-bk-big">Weekends carry &lt;b&gt;80%&lt;/b&gt; of revenue</div><div class="hq-bk-lbl">Evidence</div><div class="hq-bk-row"><span class="hq-bk-dot"></span><span>41 of 52', fd, "the headline as text, then the evidence"),
            ('Quick one<span class="hq-bk-r">80% confidence</span>', fd2, "a confidence of 0.8 as 80%"),
            ('<div class="hq-bk-big">No headline key</div></div></div>', fd2, "text for a headline, no evidence"),
            ('<span class="hq-bk-r">Low confidence</span>', fd3, "a confidence that already says so, not doubled"),
            ('<div class="hq-bk hq-bk-ref"><div class="hq-bk-h"><span class="hq-i" aria-hidden="true">fact_check</span>What this rests on</div>', asm, "a gray card, nothing on the right"),
            ('<div class="hq-bk-lbl">I assumed</div><div class="hq-bk-row"><span class="hq-bk-dot"></span><span>$45 a session, as on the site</span></div>', asm, "what was assumed"),
            ('<div class="hq-bk-lbl">I don&#39;t know</div><div class="hq-bk-unk"><div class="hq-bk-row"><span class="hq-i" aria-hidden="true">help</span><span>What the permit office will say</span>', asm, "what isn't known"),
            ('Rests on</div><div class="hq-bk-b"><div class="hq-bk-lbl">I assumed</div>', asm2, "assumed only"),
            ('Nothing assumed', asm0, "an empty one saying so"),
            ('<div class="hq-bk hq-bk-pick hq-bk-bl hq-bk-cf"><div class="hq-bk-h"><span class="hq-i" aria-hidden="true">flag</span>Bottom line<span class="hq-bk-r">medium confidence</span>', bl, "a purple card with its edge and confidence"),
            ('<div class="hq-bk-big">Go wood-fired and sell weekday memberships</div><div class="hq-bk-note">Hinges on the chimney permit; check it first</div>', bl, "the answer big, the note under it"),
            ('<div class="hq-bk hq-bk-pick hq-bk-bl"><div class="hq-bk-h"><span class="hq-i" aria-hidden="true">flag</span>Bottom line</div>', bl2, "no confidence, no pill")):
        must(want in got, f"the block doesn't show {what}: {got[:700]}")
    css = page("/static/hq-views.css")
    for cls in ("hq-bk-ref", "hq-bk-cf", "hq-bk-lbl", "hq-bk-unk", "hq-bk-bl"):
        must("." + cls in css, f"HQ's CSS has no .{cls}")
    return "finding (blue, evidence, confidence pill), assumptions (gray, assumed and don't know), bottomline (purple, its edge, confidence); the chat and the Library the same to the character", None


def t98():
    """Steps, stacked (owner, 2026-11-21, drawn in chat during 12e-5b: the in-progress mark looked like a circle with a
    piece missing): steps go top to bottom, joined by a line; done is a green check, now a solid blue dot with *now* by
    its name, next a hollow circle; a step can carry a note; the header says how many are done. The chat and the
    Library draw it to the same character, and the old spinner-like mark is gone."""
    from jinja2 import Environment, FileSystemLoader
    from hq.blockfmt import add_to
    env = Environment(loader=FileSystemLoader(ROOT / "hq" / "templates"), autoescape=True)
    add_to(env)
    blocks = [{"type": "steps", "title": "Fall 2026", "steps": [{"name": "Sprint 1", "state": "done"}, {"name": "Sprint 2", "state": "now", "note": "day 9 of 14"},
               {"name": "Sprint <3>", "state": "next"}, {"name": "Odd", "state": "later"}, "not a step"]},
              {"type": "steps", "steps": []}]
    drawn = []
    for b in blocks:
        chat = draw_chat("<block>" + json.dumps(b) + "</block>").strip()
        lib = env.get_template("block.html").render(b=b)
        lib = lib[lib.index('<div class="hq-bk'):lib.rindex("</div>")].strip()
        must(chat == lib, f"the chat and the Library draw the steps differently:\nchat {chat[:700]}\nlib  {lib[:700]}")
        drawn.append(chat)
    st, empty = drawn
    for want, got, what in (
            ('route</span>Fall 2026<span class="hq-bk-r">1 of 4 done</span>', st, "how many are done in the header"),
            ('<div class="hq-bk-st hq-bk-st-done"><span class="hq-bk-mk"><span class="hq-i" aria-hidden="true">check</span></span><span class="hq-bk-stt">Sprint 1</span></div>', st, "a done step with its check"),
            ('<div class="hq-bk-st hq-bk-st-now"><span class="hq-bk-mk"><span class="hq-bk-mkd"></span></span><span class="hq-bk-stt">Sprint 2<span class="hq-bk-now">now</span><span class="hq-bk-sub">day 9 of 14</span></span></div>', st, "the step now: a solid dot, *now*, its note"),
            ('<div class="hq-bk-st hq-bk-st-next"><span class="hq-bk-mk"></span><span class="hq-bk-stt">Sprint &lt;3&gt;</span></div>', st, "a next step, hollow, its name as text"),
            ('<span class="hq-bk-stt">Odd</span>', st, "an unknown state as next"),
            ('route</span>Steps</div><div class="hq-bk-b"><div class="hq-bk-steps"></div>', empty, "no steps, nothing on the right")):
        must(want in got, f"the steps don't show {what}: {got[:700]}")
    must("progress_activity" not in st and "radio_button_unchecked" not in st, "the old circle marks are still there")
    css = page("/static/hq-views.css")
    must(re.search(r"\.hq-bk-steps\{display:flex;flex-direction:column\}", css), "the steps don't stack top to bottom")
    for cls in ("hq-bk-mk", "hq-bk-mkd", "hq-bk-stt", "hq-bk-now", "hq-bk-st-now", "hq-bk-st-next"):
        must("." + cls in css, f"HQ's CSS has no .{cls}")
    return "steps stacked with a line between: done a check, now a solid dot with *now* and its note, next hollow; 1 of 4 done in the header; the chat and the Library the same", None


def t99():
    """Choice, actions, nextsteps (12e-7a, owner 2026-11-21, drawn in chat): buttons whose words go back as your reply.
    A choice is a purple card, the question big, an option a line each, one marked recommended; actions are up to 4
    buttons; nextsteps are numbered, a step can carry a button. The chat and the Library draw each to the same
    character; only the chat sends a click, as your reply, and only on its latest reply (older buttons grey out, the
    one you sent stays marked); the chat note tells the agent, and that a click is only a reply."""
    from jinja2 import Environment, FileSystemLoader
    from hq.blockfmt import add_to
    from hq.chat import SUGGEST_NOTE, FORMAT_NOTE
    env = Environment(loader=FileSystemLoader(ROOT / "hq" / "templates"), autoescape=True)
    add_to(env)
    for k in ('"type": "choice"', '"recommended": true', '"type": "actions"', '"say": ', '"type": "nextsteps"', '"button": ', "A click is only their reply"):
        must(k in SUGGEST_NOTE, f"the chat note doesn't show {k}")
    must("stays a suggested reply" not in SUGGEST_NOTE or "a choice block" in SUGGEST_NOTE, "the chat note still sends every choice to suggested replies")
    must(all(k in FORMAT_NOTE for k in ("a choice", "actions", "nextsteps")) and re.search(r"\w,\w", FORMAT_NOTE) is None, "the reminder leaves a 12e-7a block out, or runs words together")
    blocks = [{"type": "choice", "question": "Which stove should I price out?", "options": [{"label": "Wood-fired", "note": "best guest feel", "recommended": True},
               {"label": "Electric \"6kW\"", "note": "no tending", "recommended": True}, "Both", "", {"note": "no label"}]},
              {"type": "choice", "title": "Pick", "options": []},
              {"type": "actions", "actions": ["Update accounts", {"label": "Show me March", "say": "Show me March's spending"}, "Three", "Four", "Five"]},
              {"type": "actions", "actions": []},
              {"type": "nextsteps", "steps": [{"text": "Call the permit office", "button": "Draft the email"}, "Get a quote", {"text": "Pick a weekend", "button": "Do it", "say": "Pick an opening weekend for me"}]},
              {"type": "nextsteps", "steps": []}]
    drawn = []
    for b in blocks:
        chat = draw_chat("<block>" + json.dumps(b) + "</block>").strip()
        lib = env.get_template("block.html").render(b=b)
        lib = lib[lib.index('<div class="hq-bk'):lib.rindex("</div>")].strip()
        must(chat == lib, f"the chat and the Library draw {b['type']} {b.get('title')!r} differently:\nchat {chat[:700]}\nlib  {lib[:700]}")
        drawn.append(chat)
    ch, ch0, ac, ac0, ns, ns0 = drawn
    for want, got, what in (
            ('<div class="hq-bk hq-bk-pick"><div class="hq-bk-h"><span class="hq-i" aria-hidden="true">touch_app</span>Your call</div>', ch, "a purple card"),
            ('<div class="hq-bk-q">Which stove should I price out?</div>', ch, "the question big"),
            ('<button type="button" class="hq-bk-opt hq-bk-rec" data-say="Wood-fired"><span><b>Wood-fired</b><span class="hq-bk-sub">best guest feel</span></span><span class="hq-bk-recb">recommended</span></button>', ch, "the recommended option, its words as the reply"),
            ('<button type="button" class="hq-bk-opt" data-say="Electric &#34;6kW&#34;"><span><b>Electric &#34;6kW&#34;</b>', ch, "a second recommended one not marked, its quotes kept safe"),
            ('data-say="Both"><span><b>Both</b></span></button>', ch, "an option given as text"),
            ('No options', ch0, "no options saying so"),
            ('<button type="button" class="hq-btn hq-bk-act" data-say="Update accounts">Update accounts</button>', ac, "an action"),
            ('data-say="Show me March&#39;s spending">Show me March</button>', ac, "an action whose reply isn't its label"),
            ('Nothing to do', ac0, "no actions saying so"),
            ('east</span>Next steps<span class="hq-bk-r">3 steps</span>', ns, "the steps counted"),
            ('<div class="hq-bk-ns"><span class="hq-bk-num">1</span><span class="hq-bk-nst">Call the permit office</span><button type="button" class="hq-btn hq-bk-act" data-say="Draft the email: Call the permit office">Draft the email</button></div>', ns, "a step with its button"),
            ('<span class="hq-bk-num">2</span><span class="hq-bk-nst">Get a quote</span></div>', ns, "a step with no button"),
            ('data-say="Pick an opening weekend for me">Do it</button>', ns, "a step's own reply"),
            ('No steps', ns0, "no steps saying so")):
        must(want in got, f"the block doesn't show {what}: {got[:700]}")
    must(ch.count("hq-bk-recb") == 1 and ac.count("<button") == 4, "more than one recommended, or more than 4 actions")
    js = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
    for k, what in (("document.addEventListener('click', hqSayClick)", "a click on a block's button isn't heard"),
                    ("f.message.value = btn.dataset.say;", "a click doesn't put its words in your reply"), ("hqChatSay(f);", "a click doesn't send"),
                    ("!btn.closest('.v-msg')", "a button outside the chat (the Library) would send"),
                    ("DOCUMENT_POSITION_FOLLOWING", "older replies' buttons don't grey out"), ("btn.classList.add('hq-bk-picked')", "your pick isn't marked")):
        must(k in js, what)
    css = page("/static/hq-views.css")
    for cls in ("hq-bk-q", "hq-bk-opt", "hq-bk-rec", "hq-bk-recb", "hq-bk-acts", "hq-bk-ns", "hq-bk-num", "hq-bk-picked"):
        must("." + cls in css, f"HQ's CSS has no .{cls}")
    return "choice (purple, the question big, one recommended), actions (up to 4), nextsteps (numbered, a button where it can act); each button's words your reply; the chat and the Library the same; clicks only on the latest reply", None


def t100():
    """Plan and recap (12e-7b, owner 2026-11-21, drawn in chat): a plan is blue with the steps block's marks and how
    many are done; the agent posts it again as it goes, and in each turn the chat shows only the latest, in the first
    one's place. A recap is gray: done green, not done or not checked amber, next blue, an empty part left out. The
    chat and the Library draw each to the same character, and the chat note tells the agent."""
    from jinja2 import Environment, FileSystemLoader
    from hq.blockfmt import add_to
    from hq.chat import SUGGEST_NOTE, FORMAT_NOTE
    env = Environment(loader=FileSystemLoader(ROOT / "hq" / "templates"), autoescape=True)
    add_to(env)
    for k in ('"type": "plan"', "post it again", "only the latest", '"type": "recap"', '"not_done": ['):
        must(k in SUGGEST_NOTE, f"the chat note doesn't show {k}")
    must("a plan" in FORMAT_NOTE and "a recap" in FORMAT_NOTE and re.search(r"\w,\w", FORMAT_NOTE) is None, "the reminder leaves plan or recap out, or runs words together")
    blocks = [{"type": "plan", "steps": [{"name": "Read October's bookings", "state": "done"}, {"text": "Score them", "state": "now"}, "Recommend <one>", "", None]},
              {"type": "plan", "title": "Empty", "steps": []},
              {"type": "recap", "done": ["Scored three stoves"], "not_done": ["Gas prices are from 2025, not checked"], "next": ["The permit call decides it"]},
              {"type": "recap", "title": "Short", "done": ["All of it"], "not_done": []},
              {"type": "recap"}]
    drawn = []
    for b in blocks:
        chat = draw_chat("<block>" + json.dumps(b) + "</block>").strip()
        lib = env.get_template("block.html").render(b=b)
        lib = lib[lib.index('<div class="hq-bk'):lib.rindex("</div>")].strip()
        must(chat == lib, f"the chat and the Library draw {b['type']} {b.get('title')!r} differently:\nchat {chat[:700]}\nlib  {lib[:700]}")
        drawn.append(chat)
    pl, pl0, rc, rc1, rc0 = drawn
    for want, got, what in (
            ('<div class="hq-bk hq-bk-info hq-bk-plan"><div class="hq-bk-h"><span class="hq-i" aria-hidden="true">checklist</span>Plan<span class="hq-bk-r">1 of 3 done</span>', pl, "a blue plan, how many done"),
            ('<div class="hq-bk-st hq-bk-st-done"><span class="hq-bk-mk"><span class="hq-i" aria-hidden="true">check</span></span><span class="hq-bk-stt">Read October&#39;s bookings</span></div>', pl, "a done step"),
            ('<div class="hq-bk-st hq-bk-st-now"><span class="hq-bk-mk"><span class="hq-bk-mkd"></span></span><span class="hq-bk-stt">Score them<span class="hq-bk-now">now</span></span></div>', pl, "the step now, named by text"),
            ('<div class="hq-bk-st hq-bk-st-next"><span class="hq-bk-mk"></span><span class="hq-bk-stt">Recommend &lt;one&gt;</span></div>', pl, "a step given as text, next, as text"),
            ('No steps', pl0, "an empty plan saying so"),
            ('<div class="hq-bk hq-bk-ref"><div class="hq-bk-h"><span class="hq-i" aria-hidden="true">summarize</span>Recap</div>', rc, "a gray recap"),
            ('<div class="hq-bk-lbl">Done</div><div class="hq-bk-rc-done"><div class="hq-bk-row"><span class="hq-i" aria-hidden="true">check_circle</span><span>Scored three stoves</span></div></div>', rc, "what's done"),
            ('<div class="hq-bk-lbl">Not done or not checked</div><div class="hq-bk-rc-not_done"><div class="hq-bk-row"><span class="hq-i" aria-hidden="true">error</span>', rc, "what's not done or not checked"),
            ('<div class="hq-bk-lbl">Next</div><div class="hq-bk-rc-next"><div class="hq-bk-row"><span class="hq-i" aria-hidden="true">arrow_forward</span><span>The permit call decides it</span>', rc, "what's next"),
            ('Nothing to recap', rc0, "an empty recap saying so")):
        must(want in got, f"the block doesn't show {what}: {got[:700]}")
    must("Not done" not in rc1 and "Next" not in rc1, f"an empty part of a recap still shows: {rc1[:400]}")
    js = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
    for k, what in (("function hqPlanLatest()", "the chat doesn't keep only the latest plan"), ("hqSayLive(); hqPlanLatest();", "the latest plan isn't kept as replies draw"),
                    ("ps[0].innerHTML = last.innerHTML", "the latest plan doesn't take the first one's place"), ("p.classList.toggle('hq-bk-gone', j > 0)", "older plans aren't hidden"),
                    ("turns.push([])", "plans aren't kept per turn (up to your next message)")):
        must(k in js, what)
    css = page("/static/hq-views.css")
    for cls in ("hq-bk-gone", "hq-bk-rc-done", "hq-bk-rc-not_done", "hq-bk-rc-next"):
        must("." + cls in css, f"HQ's CSS has no .{cls}")
    return "plan (blue, ticks, how many done; only a turn's latest shows, in the first one's place) and recap (done, not done or not checked, next; empty parts left out); the chat and the Library the same", None

def t101():
    """Form (12e-7c, owner 2026-11-22, drawn in chat): purple, a few fields (select, number, text; up to 8), a * on the
    required ones, and Send. In chat Send won't go while a required field is empty (it says so under that field), then
    sends the filled fields as one reply, "Label: value · Label: value", and the form locks; once you've replied, an
    old form stays locked. The chat and the Library draw it to the same character, and the chat note tells the agent."""
    from jinja2 import Environment, FileSystemLoader
    from hq.blockfmt import add_to
    from hq.chat import SUGGEST_NOTE, FORMAT_NOTE
    env = Environment(loader=FileSystemLoader(ROOT / "hq" / "templates"), autoescape=True)
    add_to(env)
    for k in ('"type": "form"', '"kind": "select"', '"required": true', "one reply"):
        must(k in SUGGEST_NOTE, f"the chat note doesn't show {k}")
    must("a form" in FORMAT_NOTE and re.search(r"\w,\w", FORMAT_NOTE) is None, "the reminder leaves form out, or runs words together")
    blocks = [{"type": "form", "title": "A few details for the sauna", "question": "For the quote",
               "fields": [{"label": "Size", "kind": "select", "options": ["2-person", "4-person"], "value": "4-person"},
                          {"label": "Budget ($)", "kind": "number", "required": True, "placeholder": "4000"},
                          {"label": "Wood", "kind": "select", "required": True, "placeholder": "Pick one", "options": ["Cedar", "Spruce"]},
                          {"text": "Start by", "kind": "date?", "value": "March \"early\""}, "", None, {"label": ""}]},
              {"type": "form", "fields": [{"label": "F" + str(j)} for j in range(10)], "button": "Go"},
              {"type": "form", "title": "Empty"}]
    drawn = []
    for b in blocks:
        chat = draw_chat("<block>" + json.dumps(b) + "</block>").strip()
        lib = env.get_template("block.html").render(b=b)
        lib = lib[lib.index('<div class="hq-bk'):lib.rindex("</div>")].strip()
        must(chat == lib, f"the chat and the Library draw form {b.get('title')!r} differently:\nchat {chat[:900]}\nlib  {lib[:900]}")
        drawn.append(chat)
    fm, many, empty = drawn
    for want, got, what in (
            ('<div class="hq-bk hq-bk-pick"><div class="hq-bk-h"><span class="hq-i" aria-hidden="true">edit_note</span>A few details for the sauna</div>', fm, "a purple form with its title"),
            ('<div class="hq-bk-q">For the quote</div>', fm, "the question"),
            ('<label class="hq-bk-fl"><span class="hq-bk-fn">Size</span><select data-label="Size"><option>2-person</option><option selected>4-person</option></select></label>', fm, "a select with its value picked"),
            ('<span class="hq-bk-fn">Budget ($)<b class="hq-bk-req">*</b></span><input type="number" data-label="Budget ($)" required placeholder="4000"></label><span class="hq-bk-ferr" hidden>Fill this in first</span>', fm, "a required number with its hint and its hidden error"),
            ('<select data-label="Wood" required><option value="">Pick one</option><option>Cedar</option>', fm, "a required select starting empty"),
            ('<span class="hq-bk-fn">Start by</span><input type="text" data-label="Start by" value="March &#34;early&#34;"></label>', fm, "an unknown kind as text, named by text, its value escaped"),
            ('<button type="button" class="hq-btn hq-bk-fsend" data-form>Send</button>', fm, "Send"),
            ('data-form>Go</button>', many, "the button's own words"),
            ('No fields', empty, "an empty form saying so")):
        must(want in got, f"the form doesn't show {what}: {got[:900]}")
    must(fm.count("hq-bk-fl") == 4 and fm.count("hq-bk-ferr") == 2, f"empty fields aren't left out, or errors aren't only on required ones: {fm[:900]}")
    must(many.count("hq-bk-fl") == 8, "a form shows more than 8 fields")
    js = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
    for k, what in (("if (x.required && !v)", "Send doesn't check required fields"), ("err.hidden = false", "an empty required field isn't named"),
                    ("if (bad) { bad.focus(); return; }", "Send goes with a required field empty"),
                    ("parts.push(x.dataset.label + ': ' + v)", "the reply isn't Label: value"), ("parts.join(' · ')", "the fields aren't one reply"),
                    ("[data-label], button[data-form]').forEach((x) => { x.disabled = true; })", "the form doesn't lock once sent"),
                    ("document.addEventListener('click', hqFormSend)", "Send isn't wired"), ("document.addEventListener('input', hqFormEdit)", "the error doesn't clear as you type"),
                    (".v-msg button[data-form], .v-msg [data-label]", "an old form isn't locked after you reply")):
        must(k in js, what)
    css = page("/static/hq-views.css")
    for cls in ("hq-bk-form", "hq-bk-fl", "hq-bk-req", "hq-bk-ferr"):
        must("." + cls in css, f"HQ's CSS has no .{cls}")
    return "form (purple; select, number, text, up to 8; * on required; Send checks them, sends one reply, locks); the chat and the Library the same", None

def t102():
    """Stop what's running (12e-8, owner 2026-11-22): a step that started work of its own (an ask to another agent, a
    skill run) has Stop while it goes. Stop ends that work now (the asked agent's process, the skill run), the step says
    Stopped by you, its late result doesn't redraw it, and the agent is told it was stopped, so the chat goes on. Stop at
    the bottom ends those steps too (the bug: once you sent again, the first one couldn't be stopped). A step whose work
    already ended (an HQ restart) just stops spinning."""
    import subprocess, sys, threading, time as _t
    from hq.asks import RUNNING, RUNNING_LOCK, STOPPED_WHY, run_stream, stop_ask
    from hq.chat import Chat, step, stoppable
    from hq.live import CTLS, FROM_CHAT, stop_from_chat
    from hq.runner import Ctl
    must(stoppable("mcp__hq__ask_agent") and stoppable("mcp__hq__run_skill") and not stoppable("mcp__hq__look") and not stoppable("Read"),
         "only asks and skill runs get Stop")
    # an ask: Stop ends the asked agent's process at once
    slow = [sys.executable, "-c", "import time; time.sleep(60)"]
    job = {"done": threading.Event()}
    key = ("sess-t102", "general", "builder", "Move them all to 5")
    with RUNNING_LOCK:
        RUNNING[key] = job
    out = {}
    th = threading.Thread(target=lambda: out.update(r=run_stream(slow, "", 120, None, job=job)), daemon=True)
    t0 = _t.time()
    th.start()
    for _ in range(50):
        if job.get("proc") is not None:
            break
        _t.sleep(0.1)
    must(stop_ask(*key), "Stop found no running ask")
    th.join(15)
    with RUNNING_LOCK:
        RUNNING.pop(key, None)
    must(not th.is_alive() and _t.time() - t0 < 15, "Stop didn't end the asked agent's process")
    must(out["r"][0] is None and job.get("stopped") is True, f"a stopped ask still came back with a result: {out}")
    must(not stop_ask("sess-t102", "general", "builder", "something else"), "Stop claims an ask that isn't running")
    must("pressed Stop" in STOPPED_WHY and "don't ask again" in STOPPED_WHY, "the agent isn't told it was stopped")
    src = (ROOT / "hq" / "asks.py").read_text(encoding="utf-8")
    must("if (job or {}).get(\"stopped\"):" in src and "return refuse(STOPPED_WHY)" in src, "a stopped ask isn't recorded as stopped by you")
    # a skill run: Stop cuts it off
    ctl = Ctl()
    CTLS[999901], FROM_CHAT[999901] = ctl, ("sess-t102", "general", "update-accounts")
    try:
        must(not stop_from_chat("sess-t102", "general", "remind"), "Stop hit a different skill run")
        must(stop_from_chat("sess-t102", "general", "update-accounts") and ctl.stopped, "Stop didn't cut the skill run off")
    finally:
        CTLS.pop(999901, None)
        FROM_CHAT.pop(999901, None)
    # the chat: a step that goes gets Stop; once stopped, its late result doesn't redraw it; Stop at the bottom stops it too
    c = Chat.__new__(Chat)
    c.domain, c.agent, c.sid, c.model = {"name": "general", "folder": str(ROOT)}, "advisor", "sess-t102", ""
    c.events, c.finding, c.calls, c.stopped, c.waiting = [], {}, {}, set(), []
    c.cond, c.replying, c.stopping, c.last = threading.Condition(), True, False, 0
    use = lambda i, q: json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": i, "name": "mcp__hq__ask_agent",
                                                                                  "input": {"agent": "hq/builder", "question": q}}]}})
    res = lambda i: json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": i, "content": "HQ refused the ask: x"}]}})
    class P: pass
    c.proc = P()
    c.proc.stdout = [use("tu1", "Move them all to 5")]
    c.read()
    st = [e for e in c.events if e.get("t") == "step"]
    must(st and st[0].get("stop") is True and "tu1" in c.calls, f"a running ask's step has no Stop: {c.events}")
    c.stop_step("tu1")
    end = [e for e in c.events if e.get("t") == "stepend" and e.get("id") == "tu1"]
    must(end and end[-1]["how"] == "stopped" and end[-1]["text"].startswith("Stopped by you · Asked hq/builder"), f"the step doesn't say Stopped by you: {end}")
    n = len(c.events)
    c.proc.stdout = [res("tu1"), use("tu2", "Run update accounts"), use("tu3", "Show me March")]
    c.read()
    must(not [e for e in c.events[n:] if e.get("t") == "stepend" and e.get("id") == "tu1"], "a stopped step's late result redrew it")
    c.stop_steps()
    for i in ("tu2", "tu3"):
        must(any(e.get("t") == "stepend" and e.get("id") == i and e.get("how") == "stopped" for e in c.events), f"Stop at the bottom left step {i} going")
    c.stop_step("gone-after-restart", "Asked hq/builder: Move these four schedules")
    must(c.events[-1] == {"t": "stepend", "id": "gone-after-restart", "how": "stopped", "icon": "cancel",
                          "text": "Stopped by you · Asked hq/builder: Move these four schedules"}, f"a step whose work had ended still spins: {c.events[-1]}")
    web = (ROOT / "hq" / "web.py").read_text(encoding="utf-8")
    must('@app.post("/d/{name}/chat/{rid}/step/{sid}/stop")' in web and "chat.stop_steps()" in web, "HQ has no Stop for a step, or Stop at the bottom doesn't end its steps")
    js = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
    for k, what in (("if (e.stop && e.id) b.stopId = e.id;", "the page doesn't know which steps can stop"),
                    ("btn.className = 'v-step-x';", "a going step has no Stop"), ("stop_circle</span>';", "Stop isn't an icon"), ("btn.setAttribute('aria-label', 'Stop');", "the Stop icon has no name"), ("'/step/' + encodeURIComponent(b.stopId) + '/stop?text='", "Stop isn't sent to HQ"),
                    ("end(b, {how: 'stopped', icon: 'cancel', text: 'Stopped by you · ' + said});", "the step doesn't say Stopped by you at once")):
        must(k in js, what)
    css = page("/static/hq.css")
    must(".v-step:hover .v-step-x" in css and "@media (hover:none){.v-step-x{visibility:visible}}" in css, "Stop doesn't show on hover (or always, on a touch screen)")
    return "Stop on an ask or skill run while it goes ends it (process, run), says Stopped by you, the agent is told; Stop at the bottom ends them too; a dead step stops spinning", None


def t103():
    """Copy and speak (12e-8b, owner 2026-11-22, drawn in chat): a finished reply's Worked line has Copy and Read aloud
    on hover (always on a touch screen). Both take the reply's words as you see them, its blocks included (header, then
    what's in it), never raw tags, block JSON, icon names, a chart's drawing or its suggestions; speak reads each line as
    a sentence, in Microsoft David's voice for now, one reply at a time."""
    src = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
    js = src[src.index("// Its suggestion block (22e)"):src.index("</script>", src.index("// Its suggestion block (22e)"))]
    js += "\nlet s='';process.stdin.on('data',d=>s+=d).on('end',()=>{const p=hqPlain(s);process.stdout.write(JSON.stringify([p,hqSpoken(p)]));});"
    b = lambda **x: "<block>" + json.dumps(x) + "</block>"
    reply = "\n\n".join(["You're a **little** under. Here's where it stands:",
        b(type="progress", title="Groceries · November", items=[{"label": "Groceries", "done": 412, "of": 500, "text": "$412 of $500"}]),
        b(type="chart", kind="line", title="Spend", unit="$", data=[["Oct", 300], ["Nov", 412]]),
        b(type="table", title="Top stores", columns=["Store", "Spent"], rows=[["Costco", "$210"], ["Aldi & Co", "$120"]]),
        b(type="status", state="ok", text="On track"),
        "At this pace you'll finish about $40 under.\n<suggest>\nShow me March\n</suggest>"])
    f = Path(tempfile.mkdtemp(prefix="hq-draw-")) / "plain.js"
    f.write_text(js, encoding="utf-8")
    try:
        text, said = json.loads(subprocess.run(["node", str(f)], input=reply.encode("utf-8"), capture_output=True, timeout=30, check=True).stdout.decode("utf-8"))
    finally:
        shutil.rmtree(f.parent, ignore_errors=True)
    lines = text.split("\n")
    for want, what in (("You're a little under. Here's where it stands:", "the agent's words (without Markdown marks)"),
                       ("Groceries · November", "a block's header"), ("Groceries $412 of $500", "what's in the block"),
                       ("Spend · $412, +$112 since Oct", "a chart's header with what it adds up to"),
                       ("Costco · $210", "a table row"), ("Aldi & Co · $120", "a table row (as text, not &amp;)"),
                       ("On track", "a status"), ("At this pace you'll finish about $40 under.", "the last words")):
        must(want in lines, f"copy leaves out {what}: {lines}")
    for bad in ("<", "{", "**", "donut_large", "check_circle", "Show me March", "Nov\n"):
        must(bad not in text, f"copy has {bad!r} in it: {text!r}")
    must("Groceries, November. Groceries $412 of $500." in said and said.endswith("about $40 under."), f"speak doesn't read each line as a sentence: {said}")
    for k, what in (("d.dataset.turn = turn;", "the Worked line doesn't know its turn"), ("tools.className = 'v-reply-x';", "the Worked line has no copy and speak"),
                    ("['content_copy', 'Copy', hqCopy], ['volume_up', 'Read aloud', hqSpeak]", "copy and speak have no icons or names"),
                    ("b.setAttribute('aria-label', name);", "the buttons have no names"), ("hqPlain(m.lastChild.raw || '')", "they don't take the turn's replies"),
                    ("const HQ_VOICE = /david/i;", "speak isn't in David's voice"), ("s.cancel();", "speak doesn't stop what's reading first"),
                    ("navigator.clipboard.writeText(text)", "copy doesn't use the clipboard"), ("'Copied'", "copy doesn't say Copied"),
                    ("w.classList.add('v-hot')", "hovering a reply doesn't show its buttons")):
        must(k in src, what)
    css = page("/static/hq.css")
    must(".v-worked.v-hot .v-reply-x" in css and "@media (hover:none){.v-reply-x{visibility:visible}}" in css, "copy and speak don't show on hover (or always, on a touch screen)")
    return "A reply's Worked line has Copy and Read aloud: its words and blocks as you see them, no tags or icons; speak a sentence a line, David's voice", None


def t104():
    """Lewis reads aloud (12e-8c, owner 2026-11-22): speak gets its audio from HQ (POST /speak), Kokoro's bm_lewis made on
    this computer, a sentence at a time (made back to back, ahead of what plays), so it starts quickly; without Kokoro or
    its files HQ says 503 and the page reads with the browser's Microsoft David instead. The model is never in git."""
    from hq import voice
    must(voice.VOICE == "bm_lewis" and voice.LANG == "en-gb", "the voice isn't Lewis")
    said = voice.clean("  You're **a little** under.\n\n<b>`x`</b> ")
    must(said == "You're a little under. x", f"what Lewis says isn't plain words: {said!r}")
    must(len(voice.clean("word " * 400)) == voice.MOST, "a long text isn't cut")
    import numpy as np, wave as _w, io as _io
    w = voice.to_wav(np.array([0.0, 0.5, -1.5, 1.0], dtype="float32"), 24000)
    with _w.open(_io.BytesIO(w)) as f:
        must(f.getframerate() == 24000 and f.getnchannels() == 1 and f.getsampwidth() == 2 and f.getnframes() == 4, "the sound isn't a WAV the browser plays")
    was = voice.MODEL
    try:
        voice.MODEL = Path(tempfile.gettempdir()) / "no-such-kokoro.onnx"
        must(not voice.available() and voice.speak("Hello there.") is None, "HQ claims Lewis without his model file")
    finally:
        voice.MODEL = was
    must(voice.speak(" ** ") is None, "an empty sentence was made")
    must(voice.FIRST >= 0.3 and 0 < voice.NEXT < voice.FIRST, "the first sentence has no lead of silence (its first words were cut off while the speakers woke up)")
    must('voice.speak, body.get("text", ""), bool(body.get("first"))' in (ROOT / "hq" / "web.py").read_text(encoding="utf-8"), "HQ doesn't pass on which sentence is first")
    real = voice.available()
    if real:  # on the owner's computer: one real sentence
        must(voice.speak("On track.")[:4] == b"RIFF", "Lewis didn't make a sentence")
    must("data/" in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines(), "the model folder (data/voice) could end up in git")
    web = (ROOT / "hq" / "web.py").read_text(encoding="utf-8")
    must('@app.post("/speak")' in web and "status_code=503 if not voice.available()" in web and '@app.post("/speak/warm")' in web, "HQ has no /speak, or no 503 without Kokoro")
    src = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
    js = src[src.index("// Its suggestion block (22e)"):src.index("</script>", src.index("// Its suggestion block (22e)"))]
    js += "\nprocess.stdout.write(JSON.stringify(hqSentences(\"You're a little under. OK. Groceries, November: 412 dollars of 500, 82 percent. Is it $37.6k? Yes!\")));"
    f = Path(tempfile.mkdtemp(prefix="hq-draw-")) / "say.js"
    f.write_text(js, encoding="utf-8")
    try:
        parts = json.loads(subprocess.run(["node", str(f)], capture_output=True, timeout=30, check=True).stdout.decode("utf-8"))
    finally:
        shutil.rmtree(f.parent, ignore_errors=True)
    must(parts == ["You're a little under. OK.", "Groceries, November:", "412 dollars of 500, 82 percent.", "Is it $37.6k? Yes!"], f"the reply isn't split into sentences: {parts}")
    for k, what in (("fetch('/speak', {method: 'POST'", "the page doesn't ask HQ for Lewis"), ("const made = parts.map((p, i) => (chain = chain.then(() => run.stopped ? null : make(p, i))));", "the sentences aren't made back to back, ahead of what plays"),
                    ("JSON.stringify({text: t, first: !i})", "the first sentence isn't marked first (its lead of silence)"),
                    ("if (got === null) { david(parts.slice(i).join(' ')); return; }", "without Kokoro it doesn't fall back to David"),
                    ("const HQ_VOICE = /david/i;", "the fallback isn't David"), ("run.ctl.abort();", "Stop doesn't end what's being made"), ("run.audio.pause();", "Stop doesn't end what's playing"),
                    ("fetch('/speak/warm'", "the model isn't loaded before the first press"),
                    ("audio: new Audio(HQ_HUSH)}", "no one player started in the press (on a phone it reads one sentence and stops)"),
                    ("run.audio.src = url;", "each sentence gets a new player (a phone blocks all but the first)")):
        must(k in src, what)
    return ("Lewis reads a sentence at a time from HQ (" + ("made one for real" if real else "Kokoro not here, so David") + "); no Kokoro means 503 and David; never in git"), None


def t105():
    """Try again (12e-8d, owner 2026-11-22, drawn in chat): the latest reply's Worked line has only a refresh icon; it
    opens Try again, Shorter, Simpler, and a pick closes it and sends a marked message (no bubble), in the same chat, so
    the agent sees it all. The new answer takes the old one's place and ‹ 2 of 2 › flips between them; the mark is in
    the message, so a chat opened again draws the same."""
    src = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
    js = src[src.index("// Its suggestion block (22e)"):src.index("</script>", src.index("// Its suggestion block (22e)"))]
    js += ("\nprocess.stdout.write(JSON.stringify({said: HQ_AGAIN.map(([k]) => hqAgainText(k)), back: HQ_AGAIN.map(([k]) => hqAgainOf(hqAgainText(k))),"
           " labels: HQ_AGAIN.map(([, l]) => l), plain: hqAgainOf('Try again please'), mid: hqAgainOf('ok [Try again] x')}));")
    f = Path(tempfile.mkdtemp(prefix="hq-draw-")) / "again.js"
    f.write_text(js, encoding="utf-8")
    try:
        r = json.loads(subprocess.run(["node", str(f)], capture_output=True, timeout=30, check=True).stdout.decode("utf-8"))
    finally:
        shutil.rmtree(f.parent, ignore_errors=True)
    must(r["labels"] == ["Try again", "Shorter", "Simpler"], f"the menu isn't Try again, Shorter, Simpler: {r['labels']}")
    must(r["back"] == ["", "shorter", "simpler"], f"a try-again message isn't known again from its mark: {r['back']}")
    must(r["plain"] is None and r["mid"] is None, "an ordinary message is taken for a try again")
    said = r["said"]
    must(said[0].startswith("[Try again] Answer my last message again") and said[1].startswith("[Try again · shorter] ") and "shorter" in said[1]
         and said[2].startswith("[Try again · simpler] ") and "simpler" in said[2], f"what a pick sends: {said}")
    must(all("don't mention this note" in s for s in said), "the agent isn't told to give only the new answer")
    must(not any(s.lstrip().startswith("<") for s in said), "the mark starts with <, which a chat opened again drops (past)")
    for k, what in (("b.innerHTML = '<span class=\"hq-i\" aria-hidden=\"true\">refresh</span>';", "↻ isn't only an icon"),
                    ("menu.hidden = true;", "the menu shows before you press ↻"),
                    ("x.onclick = () => { wrap.remove(); againBtn = null; hqAgain(kind); };", "a pick doesn't close the menu and send"),
                    ("if (againBtn) { againBtn.remove(); againBtn = null; }  // ↻ is only on the latest reply", "↻ stays on older replies"),
                    ("const tried = hqAgainOf(e.text), edited = hqEditOf(e.text);", "the page doesn't spot a try again"),
                    ("if (tried !== null) {  // 12e-8d: no bubble", "a try again shows as your bubble"),
                    ("x.classList.toggle('v-alt-off', m !== shown)", "the answers don't take each other's place"),
                    ("(i + 1) + ' of ' + group.length + (kind ? ' · ' + kind : '')", "the arrows don't say 2 of 2 · shorter"),
                    ("aria-label=\"Earlier answer\"", "the arrows have no names"),
                    ("a try that was stopped has no Worked line", "a stopped try hides the old answer for good")):
        must(k in src, what)
    css = page("/static/hq.css")
    must(".v-alt-off{display:none !important}" in css and "left:0;bottom:100%;margin-bottom:4px;z-index:6;" in css and ".v-again-menu[hidden]{display:none}" in css and ".v-reply-x:has(.v-alt-sw){visibility:visible}" in css,
         "the hidden answer, the closed menu (opening upward, over the reply box) or the arrows don't look right")
    return "↻ on the latest reply opens Try again · Shorter · Simpler; a pick sends a marked message, no bubble; the new answer takes the old one's place, ‹ 2 of 2 › flips", None


def t106():
    """Edit (12e-8e, owner 2026-11-22, drawn in chat): ✎ under your latest message, once its reply is done, turns it into
    a box with Cancel and Send; sent, it goes as a marked message in the same chat, drawn as the message's next version
    (your words only, never the mark), and ‹ 2 of 2 › under it flips between the versions with their answers."""
    src = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
    js = src[src.index("// Its suggestion block (22e)"):src.index("</script>", src.index("// Its suggestion block (22e)"))]
    js += ("\nprocess.stdout.write(JSON.stringify({said: hqEditText('  What about October? '), back: hqEditOf(hqEditText('What about\\nOctober?')),"
           " plain: hqEditOf('[Edited] x'), mid: hqEditOf('ok ' + hqEditText('x')), again: hqEditOf(hqAgainText('shorter')), tried: hqAgainOf(hqEditText('x'))}));")
    f = Path(tempfile.mkdtemp(prefix="hq-draw-")) / "edit.js"
    f.write_text(js, encoding="utf-8")
    try:
        r = json.loads(subprocess.run(["node", str(f)], capture_output=True, timeout=30, check=True).stdout.decode("utf-8"))
    finally:
        shutil.rmtree(f.parent, ignore_errors=True)
    must(r["said"].startswith("[Edited · ") and r["said"].endswith("] What about October?") and "replaces my last message" in r["said"]
         and "don't mention the change" in r["said"], f"what an edit sends: {r['said']}")
    must(r["back"] == "What about\nOctober?",f"an edited message isn't drawn as your words: {r['back']!r}")
    must(r["plain"] is None and r["mid"] is None and r["again"] is None and r["tried"] is None, "an ordinary message or a try again is taken for an edit, or the other way round")
    # 12e-8k (owner, 2026-11-22): ✎ goes back to before the message (rewind, T112) instead of sending a marked edit; an
    # edit sent before then is still drawn as the message's next version
    for k, what in (("b.innerHTML = '<span class=\"hq-i\" aria-hidden=\"true\">edit</span>';", "✎ isn't only an icon"),
                    ("chat.querySelectorAll('.v-rw-pen').forEach((b) => { const r = b.parentNode; b.remove(); tidy(r); });  // ✎ waits for the reply", "✎ shows while the agent works"),
                    ("hqChatBusy(false);\n      vPens();", "✎ doesn't come back once a reply is done"),
                    ("if (!you || hqReplying || chat.querySelector('.v-edit-box')) return;", "you can edit while it works"),
                    (">Cancel</button><button type=\"button\" class=\"hq-btn hq-btn-primary\" data-track=\"edit-send\">Send</button>", "the box has no Cancel and Send"),
                    ("ta.value = you.lastChild.textContent;", "the box doesn't start with your message"),
                    ("hqRewindSend({before: t}, v)", "Send doesn't go back to before the message"),
                    ("body.textContent = edited !== null ? edited : brief !== null ? brief : e.text;", "the mark shows in your bubble"),
                    ("const from = rwNext ? rwNext.p : edited !== null && lastYou ? par[lastYou] : path[path.length - 1] || 0;", "an old edit isn't the last message's next version"),
                    ("x.classList.toggle('v-rw-off', !on.has(+x.dataset.turn))", "the versions don't take each other's place"),
                    ("aria-label=\"Earlier version\"", "the arrows have no names"),
                    ("'\"]:not(.v-msg-you):not(.v-you-x)').forEach((x) => x.classList.toggle('v-alt-off', m !== shown))", "flipping tries hides the version arrows under your message"),
                    ("sw.children[1].textContent = (i + 1) + ' of ' + sib.length;", "the arrows don't say 2 of 2")):
        must(k in src, what)
    css = page("/static/hq.css")
    must(".v-rw-off{display:none !important}" in css and ".v-you-x .v-edit{visibility:hidden}" in css and ".v-you-x.v-hot .v-edit" in css
         and "@media (hover:none){.v-you-x .v-edit{visibility:visible}}" in css, "the hidden version or ✎ on hover don't look right")
    return "✎ on your messages once it's answered; an old marked edit is drawn as your words and the next version; versions take each other's place, ‹ 2 of 2 › flips", None

def t107():
    """Remember this (12e-8f, owner 2026-11-22, drawn in chat): 🔖 on a reply's Worked line asks its agent, in the same
    chat, to work out what in that reply is worth keeping and offer it as the Save tray (2d), asking first when what or
    where isn't clear; your message shows as a small line, no bubble; nothing is saved before your Save."""
    src = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
    js = src[src.index("// Its suggestion block (22e)"):src.index("</script>", src.index("// Its suggestion block (22e)"))]
    long = "You spent $412 of your $500 groceries budget in November, which is 82 percent with eight days still to go this month."
    js += ("\nprocess.stdout.write(JSON.stringify({said: hqRememberText('Groceries · November\\nYou spent $412.'), long: hqRememberText(" + json.dumps(long) + "),"
           " back: hqRememberOf(hqRememberText('x')), plain: hqRememberOf('Remember this please'), again: hqAgainOf(hqRememberText('x')),"
           " edit: hqEditOf(hqRememberText('x'))}));")
    f = Path(tempfile.mkdtemp(prefix="hq-draw-")) / "remember.js"
    f.write_text(js, encoding="utf-8")
    try:
        r = json.loads(subprocess.run(["node", str(f)], capture_output=True, timeout=30, check=True).stdout.decode("utf-8"))
    finally:
        shutil.rmtree(f.parent, ignore_errors=True)
    said = r["said"]
    must(said.startswith("[Remember this] From your reply that starts “Groceries · November”: "), f"the reply isn't named by its opening words: {said}")
    must("offer_save" in said and "ask me first" in said and "Save nothing yourself" in said, f"the agent isn't told to offer, ask when unclear, and save nothing: {said}")
    must("“You spent $412 of your $500 groceries budget in November, which is 82 percent…”" in r["long"], f"a long opening isn't cut at a word: {r['long']}")
    must(r["back"] is True and r["plain"] is False and r["again"] is None and r["edit"] is None, "a remember message is mistaken for something else, or the other way round")
    must(not said.lstrip().startswith("<"), "the mark starts with <, which a chat opened again drops (past)")
    for k, what in (("['bookmark_add', 'Remember this', hqRemember]", "the Worked line has no 🔖"),
                    ("if (hqReplying || !String(words || '').trim()) return;", "🔖 sends while the agent works, or for an empty reply"),
                    ("if (hqRememberOf(e.text)) {  // 12e-8f: no bubble", "your remember message shows as a bubble"),
                    ("You asked to remember this · ", "there's no small line for it"),
                    ("const you = chat.querySelector('.v-msg-you[data-turn=\"' + t + '\"]');\n      if (!you) return;\n      const r = youRow(t), b", "✎ offers to edit the remember message")):
        must(k in src, what)
    css = page("/static/hq.css")
    must(".v-remember{align-self:flex-end;" in css, "the small line isn't styled")
    return "🔖 on a reply asks its agent for a Save tray of what's worth keeping (named by its opening words), asking first when unclear; a small line, no bubble", None

def t108():
    """HQ page links in the agent's words (12e-8g, owner 2026-11-22, drawn in chat): an agent links an HQ page it names
    the Markdown way; the chat page asks HQ (POST /links) which pages are real and draws only those as small chips with
    the page's icon; a made-up page, a missing run or anything outside HQ's pages stays plain words."""
    code, j = post_json("/links", {"paths": ["/d/testbed", "/d/testbed/agent/helper", "/d/testbed/agent/nobody", "/d/nowhere",
                                              "/d/testbed/run/987654321", "/todo/987654321", "/etc/passwd", "/d/testbed/agent/../x"]})
    must(code == 200, f"/links answered {code}")
    must(j.get("/d/testbed") == "domain" and j.get("/d/testbed/agent/helper") == "agent", f"real pages aren't known: {j}")
    must(all(j.get(p) is None for p in ("/d/testbed/agent/nobody", "/d/nowhere", "/d/testbed/run/987654321", "/todo/987654321",
                                         "/etc/passwd", "/d/testbed/agent/../x")), f"a page that isn't there is called real: {j}")
    src = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
    js = src[src.index("// Its suggestion block (22e)"):src.index("</script>", src.index("// Its suggestion block (22e)"))]
    js += ("\nHQ_LINKS['/d/testbed/agent/helper'] = 'agent'; HQ_LINKS['/d/testbed/run/5'] = false;"
           "\nprocess.stdout.write(JSON.stringify({real: hqMdText('Ask [helper](/d/testbed/agent/helper) now.'),"
           " wait: hqMdText('See [run #7](/d/testbed/run/7).'), gone: hqMdText('See [run #5](/d/testbed/run/5).'),"
           " bad: hqMdText('Open [this](/etc/passwd).'), web: hqMdText('[Docs](https://example.com)'),"
           " paren: hqMdText('See [Bach](https://en.wikipedia.org/wiki/Bach_(composer)) and *this*.'),"
           " star: hqMdText('[a](http://x.com/a*b*c) *it*'), bare: hqMdText('Read https://www.example.com/guide. Then /d/testbed/agent/helper.'),"
           " code: hqMdText('`https://x.com` and `/d/testbed`'), win: hqMdText('In C:/Users/d/testbed and C:\\\\d\\\\x'),"
           " blk: hqBlock('<block>' + JSON.stringify({type: 'link', to: 'http://www.rei.com/learn', label: 'Tents', note: 'How to pick one'}) + '</block>'),"
           " hqb: hqBlock('<block>' + JSON.stringify({type: 'link', to: '/d/general/season', label: 'Fall 2026'}) + '</block>'),"
           " bare_site: hqBlock('<block>' + JSON.stringify({type: 'link', to: 'https://www.rei.com/learn', label: 'Tents'}) + '</block>')}));")
    f = Path(tempfile.mkdtemp(prefix="hq-draw-")) / "links.js"
    f.write_text(js, encoding="utf-8")
    try:
        r = json.loads(subprocess.run(["node", str(f)], capture_output=True, timeout=30, check=True).stdout.decode("utf-8"))
    finally:
        shutil.rmtree(f.parent, ignore_errors=True)
    must('<a class="hq-pl" href="/d/testbed/agent/helper"><span class="hq-i" aria-hidden="true">support_agent</span>helper</a>' in r["real"],
         f"a real page isn't a chip with its icon: {r['real']}")
    must('<span class="hq-pl-wait" data-pl="/d/testbed/run/7">run #7</span>' in r["wait"], f"an unchecked link isn't plain words waiting for HQ: {r['wait']}")
    must("See run #5." in r["gone"] and "<a" not in r["gone"] and "hq-pl" not in r["gone"], f"a page that isn't there is a link: {r['gone']}")
    must("Open this." in r["bad"] and "<a" not in r["bad"], f"a path outside HQ's pages is a link: {r['bad']}")
    # improve #21 (chat links): web links are blue chips; ) and * in a URL are safe; bare URLs and HQ paths link, not in code or Windows paths
    web = lambda url, label: f'<a class="hq-pl hq-pl-ext" href="{url}" target="_blank" rel="noopener">{label}<span class="hq-i" aria-hidden="true">open_in_new</span></a>'
    must(web("https://example.com", "Docs") in r["web"], f"a web link isn't a blue chip: {r['web']}")
    must(web("https://en.wikipedia.org/wiki/Bach_(composer)", "Bach") + " and <i>this</i>." in r["paren"], f"a ) in a URL breaks the link: {r['paren']}")
    must(web("http://x.com/a*b*c", "a") + " <i>it</i>" in r["star"], f"a * in a URL breaks the link: {r['star']}")
    must("Read " + web("https://www.example.com/guide", "example.com/guide") + ". Then " in r["bare"]
         and '<a class="hq-pl" href="/d/testbed/agent/helper">' in r["bare"], f"bare URLs or HQ paths aren't linked: {r['bare']}")
    must("<a" not in r["code"] and "hq-pl" not in r["code"], f"a URL or path in code is linked: {r['code']}")
    must("hq-pl" not in r["win"], f"a Windows path is linked: {r['win']}")
    # improve #21 round 2: the simple white link card: web or page icon, bold label, grey note (the site when none), no kind, no square
    must('<a class="hq-bk hq-bk-link" href="http://www.rei.com/learn" target="_blank" rel="noopener"><span class="hq-i hq-bk-lic" aria-hidden="true">web</span>'
         '<span class="hq-bk-lt"><span class="hq-bk-ll">Tents</span><span class="hq-bk-l hq-bk-ln">How to pick one</span></span><span class="hq-i" aria-hidden="true">open_in_new</span></a>' in r["blk"],
         f"the web link card isn't icon, label, note, open_in_new: {r['blk']}")
    must('<span class="hq-bk-ln">rei.com</span>' in r["bare_site"].replace("hq-bk-l hq-bk-ln", "hq-bk-ln"), f"a web link card with no note doesn't show its site: {r['bare_site']}")
    must('<span class="hq-i hq-bk-lic" aria-hidden="true">description</span>' in r["hqb"] and "arrow_forward" in r["hqb"] and "target=" not in r["hqb"]
         and "hq-bk-ln" not in r["hqb"], f"the HQ page link card isn't page icon, label, arrow: {r['hqb']}")
    must(all("hq-bk-lk" not in r[k] and "hq-bk-lsq" not in r[k] for k in ("blk", "hqb", "bare_site")), "a link card still has the kind label or icon square")
    for k, what in (("reply.innerHTML = hqMd(hqNoSuggest(reply.raw), true); hqLinkCheck(); }", "the page doesn't ask HQ about a reply's links"),
                    ("fetch('/links', {method: 'POST'", "the page doesn't ask HQ which pages are real")):
        must(k in src, what)
    note = (ROOT / "hq" / "chat.py").read_text(encoding="utf-8")
    must("when you name an HQ page, link it the Markdown way with its path" in note and "HQ shows a link only when the page exists" in note,
         "agents aren't told to link the HQ pages they name")
    css = page("/static/hq.css")
    pl = re.search(r"\.hq-pl\{[^}]*\}", css)
    must(pl and "background:var(--accent-bg" in pl.group(0) and "color:var(--accent)" in pl.group(0) and ".hq-pl-ext{" in css, "the link chips aren't all blue")
    views = page("/static/hq-views.css")
    must(".hq-bk-ll,.hq-bk-ln{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}" in views and ".hq-bk-lsq{" not in views and ".hq-bk-lk{" not in views,
         "the link card's one-line label and note aren't styled, or its old square and kicker are")
    must("lean to a link" in note and "passing mention" in note and "never a raw long URL" in note and '\\"kind\\": \\"HQ page\\"' not in note,
         "agents aren't nudged to a link card (label and note, no kind)")
    return "an agent's [helper](/d/testbed/agent/helper) is a chip with its icon once HQ says the page is real; made-up pages and paths outside HQ stay words", None


def t109():
    """Context use (12e-8h, owner 2026-11-22, drawn in chat): a ring by the Model picker says how full the chat is; its
    panel says Chat 38% full · 76k of 200k with a bar and rows for agent notes, memory it read, files you added,
    messages and free. The total is exact (the size the agent's last message reported); the parts are HQ's estimates
    ("about"), agent notes the rest, and they never add up to more than the total. After a compact only what came after
    counts; a chat opened again shows it too."""
    from hq.chat import fill
    j = lambda **x: json.dumps(x)
    use = lambda n: {"input_tokens": 2, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": n - 1100, "output_tokens": 98}
    lines = [j(type="user", message={"role": "user", "content": [{"type": "text", "text": "x" * 4000},
                                                                  {"type": "image", "source": {"type": "base64", "data": "AAAA"}}]}),
             j(type="assistant", message={"model": "claude-opus-5-5", "usage": use(50000), "content": [
                 {"type": "tool_use", "id": "r1", "name": "mcp__hq__run_skill", "input": {"skill": "general/recall"}},
                 {"type": "tool_use", "id": "b1", "name": "Bash", "input": {"command": "ls"}}]}),
             j(type="user", message={"role": "user", "content": [{"type": "tool_result", "tool_use_id": "r1", "content": "m" * 8000},
                                                                  {"type": "tool_result", "tool_use_id": "b1", "content": "b" * 400}]}),
             j(type="assistant", isSidechain=True, message={"usage": use(900000), "content": [{"type": "text", "text": "y" * 99999}]}),
             "not json",
             j(type="assistant", message={"model": "claude-opus-5-5", "usage": use(76000), "content": [{"type": "text", "text": "z" * 2000}]})]
    f = fill(lines)
    must(f and f["used"] == 76000 and f["window"] == 200000 and f["pct"] == 38, f"the total isn't the last reported size of 200k: {f}")
    must(f["memory"] == 2000 and f["files"] == 1600, f"memory it read or files you added are off: {f}")
    must(f["messages"] == 1000 + 100 + 500 + len(json.dumps({"skill": "general/recall"})) // 4 + len(json.dumps({"command": "ls"})) // 4,
         f"messages are off (a side agent's words count?): {f}")
    must(f["notes"] == 76000 - f["memory"] - f["files"] - f["messages"], f"agent notes aren't the rest: {f}")
    must(fill(lines[:1]) is None, "a chat with no reply yet has a ring")
    small = fill([lines[0], j(type="assistant", message={"usage": use(3000), "content": [{"type": "text", "text": "z" * 40000}]})])
    must(small["notes"] >= 0 and sum(small[k] for k in ("notes", "memory", "files", "messages")) == 3000, f"the parts add up to more than the total: {small}")
    after = fill([*lines, j(type="system", subtype="compact_boundary"), j(type="assistant", message={"usage": use(9000), "content": []})])
    must(after["used"] == 9000 and after["memory"] == after["files"] == after["messages"] == 0, f"what came before a compact still counts: {after}")
    big = fill([j(type="assistant", message={"model": "claude-opus-5-5[1m]", "usage": use(76000), "content": []})])
    must(big["window"] == 1000000 and fill(lines, 500000)["window"] == 500000, "the window isn't 1M for a [1m] model, or Claude Code's own size")
    # a chat opened again (after a restart) keeps the size Claude Code last reported for its model (owner, 2026-11-22: Sonnet's 1M)
    must(fill(lines)["window"] == 500000, "a chat opened again forgets the size Claude Code reported")
    src = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
    js = src[src.index("// Its suggestion block (22e)"):src.index("</script>", src.index("// Its suggestion block (22e)"))]
    js += "\nconst f = " + json.dumps(f) + ";\nprocess.stdout.write(JSON.stringify({ring: hqFillRing(f), panel: hqFillPanel(f), high: hqFillRing({pct: 85})}));"
    d = Path(tempfile.mkdtemp(prefix="hq-draw-")) / "fill.js"
    d.write_text(js, encoding="utf-8")
    try:
        r = json.loads(subprocess.run(["node", str(d)], capture_output=True, timeout=30, check=True).stdout.decode("utf-8"))
    finally:
        shutil.rmtree(d.parent, ignore_errors=True)
    must(r["ring"].endswith("</svg>38%") and "v-fill-high" not in r["ring"] and "v-fill-high" in r["high"], f"the ring is off: {r['ring']}")
    for k in ("Chat 38% full · 76k of 200k", "Agent notes<span class=\"v-fill-n\">about 71k", "Memory it read<span class=\"v-fill-n\">about 2k",
              "Files you added<span class=\"v-fill-n\">about 2k", "Messages<span class=\"v-fill-n\">about 2k", "Free<span class=\"v-fill-n\">124k",
              "Past about 80%, HQ suggests a new chat.", 'class="v-fill-memory" style="width:1.00%"'):
        must(k in r["panel"], f"the panel doesn't say {k}: {r['panel']}")
    must('id="fill" hidden' in src and "else if (e.t === 'fill') hqFillShow(e);" in src, "the chat page doesn't draw the ring from its events")
    code = (ROOT / "hq" / "chat.py").read_text(encoding="utf-8")
    must("self.add_fill(" in code and 'events.append({"t": "fill", **got})' in code, "a reply or a chat opened again doesn't send how full it is")
    must(".v-fill-panel{" in page("/static/hq.css"), "the panel isn't styled")
    return "76k used of 200k shows 38% by Model; its panel: agent notes about 71k, memory about 2k, files about 2k, messages about 2k, 124k free", None


def t110():
    """Suggest a new session (12e-8i, owner 2026-11-22, drawn in chat): when a new chat would go better, for any reason
    the agent judges (a new subject, the chat getting full, you asked, a long detour, going in circles…), it ends its
    reply with a newchat card: This would go better in a new chat, why, and the opening prompt to read and change; Not now
    leaves it, Start new chat starts a chat with the same agent from that prompt and links it. Only ever the card, never
    a nudge at the bottom: from about 80% full HQ tells the agent with your message, and the agent decides."""
    from hq.chat import FORMAT_NOTE, SUGGEST_NOTE, full_note
    must(FORMAT_NOTE.startswith("HQ chat: first check whether a new chat would go better") and "newchat card" in FORMAT_NOTE.split(". ")[0],
         "the reminder with every message doesn't ask the agent first whether a new chat would go better (it never offered one)")
    must('"type": "newchat"' in SUGGEST_NOTE and '"prompt":' in SUGGEST_NOTE and "Use your judgment" in SUGGEST_NOTE
         and all(w in SUGGEST_NOTE for w in ("changed subject", "getting full", "ask for one", "going in circles")),
         "the chat note doesn't tell the agent about the newchat card and its many reasons")
    j = lambda **x: json.dumps(x)
    use = lambda n: {"input_tokens": n, "output_tokens": 0}
    d = Path(tempfile.mkdtemp(prefix="hq-full-"))
    try:
        (d / "low.jsonl").write_text(j(type="assistant", message={"usage": use(150000), "content": []}) + "\n", encoding="utf-8")
        (d / "high.jsonl").write_text(j(type="assistant", message={"usage": use(164000), "content": []}) + "\n", encoding="utf-8")
        must(full_note(str(d / "low.jsonl")) == "" and full_note(str(d / "nowhere.jsonl")) == "" and full_note(None) == "",
             "the agent hears about a new chat below 80% full, or the hook breaks without a file")
        high = full_note(str(d / "high.jsonl"))
        must(high.startswith("HQ: this chat is 82% full.") and "newchat" in high, f"at 82% full the agent isn't told: {high}")
    finally:
        shutil.rmtree(d, ignore_errors=True)
    must("full_note(event.get(\"transcript_path\"))" in (ROOT / "hq" / "hook.py").read_text(encoding="utf-8"),
         "the hook doesn't pass how full the chat is with your message")
    src = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
    must("Suggest a new chat" not in src and "hqFillNudge" not in src, "the page nudges for a new chat at the bottom (owner: only ever in the chat)")
    card = {"type": "newchat", "why": "New subject: this chat is about your <budget>.", "prompt": "Help me plan a camping trip in June."}
    html = draw_chat("Different subject.\n\n<block>" + json.dumps(card) + "</block>", True)
    for k in ("This would go better in a new chat", "New subject: this chat is about your &lt;budget&gt;.", "It starts with",
              '<textarea class="hq-bk-nc" rows="3" aria-label="How the new chat starts">Help me plan a camping trip in June.</textarea>',
              'data-newchat="no">Not now</button>', 'data-newchat="go">Start new chat</button>'):
        must(k in html, f"the card doesn't show {k}: {html}")
    must("<budget>" not in html, "the card's words are drawn as HTML")
    bare = draw_chat("<block>" + json.dumps({"type": "newchat", "why": "Fresh start"}) + "</block>", True)
    must("Start new chat" not in bare and "Fresh start" in bare, f"a card with no opening prompt can still start a chat: {bare}")
    must("document.addEventListener('click', hqNewChatGo);" in src and "'/newchat'" in src, "Start new chat isn't wired to HQ")
    rid, _ = session("testbed", "helper", [], "New chat card")
    try:
        press(f"/d/testbed/chat/{rid}/newchat", prompt="  ")
        must(False, "an empty opening prompt started a chat")
    except urllib.error.HTTPError as e:
        must(e.code == 400, f"an empty opening prompt answered {e.code}, not 400")
    try:
        press("/d/testbed/chat/987654321/newchat", prompt="Hi")
        must(False, "a chat that isn't there started a new one")
    except urllib.error.HTTPError as e:
        must(e.code == 404, f"a chat that isn't there answered {e.code}, not 404")
    css = page("/static/hq-views.css")
    must(".hq-bk-nc{" in css and ".hq-bk-ncgo{" in css, "the card isn't styled")
    return "the agent's card: This would go better in a new chat, why, the prompt to change, Not now and Start new chat; at 82% full the agent hears it, nothing at the bottom", None


def t111():
    """The chat renames itself (12e-8j, owner 2026-11-22, drawn in chat): every 3 exchanges (your message and its reply)
    a small fast model names the chat from what was said, at most about 6 words, so the name stays up to date; it shows
    on the chat page with "renamed after 6 exchanges" and wherever the chat is listed. A name you gave it yourself is
    never changed. Naming itself needs AI; here everything around it is checked."""
    import uuid
    from hq.chat import NAMING, clean_name, exchanges, keep_name, rename_due
    from hq.sessions import session_file, session_name
    j = lambda **x: json.dumps(x)
    you = lambda t: j(type="user", message={"role": "user", "content": t})
    it = lambda t: j(type="assistant", message={"role": "assistant", "content": [{"type": "text", "text": t}]})
    tool = j(type="user", message={"role": "user", "content": [{"type": "tool_result", "tool_use_id": "x", "content": "found"}]})
    lines = [you("Is HQ useful?"), it("Mostly to organized households. <block>{\"type\": \"list\"}</block>"),
             you("Plan my grandparents' visit"), tool, it("Here's a 5-day shape."), it("Anything else?"),
             j(type="user", isMeta=True, message={"content": "<command-name>x</command-name>"}),
             you("Malachi won't roll over"), it("A 5-step plan.\n<suggest>\nShow week 1\n</suggest>"),
             j(type="assistant", isSidechain=True, message={"content": [{"type": "text", "text": "side work"}]})]
    n, said = exchanges(lines)
    must(n == 3, f"3 messages answered aren't 3 exchanges: {n}")
    must("You: Plan my grandparents' visit" in said and "Agent: A 5-step plan." in said and "<block>" not in said
         and "Show week 1" not in said and "side work" not in said and "found" not in said, f"what's named from is off: {said}")
    must(exchanges(lines[:-3] + [you("one more")])[0] == 2, "a message not yet answered counts as an exchange")
    sid = str(uuid.uuid4())
    must(rename_due(lines[:4], sid) is None and rename_due(lines, sid)[0] == 3, "it isn't renamed at 3 exchanges, or is before")
    must(rename_due(lines + [j(type="custom-title", customTitle="My dog plans")], sid) is None, "a name you gave it would be changed")
    keep_name(sid, "Grandparents' visit and Malachi", 3)
    more = lines + [you("Treats?"), it("Chicken bits."), you("How long?"), it("Two weeks.")]
    must(rename_due(more, sid) is None and rename_due(more + [you("Ok"), it("Good.")], sid)[0] == 6, "it isn't renamed every 3 exchanges")
    for raw, want in (('"Grandparents\' visit and Malachi."', "Grandparents' visit and Malachi"), ("Title: **Dog plan**", "Dog plan"),
                      ("Name: HQ, visits\nand more", "HQ, visits"), ("", None), ("x" * 61, None)):
        must(clean_name(raw) == want, f"the name {raw!r} comes out {clean_name(raw)!r}, not {want!r}")
    must("at most 6 words" in NAMING and "main subjects first" in NAMING, "the model isn't asked for a short name, main subjects first")
    # on the chat page and wherever it's listed: HQ's name, renamed after N; your own name wins
    rid, f = session("testbed", "helper", [json.loads(x) for x in lines[:5]], "unused")
    from hq.record import get_run
    sid2 = get_run(rid)["input"]["session"]
    f.write_text("\n".join(lines[:5] + [j(type="ai-title", aiTitle="Usefulness of hq")]) + "\n", encoding="utf-8")
    keep_name(sid2, "HQ's use and a grandparents' visit", 3)
    chat = page(f"/d/testbed/chat/{rid}")
    must('<span id="chat-name">HQ&#39;s use and a grandparents&#39; visit</span>' in chat and "renamed after 3 exchanges</span>" in chat,
         "the chat page doesn't show HQ's name and when it was renamed")
    must(session_name(folder_of("testbed"), sid2) == "HQ's use and a grandparents' visit", "lists don't use HQ's name before Claude Code's")
    with f.open("a", encoding="utf-8") as w:
        w.write(j(type="custom-title", customTitle="My own name") + "\n")
    chat = page(f"/d/testbed/chat/{rid}")
    must('<span id="chat-name">My own name</span>' in chat and 'id="renamed" hidden' in chat, "your own name doesn't win, or still says renamed")
    src = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
    must("else if (e.t === 'title') hqRenamed(e);" in src and "function hqRenamedText(at) { return 'renamed after ' + at + ' exchanges'; }" in src,
         "the page doesn't take a new name as it comes")
    code = (ROOT / "hq" / "chat.py").read_text(encoding="utf-8")
    must('"--model", "haiku", "--tools", ""' in code and "threading.Thread(target=self.rename" in code and 'self.add(t="title", name=name, at=n)' in code,
         "after a reply, a small model with no tools doesn't name it in the background")
    must(".v-renamed{" in page("/static/hq.css"), "the renamed note isn't styled")
    return "3 exchanges answered → renamed (again at 6); the page shows the name with renamed after 3 exchanges; your own name always wins", None


def t112():
    """Rewind (12e-8k, owner 2026-11-22, drawn in chat): ✎ on any message of yours goes back to before it, and a message
    sent while an older version shows goes on from that version. HQ adds a line to Claude Code's file that follows the
    right line, and points the chat's last-prompt at it, so the agent knows only that path; the other stays in the file
    and the page draws it as a version, ‹ 2 of 2 › under the message. (Checked by hand with Haiku: after a rewind it
    remembered only what came before.)"""
    import uuid
    from hq.chat import past_events, rewind_file, user_text
    rows, prev = [], None
    def add(kind, **x):
        nonlocal prev
        d = {"type": kind, "uuid": str(uuid.uuid4()), "parentUuid": prev, "sessionId": "s1", "cwd": "C:/x",
             "isSidechain": False, "timestamp": "2026-11-22T10:%02d:00Z" % len(rows)} | x
        rows.append(d)
        prev = d["uuid"]
        return d
    you = lambda t: add("user", message={"role": "user", "content": t})
    it = lambda t: add("assistant", message={"role": "assistant", "content": [{"type": "text", "text": t}]})
    def save():
        rows.append({"type": "last-prompt", "leafUuid": prev, "sessionId": "s1"})
        f.write_text("".join(json.dumps(d) + "\n" for d in rows), encoding="utf-8")
    f = Path(tempfile.mkdtemp(prefix="hq-rewind-")) / "s1.jsonl"
    load = lambda: [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()]
    try:
        you("hi how are you"); it("Doing well")
        two = you("Going good, I'm going to test something")
        add("assistant", message={"content": [{"type": "tool_use", "id": "t1", "name": "x"}]})
        add("user", message={"content": [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]})
        end2 = it("Sure, go ahead")
        save()
        before = f.read_text(encoding="utf-8")
        must(not rewind_file(f, before=3) and not rewind_file(f, after=0) and not rewind_file(f) and f.read_text(encoding="utf-8") == before,
             "a message that isn't there is gone back to, or the file changed")
        # ✎ on message 2: the agent goes back to before it
        must(rewind_file(f, before=2), "going back to before message 2 failed")
        mark, lp = load()[-2:]
        must(mark["type"] == "system" and mark["parentUuid"] == two["parentUuid"] and mark["hqRewind"] == {"before": 2}
             and lp["type"] == "last-prompt" and lp["leafUuid"] == mark["uuid"],
             "HQ's line doesn't follow the line before the message, or the chat doesn't go on from it")
        rows[:] = load()
        prev = mark["uuid"]
        you("hi how are you?"); it("Doing well, thanks"); save()
        # you flip back to version 1 (message 2) and send test1: it goes on from the end of message 2's answer
        must(rewind_file(f, after=2), "going on from message 2 failed")
        mark = load()[-2]
        must(mark["parentUuid"] == end2["uuid"] and mark["hqRewind"] == {"after": 2},
             "a message on an older version doesn't go on from the end of its answer (owner, 2026-11-22: test1 went to the other version)")
        rows[:] = load()
        prev = mark["uuid"]
        you("test1"); it("test1 received"); save()
        must(rewind_file(f, before=1) and load()[-2]["parentUuid"] is None, "going back to before the first message doesn't start over")
        drawn = past_events(f.read_text(encoding="utf-8").splitlines(), {"folder": str(f.parent)}, "helper")
        kinds = [e["t"] + ":" + (e["text"] if e["t"] == "you" else json.dumps({k: e[k] for k in ("before", "after") if k in e}))
                 for e in drawn if e["t"] in ("you", "rewind")]
        must(kinds == ["you:hi how are you", "you:Going good, I'm going to test something", 'rewind:{"before": 2}', "you:hi how are you?",
                       'rewind:{"after": 2}', "you:test1", 'rewind:{"before": 1}'], f"a chat opened again doesn't draw every version with HQ's lines between: {kinds}")
        must(user_text({"type": "user", "message": {"content": "<command-name>x</command-name>"}}) is None
             and user_text({"type": "attachment", "attachment": {"type": "queued_command", "prompt": "sent mid-reply"}}) == "sent mid-reply"
             and user_text({"type": "user", "message": {"content": [{"type": "tool_result", "content": "x"}]}}) is None,
             "a message sent while it worked isn't counted, or a tool result or note counts as yours")
    finally:
        shutil.rmtree(f.parent, ignore_errors=True)
    # the page: which versions show, and where your next message goes (the owner's case, 2026-11-22)
    src = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
    js = src[src.index("// Its suggestion block (22e)"):src.index("</script>", src.index("// Its suggestion block (22e)"))]
    js += ("\nconst v = {par: {}, kids: {}, pick: {}}, out = {};"
           "\nhqFollows(v, 1, 0); hqFollows(v, 2, 1); hqFollows(v, 3, 1); hqFollows(v, 4, 3);"  # 2 and 3 are versions; 4 follows 3
           "\nout.newest = hqPath(v); out.offNewest = hqOffPathOf(v, 4);"
           "\nv.pick[1] = 2; out.older = hqPath(v); out.offOlder = hqOffPathOf(v, 4);"  # you flip to version 1
           "\nhqFollows(v, 5, 2); out.after = hqPath(v);"  # test1 goes on from it and stays shown
           "\nconst w = {par: {}, kids: {}, pick: {}};"  # drawn again from HQ: the newest message's path shows
           "\n[[1, 0], [2, 1], [3, 1], [4, 3], [5, 2]].forEach(([t, p]) => hqFollows(w, t, p)); out.again = hqPath(w);"
           "\nout.hint = [hqRewindHint(2, 1), hqRewindHint(1, 2), hqRewindHint(0, 1)];"
           "\nprocess.stdout.write(JSON.stringify(out));")
    g = Path(tempfile.mkdtemp(prefix="hq-draw-")) / "rewind.js"
    g.write_text(js, encoding="utf-8")
    try:
        r = json.loads(subprocess.run(["node", str(g)], capture_output=True, timeout=30, check=True).stdout.decode("utf-8"))
    finally:
        shutil.rmtree(g.parent, ignore_errors=True)
    must(r["newest"] == [1, 3, 4] and r["offNewest"] == 0, f"the newest version isn't shown, or a message there doesn't just send: {r}")
    must(r["older"] == [1, 2] and r["offOlder"] == 2, f"on version 1 your next message doesn't go on from it: {r}")
    must(r["after"] == [1, 2, 5] and r["again"] == [1, 2, 5], f"your message on version 1 doesn't stay on it, also drawn again: {r}")
    must(r["hint"] == ["Goes back to here. The 2 messages after it stay as version 1.", "Goes back to here. The message after it stays as version 2.",
                       "Goes back to here. What came after it stays as version 1."], f"the box's line: {r['hint']}")
    for k, what in (("if (hqReplying) return;\n    shownPath().forEach((t) => {", "✎ shows while it works, or not on every message of the path shown"),
                    ("off = was ? 0 : document.getElementById('chat').offPath();", "a message on an older version doesn't go on from it"),
                    ("if (off) body.append('after', String(off));", "a message on an older version doesn't say where it goes on from"),
                    ("if (off) return hqRewindSend({after: off}, message);", "try again or remember on an older version goes to the newest"),
                    ("else if (e.t === 'rewind') rewound(e);", "a chat opened again doesn't draw HQ's rewind lines"),
                    ("turn = 0;  // the page's message numbers are HQ's", "a chat opened again numbers its messages differently from HQ")):
        must(k in src, what)
    css = page("/static/hq.css")
    must(".v-rw-off{display:none !important}" in css and ".v-edit-hint{" in css, "the hidden version or the box's line don't look right")
    # HQ: a message that isn't there is refused, and nothing starts
    rid, _ = session("testbed", "helper", [{"type": "user", "uuid": str(uuid.uuid4()), "parentUuid": None, "message": {"content": "Hi"}}], "Rewind")
    def post(**form):
        req = urllib.request.Request(HQ + f"/d/testbed/chat/{rid}/rewind", data=urllib.parse.urlencode(form).encode(), method="POST")
        try:
            return urllib.request.urlopen(req, timeout=60).status
        except urllib.error.HTTPError as e:
            return e.code
    got = (post(before=5, message="x"), post(after=5, message="x"), post(message="x"), post(before=1, after=1, message="x"))
    must(got == (409, 409, 400, 400), f"a rewind to a message that isn't there, or without before or after, isn't refused: {got}")
    return "✎ goes back to before a message; a message on an older version goes on from it and stays shown; every version drawn; a message not there is refused", None


def t113():
    """The top bar stays at the top (12e-8l, owner 2026-11-22, drawn in chat): Home, what's ready and new chat stay at the
    top of every page as you scroll, and the chat's title sticks right under it. (Checked in the browser pane: scrolled
    down a chat and Home, the bar stays at 0 and the chat's title at its bottom.)"""
    css = page("/static/hq.css")
    must(".v-bar{position:sticky;top:0;z-index:11}" in css, "the top bar isn't pinned at the top")
    must(".v-hdr.hq.v-chat-hdr{position:sticky;top:calc(var(--hq-tb-h,0px) + var(--hq-test-h,0px));" in css, "the chat's title doesn't stick under the top bar")
    must(".v-bar{position:relative" not in css, "something still puts the top bar back in the page's flow")
    home = page("/")
    must('id="topbar"' in home and 'setProperty("--hq-tb-h", b.offsetHeight + "px")' in home and "ResizeObserver" in home,
         "the page doesn't tell the chat's title how tall the top bar is")
    return "the top bar is pinned at the top of every page; the chat's title sticks right under it", None

def t114():
    """The morning brief, D1 (owner, 2026-11-22, drawn in chat; no AI): /today, on Home under the sprint in What guides us,
    shows Sprint first (day x of 14 and the check-in Sunday, focus, a bar with how much of the sprint is gone, each to-do
    left with its state and the goal it serves, a line with the season's goals and the era), then Today, one block (owner, 2026-11-23):
    what needs you first (a check-in due today or late, a to-do whose day has passed, a yearly day like a birthday),
    then the calendar's items with their time and the sprint to-dos set for today; then This week (the rest
    of the Sunday-to-Saturday week by day, calendar and planned to-dos; on a Saturday, the next week). Done to-dos and
    days past the week are left out."""
    from datetime import date, timedelta
    from html import unescape
    from hq.plan import brief_view, season_of, season_span, sprint_of, sprint_start
    today = date.today()
    sid, n = season_of(today), sprint_of(today)
    start = sprint_start(n)
    d = 2 if today == start + timedelta(days=3) else 3  # a day well inside the sprint, for the reminders' days; never today (its own events would join it)
    x = start + timedelta(days=d)
    remember("general", "advisor", kind="fact", subject="goals", title="Goal: 4+ sample kids", text="A sample family goal", key="goal-kids", frame="goals")
    kids = memory_row("general", "Goal: 4+ sample kids")["id"]
    go = lambda **form: press("/d/general/plan", back="/today", **form)
    go(do="era", title="The sample build years", until="about 30", focus="Build it while we're young")
    go(do="goal", season=sid, title="Sauna ready by spring", big=f"general#{kids}", big_title="4+ sample kids")
    go(do="goal", season=sid, title="Budget on track", big=f"general#{kids}", big_title="4+ sample kids")
    go(do="season", season=sid, focus="Home base", state="on")
    goals = {r["title"]: r["id"] for r in rows("general", "plan") if r.get("kind") == "goal"}
    go(do="sprint", sprint=n, focus="Steady mornings before January")
    day = lambda k: (x + timedelta(days=k)).isoformat()
    cal = folder_of("general") / "data" / "calendar.json"
    cal.parent.mkdir(parents=True, exist_ok=True)
    cal.write_text(json.dumps([
        {"id": 1, "date": day(0), "time": "18:30", "title": "Sample dinner at grandma's", "note": "", "removed": False, "every": "", "count": False},
        {"id": 2, "date": day(0), "time": "10:00", "title": "Sample library", "note": "", "removed": False, "every": "", "count": False},
        {"id": 3, "date": "1990-" + (x + timedelta(days=3)).strftime("%m-%d"), "time": "", "title": "Sample birthday", "note": "", "removed": False, "every": "year", "count": True},
        {"id": 4, "date": day(6), "time": "", "title": "Sample far off", "note": "", "removed": False, "every": "", "count": False},
        {"id": 6, "date": "1990-" + x.strftime("%m-%d"), "time": "", "title": "Sample grandma's birthday", "note": "", "removed": False, "every": "year", "count": True},
        {"id": 7, "date": "1990-" + today.strftime("%m-%d"), "time": "", "title": "Sample cousin's birthday", "note": "", "removed": False, "every": "year", "count": True},
        {"id": 5, "date": today.isoformat(), "time": "09:15", "title": "Sample today event", "note": "", "removed": False, "every": "", "count": False}]), encoding="utf-8")
    go(do="todo", sprint=n, title="Sauna frame started", goal=goals["Sauna ready by spring"])
    go(do="todo", sprint=n, title="Order sauna lumber", goal=goals["Sauna ready by spring"], day=day(0))
    go(do="todo", sprint=n, title="Budget review", goal=goals["Budget on track"], day=day(2))
    go(do="todo", sprint=n, title="Sample done one", goal="none")
    go(do="todo", sprint=n, title="Sample late one", goal="none", day=day(-1))
    ids = {r["title"]: r["id"] for r in rows("general", "plan") if r.get("kind") == "todo"}
    go(do="todo", id=ids["Sauna frame started"], status="doing")
    go(do="todo", id=ids["Sample done one"], status="done")
    b = brief_view(x)
    sp = b["sp"]
    must(sp["rest"] == f"day {d + 1} of 14 · check-in Sun {sprint_start(n + 1):%m-%d}" and sp["focus"] == "Steady mornings before January", f"the sprint line or focus: {sp['rest']} {sp['focus']}")
    ours = {"Sauna frame started", "Order sauna lumber", "Budget review", "Sample done one", "Sample late one"}  # other tests may add to-dos here too
    must(sum(t["title"] in ours for t in sp["todos"]) == 5 and sum(t["title"] in ours and t["status"] == "done" for t in sp["todos"]) == 1
         and b["gone"] == round(100 * (d + 1) / 14) and sp["progress"]["of"] == len(sp["todos"]), f"the bar: {sp['progress']} {b['gone']}")
    must([(t["title"], t["status"], (t["tag"] or {}).get("title")) for t in b["left"] if t["title"] in ours] ==
         [("Sauna frame started", "doing", "Sauna ready by spring"), ("Order sauna lumber", "to do", "Sauna ready by spring"), ("Budget review", "to do", "Budget on track"),
          ("Sample late one", "to do", None)],
         f"the to-dos left: {[(t['title'], t['status']) for t in b['left']]}")
    name = season_span(sid)["name"]
    must(b["line"].startswith(f"{name} goals: ") and "Sauna ready by spring · Budget on track · Era: The sample build years" in b["line"], f"the goals and era line: {b['line']}")
    must([(e["time"], e["title"], e["from"]) for e in b["today"]] ==
         [("10:00", "Sample library", "calendar"), ("18:30", "Sample dinner at grandma's", "calendar"), ("", "Order sauna lumber", "sprint to-do")], f"Today: {b['today']}")
    on = lambda k: f"{x + timedelta(days=k):%a %m-%d}"
    must([(r["title"], r["from"]) for r in b["remind"]] ==
         [(f"Sample late one was planned {on(-1)}, not done yet", "sprint to-do · late"), ("Sample grandma's birthday is today", "calendar, every year")], f"Reminders: {b['remind']}")
    mine = ("Budget review", "Sample birthday")  # only ours: today's own events join whichever day is today (checked on the page below)
    week = [(w["day"], [(e["title"], e["from"]) for e in w["things"] if e["title"] in mine]) for w in b["week"]]
    must([w for w in week if w[1]] ==
         [(on(2), [("Budget review", "sprint to-do")]), (on(3), [("Sample birthday", "calendar, every year")])], f"This week: {b['week']}")
    must(b["week_span"] == f"{start:%a %m-%d} – {start + timedelta(days=6):%a %m-%d}", f"the week: {b['week_span']}")
    must(brief_view(start + timedelta(days=6))["week_span"].startswith(f"{start + timedelta(days=7):%a %m-%d}"), "on Saturday This week isn't the next week")
    nxt = sprint_start(n + 1)
    must((f"Sprint {n} check-in is due today", "plan") in [(r["title"], r["from"]) for r in brief_view(nxt)["remind"]], "the check-in isn't a reminder on its Sunday")
    must(any(r["title"].startswith(f"Sprint {n} check-in · was due") for r in brief_view(nxt + timedelta(days=1))["remind"]), "a late check-in isn't a reminder")
    html = unescape(page("/today"))
    # since 2026-12-13 (work item #50, the approved Today remake): no Sprint or This week block on Today; the header says
    # Today · the date and Sprint N (day x of 14), a link to the sprint page, where the sprint's focus and to-dos are
    must('data-k="today"' in html, "Today has no day list")  # what's gone from Today is T249's (owner, 2026-12-14)
    block = html[html.index('data-k="today"'):html.index('id="br-left"') if 'id="br-left"' in html else html.index('onsubmit="return brAdd(this)"')]
    must("Sample cousin's birthday is today" in block and block.index("Sample cousin's birthday is today") < block.index("Sample today event"),
         "what needs you today isn't first in the Today block")
    must(f"Today · {today:%a %m-%d}" in html and f'<a href="/d/general/sprint" id="dy-sprint">Sprint {n}</a> · day {(today - start).days + 1} of 14' in html,
         "the day page lacks its heading, or Sprint N with its day, linking to the sprint page")
    spg = unescape(page(f"/d/general/sprint/{n}"))
    must("Steady mornings before January" in spg and "Sauna frame started" in spg, "the sprint page (Today's header link) lacks the focus or the to-dos")
    wkp = unescape(page(f"/week?day={x}&embed=1"))  # the brief's Sprint block still draws in the week's card
    must('data-k="sprint"' in wkp and "Steady mornings before January" in wkp and "% of the sprint gone" in wkp and "Sauna frame started" in wkp
         and "Era: The sample build years" in wkp, "the Sprint block lacks its focus, bar, to-dos or era line")
    must("09:15" in html and "Sample today event" in html, "today's calendar item isn't on the page")
    home = unescape(page("/"))
    must(f"{today:%a %m-%d} · your day" in home and 'href="/today"' in home, "Home has no Today row")
    must(home.index('href="/d/general/era"') < home.index('href="/d/general/sprint"') < home.rindex('href="/today"'), "Today isn't under the sprint on Home")  # the last: Ready for you has one too
    for t in ours:  # take our days off, so they aren't yesterday's or today's in the tests after this one
        go(do="todo", id=ids[t], day="-")
    look("The morning brief: the header's Sprint link, Today (what needs you first), the Sprint block on the sprint's card", "/today")
    return f"the brief: Sprint (day {d + 1} of 14, focus, bar, 3 left with their goals, goals and era line), Today (2 timed, 1 to-do), Reminders for today (late, birthday, check-in due or late), This week by day (next week on Saturday); on Home under the sprint", "/today"


def t115():
    """The morning brief, D2 (owner, 2026-11-23, drawn in chat; no AI here): Today's list under Today, small things for
    the day, each a plan run by you (`do` item): add, tick, untick, take off; the count says how many are done; a tick,
    a take-off or an add shows at once, the save follows. Open as chat at the top (owner, 2026-11-23: no chat on the
    page): the day's chat with advisor, started the first time (*Brief · Mon 11-23*) with the brief as it is now (each
    to-do's and item's #) and what a midday update, a today review and planning are; advisor shows the brief there as a
    card (plan show view today, the page with ?embed=1); the chat shows only *Opened the brief as a chat*. The blocks are
    drawn again from /today/blocks."""
    from datetime import date
    from html import unescape
    from hq.plan import BRIEF_MARK, brief_message, brief_view, set_brief_chat, sprint_of
    today = date.today()
    n = sprint_of(today)
    go = lambda **form: urllib.parse.unquote(press("/d/general/plan", back="/d/general/sprint", **form))
    go(do="sprint", sprint=n, focus="Sample steady mornings")
    go(do="todo", sprint=n, title="Sample sauna frame", goal="none")
    said = go(do="item", title="Call Dad about Wednesday")
    must(f"Added to the list for {today:%m-%d}: Call Dad about Wednesday" in said, f"adding an item: {said}")
    go(do="item", title="Buy pie crusts")
    go(do="item", title="Sample not today", day="2030-01-02")
    ids = {r["title"]: r["id"] for r in rows("general", "plan") if r.get("kind") == "item"}
    must("Ticked: Buy pie crusts" in go(do="item", id=ids["Buy pie crusts"], status="done"), "ticking an item")
    must("Ticked" in go(do="item", id=ids["Call Dad about Wednesday"], status="done"), "ticking a second item")
    must("Unticked: Call Dad about Wednesday" in go(do="item", id=ids["Call Dad about Wednesday"], status="to do"), "unticking an item")
    go(do="item", title="Sample to take off")
    ids = {r["title"]: r["id"] for r in rows("general", "plan") if r.get("kind") == "item"}
    must("Took off the list: Sample to take off" in go(do="item", id=ids["Sample to take off"], status="dropped"), "taking an item off")
    must("status" in go(do="item", id=ids["Buy pie crusts"], status="waiting"), "an item took a status it can't have")
    must("title" in go(do="item"), "an item with no words went in")
    b = brief_view()
    must([(t["title"], t["status"]) for t in b["list"]] == [("Call Dad about Wednesday", "to do"), ("Buy pie crusts", "done")] and b["list_done"] == 1,
         f"today's list: {[(t['title'], t['status']) for t in b['list']]}")
    from hq.record import runs_for
    inp = lambda x: x["input"] if isinstance(x["input"], dict) else json.loads(x["input"] or "{}")
    mine = [x for x in runs_for("general") if x["what"] == "plan" and inp(x).get("do") == "item"]
    must(len(mine) >= 7 and all(x["started_by"] == "human" for x in mine), f"a list change isn't a plan run by you: {[(x['started_by']) for x in mine]}")
    blocks = unescape(page("/today/blocks"))
    # since 2026-12-13 (work item #50, the approved Today remake): Suzy's rows come first in the day's list, no Suzy or This week block
    must(blocks.index('data-k="today"') < blocks.index("Suzy Morning") < blocks.index("Call Dad about Wednesday", blocks.index('data-k="today"')) and 'data-k="list"' not in blocks
         and 'data-k="suzy"' not in blocks and 'data-k="week"' not in blocks,
         "the list isn't in Today (owner, 2026-11-23: one checklist), Suzy's rows aren't first in it, or a Suzy or This week block is still there")
    bv = brief_view()
    must(f"{bv['check_done']} of {len(bv['check'])} done" in blocks and 'v-br-it v-br-done" data-kind="item" data-id="' + str(ids["Buy pie crusts"]) + '"' in blocks and "Sample not today" not in blocks,
         "the list's count, a ticked item, or another day's item")
    must("Add something for today" in blocks and "brTick(this)" in blocks and "brDrop(this)" in blocks, "the list can't be ticked, taken off or added to")
    js = page("/today") + page("/static/brief.js")  # the brief's script is shared with the week plan
    must('row.classList.toggle("v-br-done", on);' in js and "row.remove();" in js and 'row.className = "v-pl-li v-br-it v-br-new";' in js,
         "a tick, a take-off or an add waits for the save (owner, 2026-11-23: no lag)")
    html = unescape(page("/today"))
    # Advisor's take (owner, 2026-11-29): an Advisor section near the top, the day's chat drawn small; no Open as chat
    must('data-k="advisor"' in html and 'id="take-t"' in html and 'action="/today/say"' in html and "Reply to advisor" in html
         and "<iframe" not in html.split('data-k="advisor"')[1][:1500] and html.index('data-k="advisor"') < html.index('data-k="today"'),  # no Sprint block since #50: before Days
         "the Advisor section isn't a small message and a reply bar near the top of the day page (owner, 2026-11-29)")
    must("Open as chat" not in html and "talk it through with advisor" not in html and 'onclick="dyTake(this)"' in html and '"/today/take"' in html,
         "the day page still has Open as chat, or no ↻ for a fresh take")
    must('data-k="chat"' not in html and "Midday update" not in html, "the brief still has a whole chat of its own (owner, 2026-11-29: a small take and a reply bar)")
    must("if (brSig !== null && s !== brSig) { brRedraw(true);" in page("/static/brief.js") and 'data-src="/today/blocks"' in html, "the blocks aren't drawn again after a change")
    emb = unescape(page("/today?embed=1"))
    must('data-k="today"' in emb and 'id="br-todo"' in emb and "Good morning" not in emb and "Open as chat" not in emb and 'id="topbar"' not in emb,
         "the brief as a card in the chat has its heading, button or top bar, or lacks its blocks")
    # what Open as chat starts the day's chat with (no AI: only the words)
    m = brief_message()
    must(m.startswith(f"{BRIEF_MARK}{today:%a %m-%d}] Opened the brief as a chat\n\n[The brief now, for you; I don't see this part]\n"), f"the message's mark or words: {m[:160]}")
    todo = next(r["id"] for r in rows("general", "plan") if r.get("kind") == "todo" and r["title"] == "Sample sauna frame")
    must(f"#{todo} Sample sauna frame (to do)" in m and f"#{ids['Buy pie crusts']} Buy pie crusts (done)" in m and "Today's checklist (" in m,
         f"the brief it carries lacks a to-do's or item's #: {m}")
    must(all(x in m for x in ("Advisor section", "no advice or recommendations", "never mention the brief, a card", "Go by the time now", "It's ", "wait for me", "midday update", "today review", "change nothing", "plan `do` item", "plan `do` todo", "my OK", "planning")),
         f"advisor isn't told to show the brief, or what a midday update, a today review and planning are: {m[-700:]}")
    src = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
    js = src[src.index("// Its suggestion block (22e)"):src.index("</script>", src.index("// Its suggestion block (22e)"))]
    js += ("\nprocess.stdout.write(JSON.stringify({open: hqBriefOf(" + json.dumps(m) + "), plain: hqBriefOf('[Brief] hi'), other: hqBriefOf('hello')}));")
    f = Path(tempfile.mkdtemp(prefix="hq-draw-")) / "brief.js"
    f.write_text(js, encoding="utf-8")
    try:
        r = json.loads(subprocess.run(["node", str(f)], capture_output=True, timeout=30, check=True).stdout.decode("utf-8"))
    finally:
        shutil.rmtree(f.parent, ignore_errors=True)
    must(r == {"open": "Opened the brief as a chat", "plain": None, "other": None}, f"the chat's bubble for the brief's message: {r}")
    must("body.textContent = edited !== null ? edited : brief !== null ? brief : e.text;" in src, "the chat draws the whole brief in your bubble")
    # advisor shows the brief as a card in the chat
    card = skill_as("general", "advisor", "plan", do="show", view="today")
    res = result_of(rid_in(card)) or ""
    must('"type": "plan-card"' in res and '"href": "/today"' in res and '"page": true' in res and f"Today · {today:%a %m-%d}" in res,
         f"plan show view today has no brief card for the chat: {res[:300]}")
    must("Today's list (" in res and "Buy pie crusts (done)" in res, f"plan show doesn't list today's list: {res[-400:]}")
    # Open as chat: the day's chat, once there is one
    rid, _ = session("general", "advisor", [], f"Brief · {today:%a %m-%d}")
    set_brief_chat(today.isoformat(), rid)

    class NoFollow(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k): return None
    try:
        urllib.request.build_opener(NoFollow).open(f"http://localhost:{PORT}/today/chat")
        must(False, "Open as chat didn't go to a chat")
    except urllib.error.HTTPError as e:
        must(e.code == 303 and e.headers["location"] == f"/d/general/chat/{rid}", f"/today/chat doesn't open the day's chat: {e.code} {e.headers.get('location')}")
    for _ in range(2):  # the Advisor section's take: the same chat, a second time too (no new chat)
        tk = json.loads(page("/today/take"))
        must(tk.get("chat") == f"/d/general/chat/{rid}" and tk.get("text") == "", f"the Advisor section isn't the day's chat: {tk}")
    try:  # Send with nothing typed: the whole chat opens, nothing sent
        urllib.request.build_opener(NoFollow).open(urllib.request.Request(f"http://localhost:{PORT}/today/say", data=b"message=", method="POST"))
        must(False, "the bar's Send didn't open the chat")
    except urllib.error.HTTPError as e:
        must(e.code == 303 and e.headers["location"] == f"/d/general/chat/{rid}", f"the bar's Send doesn't open the whole chat: {e.code} {e.headers.get('location')}")
    from hq.plan import brief_message
    t = brief_message()  # what a new day's chat, or ↻'s new chat, starts with
    must(t.startswith(f"{BRIEF_MARK}{today:%a %m-%d}] Opened the brief as a chat\n\n[The brief now, for you; I don't see this part]\nIt's ") and "Buy pie crusts" in t
         and "never mention the brief" in t, f"the take's first message: {t[:200]}")
    # Today's chats (owner, 2026-11-29: *show us our last few sessions on that day just for that day*), as Home's Last conversations
    old, _ = session("general", "advisor", [], "Sample chat from Home")  # started today, but not from the Advisor section
    from hq.plan import add_brief_chat, brief_chats, reply_message
    must(json.loads(page("/today/take"))["recent"] == [] and brief_chats(today.isoformat()) == [],
         "a take you didn't answer is in Today's chats (a new one comes each time you open Today)")
    add_brief_chat(today.isoformat(), rid)  # as Send does: you talked in it
    rec = json.loads(page("/today/take"))["recent"]  # owner, 2026-11-29: *only chats that were started by this today reply to advisor chat window*
    must(any(r["href"] == f"/d/general/chat/{rid}" and r["title"] == f"advisor · Brief · {today:%a %m-%d}" and r["when"].startswith("today") for r in rec)
         and not any(r["href"] == f"/d/general/chat/{old}" for r in rec) and len(rec) <= 3, f"Today's chats: {rec}")
    must(brief_chats(today.isoformat()) == [rid], f"the Advisor section's chats today: {brief_chats(today.isoformat())}")
    m = reply_message("Sample: what about tomorrow?", "A sample take.")  # a later Send's new chat (owner, 2026-11-29: *Yes, new chat*)
    must(m.startswith(f"{BRIEF_MARK}{today:%a %m-%d}] Sample: what about tomorrow?\n\n[The brief now, for you; I don't see this part]\nIt's ")
         and "Buy pie crusts" in m and "“A sample take.”" in m and "were for the take only" in m, f"a later Send's first message: {m[:200]}")
    must(json.loads(page("/today/take"))["replied"] is False, "a take with no reply yet counts as answered")
    html = unescape(page("/today"))
    must('id="take-recent"' in html and "Today's chats" in html and 'a.className = "v-recent-r"' in html, "the Advisor section has no Today's chats, or not drawn as Home's")
    must("if (dyT) dyTakeFresh();" in html and "e.persisted && dyT" in html, "opening Today (or coming back to it) doesn't ask for a fresh take")
    look("The day page: the Advisor section near the top (a small take and a reply bar), Today's list (tick, take off, add)", "/today")
    return ("Today's list: added 2 (and one for another day), ticked, unticked, took one off, refused a bad status and no words, 1 of 2 done; "
            "the Advisor section is the day's latest take and a reply bar (the same chat each time; Send opens it whole), started with the brief (#s), a take with no advice, and what a midday update, today review and planning are; "
            "only your words show; plan show view today is the brief's card"), "/today"


def t116():
    """Suzy's block, D3 (owner, 2026-11-23, drawn in chat; no AI): under Today, her morning and afternoon, each a pick and
    a smaller backup, chosen from one dropdown (one list for both) grouped Outside, Inside, then Already this week (what another day this
    week has), with small tags (Wed, errand, $, needs a yes); each pick a plan run by you (`do` suzy), shown at once;
    a faint This week line; the brief's text for advisor has her day. No waiting line, no heads-up."""
    from datetime import date, timedelta
    from html import unescape
    from hq.plan import brief_message, brief_view
    today = date.today()
    sun = today - timedelta(days=(today.weekday() + 1) % 7)
    other = sun if today != sun else sun + timedelta(days=1)
    go = lambda **form: urllib.parse.unquote(press("/d/general/plan", back="/d/general/sprint", **form))
    said = go(do="suzy", slot="morning", title="Grandma's house")
    must(f"Suzy's morning on {today:%m-%d}: Grandma's house" in said, f"picking her morning: {said}")
    go(do="suzy", slot="morning_backup", title="Park and playground")
    go(do="suzy", slot="afternoon", title="Play-doh at the table")
    go(do="suzy", slot="afternoon", title="Blocks and books")
    go(do="suzy", day=other.isoformat(), slot="morning", title="Library story time")
    must("slot" in go(do="suzy", slot="evening", title="Bath"), "a pick went in with no such slot")
    must(f"Suzy's afternoon backup on {today:%m-%d}: nothing" in go(do="suzy", slot="afternoon_backup", title=""), "clearing a pick")
    sz = brief_view()["suzy"]
    m, a = sz["parts"]
    must((m["label"], m["plan"]["title"], m["plan"]["tag"], m["backup"]["title"]) == ("Morning", "Grandma's house", "needs a yes", "Park and playground"),
         f"her morning: {m['plan']} {m['backup']}")
    must(a["plan"]["title"] == "Blocks and books" and a["backup"] is None, f"her afternoon (the later pick wins, the cleared backup is empty): {a['plan']} {a['backup']}")
    names = [g["name"] for g in m["groups"]]
    must([x for x in names if x not in ("From the calendar", "From the day's to-dos")] == ["Outside", "Inside", "Already this week"], f"the morning's groups: {names}")  # the day's calendar first, if any (2026-11-23)
    grp = lambda part, name: next(g["opts"] for g in part["groups"] if g["name"] == name)
    done = grp(m, "Already this week")
    must([(o["title"], o["tag"]) for o in done] == [("Library story time", f"{other:%a} · Wed")] and all(o["done"] for o in done),
         f"Already this week: {done}")
    inside = [o["title"] for o in grp(m, "Inside")]
    must("Library story time" not in inside and "Trampoline park" in inside and "Grandma's house" in inside, f"Inside: {inside}")
    must({o["title"]: o["tag"] for o in grp(m, "Inside")}.get("Trampoline park") == "$", "a paid one isn't tagged $")
    every = lambda part: sorted(o["title"] for g in part["groups"] if g["name"] not in ("From the calendar", "From the day's to-dos") for o in g["opts"])
    must(every(m) == every(a) and "Play-doh at the table" in every(m) and "Park and playground" in every(a),
         "morning and afternoon don't pick from one list (owner, 2026-11-23)")
    must(f"{other:%a} Library story time" in sz["week"] and f"{today:%a} Grandma's house" in sz["week"], f"This week: {sz['week']}")
    html = unescape(page("/today/blocks"))
    # since 2026-12-13 (work item #50, the approved Today remake): no Suzy block; her Morning and Afternoon are the first two
    # rows of the day's list in Days, each a pick from one dropdown (Clear, Outside, Inside), no backup row on Today (the
    # backup is still kept: brief_view above and advisor's brief below); her rhythm is on her week's page
    blk = html[html.index('data-k="today"'):html.index('onsubmit="return brAdd(this)"')]
    must('data-k="suzy"' not in html and blk.index("Suzy Morning") < blk.index("Suzy Afternoon"), "Suzy's rows aren't in Today's list, morning first")
    must(blk.count('class="v-pl-li v-sz-row') == 2 and "v-sz-b" not in blk and blk.count('class="v-sz-dd"') == 2 and "Park and playground</span>" in blk,
         "each part lacks its one row with a dropdown, or a backup row shows")
    must(re.findall(r'<span class="v-sz-v">([^<]*)', blk) == ["Grandma's house", "Blocks and books"] and 'v-sz-t v-sz-y">needs a yes' in blk, "her picks or their tags on her rows")
    oth = unescape(page(f"/today/day?day={other}"))
    must('<span class="v-sz-none">Pick one</span>' in oth, "an empty pick on another day")
    must("nap about 1–4 · bed 7:30" in unescape(page(f"/suzy/week?day={today}")), "her rhythm isn't on her week")
    must("Heads-up" not in blk and "She said yes" not in blk and "Raining" not in blk, "the rows have a heads-up, a waiting line or the old buttons")
    js = page("/today") + page("/static/brief.js")  # the brief's script is shared with the week plan
    must('brPlan({do: "suzy", day: row.dataset.day || brDay, slot: row.dataset.slot, title: t});' in js and 'row.classList.add("v-br-new")' in js, "a pick waits for its save")
    msg = brief_message()
    must("Suzy today:\n- Morning: Grandma's house (backup: Park and playground)\n- Afternoon: Blocks and books\n" in msg and "plan `do` suzy" in msg,
         f"advisor's brief lacks her day, or how to change it: {msg[msg.find('Suzy'):msg.find('Suzy') + 200]}")
    look("Suzy's block: morning and afternoon, each with a backup, one grouped dropdown", "/today")
    return ("Suzy: morning Grandma's house (needs a yes) with the park as backup, afternoon changed to blocks and books, a backup cleared, "
            "a bad slot refused; Outside, Inside, Already this week (library on another day); This week line; in advisor's brief"), "/today"


def t117():
    """Suzy's activities made editable (owner, 2026-11-23, drawn in chat; no AI): the Edit list page (from *Edit list* on
    her block) shows Outside and Inside, each with its tags and when it was last picked; add, change (name, Outside or
    Inside, $, needs a yes, a tag) and take off (✕, then *Take off?*), each a plan run by you (`do` activity); the first change keeps the starter
    list in plan; the brief's dropdowns use the list; advisor's brief says how to change it. The skill's starter list is the
    same as HQ's."""
    from datetime import date
    from html import unescape
    from hq.plan import SUZY_STARTER, brief_message, brief_view, suzy_list
    today = date.today()
    skill = (folder_of("general") / ".claude" / "skills" / "plan" / "run.py").read_text(encoding="utf-8")
    ns = {}
    exec(skill[skill.index("STARTER = ["):skill.index("]", skill.index("STARTER = [")) + 1], ns)
    must(ns["STARTER"] == SUZY_STARTER, "the plan skill's starter list isn't the same as HQ's")
    before = suzy_list()
    must(len(before) == len(SUZY_STARTER) and not [r for r in rows("general", "plan") if r.get("kind") == "activity"], "the starter list isn't what shows before any change")
    go = lambda **form: urllib.parse.unquote(press("/d/general/plan", back="/d/general/today", **({"do": "activity"} | form)))
    said = go(title="Splash pad", where="outside", paid="yes")
    must("Added to Suzy's list: Splash pad" in said, f"adding an activity: {said}")
    acts = [r for r in rows("general", "plan") if r.get("kind") == "activity"]
    must(len({r["id"] for r in acts}) == len(SUZY_STARTER) + 1, f"the first change didn't keep the starter list in plan: {len(acts)} rows")
    ids = {a["title"]: a["id"] for a in suzy_list()}
    must("Changed on Suzy's list: Grandma's house" in go(id=ids["Grandma's house"], needs_yes="no", tag="Sun"), "changing one")
    must("Took off Suzy's list: Walk to the mailbox" in go(id=ids["Walk to the mailbox"], status="dropped"), "taking one off")
    go(id=ids["Blocks and books"], title="Blocks, books and puzzles", where="outside")
    must("where" in go(title="Sample nowhere", where="space"), "an activity went in neither outside nor inside")
    must("title" in go(where="inside"), "an activity with no name went in")
    go(do="suzy", slot="morning", title="Splash pad")
    lst = {a["title"]: a for a in suzy_list()}
    must("Walk to the mailbox" not in lst and lst["Splash pad"]["tags"] == "$" and lst["Splash pad"]["where"] == "outside", f"the list after the changes: {list(lst)}")
    must(lst["Grandma's house"]["tags"] == "Sun" and not lst["Grandma's house"]["yes"], "Grandma's house wasn't changed (tag Sun, no yes needed)")
    must(lst["Blocks, books and puzzles"]["where"] == "outside" and lst["Splash pad"]["last"] == f"{today:%m-%d}", "a renamed one moved, or the last day picked")
    opts = [o["title"] for g in brief_view()["suzy"]["parts"][1]["groups"] for o in g["opts"]]
    must("Splash pad" in opts and "Walk to the mailbox" not in opts and "Blocks, books and puzzles" in opts, f"the brief's dropdown doesn't use the list: {opts}")
    html = unescape(page("/today/suzy"))
    must("Suzy's activities" in html and html.index('v-sz-g">Outside<') < html.index("Splash pad") < html.index('v-sz-g">Inside<') < html.index("Grandma's house"), "the page's groups")
    must(f"last {today:%m-%d}" in html and "not yet" in html and 'name="needs_yes"' in html and 'name="paid"' in html and "Add an activity" in html,
         "the page lacks last picked, the row's edit (needs a yes, $) or Add")
    must('href="/today/suzy">Edit list' in unescape(page("/today/blocks")), "Suzy's block has no Edit list")
    must('b.textContent = "Take off?";' in html and "setTimeout(" in html and 'if (!b.classList.contains("v-sl-sure"))' in html,
         "✕ takes one off without a second tap (owner, 2026-11-23)")
    must('row.className = "v-sl-it v-sl-new";' in html and "slRun({title: t, where: f.where.value}, slFresh);" in html and "location.reload()" not in html,
         "an added one waits for its save, or the page reloads (owner, 2026-11-23: no lag)")
    must("plan `do` activity" in brief_message(), "advisor isn't told how to change Suzy's list")
    look("Suzy's activities: Outside and Inside, last picked, Edit, take off, Add", "/today/suzy")
    return ("Suzy's list: the starter list kept in plan on the first change; added the splash pad ($), changed Grandma's, took the mailbox walk off, "
            "renamed and moved one, refused nowhere and no name; the brief's dropdowns use it; the page; Edit list; advisor told"), "/today/suzy"


def t118():
    """The 5:00 brief, D4 (owner, 2026-11-23, drawn in chat; no AI): from 5:00 *Your brief · Tue 11-24* is in Ready for you
    with a short line (sprint day, Suzy's morning, what yesterday's list left), until the brief is opened that day; under
    Today's list, *Left from yesterday*: each unticked item with Bring to today (it moves) or Let go (dropped), at once."""
    from datetime import date, datetime, timedelta
    from html import unescape
    from hq.plan import brief_view
    today = date.today()
    yday = (today - timedelta(days=1)).isoformat()
    go = lambda **form: urllib.parse.unquote(press("/d/general/plan", back="/d/general/today", **form))
    go(do="sprint", sprint=__import__("hq.plan", fromlist=["sprint_of"]).sprint_of(today), focus="Sample steady mornings")
    for title in ("Sample call the vet", "Sample buy stamps", "Sample done yesterday", "Sample dropped yesterday"):
        go(do="item", title=title, day=yday)
    ids = {r["title"]: r["id"] for r in rows("general", "plan") if r.get("kind") == "item"}
    go(do="item", id=ids["Sample done yesterday"], status="done")
    go(do="item", id=ids["Sample dropped yesterday"], status="dropped")
    go(do="suzy", slot="morning", title="Park and playground")
    b = brief_view()
    must([t["title"] for t in b["left_over"]] == ["Sample call the vet", "Sample buy stamps"], f"left from yesterday: {[t['title'] for t in b['left_over']]}")
    html = unescape(page("/today"))
    must("Left from yesterday" in html and html.count('class="v-br-lo"') == 2 and "Bring to today" in html and "Let go" in html, "the leftovers on Today's list")
    # since 2026-12-13 (work item #50) the check-in is under today's list in Days, not a Your day section
    blocks = html[html.index('data-sec="days"'):]
    blocks = blocks[blocks.index('id="br-todo"'):blocks.index('onsubmit="return brAdd(this)"')]
    must("Sample call the vet" in blocks and 'id="br-left"' in blocks, "the leftovers aren't under today's list in Days")
    bjs = page("/static/brief.js")
    must('brPlan({do: "item", id: row.dataset.id, day: day});' in bjs and 'dataset.today || brDay' in bjs and 'brPlan({do: "item", id: row.dataset.id, status: "dropped"});' in bjs and "brLeftDone(row);" in bjs,
         "Bring to today or Let go waits for the save, or doesn't move or drop it")
    go(do="item", id=ids["Sample call the vet"], day=today.isoformat())
    go(do="item", id=ids["Sample buy stamps"], status="dropped")
    b = brief_view()
    must(b["left_over"] == [] and "Sample call the vet" in [t["title"] for t in b["list"]], f"after Bring and Let go: {[t['title'] for t in b['list']]} {b['left_over']}")
    must('id="br-left"' not in unescape(page("/today/blocks")), "with nothing left, Left from yesterday still shows")
    look("Check in on yesterday on the day page", "/today")
    return "Check in on yesterday: 2 left; brought one to today, let one go, then nothing left", "/today"


def t119():
    """Today as one checklist (owner, 2026-11-23): every item is a to-do: the calendar's events and Suzy's picks (at 9:00 and
    16:00) sorted by time first, then the sprint to-dos set for today, then our list; each can be ticked (a calendar event
    or Suzy's pick as a tick kept for the day, `do` item with `ref`; a sprint to-do as done, `do` todo); Suzy's block stays
    on its own and a pick there shows in Today; the count covers all of it."""
    from datetime import date
    from html import unescape
    from hq.plan import brief_view, sprint_of
    today = date.today()
    go = lambda **form: urllib.parse.unquote(press("/d/general/plan", back="/d/general/today", **form))
    cal = folder_of("general") / "data" / "calendar.json"
    cal.parent.mkdir(parents=True, exist_ok=True)
    cal.write_text(json.dumps([
        {"id": 31, "date": today.isoformat(), "time": "18:30", "title": "Sample dinner out", "note": "", "removed": False, "every": "", "count": False},
        {"id": 32, "date": today.isoformat(), "time": "10:30", "title": "Sample dentist", "note": "", "removed": False, "every": "", "count": False}]), encoding="utf-8")
    go(do="suzy", slot="morning", title="Park and playground")
    go(do="suzy", slot="afternoon", title="Play-doh at the table")
    go(do="todo", sprint=sprint_of(today), title="Sample cut the studs", goal="none", day=today.isoformat())
    go(do="item", title="Sample call the plumber")
    check = brief_view()["check"]
    titles = [(c["time"], c["title"]) for c in check]
    want = [("09:00", "Suzy: Park and playground"), ("10:30", "Sample dentist"), ("16:00", "Suzy: Play-doh at the table"), ("18:30", "Sample dinner out")]
    must(titles[:4] == want, f"the timed ones aren't first in time order: {titles}")
    must(titles.index(("", "Sample cut the studs")) < titles.index(("", "Sample call the plumber")), f"the sprint to-do isn't before our list: {titles}")
    go(do="item", title="Sample dentist", day=today.isoformat(), ref="cal:32", status="done")
    go(do="item", title="Suzy: Park and playground", day=today.isoformat(), ref="suzy:morning:Park and playground", status="done")
    go(do="item", title="Suzy: Park and playground", day=today.isoformat(), ref="suzy:morning:Park and playground", status="to do")
    go(do="item", title="Suzy: Park and playground", day=today.isoformat(), ref="suzy:morning:Park and playground", status="done")
    todo = next(r["id"] for r in rows("general", "plan") if r.get("kind") == "todo" and r["title"] == "Sample cut the studs")
    go(do="todo", id=todo, status="done")
    b = brief_view()
    done = {c["title"]: c["done"] for c in b["check"]}
    must(done["Sample dentist"] and done["Suzy: Park and playground"] and done["Sample cut the studs"] and not done["Sample dinner out"], f"ticks: {done}")
    refs = [r for r in rows("general", "plan") if r.get("kind") == "item" and r.get("ref") == "suzy:morning:Park and playground"]
    must(len({r["id"] for r in refs}) == 1, f"ticking Suzy's pick again made a new item: {len(refs)} rows, ids {set(r['id'] for r in refs)}")
    must("Sample dentist" not in [t["title"] for t in b["list"]] and not [t for t in b["left_over"] if t.get("ref")], "a tick shows as a list item, or as a leftover")
    go(do="suzy", slot="morning", title="Library story time")
    b = brief_view()
    must(("09:00", "Suzy: Library story time", False) in [(c["time"], c["title"], c["done"]) for c in b["check"]], "a new pick in Suzy's block isn't in Today, unticked")
    html = unescape(page("/today/blocks"))
    blk = html[html.index('data-k="today"'):html.index('onsubmit="return brAdd(this)"')]
    must(f"{b['check_done']} of {len(b['check'])} done" in blk and 'data-kind="ref" data-ref="cal:31"' in blk and 'data-kind="todo" data-id="' + str(todo) + '"' in blk,
         "Today's count, or a calendar event or sprint to-do can't be ticked")
    # since 2026-12-13 (work item #50, the approved Today remake): the page's list is Suzy Morning, Suzy Afternoon (her own
    # rows, no Suzy block), the events in time order, our list, then the sprint to-dos (brief_view's check keeps its order above)
    must(blk.index("Suzy Morning") < blk.index("Suzy Afternoon") < blk.index("10:30") < blk.index("18:30") < blk.index("Sample call the plumber") < blk.index("Sample cut the studs"),
         "Today isn't Suzy's rows, the events in time order, our list, then the sprint to-do")
    must('data-k="suzy"' not in html and 'data-ref="suzy:morning:Library story time"' in blk and "v-sz-pick" in blk, "Suzy's pick isn't on her row in Today's list")
    js = page("/today") + page("/static/brief.js")  # the brief's script is shared with the week plan
    must('k === "ref" ? {do: "item", title: row.dataset.title, day: brListDay(row), ref: row.dataset.ref, status: st}' in js and 'k === "todo" ? {do: "todo", id: row.dataset.id, status: st}' in js,  # brListDay: the day page's own day (2026-11-24)
         "a calendar event, Suzy's pick or a sprint to-do can't be ticked from Today")
    look("Today as one checklist in time order: calendar, Suzy's picks, sprint to-dos, our list", "/today")
    return ("Today: 9:00 Suzy, 10:30 dentist, 16:00 Suzy, 18:30 dinner, then the sprint to-do, then our list; ticked the dentist, Suzy's morning "
            "(one row however often) and the sprint to-do; a new pick shows unticked"), "/today"


def t120():
    """The week plan (owner, 2026-11-23, drawn in chat; no AI here): /week, like the brief: Open as chat and Done planning on
    top, the Sprint block as on the brief (no day pickers), what the week is about, seven day tabs Sunday to Saturday (dots
    for Suzy's picks, calendar, to-dos), one day shown: its checklist (Add a to-do, or a sprint to-do, which gets that day)
    and Suzy's block for that day; what's set for a day is what the brief shows that day; a tab shows its day in place; ✕ on
    every row (after *Remove?*). No line for what the week is about. Home has a Week row between Sprint and Today;
    on Sunday from 5:00 *Plan the week* is in Ready for you until Done planning. Its chat starts with the week in it."""
    from datetime import date, datetime, timedelta
    from html import unescape
    from hq.plan import brief_view, sprint_of, week_message, week_of, week_view
    today = date.today()
    sun = week_of(today)
    wed = sun + timedelta(days=4 if sun + timedelta(days=3) == today else 3)  # a midweek day, never today (its checklist says Today, not the date)
    go = lambda **form: urllib.parse.unquote(press("/d/general/plan", back="/d/general/today", **form))
    n = sprint_of(today)
    go(do="sprint", sprint=n, focus="Sample steady mornings")
    go(do="todo", sprint=n, title="Sample budget review", goal="none")
    todo = next(r["id"] for r in rows("general", "plan") if r.get("kind") == "todo" and r["title"] == "Sample budget review")
    html = unescape(page(f"/today?day={wed}"))  # owner, 2026-11-24: the week is planned on the day page, its tabs the sprint's days
    # since 2026-12-13 (work item #50, the approved Today remake): no Sprint block; the header's Sprint N links to the sprint page
    must('<a href="/d/general/sprint" id="dy-sprint">' in html and "v-wk-sp" in html and html.count('role="tab"') == 14,
         f"the header's Sprint link, the sprint to-do picker or the 14 tabs: {html.count('role=\"tab\"')}")
    must(f'data-day="{wed}" onclick="dyDay(this); return false" aria-selected="true"' in html, "the chosen day's tab")
    blk = html[html.index('data-k="today"'):]
    must(f"{wed:%a %m-%d}" in blk and "Add a to-do for this day" in blk and f'<option value="{todo}">Sample budget review' in blk, f"the day's checklist: {blk[:300]}")
    # set Wednesday: a to-do, a sprint to-do, Suzy's morning; what it's about; Done planning
    go(do="item", title="Sample book the dentist", day=wed.isoformat())
    go(do="todo", id=todo, day=wed.isoformat())
    go(do="suzy", day=wed.isoformat(), slot="morning", title="Library story time")
    must("Saved what the week of" in go(do="week", day=wed.isoformat(), focus="Sample: the sauna frame while Dad's here"), "saving what the week is about")
    v = week_view(wed)
    tab = next(t for t in v["tabs"] if t["date"] == wed.isoformat())
    must(tab["suzy"] == 1 and tab["todo"] >= 2 and v["about"] == "Sample: the sauna frame while Dad's here" and not v["planned"], f"Wednesday's tab or the week: {tab} {v['about']}")
    must(all(t["id"] != todo for t in v["sprint_opts"]), "a sprint to-do on this day is still offered for it")
    check = [c["title"] for c in brief_view(wed)["check"]]
    must(check[0] == "Suzy: Library story time" and "Sample budget review" in check and "Sample book the dentist" in check, f"the brief for that day doesn't show the plan: {check}")
    must("Planned the week of" in go(do="week", day=sun.isoformat(), state="done"), "Done planning")
    must(week_view(wed)["planned"], "Done planning isn't kept")
    js = page("/static/day.js")
    must("This week is about" not in html and 'onclick="dyDay(this); return false"' in html and "history.replaceState" in js,
         "the week has its about line, or a day tab reloads the page (owner, 2026-11-23)")
    must("if (dyAhead[d])" in js and "dyFetchAhead();" in js, "the other days aren't fetched ahead, so a tab waits")
    # ✕ on every row of a day: a calendar event off the day (the calendar keeps it), Suzy's pick cleared, a sprint to-do's day off
    cal = folder_of("general") / "data" / "calendar.json"
    cal.parent.mkdir(parents=True, exist_ok=True)
    cal.write_text(json.dumps([{"id": 41, "date": wed.isoformat(), "time": "11:00", "title": "Sample swim class", "note": "", "removed": False, "every": "", "count": False}]), encoding="utf-8")
    blk = unescape(page(f"/today/blocks?day={wed}"))
    rows_ = blk[blk.index('id="br-todo"'):blk.index("Add a to-do for this day")]
    # since 2026-12-13 (work item #50): Suzy's rows are cleared with Clear in her picker, every other row has its ✕
    picks = sum(1 for c in brief_view(wed)["check"] if (c.get("ref") or "").startswith("suzy:"))
    sz = rows_[rows_.index('data-slot="morning"'):rows_.index('data-slot="afternoon"')]
    must(picks == 1 and rows_.count('onclick="brDrop(this)"') == len(brief_view(wed)["check"]) - picks and '<span>Clear</span>' in sz and 'data-title=""' in sz,
         "not every row of the day has its ✕, or Suzy's row has no Clear")
    go(do="item", title="Sample swim class", day=wed.isoformat(), ref="cal:41", status="dropped")
    go(do="suzy", day=wed.isoformat(), slot="morning", title="")
    go(do="todo", id=todo, day="-")
    left = [c["title"] for c in brief_view(wed)["check"]]
    must("Sample swim class" not in left and "Suzy: Library story time" not in left and "Sample budget review" not in left and "Sample book the dentist" in left, f"after the ✕s: {left}")
    must(json.loads(cal.read_text(encoding="utf-8"))[0]["title"] == "Sample swim class", "✕ on a calendar event changed the calendar")
    must(any(t["title"] == "Sample budget review" and t["status"] != "dropped" for t in __import__("hq.plan", fromlist=["read_all"]).read_all()["todo"].values()),
         "✕ on a sprint to-do dropped it from the sprint")
    bjs = page("/static/brief.js")
    must('b.textContent = "Remove?";' in bjs and '{do: "todo", id: row.dataset.id, day: "-"}' in bjs and '{do: "suzy", day: day, slot: row.dataset.slot, title: ""}' in bjs
         and 'ref: row.dataset.ref, status: "dropped"}' in bjs, "✕ asks no second tap, or doesn't take each kind off its own way")
    m = week_message(wed)
    must("] Opened the week plan as a chat" in m and f"{wed:%a %m-%d}: " in m and "Sample book the dentist" in m and "I lead the planning" in m and "plan `do` week" in m,
         f"the week's chat message: {m[:400]}")
    go(do="suzy", day=wed.isoformat(), slot="morning", title="Library story time")  # picked again (✕ took it off above)
    card = skill_as("general", "advisor", "plan", do="show", view="week", day=wed.isoformat())
    res = result_of(rid_in(card)) or ""
    must('"href": "/week"' in res and '"page": true' in res, f"plan show view week has no card: {res[:300]}")
    must("Suzy's week (also on the calendar" in card and f"{wed:%a %m-%d} morning Library" in card,  # owner, 2026-11-29: advisor couldn't see her days
         f"advisor's week view doesn't list Suzy's picks: {card[-500:]}")
    emb = unescape(page(f"/week?day={wed}&embed=1"))
    must("Open as chat" not in emb and 'data-k="suzyweek"' in emb, "the week as a card in its chat")
    js = page("/static/brief.js")
    must('brPlan({do: "todo", id: s.value, day: brListDay(s)});' in js, "a sprint to-do picked on a day doesn't get that day")
    look("A day of the week on the day page: its checklist and Suzy", f"/today?day={wed}")
    return ("a day of the week on the day page (14 tabs): Wednesday got a to-do, a sprint to-do and Suzy's library; what it's about; "
            "Done planning kept; the brief that day shows it; ✕ on each row; the week's chat words and its card"), f"/today?day={wed}"


def t121():
    """The day's planning in Ready for you (owner, 2026-11-24: one row a day, one page; no AI): from 5:00 until the day
    page's Done, its title by where we are: *Plan sprint N* on a sprint's first Sunday, *Plan the week* on the Sunday
    mid-sprint, *Your day* every other morning; all go to /today. The steps under it still build up over a sprint:
    3, 1, 1, 1, 1, 1, 1, 2, 1, … then 3 again (sprint, week and day; week and day; the day)."""
    from datetime import date, datetime, timedelta
    from hq.plan import finish_day, plan_ready, sprint_of, sprint_planned, sprint_start, steps_for
    first = sprint_start(sprint_of(date.today()))
    counts = [len(steps_for(first + timedelta(days=k))) for k in range(15)]
    must(counts == [3, 1, 1, 1, 1, 1, 1, 2, 1, 1, 1, 1, 1, 1, 3], f"the steps over a sprint: {counts}")
    nxt = first + timedelta(days=14)  # the next sprint's first Sunday: nothing of it planned yet
    n2 = sprint_of(nxt)
    at = lambda d, h: datetime(d.year, d.month, d.day, h)
    must(plan_ready(at(nxt, 4)) == [], "a planning row before 5:00")
    for d, starts in ((nxt, f"Plan sprint {n2} · "), (nxt + timedelta(days=7), "Plan the week · "), (nxt + timedelta(days=1), "Your day · ")):
        r = plan_ready(at(d, 5))
        must(len(r) == 1 and r[0]["row"]["href"] == "/today" and r[0]["row"]["title"].startswith(starts), f"{d}: {[x['row'] for x in r]}")
    must(f"Sprint {n2} week 2" in plan_ready(at(nxt + timedelta(days=7), 5))[0]["row"]["title"], "the week's row doesn't say which week")
    must(finish_day(nxt) == ["sprint", "week", "today"] and sprint_planned(n2), "Done on the sprint's Sunday didn't mark its steps")
    must(plan_ready(at(nxt, 6)) == [] and plan_ready(at(nxt, 23)) == [], "the row stays after Done")
    must(len(plan_ready(at(nxt + timedelta(days=1), 5))) == 1, "the row isn't back the next morning")
    cur = sprint_of(date.today())
    from html import unescape
    html = unescape(page(f"/d/general/sprint/{cur}"))
    must(f'action="/d/general/sprint/{cur}/planned"' in html, "the sprint page lost its Done planning")
    look("One row in Ready for you each morning, its title by where we are", "/")
    return ("steps over a sprint 3,1,1,1,1,1,1,2,1,1,1,1,1,1,3; one row a day from 5:00: Plan sprint N, Plan the week (week 2), "
            "Your day, all to /today; gone after Done, back the next morning"), "/"


def t132():
    """The day page (owner, 2026-11-24, drawn in chat: one page instead of the sprint page, the week plan and the brief; no
    AI): Open as chat and Done on top; the steps build up (the sprint's on its first Sunday, the week's every Sunday, the
    day's every morning: check in on yesterday); then the sprint's 14 day tabs (today's says Today), the chosen day's
    list with Suzy's rows, Suzy's week on Sundays. Since 2026-12-13 (work item #50): no board (Sprint N in the header links
    to the sprint page), no calendar section and no separate Your day (yesterday's check-in is under today's list in
    Days). /week goes to it; Home has no Week row."""
    from datetime import date, timedelta
    from html import unescape
    from hq.plan import day_view, sprint_of, sprint_start
    today = date.today()
    n = sprint_of(today)
    start = sprint_start(n)
    yday = today - timedelta(days=1)
    go = lambda **form: urllib.parse.unquote(press("/d/general/plan", back="/d/general/today", **form))
    go(do="sprint", sprint=n, focus="Sample steady mornings")
    for t in ("Sample budget review", "Sample sauna frame", "Sample permit reply"):
        go(do="todo", sprint=n, title=t, goal="none")
    ids = {r["title"]: r["id"] for r in rows("general", "plan") if r.get("kind") == "todo"}
    go(do="todo", id=ids["Sample sauna frame"], status="doing", day=yday.isoformat())
    go(do="todo", id=ids["Sample permit reply"], status="waiting")
    go(do="item", title="Sample call the vet", day=yday.isoformat())
    # the steps build up: a sprint's first Sunday, the Sunday mid-sprint, a weekday
    v = day_view(start, start)
    must(v["steps"] == ["sprint", "week", "today"] and "sprint" in v and "week" in v and v["title"].startswith(f"Sprint {n} starts"), f"the sprint's Sunday: {v['steps']} {v['title']}")
    v = day_view(start + timedelta(days=7), start + timedelta(days=7))
    must(v["steps"] == ["week", "today"] and "sprint" not in v and "week" in v and v["title"].startswith("Week 2 of"), f"the mid-sprint Sunday: {v['steps']} {v['title']}")
    must("Sample budget review" in [t["title"] for t in v["week"]["noday"]], "the week's step doesn't list the to-dos with no day")
    sun = unescape(page(f"/today?day={(start + timedelta(days=7)).isoformat()}"))  # no Week plan section (owner, 2026-11-29)
    must('data-sec="week-plan"' not in sun and 'data-k="step-week"' not in sun and "dyTodoDay" not in page("/static/day.js"), "a Sunday still has the Week plan section")
    v = day_view(start + timedelta(days=2), start + timedelta(days=2))
    must(v["steps"] == ["today"] and "sprint" not in v and "week" not in v, f"a weekday: {v['steps']}")
    v = day_view()
    must(len(v["tabs"]) == 14 and v["tabs"][0]["date"] == start.isoformat() and sum(t["today"] for t in v["tabs"]) == 1, "the 14 day tabs")
    if yday >= start:
        must([t["title"] for t in v["yday_todos"]] == ["Sample sauna frame"] and [t["title"] for t in v["left_over"]] == ["Sample call the vet"],
             f"check in on yesterday: {[t['title'] for t in v['yday_todos']]} {[t['title'] for t in v['left_over']]}")
    html = unescape(page("/today"))
    must('data-k="advisor"' in html and 'id="dy-done"' in html and "Done planning</button>" in html and html.index('data-k="advisor"') < html.index('class="v-wk-tabs v-dy-tabs"'), "the Advisor section and Done aren't on top")
    # the new Today (owner, 2026-12-13, work item #50): no board (the header's Sprint N links to the sprint page), no
    # calendar section (the day's events are in its list), no Your day (Days is the day: yesterday's check-in under
    # today's list); Suzy's week only on a Sunday
    sunday = day_view()["sunday"]
    order = ['class="v-wk-tabs v-dy-tabs"', 'data-k="today"'] + (['id="br-left"'] if yday >= start and v["left_over"] else []) + (['data-k="suzyweek"'] if sunday else [])
    pos = [html.find(k) for k in order]
    must(-1 not in pos and pos == sorted(pos), f"the blocks' order: {dict(zip(order, pos))}")
    must(('data-k="suzyweek"' in html) == sunday, "Suzy's week shows on a day that isn't Sunday, or is missing on a Sunday")
    must(html.count('role="tab"') == 14 and "<b>Today</b>" in html, "the tabs, or today's doesn't say Today")
    must('id="dy-sprint"' in html, "the Sprint link is gone")  # what's gone from Today is T249's (owner, 2026-12-14)
    if yday >= start:
        step = html[html.index('id="br-left"'):]
        step = step[:step.index('onsubmit="return brAdd(this)"')]
        must("Sample sauna frame" in step and "Sample call the vet" in step and "Bring to today" in step, "yesterday's check-in isn't under today's list in Days")
    other = next(d for d in (start + timedelta(days=9), start + timedelta(days=10)) if d != today).isoformat()  # not today (2026-12-01: it was)
    blk = unescape(page(f"/today/blocks?day={other}"))
    must(f'data-day="{other}" onclick="dyDay(this); return false" aria-selected="true"' in blk and "Add a to-do for this day" in blk and 'id="br-left"' not in blk,
         f"another day's tab ({other}): selected {re.findall(r'<[^<]*aria-selected=.true.[^>]*>', blk)[:2]}; Add a to-do: {'Add a to-do for this day' in blk}")
    try:
        urllib.request.build_opener(NoRedirect).open(urllib.request.Request(HQ + "/week"), timeout=60)
        must(False, "/week didn't send us on")
    except urllib.error.HTTPError as e:
        must(e.code == 303 and e.headers["Location"] == "/today", f"/week: {e.code} {e.headers.get('Location')}")
    must('data-k="suzyweek"' in unescape(page(f"/week?day={other}&embed=1")), "the week's card in an old chat")
    home = unescape(page("/"))
    must('href="/week"' not in home and "your day" in home, "Home still has the Week row, or no day row")
    js = page("/static/day.js")
    must('brPost("/today/done", {})' in js and '{do: "week", day: dyBox.dataset.today, state: "done"}' in js and "history.replaceState" in js, "Done, or a tab in place")
    bj = page("/static/brief.js")  # no board to drag since work item #50: typing or an open picker holds the redraw
    must("if (document.hidden || brBusy()) return;" in bj and '#br-blocks input, #br-blocks select' in bj and ".v-sz-dd:not([hidden])" in bj, "the page redraws while you type or pick")
    must('"steps"' in press("/today/done"), "Done")
    top = unescape(page("/today"))
    import re as _re
    must(day_view()["done"] and _re.search(r'id="dy-done"><span class="hq-i" aria-hidden="true">check</span>Planned \d{1,2}:\d\d</span>', top)
         and "Done planning</button>" not in top and "press Done planning" not in top, "Done planning isn't kept as a quiet Planned 7:42, or the button stays")
    look("The day page: steps, 14 day tabs, the day's list with Suzy's rows, Suzy's week on Sundays; no board or calendar", "/today")
    return ("the steps build up (sprint+week+day, week+day, day); yesterday's check-in; no board or calendar (Sprint link); 14 tabs with Today; "
            "another day in place; Suzy's week on Sundays; /week goes here; Done kept"), "/today"


def t133():
    """The day page's sections (owner, 2026-11-24, drawn in chat: each part folds, all start closed, and they're Home's
    folding section so the page looks like the rest of HQ; no AI): the sprint plan (a sprint's first Sunday), the week
    plan (a sprint's first Sunday), the days (tabs, the day and Suzy's) and Suzy's week, each an icon, its name and a
    short count; the one open stays open through the redraw and a day tab. Since 2026-12-13 (work item #50): Advisor on
    top, open; no Your day, board or calendar (Days is the day: our list for today, its add and dropdown); Suzy's week
    on Sundays only; the Lesson at the bottom, shut."""
    import re
    from html import unescape
    from hq.plan import day_view
    v = day_view()
    blocks = (["sprint-plan"] if "sprint" in v["steps"] else []) + ["days"] + (["suzy-week"] if v["sunday"] else [])
    want = ["advisor"] + blocks + ["lesson"]
    html = unescape(page("/today"))
    secs = re.findall(r'<div class="hq-sec v-dy-sec( hq-op)?" data-fold data-sec="([a-z-]+)">', html)
    must([k for _, k in secs] == want, f"the sections: {secs} (want {want})")
    must([k for o, k in secs if o] == ["advisor"], "a section but Advisor starts open")
    heads = re.findall(r'<button class="hq-plain hq-sh" aria-expanded="false" onclick="hqFold\(this\)"><span class="hq-sh-t"><span class="hq-i v-fold" aria-hidden="true">expand_more</span><span class="hq-i v-icon" aria-hidden="true">([a-z_]+)</span>([^<]+)</span><span class="hq-m v-count">([^<]*)</span></button>', html)
    must(len(heads) == len(want) - 1 and all(ic and n.strip() and c.strip() for ic, n, c in heads), f"each header's icon, name and count (Home's block): {heads}")
    dy = html[html.index('data-sec="days"'):html.index('data-sec="lesson"')]
    must('data-k="today"' in dy and 'id="br-todo"' in dy and "Add something for today" in dy and "or a sprint to-do" in dy,
         "Days doesn't have our list for today, with its add and dropdown")
    blk = page("/today/blocks")
    must(blk.count('class="hq-sec v-dy-sec') == len(blocks), "the blocks alone aren't in their sections")
    js = page("/static/brief.js")
    must("brListDay(f)" in js and "brCount(row)" in js, "a change on Days' list doesn't go to its day")
    js, dj = page("/static/brief.js"), page("/static/day.js")
    must("function brKeep" in js and "brKeep(box, html);" in js and "setFold(n, open);" in dj, "the open section doesn't stay open through a redraw or a tab")
    look("The day page's sections, Home's folding block, Advisor open, the rest closed: icon, name, a count each", "/today")
    return f"{len(want)} sections ({', '.join(want)}), no Your day; Advisor open, the rest closed, each an icon, name and count; the open one kept through a redraw", "/today"


def t134():
    """advisor knows the era (step 12d-5b-4, owner 2026-11-24; no AI): plan's lines give the era, its limits and its big
    goals by key with done looks like; *show me the era* is a card in the chat with the era page in its frame, which stays
    there after a change; a big goal offered in the Save tray carries done looks like (shown, editable) and saves as a
    goals line with it as its gist; done on a line that isn't a big goal is refused."""
    from html import unescape
    from hq.plan import era_now
    from hq.record import get_run
    remember("gauchat-finances", "financial-adviser", kind="fact", subject="goals", title="Goal: Sample independence",
             text="Our sample money goal", key="goal-sample-fi", frame="goals", gist="$500k sample net worth")
    big = memory_row("gauchat-finances", "Goal: Sample independence")
    go = lambda **form: urllib.parse.unquote(press("/d/general/plan", back="/d/general/era", **form))
    go(do="era", title="The sample build years", until="about 30", focus="Build the base", limits="No new debt")
    e = era_now()
    said = skill_as("general", "advisor", "plan", do="show")
    res = result_of(rid_in(said))
    must("- Era: The sample build years (until about 30): Build the base" in res and "  - Limit: No new debt" in res, f"plan's lines don't give the era and its limit: {res[-600:]}")
    must(f"  - Big goal gauchat-finances#{big['id']}: Sample independence · done looks like: $500k sample net worth" in res,
         f"plan's lines don't give the big goal by key with done looks like: {res[-600:]}")
    said = skill_as("general", "advisor", "plan", do="show", view="era")
    rid = rid_in(said)
    cards = [b for b in blocks(result_of(rid)) if b.get("type") == "plan-card"]
    must(cards and cards[0]["label"] == "Era · The sample build years" and cards[0]["href"] == "/d/general/era" and cards[0].get("page"),
         f"show view era isn't an era card with its page: {cards}")
    must('<iframe class="v-pl-frame" src="/d/general/era?embed=1"' in page(f"/d/general/run/{rid}/charts"), "the chat doesn't show the era page in its frame")
    em = unescape(page("/d/general/era?embed=1"))
    must("The sample build years" in em and "This era" not in em and 'value="/d/general/era?embed=1"' in em, "the era in a frame has the page header, or a change would leave the frame")
    back = press("/d/general/plan", back="/d/general/era?embed=1", do="era", id=e["id"], focus="Build the base, together")
    must(back.startswith("/d/general/era?said=") and back.endswith("&embed=1"), f"a change in the frame left it: {back}")
    rid2, _ = session("general", "advisor", [], "Sample era chat")
    sid = get_run(rid2)["input"]["session"]
    bad = agent_tool("general", "advisor", "offer_save", {"items": [{"domain": "general", "section": "goals", "title": "Sample black belt",
                                                                     "text": "A black belt one day", "frame": "aspirations", "done": "black belt"}]}, session=sid)
    must("done is only for a big goal" in bad, f"done on an aspiration wasn't refused: {bad[:200]}")
    said = agent_tool("general", "advisor", "offer_save", {"items": [{"domain": "gauchat-finances", "section": "goals", "title": "Goal: Sample house paid off",
                                                                      "text": "No mortgage while we're young", "frame": "goals", "done": "house paid off"}]}, session=sid)
    oid = re.search(r"offer ([0-9a-f]{8})", said).group(1)
    tray = json.loads(page(f"/d/general/chat/{rid2}/save/{oid}"))["items"][0]
    must(tray["frame"] == "goals" and tray["done"] == "house paid off", f"the tray line doesn't carry done looks like: {tray}")
    js = page(f"/d/general/chat/{rid2}")
    must("v-save-done" in js and "Done looks like" in js and "body.append('done'" in js, "the tray doesn't show done looks like, or it can't be edited")
    press(f"/d/general/chat/{rid2}/save/{oid}?i=0&choice=ok", done="house paid off by 30", what="No mortgage while we're young", domain="gauchat-finances", section="goals")
    row = memory_row("gauchat-finances", "Goal: Sample house paid off")
    must(row["extra"].get("frame") == "goals" and row["extra"].get("gist") == "house paid off by 30", f"the big goal wasn't saved with its edited done looks like: {row}")
    must("Sample house paid off</b><div>house paid off by 30</div>" in unescape(page("/d/general/era")), "the new big goal isn't on the era page with its done looks like")
    must(not [f for f in failures("general") if f["part"] in ("plan", "advisor")], "plan or advisor fails a check")
    look("advisor's era card in a chat, and a big goal in the Save tray with done looks like", f"/d/general/chat/{rid2}")
    return "plan's lines: era, limit, big goal by key; the era card in the chat, its frame kept; a big goal saved from the tray with its done looks like", f"/d/general/chat/{rid2}"


def offers_in(rid: int) -> list[dict]:
    """The Save trays an agent offered in a chat, as the chat draws them (offers.view)."""
    from hq import offers
    from hq.record import get_run
    sid = get_run(rid)["input"]["session"]
    out = []
    for f in sorted(offers.DIR.glob("*.json")) if offers.DIR.exists() else []:
        o = json.loads(f.read_text(encoding="utf-8"))
        if o.get("session") == sid:
            out.append(offers.view(o | {"id": f.stem}))
    return out


def t135():
    """A big goal through advisor, for real (step 12d-5b-4, owner 2026-11-24; AI, --ai, on sonnet or HQ_T88_MODEL): told
    *a new big goal: our house paid off by 30*, advisor offers one Save tray line as a big goal (frame goals) in
    gauchat-finances with that done looks like, and saves nothing itself; told *and a black belt one day*, it isn't a big goal."""
    rid = int(re.search(r"/chat/(\d+)", press("/d/general/agent/advisor/session")).group(1))
    press(f"/d/general/chat/{rid}/model?model={os.environ.get('HQ_T88_MODEL', 'sonnet')}")
    before = len(memory_rows("gauchat-finances"))
    chat_turn(rid, "A new big goal for this era: our house paid off by the time I'm 30.")
    trays = offers_in(rid)
    lines = [x for t in trays for x in t["items"] if not x.get("type")]
    must(len(lines) == 1 and lines[0]["frame"] == "goals" and lines[0]["domain"] == "gauchat-finances" and re.search(r"paid|mortgage|\$0|30", lines[0]["done"].lower()),
         f"advisor didn't offer one big goal in gauchat-finances with its done looks like: {lines}")
    must(len(memory_rows("gauchat-finances")) == before, "advisor saved it itself, without the tray")
    chat_turn(rid, "And a black belt one day.")
    lines = [x for t in offers_in(rid) for x in t["items"] if not x.get("type")]
    must(not any(x["frame"] == "goals" and "belt" in (x["what"] or "").lower() for x in lines), f"the black belt went in as a big goal: {lines}")
    return f"one tray line: {lines[0]['where']} · big goal · done {lines[0]['done']}; the black belt wasn't a big goal", f"/d/general/chat/{rid}"


def t136():
    """A restart cuts off an ask (owner, 2026-11-24: at 12:51 three drafts were left in Ready for you with no card in any
    chat, and asking again made copies; no AI): the ask ends stopped, saying ask again, and so do the drafts its agent
    made while it answered, with nothing written; a run that has nothing to do with it still waits where it was."""
    import uuid
    from hq.changecard import changes_in_ask
    from hq.record import add_current, reserve_id
    other = run_id(press("/d/testbed/workflow/note-flow/start", text="Not part of the ask"))
    at(other, "waiting", "check")
    since = time.time()
    ask = reserve_id()
    add_current(id=ask, domain="hq", kind="ask", what="builder", title="general/advisor asked: sample trash reminder",
                started_by="agent:general/advisor", input={"question": "Sample: add a trash reminder"}, state="running", started=since)
    f = folder_of("general") / ".claude" / "skills" / "remind" / "SKILL.md"
    before = f.read_text(encoding="utf-8")
    line = '{ schedule: { every: Thursday, at: "19:00", show: ready, input: { text: "Sample trash" } } }'
    after = re.sub(r"started_by: \[(.*)\]\n", lambda m: f"started_by: [{m.group(1)}, {line}]\n", before, count=1)
    agent_tool("hq", "builder", "run_skill", {"skill": "change-part", "inputs": {
        "change": "Sample: add the trash reminder", "draft": "=== general/.claude/skills/remind/SKILL.md\n" + after}}, str(uuid.uuid4()))
    made = changes_in_ask("hq", "builder", since)
    must(len(made) == 1, f"builder's draft wasn't found as the ask's: {made}")
    at(made[0], "waiting", "small-change")
    restart_hq()
    a, d = done(ask, 20), done(made[0], 20)
    must(a["state"] == "stopped" and "ask again" in a["outcome"], f"the cut-off ask: {a['state']} {a['outcome']}")
    must(d["state"] == "stopped" and f"run #{ask}" in d["outcome"] and "never reached your chat" in d["outcome"] and "nothing was written" in d["outcome"],
         f"the ask's draft wasn't stopped with it: {d['state']} {d['outcome']}")
    must(f.read_text(encoding="utf-8") == before, "the draft was written")
    must(f"/d/hq/run/{made[0]}" not in page("/"), "the draft still waits in Ready for you")
    at(other, "waiting", "check", 20)
    press(f"/d/testbed/run/{other}/decide", choice="ok", comment="")
    done(other)
    look("History: the cut-off ask and its draft, both stopped", f"/d/hq/run/{made[0]}")
    return f"restart: ask #{ask} stopped (ask again), its draft #{made[0]} stopped with nothing written; note-flow #{other} still waited", f"/d/hq/run/{made[0]}"


def t139():
    """Every change an ask sent is its own card (owner, 2026-11-24: an ask that made three changes showed a card for the
    last only, so the other two waited in Ready for you; no AI): builder drafts two in one ask; advisor is told about
    both, the chat's step carries both, each is a card waiting in advisor's chat, and No on each clears Ready for you."""
    import uuid
    from hq.changecard import changes_in_ask
    from hq.chat import outcome
    from hq.mcp import change_cards
    rid, _ = session("general", "advisor", [], "Two changes in one ask")
    pm, since = str(uuid.uuid4()), time.time()
    f = folder_of("general") / ".claude" / "skills" / "remind" / "SKILL.md"
    before = f.read_text(encoding="utf-8")
    for n, what in enumerate(("Sample trash", "Sample coop hay")):
        line = '{ schedule: { every: Thursday, at: "19:0' + str(n) + '", show: ready, input: { text: "' + what + '" } } }'
        after = re.sub(r"started_by: \[(.*)\]\n", lambda m: f"started_by: [{m.group(1)}, {line}]\n", before, count=1)
        agent_tool("hq", "builder", "run_skill", {"skill": "change-part", "inputs": {
            "change": f"Sample: add {what}", "draft": "=== general/.claude/skills/remind/SKILL.md\n" + after}}, pm)
    made = changes_in_ask("hq", "builder", since)
    must(len(made) == 2, f"builder's two drafts weren't both found as the ask's: {made}")
    told = change_cards(made)
    must(all(f"#{m}" in told for m in made) and "one each" in told, f"advisor isn't told about both changes: {told}")
    must(change_cards(made[:1]) == f"its change is a card in this chat (run #{made[0]})", "one change isn't said as before")
    shown = outcome({"content": f"builder answered (run #{since:.0f}, in hq's History); {told} for the person's OK.\n\nSent both"})
    must(shown.get("changes") == made and shown.get("change") == made[-1], f"the chat's step doesn't carry both changes: {shown}")
    must("(e.changes || (e.change ? [e.change] : [])).forEach((run) => changeCard(b, run))" in page(f"/d/general/chat/{rid}"),
         "the chat doesn't draw a card for each change")
    for m in made:
        card = json.loads(page(f"/d/general/chat/{rid}/change/{m}"))
        must(card["card"] and card["state"] == "waiting", f"change #{m} isn't a card waiting in advisor's chat: {card}")
        press(f"/d/general/chat/{rid}/change/{m}?choice=no", comment="")
    must(not any(f"/d/hq/run/{m}" in page("/") for m in made) and f.read_text(encoding="utf-8") == before, "a No'd change still waits, or was written")
    return f"one ask, changes #{made[0]} and #{made[1]}: advisor told both, the chat's step carries both, each its own card; No on each cleared them", f"/d/general/chat/{rid}"


def t122():
    """Suzy's week, a block (owner, 2026-11-23: a part of the week plan, not tied to it, on its own page too): her seven
    days, morning and afternoon from the same dropdown; Plan with AI suggests for the empty ones (General's suggest skill,
    AI: T123 in --all), her rules checked by a script (no AI): on her list, today to Saturday, an empty slot, never the same
    that day or the day before or after, nothing more than twice; Keep all saves only the ones that keep them; Edit her
    list; her rules shown."""
    from datetime import date, timedelta
    from html import unescape
    from hq.plan import read_all, suzy_check, suzy_context, suzy_list, week_of
    today = date.today()
    sun = week_of(today)
    days = [(sun + timedelta(days=k)) for k in range(7)]
    left = [d for d in days if d >= today]
    go = lambda **form: urllib.parse.unquote(press("/d/general/plan", back="/d/general/today", **form))
    cal0 = folder_of("general") / "data" / "calendar.json"  # an empty calendar first; the calendar part below adds its own
    cal0.parent.mkdir(parents=True, exist_ok=True)
    cal0.write_text("[]", encoding="utf-8")
    time.sleep(1.1)
    for d in days:  # a clean week (the brief's and week plan's tests picked some)
        for slot in ("morning", "afternoon"):
            go(do="suzy", day=d.isoformat(), slot=slot, title="")
    go(do="suzy", day=left[0].isoformat(), slot="morning", title="Park and playground")
    p = lambda d, slot, t: {"day": d.isoformat(), "slot": slot, "title": t}
    A, B, C = [o["title"] for o in suzy_list(today) if o["title"] != "Park and playground"][:3]  # her list as T117 left it
    picks = [p(left[0], "afternoon", B), p(left[0], "morning", C)]
    if len(left) > 1:
        picks += [p(left[1], "morning", "Park and playground")]
    if len(left) > 2:
        picks += [p(left[2], "morning", B), p(left[2], "afternoon", B)]
    picks += [p(today - timedelta(days=1) if today > sun else sun - timedelta(days=1), "morning", "Grocery run together"), p(today, "afternoon", "Nap in a hammock")]
    kept, broken = suzy_check(picks)
    why = {(x["day"], x["slot"], x["title"]): x["why"] for x in broken}
    must(kept[0] == picks[0], f"a good pick was left out: {kept} {broken}")
    must(why.get((left[0].isoformat(), "morning", C)) == "that slot isn't empty", f"a pick over ours: {broken}")
    if len(left) > 1:
        must(why.get((left[1].isoformat(), "morning", "Park and playground")) == "two days running", f"two days running: {broken}")
    if len(left) > 2:
        must(why.get((left[2].isoformat(), "afternoon", B)) in ("two days running", "more than twice in the week"), f"twice in a day: {broken}")
    must(any(x["why"] == "not a day from today to Saturday" for x in broken) and any(x["why"] == "not on her list" for x in broken), f"a past day or a made-up one: {broken}")
    ctx = suzy_context(today, "Grandma's away Thursday")
    must("Her list (use these titles exactly):" in ctx and "Empty, to suggest for (only these):" in ctx and "Grandma's away Thursday" in ctx
         and f"{left[0]} morning" not in ctx.split("Empty, to suggest for")[1].split("Her rules")[0], f"the context: {ctx[:500]}")
    r = json.loads(press("/suzy/week/keep", day=sun.isoformat(), picks=json.dumps(picks)))
    must(r["kept"] == len(kept) and len(r["broken"]) == len(broken) and r["said"].startswith(f"Kept {len(kept)} pick"), f"Keep all: {r}")
    saved = read_all().get("suzy", {})
    must(all(saved.get(x["day"], {}).get(x["slot"]) == x["title"] for x in kept) and saved[left[0].isoformat()]["morning"] == "Park and playground", "Keep all saved the wrong ones")
    for path in (f"/suzy/week?day={today}", f"/week?day={today}&embed=1"):  # /week alone goes to Today, which has her week only on Sundays
        html = unescape(page(path))
        must('data-k="suzyweek"' in html and html.count('class="v-sz-row v-sw-cell') == 14 and "Plan with AI" in html and 'href="/today/suzy">Edit her list' in html
             and "Her rules: not two days running" in html and "Fill the empty ones" not in html, f"the block on {path}")
    must("Plan her week" not in unescape(page("/today/blocks")), "Suzy's block still has Plan her week (owner, 2026-11-24: gone; her week is on the same page)")
    js = page("/static/brief.js")
    must("day: row.dataset.day || brDay" in js and '"/suzy/week/suggest"' in js and '"/suzy/week/keep"' in js and "swShow();" in js, "the block's script")
    try:
        press("/suzy/week/keep", day=sun.isoformat(), picks="nope")
        must(False, "Keep all took no list")
    except urllib.error.HTTPError as e:
        must(e.code == 400, f"a bad Keep all: {e.code}")
    # the calendar in her week (owner, 2026-11-23: not on her list): a timed event takes its slot, a trip the whole day, any
    # other all-day one is a note; the dropdown has the day's calendar first; Plan with AI leaves what it takes alone
    from hq.plan import suzy_cal_week, suzy_view, suzy_week_view
    go(do="suzy", day=today.isoformat(), slot="afternoon", title="")
    cal = folder_of("general") / "data" / "calendar.json"
    cal.parent.mkdir(parents=True, exist_ok=True)
    ev = [{"id": 901, "date": today.isoformat(), "time": "16:30", "title": "Sample doctor", "note": "", "removed": False, "every": "", "count": False},
          {"id": 902, "date": today.isoformat(), "time": "", "title": "Sample family here", "note": "", "removed": False, "every": "", "count": False}]
    if len(left) > 1:
        ev.append({"id": 903, "date": left[1].isoformat(), "time": "", "title": "Sample lake trip", "note": "", "removed": False, "every": "", "count": False})
    old = json.loads(cal.read_text(encoding="utf-8")) if cal.exists() else []
    cal.write_text(json.dumps([r for r in old if r.get("date") not in {e["date"] for e in ev}] + ev), encoding="utf-8")
    time.sleep(1.1)  # HQ keeps what it read for a second
    cw = suzy_cal_week(sun)[today.isoformat()]
    must(cw["taken"].get("afternoon") == "Sample doctor 16:30" and not cw["taken"].get("morning") and cw["notes"] == ["Sample family here"], f"today's calendar: {cw}")
    if len(left) > 1:
        tw = suzy_cal_week(sun)[left[1].isoformat()]
        must(tw["away"] == "Sample lake trip" and tw["taken"] == {"morning": "Sample lake trip", "afternoon": "Sample lake trip"}, f"a trip day: {tw}")
    _, br = suzy_check([p(today, "afternoon", A)])
    must(br and br[0]["why"] == "the calendar has it", f"a suggestion over the calendar: {br}")
    g = suzy_view(today, sun)["parts"][0]["groups"][0]
    must(g["name"] == "From the calendar" and "Sample doctor 16:30" in [o["title"] for o in g["opts"]], f"the dropdown's calendar group: {g}")
    ctx = suzy_context(today)
    must("the calendar: Sample doctor 16:30" in ctx and "all day: Sample family here" in ctx and f"{today} afternoon" not in ctx.split("Empty, to suggest for")[1], "the AI's context and the calendar")
    sw = suzy_week_view(today)
    must(next(x for x in sw["days"] if x["date"] == today.isoformat())["parts"][1]["cal"] == "Sample doctor 16:30", "the block's calendar slot")
    html = unescape(page(f"/week?day={today}&embed=1"))
    must('data-title="Sample family here"' in html and "v-sw-note" not in html and "v-sw-cal" in html and "Sample doctor 16:30" in html,
         "the block doesn't show the calendar, or still has notes under the dates (owner, 2026-11-23: in the dropdown instead)")
    # None at the top of the dropdown (owner, 2026-11-23: a pick can be undone, a calendar slot left free)
    must('<div class="v-sz-dd" role="listbox" hidden><div class="v-sz-o v-sz-clear" role="option" onclick="szPick(this)" data-title="-"><span>None</span>' in html,
         "a calendar slot's dropdown has no None at the top")
    css = page("/static/hq.css")  # the whole list shows (owner, 2026-11-29: it cut off the last few)
    must("max-height:min(70vh,640px)" in css and ".v-dy-sec.hq-op{overflow:visible}" in css and ".v-sw-grid>:nth-child(8n) .v-sz-dd" in css,
         "Suzy's dropdown is still short, cut off by its section, or Fri and Sat open off the page")
    go(do="suzy", day=today.isoformat(), slot="afternoon", title="-")
    time.sleep(1.1)
    part = next(x for x in suzy_week_view(today)["days"] if x["date"] == today.isoformat())["parts"][1]
    must(part["free"] and not part["cal"] and part["plan"] is None, f"None on the doctor's slot: {part}")
    _, br = suzy_check([p(today, "afternoon", A)])
    must(br and br[0]["why"] == "that slot isn't empty", f"Plan with AI could fill a slot we left free: {br}")
    html = unescape(page(f"/week?day={today}&embed=1"))
    must('v-sz-free">None' in html and "Suzy: -" not in html, "a free slot doesn't show None, or shows in Today")
    js = page("/static/brief.js")
    must('if (t && t !== "-")' in js, "the script shows a free slot as -")
    look("Suzy's week in the week plan: seven days, the calendar in it, None, Plan with AI, Edit her list, her rules", f"/week?day={today}")
    return (f"Suzy's week: her rules (no AI) kept {len(kept)}, left out {len(broken)} (over ours, two days running, past, not on her list); "
            "Keep all saved only those; the block in the week plan and on its own page; the calendar: a doctor's slot, a trip day, a note, "
            "the dropdown's calendar group"), f"/week?day={today}"


def t124():
    """The Calendar block and events over several days (owner, 2026-11-23: family here a few days; no AI): an event with
    `until` is on each day to its last; the Calendar block at the bottom of the week plan and the brief shows the week's
    seven days, each day's events and its sprint to-dos in grey, an event over several days one bar across them; Suzy's
    dropdown has every event covering the day."""
    from datetime import date, timedelta
    from html import unescape
    from hq.plan import cal_week_view, calendar_items, suzy_view, week_of
    today = date.today()
    sun = week_of(today)
    a, b = sun + timedelta(days=3), sun + timedelta(days=6)
    cal = folder_of("general") / "data" / "calendar.json"
    cal.parent.mkdir(parents=True, exist_ok=True)
    cal.write_text(json.dumps([
        {"id": 950, "date": a.isoformat(), "time": "", "title": "Sample family here", "note": "", "removed": False, "every": "", "count": False, "until": b.isoformat()},
        {"id": 951, "date": (sun + timedelta(days=1)).isoformat(), "time": "10:00", "title": "Sample doctor", "note": "", "removed": False, "every": "", "count": False},
        {"id": 952, "date": (sun - timedelta(days=2)).isoformat(), "time": "", "title": "Sample lake trip", "note": "", "removed": False, "every": "", "count": False,
         "until": (sun + timedelta(days=1)).isoformat()}]), encoding="utf-8")
    time.sleep(1.1)
    ci = calendar_items(sun, sun + timedelta(days=6))
    on = sorted(d for d, evs in ci.items() if any(e["title"] == "Sample family here" for e in evs))
    must(on == [(a + timedelta(days=k)).isoformat() for k in range(4)], f"an event over several days: {on}")
    v = cal_week_view(sun)
    bars = {x["title"]: (x["col"], x["span"]) for x in v["bars"]}
    must(bars.get("Sample family here") == (5, 4) and bars.get("Sample lake trip") == (2, 2), f"the bars (one started last week): {v['bars']}")
    mon = v["days"][1]["evs"]
    must([(e["time"], e["title"], e["kind"]) for e in mon if e["kind"] == "cal"] == [("10:00", "Sample doctor", "cal")], f"Monday's events: {mon}")
    must(not any(e["title"] == "Sample family here" for d in v["days"] for e in d["evs"]), "a bar's event is in the days too")
    sat = [o["title"] for o in suzy_view(b, sun)["parts"][0]["groups"][0]["opts"]]
    must("Sample family here" in sat, f"Saturday's dropdown doesn't have the visit: {sat}")
    wk = unescape(page(f"/week?day={today}&embed=1"))  # /week itself opens Today (2026-11-24); the week's card in its chat still draws it
    from hq.plan import sprint_of, sprint_start
    cw = wk[wk.find('class="hq v-pl v-br v-cw" data-k="week"'):]  # the Calendar block: the week's card draws its one week
    bars = 2  # the visit and the lake trip (the sprint's two weeks, with a 3rd bar in its 2nd week, were Today's Calendar section, gone since #50)
    must(wk.index('data-k="today"') < wk.index('class="hq v-pl v-br v-cw" data-k="week"') and cw.count('class="v-cw-bar"') == bars and "Sample family here" in cw,
         f"the week plan has no Calendar block at the bottom: bars {cw.count('class=\"v-cw-bar\"')} of {bars}, today at {wk.find('data-k=\"today\"')}, calendar at {wk.find('class=\"hq v-pl v-br v-cw\" data-k=\"week\"')}")
    # since 2026-12-13 (work item #50, the approved Today remake): no Calendar section (nor This week) on Today; each day's
    # events are in that day's list in Days, an event over several days on each of its days
    br = unescape(page("/today/blocks"))
    for k in range(4):
        dl = unescape(page(f"/today/day?day={a + timedelta(days=k)}"))
        dl = dl[dl.index('id="br-todo"'):dl.index('onsubmit="return brAdd(this)"')]
        must("Sample family here" in dl, f"the visit isn't in the list of {a + timedelta(days=k)} in Days")
    look("The Calendar block at the bottom of the week's card: Monday's doctor, the family's bar Wed–Sat", f"/week?day={today}&embed=1")
    return ("an event over several days on each day; the Calendar block (bars, each day's events) at the bottom of the week's card; "
            "on Today in each day's list in Days; Saturday's Suzy dropdown has the visit"), f"/today?day={a}"


def t125():
    """A to-do Suzy does with us (owner, 2026-11-23; no AI): her dropdown has the day's to-dos (our list and the sprint
    to-dos set for it); picked, Today has one row for it, at her time, *with Suzy*, not a second *Suzy:* row."""
    from datetime import date
    from html import unescape
    from hq.plan import brief_view, suzy_view, week_of
    today = date.today()
    go = lambda **form: urllib.parse.unquote(press("/d/general/plan", back="/d/general/today", **form))
    go(do="item", title="Sample grocery run for the soup", day=today.isoformat())
    time.sleep(1.1)
    g = {x["name"]: [o["title"] for o in x["opts"]] for x in suzy_view(today, week_of(today))["parts"][0]["groups"]}
    must("Sample grocery run for the soup" in g.get("From the day's to-dos", []), f"her dropdown has no day's to-dos: {list(g)}")
    go(do="suzy", day=today.isoformat(), slot="morning", title="Sample grocery run for the soup")
    time.sleep(1.1)
    rows = [c for c in brief_view(today)["check"] if "Sample grocery run for the soup" in c["title"]]
    must(len(rows) == 1 and rows[0]["kind"] == "item" and rows[0]["time"] == "09:00" and rows[0].get("suzy") == "morning", f"Today's rows for it: {rows}")
    html = unescape(page("/today/blocks"))
    must('class="v-br-tx" style="flex:1">Suzy: Sample grocery run for the soup' not in html and 'title="Suzy\'s morning">with Suzy' in html,
         "Today shows it twice, or not with Suzy")  # a row, not the Days section's line that names her pick (2026-11-24)
    go(do="suzy", day=today.isoformat(), slot="morning", title="")
    look("Today: the grocery run at 9:00, with Suzy", "/today")
    return "Suzy's dropdown has the day's to-dos; the grocery run picked for her morning is one row at 9:00, with Suzy", "/today"


def t123():
    """Plan with AI on Suzy's week (owner, 2026-11-23; AI, --all): General's suggest skill suggests for the empty ones, a
    script checks each against her rules; nothing is saved; a run in History, Started by You."""
    from datetime import date
    from hq.plan import read_all, suzy_check, week_of
    sun = week_of(date.today())
    before = json.dumps(read_all().get("suzy", {}), sort_keys=True)
    r = json.loads(press("/suzy/week/suggest", day=sun.isoformat(), ask="Grandma's away this week"))
    items = r.get("items") or []
    must(items and r.get("run"), f"no suggestions: {r}")
    kept, broken = suzy_check(items)
    must(not broken and all(x.get("why") for x in items), f"a suggestion breaks her rules or has no why: {broken}")
    must(all(x["title"] != "Grandma's house" for x in items), f"it suggested Grandma's: {items}")
    must(json.dumps(read_all().get("suzy", {}), sort_keys=True) == before, "Plan with AI saved something")
    return f"Plan with AI: {len(items)} suggestions, every one keeps her rules, each with why; nothing saved", "/suzy/week"


def t137():
    """Repeating events R1 (owner, 2026-11-24: *trash days are Thursdays*; no AI): the calendar takes every week and every
    N weeks on its days; adding one says how it repeats and the next three; each shows on its days only, in the calendar,
    in HQ's plan (Today, the week) and never as a bar; changing its days moves every one; a day that isn't one is refused;
    removed, it's gone; nothing waits in Ready for you."""
    from datetime import date, timedelta
    from hq.plan import brief_view, cal_week_view, calendar_items
    from hq.record import current_runs
    today = date.today()
    thu = today + timedelta(days=(3 - today.weekday()) % 7 or 7)  # the next Thursday
    tue = today + timedelta(days=(1 - today.weekday()) % 7 or 7)
    said = skill_as("general", "advisor", "calendar", do="add", title="Sample trash day", date=thu.isoformat(), every="week", days="Thu")
    want = ", ".join(f"{thu + timedelta(weeks=k):%a %m-%d}" for k in range(3))
    must(f"Sample trash day · every Thu · next {want}" in said, f"adding a weekly one doesn't say how it repeats and the next three: {said[:300]}")
    trash = int(re.search(r"#(\d+) ", said).group(1))
    said = skill_as("general", "advisor", "calendar", do="add", title="Sample recycling", date=tue.isoformat(), every="week", days="tuesday", each=2)
    want = ", ".join(f"{tue + timedelta(weeks=2 * k):%a %m-%d}" for k in range(3))
    must(f"every 2 weeks, Tue · next {want}" in said, f"every other week: {said[:300]}")
    said = skill_as("general", "advisor", "calendar", do="add", title="Sample gym", date=today.isoformat(), every="week", days="Mon and Thu")
    must("every Mon and Thu" in said, f"two days: {said[:300]}")
    gym = int(re.search(r"#(\d+) ", said).group(1))
    bad = skill_as("general", "advisor", "calendar", do="add", title="Sample nope", date=today.isoformat(), every="week", days="Funday")
    must("isn't a day" in bad, f"a day that isn't one went in: {bad[:200]}")
    bad = skill_as("general", "advisor", "calendar", do="add", title="Sample nope", date=today.isoformat(), every="week", each=0)
    must("number of weeks" in bad, f"every 0 weeks went in: {bad[:200]}")
    cal = calendar_items(today, today + timedelta(days=41))
    on = lambda title: sorted(d for d, es in cal.items() for e in es if e["title"] == title)
    must(on("Sample trash day") == [(thu + timedelta(weeks=k)).isoformat() for k in range(6) if thu + timedelta(weeks=k) <= today + timedelta(days=41)],
         f"the trash day isn't on every Thursday, once each: {on('Sample trash day')}")
    must(on("Sample recycling") == [(tue + timedelta(weeks=2 * k)).isoformat() for k in range(3) if tue + timedelta(weeks=2 * k) <= today + timedelta(days=41)],
         f"recycling isn't every other Tuesday: {on('Sample recycling')}")
    must(all(date.fromisoformat(d).weekday() in (0, 3) for d in on("Sample gym")) and len(on("Sample gym")) >= 10, f"the gym's days: {on('Sample gym')}")
    sun = thu - timedelta(days=4)
    wk = cal_week_view(sun, today)
    must(not any(b["title"] in ("Sample trash day", "Sample recycling", "Sample gym") for b in wk["bars"]), f"a weekly event drew as a bar across the week: {wk['bars']}")
    must([e["title"] for d in wk["days"] if d["date"] == thu.isoformat() for e in d["evs"]].count("Sample trash day") == 1, "the week doesn't show the trash day on Thursday, once")
    must("Sample trash day" in [c["title"] for c in brief_view(thu)["check"]], "Today doesn't have the trash day on a Thursday")
    said = skill_as("general", "advisor", "calendar", do="change", id=trash, days="Wed")
    must("every Wed" in said, f"changing its days: {said[:200]}")
    cal = calendar_items(today, today + timedelta(days=41))
    days = sorted(d for d, es in cal.items() for e in es if e["title"] == "Sample trash day")
    must(days and all(date.fromisoformat(d).weekday() == 2 for d in days), f"changing its days didn't move every one: {days}")
    skill_as("general", "advisor", "calendar", do="remove", id=gym)
    cal = calendar_items(today, today + timedelta(days=41))
    must(not any(e["title"] == "Sample gym" for es in cal.values() for e in es), "a removed weekly event still shows")
    must(not [r for r in current_runs() if r["what"] == "calendar"], "a calendar run waits (repeating events aren't schedules)")
    must(not [f for f in failures("general") if f["part"] in ("calendar", "advisor")], "calendar or advisor fails a check")
    look("The calendar: a weekly trash day and every-other-week recycling", "/today")
    return "every Thu, every 2 weeks on Tue, Mon and Thu; next three said; on its days only (calendar, week, Today), never a bar; days changed; removed; nothing in Ready for you", "/today"


def t140():
    """Repeating events R2–R4 (owner, 2026-11-24; no AI): a weekday of the month (*the first Monday*, *the last Friday*;
    a fifth one refused), every N years (*every other October*), an end, a day skipped and brought back, one day changed
    alone (another day and time) with the rest as they were; each said in words with the next three, and the same days
    in HQ's plan views; days that aren't its own are refused."""
    from calendar import monthrange
    from datetime import date, timedelta
    from hq.plan import calendar_items, nth_weekday
    today = date.today()
    add = lambda **x: skill_as("general", "advisor", "calendar", do="add", **x)
    chg = lambda **x: skill_as("general", "advisor", "calendar", do="change", **x)
    idof = lambda said: int(re.search(r"#(\d+) ", said).group(1))
    def months(n):
        y, m, out = today.year, today.month, []
        for _ in range(n):
            out.append((y, m))
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        return out
    firsts = [d for d in (nth_weekday(y, m, "1", 0) for y, m in months(5)) if d >= today]
    lasts = [d for d in (nth_weekday(y, m, "last", 4) for y, m in months(5)) if d >= today]
    must(all(d.weekday() == 0 and d.day <= 7 for d in firsts) and all(d.weekday() == 4 and d.day > monthrange(d.year, d.month)[1] - 7 for d in lasts), "nth_weekday")
    said = add(title="Sample potluck", date=today.isoformat(), every="month", on="first Monday")
    must("every month, the first Mon · next " + ", ".join(f"{d:%a %m-%d}" for d in firsts[:3]) in said, f"the first Monday: {said[:300]}")
    said = add(title="Sample book club", date=today.isoformat(), every="month", on="last fri", time="7pm")
    must("every month, the last Fri · next " + ", ".join(f"{d:%a %m-%d}" for d in lasts[:3]) in said, f"the last Friday: {said[:300]}")
    bad = add(title="Sample nope", date=today.isoformat(), every="month", on="fifth Monday")
    must("weekday of the month" in bad, f"a fifth Monday went in: {bad[:200]}")
    said = add(title="Sample rent", date=today.replace(day=20).isoformat(), every="month")
    must("every month on the 20th" in said, f"a monthly date: {said[:200]}")
    oct15 = date(today.year if today < date(today.year, 10, 15) else today.year + 1, 10, 15)
    said = add(title="Sample car registration", date=oct15.isoformat(), every="year", each=2)
    want = ", ".join(f"{date(oct15.year + 2 * k, 10, 15):%a %m-%d-%Y}" for k in range(3) if oct15.year + 2 * k <= today.year + 5)
    must(f"every other year · next {want}" in said, f"every other October: {said[:300]}")
    cal = calendar_items(today, date(today.year + 5, 12, 31))
    on = lambda title: sorted(d for d, es in cal.items() for e in es if e["title"] == title)
    must(on("Sample car registration") == [date(oct15.year + 2 * k, 10, 15).isoformat() for k in range(3) if oct15.year + 2 * k <= today.year + 5],
         f"HQ's plan doesn't have every other October: {on('Sample car registration')}")
    must([d for d in on("Sample potluck") if d <= firsts[-1].isoformat()] == [d.isoformat() for d in firsts], f"HQ's plan doesn't have the first Mondays: {on('Sample potluck')}")
    must(all(e["time"] == "19:00" for es in cal.values() for e in es if e["title"] == "Sample book club"), "the book club lost its time")
    thu = today + timedelta(days=(3 - today.weekday()) % 7 or 7)
    said = add(title="Sample trash", date=thu.isoformat(), every="week", days="Thu", ends=(thu + timedelta(weeks=4)).isoformat())
    trash = idof(said)
    must(f"until {thu + timedelta(weeks=4):%a %m-%d-%Y}" in said, f"its end isn't said: {said[:300]}")
    wk = lambda k: (thu + timedelta(weeks=k)).isoformat()
    said = chg(id=trash, skip=wk(1))
    must(f"Skipped {thu + timedelta(weeks=1):%a %m-%d}" in said, f"skip one: {said[:300]}")
    bad = chg(id=trash, skip=(thu + timedelta(days=1)).isoformat())
    must("isn't one of its days" in bad, f"skipping a day that isn't its own went in: {bad[:200]}")
    said = chg(id=trash, one=wk(2), date=(thu + timedelta(weeks=2, days=1)).isoformat(), time="7am")
    must("the rest as they were" in said, f"change one: {said[:300]}")
    cal = calendar_items(today, thu + timedelta(weeks=8))
    got = sorted((d, e["time"]) for d, es in cal.items() for e in es if e["title"] == "Sample trash")
    must(got == [(wk(0), ""), ((thu + timedelta(weeks=2, days=1)).isoformat(), "07:00"), (wk(3), ""), (wk(4), "")],
         f"the end, the skip or the changed day aren't right in HQ's plan: {got}")
    chg(id=trash, unskip=wk(1))
    cal = calendar_items(today, thu + timedelta(weeks=8))
    must(wk(1) in [d for d, es in cal.items() for e in es if e["title"] == "Sample trash"], "a skipped day didn't come back")
    shown = skill_as("general", "advisor", "calendar", do="show", **{"from": thu.isoformat()})
    must(f"#{trash} {thu + timedelta(weeks=2, days=1):%a %m-%d} 7:00 am Sample trash" in result_of(rid_in(shown)), "the calendar's own lines don't show the changed day")
    said = chg(id=trash, ends="-")
    must("until" not in said.split("·")[1], f"ends - didn't take its end off: {said[:200]}")
    must(not [f for f in failures("general") if f["part"] == "calendar"], "calendar fails a check")
    look("The calendar: first Monday, last Friday, every other October, trash with an end, a skip and a changed day", "/today")
    return "first Monday, last Friday (a fifth refused), on the 20th, every other October; an end, a skip and back, one day moved to Friday 7am; HQ's plan the same", "/today"


def t141():
    """Teach HQ 1a, as 2b changed it (owner, 2026-11-25; no AI): hq's teach skill draws the card *Teach HQ about sample
    sauna?* (Not now · Just save it · Start, each sending its words; *reads the folder* only with one) and the three-step
    strip (done with what it came to, now, next; *2 of 4* before 2b, *2 of 3* before 2026-11-27, now *2 of 2*); after Start there's no card for the
    home: it's the Save tray's setup, a new domain with a Reads folder (a missing one, a relative path, your home folder
    and a domain's own folder refused; edit changes it), made only on Set it up, its lines waiting till then; it becomes
    the domain's read-only source project, advisor gets read on it; the hook lets advisor read and search there, never
    write, and no other agent reads it."""
    from jinja2 import Environment, FileSystemLoader
    from hq.access import HOME_DIR
    from hq.blockfmt import add_to
    from hq.record import get_run
    env = Environment(loader=FileSystemLoader(ROOT / "hq" / "templates"), autoescape=True)
    add_to(env)
    draw = lambda b: env.get_template("block.html").render(b=b)
    teach = lambda **x: blocks(result_of(rid_in(skill_as("general", "advisor", "hq/teach", **x))))[0]
    proj = Path(tempfile.mkdtemp(prefix="hq-t141-sauna-"))
    (proj / "plan.md").write_text("Sample sauna: frame done, stove not picked\n", encoding="utf-8")
    other = Path(tempfile.mkdtemp(prefix="hq-t141-other-"))
    (other / "notes.md").write_text("Sample notes\n", encoding="utf-8")
    try:
        b = teach(project="sample sauna", reads=proj.as_posix())
        html = draw(b)
        for want in ("Teach HQ about sample sauna?", "It reads the folder, asks how you see it, and remembers what you OK.",
                     'data-say="Not now"', 'data-say="Just save it"', 'data-say="Start teaching HQ about sample sauna"', proj.as_posix()):
            must(want in html, f"the Teach HQ card has no {want!r}: {html[:600]}")
        html = draw(teach(project="Sam"))
        must("Teach HQ about Sam?" in html and "reads the folder" not in html and "This sounds like it could grow." in html,
             f"with no folder the card still says it reads one: {html[:400]}")
        html = draw(teach(project="sample sauna", step="save", done='{"where": "new domain", "know": "3 answers"}'))  # an old where is dropped
        for want in ("Teaching HQ · sample sauna", "2 of 2", '<div class="hq-tc-s hq-tc-done"><b>Get to know it</b><span>✓ 3 answers</span></div>',
                     '<div class="hq-tc-s hq-tc-now"><b>Save</b><span>now</span></div>'):  # owner, 2026-11-27: no What it needs
            must(want in html, f"the strip has no {want!r}: {html[:800]}")
        must("What it needs" not in html, "the strip still has What it needs (owner, 2026-11-27: removed)")
        chat_js = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
        must("'[Teach HQ] Set up and saved. Recap it.'" in chat_js and "drawNeeds" not in chat_js, "after Save the chat doesn't ask advisor for a recap")
        must("teaching ends there" in (ROOT / ".claude" / "skills" / "teach" / "SKILL.md").read_text(encoding="utf-8"), "advisor's guide doesn't end teaching at Save")
        shown = page(f"/d/hq/run/{rid_in(skill_as('general', 'advisor', 'hq/teach', project='sample sauna'))}/charts")
        must("Teach HQ about sample sauna?" in shown and 'data-say="Start teaching HQ about sample sauna"' in shown,
             f"the chat doesn't draw the Teach HQ card under its step: {shown[:300]}")
        bad = skill_as("general", "advisor", "hq/teach", project="sample sauna", step="later")
        must("pick one of: offer, know" in bad, f"a step that isn't one went in: {bad[:200]}")
        must("Where it goes" not in html, f"the strip still has Where it goes: {html[:500]}")

        rid, _ = session("general", "advisor", [], "Teach HQ")
        sid = get_run(rid)["input"]["session"]
        new = lambda **a: agent_tool("general", "advisor", "offer_new", a, session=sid)
        save = lambda setup, **x: agent_tool("general", "advisor", "offer_save", {"setup": setup, "items": [
            {"domain": "sauna-shop", "section": "build", "title": "sample frame", "text": "sample frame done", "from": "plan.md"}]} | x, session=sid)
        base = dict(type="domain", name="sauna-shop", title="Sauna shop", card="sample sauna business", group="work",
                    sections=[{"name": "build", "card": "sample frame and stove"}, {"name": "costs", "card": "sample costs"}])
        said = new(**base, reads=other.as_posix())
        must("pressed Start on Teach HQ" in said and "offer " not in said, f"a Reads card went out before Start: {said[:200]}")
        must(said.startswith("Not yet:"), f"before Start, a Reads card is a next step, not an error: {said[:200]}")
        from hq.chat import outcome
        must(outcome({"content": said})["text"] == "Teach HQ asks you first", "the chat calls the card held for Start something else")
        bad = save(base | {"reads": other.as_posix()})
        must("setup is for Teach HQ's Save only" in bad, f"a setup went in before Start: {bad[:200]}")
        said_to_advisor(sid, "Start teaching HQ about sample sauna")
        said = new(**base, reads=other.as_posix())  # 2b (owner, 2026-11-25): no card before the research; the home comes at Save
        must(said.startswith("Not now: in Teach HQ the home") and "offer " not in said and outcome({"content": said})["text"] == "The home comes at Save",
             f"after Start, offer_new still made a card: {said[:200]}")
        for reads, why in (((proj / "nope").as_posix(), "there's no folder"), ("Documents/Sauna", "a full path"),
                           (HOME_DIR.as_posix(), "too big to read"), (folder_of("general").as_posix(), "own folder")):
            said = save(base | {"reads": reads})
            must(why in said, f"Reads {reads} wasn't refused ({why}): {said[:200]}")
        bad = save(base | {"reads": other.as_posix()}, items=[{"domain": "sauna-shop", "section": "roof", "title": "x", "text": "x", "from": "plan.md"}])
        must("will have the sections build, costs" in bad, f"a line for a section the new domain won't have went in: {bad[:200]}")
        said = save(base | {"reads": other.as_posix()})
        must("step 2 of Teach HQ" in said and "One button sets it all up" in said, f"offer_save doesn't tell advisor it's Save, made on its one button: {said[:300]}")
        oid = re.search(r"offer ([0-9a-f]{8})", said).group(1)
        must(outcome({"content": said}).get("offer") == oid, f"the chat wouldn't draw the tray under its step: {said[:200]}")
        v = json.loads(page(f"/d/general/chat/{rid}/save/{oid}"))
        x = v["items"][0]
        must(x["type"] == "domain" and x["reads"] == other.resolve().as_posix() and x["teach"] == "" and v["teach"]["plan"] == 0 and not v["teach"]["made"],
             f"the setup isn't the tray's first, unmade item: {str(v)[:400]}")
        must("sauna-shop" not in (ROOT / "domains.yaml").read_text(encoding="utf-8"), "sauna-shop was made before Set it up")
        try:
            bad = press(f"/d/general/chat/{rid}/save/{oid}?i=1&choice=ok")
        except urllib.error.HTTPError as e:
            bad = e.read().decode("utf-8")
        must("Set it up first" in bad, f"a line for the new domain was saved before Set it up: {bad[:200]}")
        html = page(f"/d/general/chat/{rid}")
        must("function saveSetup(" in html and "Set it up" in html and "v-new-reads" in html, "the chat page draws no What HQ will set up")
        try:
            bad = press(f"/d/general/chat/{rid}/save/{oid}?i=0&choice=ok", name="sauna-shop", card="sample sauna business",
                        group="work", sections="build: sample frame and stove", reads="Documents/Sauna")
        except urllib.error.HTTPError as e:
            bad = e.read().decode("utf-8")
        must("a full path" in bad, f"an edited Reads that isn't a folder went in: {bad[:200]}")
        made = json.loads(press(f"/d/general/chat/{rid}/save/{oid}?i=0&choice=ok", name="sauna-shop", card="sample sauna business",
                                group="work", sections="build: sample frame and stove\ncosts: sample costs", reads=proj.as_posix()))
        must(made["items"][0]["state"] == "saved" and made["teach"]["made"], f"Set it up didn't make it: {made['items'][0]}")
        line = json.loads(press(f"/d/general/chat/{rid}/save/{oid}?i=1&choice=ok"))["items"][1]
        must(line["state"] == "saved", f"after Set it up, the line for the new domain wasn't saved: {line}")
        src = (folder_of("sauna-shop") / "sources" / "project.md").read_text(encoding="utf-8")
        must(proj.resolve().as_posix() in src and "general/advisor: [read]" in src, f"the project source isn't the edited folder, read for advisor: {src}")
        must("sources: [memory, project]" in (folder_of("sauna-shop") / "domain.md").read_text(encoding="utf-8"), "domain.md doesn't list project")
        adv = (folder_of("general") / ".claude" / "agents" / "advisor.md").read_text(encoding="utf-8")
        must("sauna-shop/project: [read]" in adv, "advisor's data line has no read on sauna-shop/project")
        broken = failures()
        must(not broken, "checks fail after making sauna-shop: " + "; ".join(f"{b['rule']} {b['domain']}/{b['part']}: {b['what']}" for b in broken[:3]))
        f = str(proj / "plan.md")
        for tool, args, want in (("Read", {"file_path": f}, "allow"), ("Grep", {"pattern": "stove", "path": str(proj)}, "allow"),
                                 ("Write", {"file_path": f, "content": "x"}, "deny"), ("Edit", {"file_path": f, "old_string": "a", "new_string": "b"}, "deny"),
                                 ("Read", {"file_path": str(other / "notes.md")}, "deny")):
            h = hook("general", "advisor", tool, args)
            must(h["decision"] == want, f"advisor's {tool} on {args.get('file_path') or args.get('path')}: {h['decision']}, not {want} ({h['reason']})")
        h = hook("testbed", "helper", "Read", {"file_path": f})
        must(h["decision"] == "deny", "helper could read the project folder")
        must(not (proj / "plan.md").read_text(encoding="utf-8").endswith("x"), "the project folder changed")
    finally:
        shutil.rmtree(proj, ignore_errors=True)
        shutil.rmtree(other, ignore_errors=True)
    look("The chat: Save with What HQ will set up (sauna-shop, its Reads folder), then set up; its line saved", f"/d/general/chat/{rid}")
    return ("the Teach HQ card (Not now · Just save it · Start; reads the folder only with one) and the strip (✓ 3 answers, now, 2 of 2, no What it needs); Save ends with a recap; "
            "a Reads card and a setup refused before Start; after it no card, the home comes at Save; Reads refused when missing, relative, "
            "your home or a domain's folder; its line waits for Set it up; Set it up with an edited Reads made source project, "
            "advisor reads and searches it, can't write, helper can't read"), f"/d/general/chat/{rid}"


def said_to_advisor(sid: str, prompt: str) -> str:
    """Your message in advisor's chat, as Claude Code hands it to HQ's hook: what HQ tells advisor with it."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_"))}
    env |= {"CLAUDE_CODE_AGENT": "advisor", "CLAUDE_PROJECT_DIR": str(folder_of("general")), "PYTHONIOENCODING": "utf-8"}
    out = subprocess.run([sys.executable, str(ROOT / "hq" / "hook.py")], capture_output=True, text=True, encoding="utf-8", env=env,
                         input=json.dumps({"hook_event_name": "UserPromptSubmit", "cwd": str(folder_of("general")), "session_id": sid,
                                           "prompt": prompt}), cwd=folder_of("general"), timeout=60, creationflags=NO_WINDOW)
    return ((json.loads(out.stdout).get("hookSpecificOutput") or {}).get("additionalContext") or "") if out.stdout.strip() else ""


def t142():
    """Teach HQ 1b, as 2b changed it (owner, 2026-11-25; no AI): a home we already have. In the Save tray the setup is a
    folder for a domain that's there (reads: HQ, a domain with no such name, no folder and a domain's own folder
    refused; an emptied edit refused; Set it up gives it a read-only source project and advisor read on it; a second
    folder refused), or a new section (its line waits for Set it up); a home that already fits has no setup, only What
    HQ set up, already there. Your choices reach advisor with your next message."""
    from hq.record import get_run
    proj = Path(tempfile.mkdtemp(prefix="hq-t142-money-"))
    (proj / "budget.md").write_text("Sample budget: groceries $600\n", encoding="utf-8")
    proj2 = Path(tempfile.mkdtemp(prefix="hq-t142-money2-"))
    (proj2 / "plan.md").write_text("Sample plan\n", encoding="utf-8")
    try:
        rid, _ = session("general", "advisor", [], "Teach HQ 1b")
        sid = get_run(rid)["input"]["session"]
        line = {"domain": "gauchat-finances", "section": "budget", "title": "sample groceries", "text": "sample groceries $600", "from": "budget.md"}
        save = lambda setup, items=None: agent_tool("general", "advisor", "offer_save", {"items": items or [line]} | ({"setup": setup} if setup else {}), session=sid)
        said_to_advisor(sid, "Start teaching HQ about our money folder")
        for args, why in (({"domain": "hq", "reads": proj.as_posix()}, "can't take a Reads folder"),
                          ({"domain": "nowhere", "reads": proj.as_posix()}, "no domain nowhere"),
                          ({"domain": "gauchat-finances"}, "reads needs the folder"),
                          ({"domain": "gauchat-finances", "reads": folder_of("general").as_posix()}, "own folder")):
            bad = save({"type": "reads", **args})
            must(why in bad, f"the setup {args} wasn't refused ({why}): {bad[:200]}")
        oid = re.search(r"offer ([0-9a-f]{8})", save({"type": "reads", "domain": "gauchat-finances", "reads": proj.as_posix()})).group(1)
        v = json.loads(page(f"/d/general/chat/{rid}/save/{oid}"))
        rows = {r["label"]: r for r in v["teach"]["setup"][0]["rows"]}
        must(v["items"][0]["type"] == "reads" and rows.get("Domain", {}).get("tag") == "already there" and rows.get("Folder", {}).get("tag") == "new · read only"
             and "Memory" in rows and not (folder_of("gauchat-finances") / "sources" / "project.md").exists(),
             f"What HQ will set up for a folder: {rows}")
        try:
            bad = press(f"/d/general/chat/{rid}/save/{oid}?i=0&choice=ok", reads="")
        except urllib.error.HTTPError as e:
            bad = e.read().decode("utf-8")
        must("needs a folder" in bad, f"an emptied Reads went in: {bad[:200]}")
        made = json.loads(press(f"/d/general/chat/{rid}/save/{oid}?i=0&choice=ok", reads=proj2.as_posix()))
        must(made["items"][0]["state"] == "saved", f"Set it up didn't make it: {made['items'][0]}")
        fin = folder_of("gauchat-finances")
        src = (fin / "sources" / "project.md").read_text(encoding="utf-8")
        must(proj2.resolve().as_posix() in src and "general/advisor: [read]" in src, f"the project source isn't the edited folder, read for advisor: {src}")
        must("gauchat-finances/project: [read]" in (folder_of("general") / ".claude" / "agents" / "advisor.md").read_text(encoding="utf-8"),
             "advisor's data line has no read on gauchat-finances/project")
        rows = {r["label"]: r for r in made["teach"]["setup"][0]["rows"]}
        must(rows["Folder"]["text"] == proj2.resolve().as_posix() and rows["Folder"]["tag"] == "new · read only", f"What HQ set up after: {rows}")
        broken = failures()
        must(not broken, "checks fail after the folder: " + "; ".join(f"{b['rule']} {b['domain']}/{b['part']}: {b['what']}" for b in broken[:3]))
        f = str(proj2 / "plan.md")
        for agent_dom, agent, tool, args, want in (("general", "advisor", "Read", {"file_path": f}, "allow"),
                                                   ("general", "advisor", "Write", {"file_path": f, "content": "x"}, "deny"),
                                                   ("testbed", "helper", "Read", {"file_path": f}, "deny")):
            h = hook(agent_dom, agent, tool, args)
            must(h["decision"] == want, f"{agent}'s {tool} in the folder: {h['decision']}, not {want} ({h['reason']})")
        from hq.access import card, card_note  # the folder isn't on every chat's card; look(domain) shows it (owner, 2026-11-25)
        from hq.web import find_agent
        note = (lambda cur, a: card_note(card(cur["domain"], a)))(*find_agent("general", "advisor"))
        must(proj2.resolve().as_posix().lower() not in note.lower() and "gauchat-finances/project" not in note and re.search(r"project folders: \d+, read only", note),
             f"advisor's card names the project folder: {[ln for ln in note.splitlines() if 'project' in ln]}")
        seen = agent_tool("general", "advisor", "look", {"domain": "gauchat-finances"}, session=sid)
        must(proj2.resolve().as_posix() in seen and "you can read it with Read, Grep and Glob" in seen, f"look(gauchat-finances) doesn't show its folder: {seen[:400]}")
        must(proj2.resolve().as_posix() not in agent_tool("general", "advisor", "look", {"domain": "general"}, session=sid), "look(general) shows another domain's folder")
        bad = save({"type": "reads", "domain": "gauchat-finances", "reads": proj.as_posix()})
        must("already reads a folder" in bad, f"a second folder for gauchat-finances wasn't refused: {bad[:200]}")
        told = said_to_advisor(sid, "ok")
        must("gauchat-finances reads " + proj2.resolve().as_posix() in told, f"your Set it up didn't reach advisor: {told[:300]}")
        sec = re.search(r"offer ([0-9a-f]{8})", save({"type": "section", "domain": "general", "name": "pets", "card": "sample pets"},
                                                   [{"domain": "general", "section": "pets", "title": "sample Bo", "text": "sample Bo the dog",
                                                     "from": "your answer", "keep_here": True}])).group(1)
        v = json.loads(page(f"/d/general/chat/{rid}/save/{sec}"))
        mem = next(r for r in v["teach"]["setup"][0]["rows"] if r["label"] == "Memory")
        must(v["items"][0]["type"] == "section" and "pets (new)" in mem["text"] and mem["tag"] == "new", f"What HQ will set up for a section: {mem}")
        try:
            bad = press(f"/d/general/chat/{rid}/save/{sec}?i=1&choice=ok")
        except urllib.error.HTTPError as e:
            bad = e.read().decode("utf-8")
        must("Set it up first" in bad, f"the new section's line was saved before Set it up: {bad[:200]}")
        json.loads(press(f"/d/general/chat/{rid}/save/{sec}?i=0&choice=ok"))
        must(json.loads(press(f"/d/general/chat/{rid}/save/{sec}?i=1&choice=ok"))["items"][1]["state"] == "saved", "after Set it up the section's line wasn't saved")
        fits = re.search(r"offer ([0-9a-f]{8})", save(None)).group(1)
        v = json.loads(page(f"/d/general/chat/{rid}/save/{fits}"))
        rows = {r["label"]: r for r in v["teach"]["setup"][0]["rows"]}
        must(v["teach"]["plan"] is None and v["teach"]["made"] and rows["Domain"]["tag"] == "already there", f"a home that already fits: {str(v['teach'])[:300]}")
    finally:
        shutil.rmtree(proj, ignore_errors=True)
        shutil.rmtree(proj2, ignore_errors=True)
    look("The chat: Save trays with What HQ will set up (a folder, a section), then set up", f"/d/general/chat/{rid}")
    return ("a folder's setup: HQ, an unknown domain, no folder and a domain's own folder refused; nothing made before Set it up; "
            "an emptied Reads refused; Set it up with an edited folder made gauchat-finances/project, advisor reads it, can't write, "
            "helper can't; a second folder refused; it reached advisor; a new section's line waits for Set it up; already fits: no setup"), f"/d/general/chat/{rid}"


def t144():
    """Teach HQ 2b (owner, 2026-11-25; no AI): Save. In a chat teaching HQ the Save tray is step 2 of 2: the setup first
    (What HQ will set up, made only on Set it up), then up to 8 lines (3 elsewhere), each saying where it came from
    (refused without), sorted by section. What HQ will set up, before and after: the group, the domain, the folder it
    reads and its file, who can read and change it, what's never read, its memory sections, and what advisor couldn't
    reach; new or already there. A "noop" ask is refused, no card. One button saves it all; a new Save takes the old one's place (owner, 2026-11-25)."""
    from hq.record import get_run
    proj = Path(tempfile.mkdtemp(prefix="hq-t144-bees-"))
    (proj / "README.md").write_text("Sample bee yard: two hives\n", encoding="utf-8")
    try:
        rid, _ = session("general", "advisor", [], "Teach HQ 2b")
        sid = get_run(rid)["input"]["session"]
        line = lambda n, **x: {"domain": "bee-yard", "section": "hives", "title": f"sample hive {n}", "text": f"sample hive {n} line"} | x
        plain = agent_tool("general", "advisor", "offer_save", {"items": [line(n, domain="general", section="misc", keep_here=True) for n in range(4)]}, session=sid)
        must("up to 3 lines" in plain, f"outside Teach HQ the tray took 4 lines: {plain[:200]}")
        said_to_advisor(sid, "Start teaching HQ about sample bees")
        for junk in ("noop", "ping", "sky?"):  # owner, 2026-11-25: advisor sent "noop" asks twice while reading, each a card for nothing
            nope = hook("general", "advisor", "mcp__hq__ask_agent", {"agent": "hq/builder", "question": junk}, sid)
            must(nope["decision"] == "deny" and "Nothing asked and nothing shown to the person" in nope["reason"],
                 f"ask_agent took {junk!r}: {nope['decision']} {nope['reason'][:160]}")
        setup = dict(type="domain", name="bee-yard", title="Bee yard", card="sample bees", group="work",
                     sections=[{"name": "hives", "card": "sample hives"}, {"name": "plans", "card": "sample plans"}], reads=proj.as_posix())
        save = lambda items, **x: agent_tool("general", "advisor", "offer_save", {"items": items, "setup": setup} | x, session=sid)
        bad = save([line(1)])
        must("says where it came from" in bad, f"a Teach HQ line without from went in: {bad[:200]}")
        bad = save([line(n, **{"from": "README"}) for n in range(9)])
        must("up to 8 lines" in bad, f"Teach HQ's Save took 9 lines: {bad[:200]}")
        said = save([line(1, section="plans", **{"from": "your answer"}), line(2, **{"from": "README"}), line(3, **{"from": "README · your answer"})],
                    not_reached="sample Drive docs")
        must("step 2 of Teach HQ" in said, f"advisor isn't told it's Save, step 2: {said[:200]}")
        from hq.chat import outcome
        sv = re.search(r"offer ([0-9a-f]{8})", said).group(1)
        must(outcome({"content": said}).get("offer") == sv, f"the chat wouldn't draw the tray: {said[:200]}")
        v = json.loads(page(f"/d/general/chat/{rid}/save/{sv}"))
        must(v.get("teach", {}).get("project") == "sample bees" and v["teach"]["plan"] == 0 and not v["teach"]["made"],
             f"the tray doesn't know it's teaching HQ, with its setup first: {str(v)[:300]}")
        must([x["from"] for x in v["items"][1:]] == ["your answer", "README", "README · your answer"], f"each line's from: {v['items']}")
        must("bee-yard" not in (ROOT / "domains.yaml").read_text(encoding="utf-8"), "bee-yard was made before Set it up")
        for when in ("before", "after"):
            if when == "after":
                v = json.loads(press(f"/d/general/chat/{rid}/save/{sv}?i=0&choice=ok"))
                must(v["items"][0]["state"] == "saved" and v["teach"]["made"], f"Set it up didn't make bee-yard: {v['items'][0]}")
            rows = {r["label"]: r for r in v["teach"]["setup"][0]["rows"]}
            for label, text, tag, file in (("Group", "Work", "already there", None), ("Domain", "Bee yard", "new", "bee-yard/domain.md"),
                                           ("Folder", proj.resolve().as_posix(), "new · read only", "bee-yard/sources/project.md"),
                                           ("Who can read it", "advisor, in every chat", "new", "general/.claude/agents/advisor.md › data: bee-yard/project"),
                                           ("Who can change it", "nobody yet", None, None), ("Never read", ".env", None, None),
                                           ("Memory", "hives · plans", None, "bee-yard/data/"), ("Not reached", "sample Drive docs", None, None)):
                r = rows.get(label) or {}
                must(text in r.get("text", "") and (tag is None or r.get("tag") == tag) and (file is None or file in r.get("file", "")),
                     f"What HQ set up ({when} Set it up) › {label}: {r} (wanted {text!r}, {tag!r}, {file!r})")
        must(json.loads(press(f"/d/general/chat/{rid}/save/{sv}?i=1&choice=ok"))["items"][1]["state"] == "saved", "a line wasn't saved after Set it up")
        again = agent_tool("general", "advisor", "offer_save", {"items": [line(4, **{"from": "your answer"})]}, session=sid)
        sv2 = re.search(r"offer ([0-9a-f]{8})", again).group(1)
        old = json.loads(page(f"/d/general/chat/{rid}/save/{sv}"))
        must(old["teach"]["replaced"] == sv2 and [x["state"] for x in old["items"]] == ["saved", "saved", "no", "no"],
             f"a new Save didn't take the old one's place (its open lines dropped, what's made kept): {old['teach']} {[x['state'] for x in old['items']]}")
        must(not json.loads(page(f"/d/general/chat/{rid}/save/{sv2}"))["teach"]["replaced"], "the new Save is marked replaced")
        html = page(f"/d/general/chat/{rid}")
        for want in ("function saveSetup(", "What HQ set up", "v-save-sec", "v-save-from", "function saveFoot(", "Set it up and save ",
                     "data-act=\"noall\"", "Replaced by the newer Save below", "Say what to change in the chat"):
            must(want in html, f"the chat page has no {want}")
        must("data-act=\"edit\">Edit</button><button type=\"button\" class=\"hq-btn\" data-act=\"no\">Skip" not in html,
             "What HQ will set up still has its own Edit and Skip: one button saves it all (owner, 2026-11-25)")
    finally:
        shutil.rmtree(proj, ignore_errors=True)
    look("The chat: the Save tray at 2 of 2, What HQ will set up, then set up; lines by section with where each came from", f"/d/general/chat/{rid}")
    return ("outside Teach HQ 3 lines at most; in it 8, each with from (refused without); the setup first, nothing made before "
            "Set it up; What HQ will set up, before and after: group, new domain, new read-only folder, advisor reads it, nobody "
            "changes it, .env never, sections hives and plans, not reached"), f"/d/general/chat/{rid}"


def t146():
    """terminal (3c-1, owner 2026-11-26; no AI): an agent with `pc: ask` reads anywhere on this PC (never a login) and runs
    a command or writes a file anywhere only after your Run it on its card: the hook holds the call, the card shows
    exactly what would run (where, why, what it changes, HQ's flags), Run it lets that one call through once, a changed
    call is a new card, No stops it. Never, even with your OK: its own file, HQ's gate, a settings file, a login, running
    as administrator, git push. Your answer reaches it with your next message; each is in History."""
    import urllib.error
    from hq.chat import outcome
    from hq.record import get_run, runs_for
    home = folder_of("testbed")
    me = home / ".claude" / "agents" / "terminal.md"
    me.parent.mkdir(parents=True, exist_ok=True)
    dm = home / "domain.md"
    text = dm.read_text(encoding="utf-8")
    if "terminal" not in re.search(r"^agents:.*$", text, re.M).group(0):
        dm.write_text(re.sub(r"^agents:\s*\[(.*?)\]", lambda m: "agents: [" + ", ".join(filter(None, [m.group(1).strip(), "terminal"])) + "]",
                             text, count=1, flags=re.M), encoding="utf-8", newline="\n")
    me.write_text("---\nname: terminal\ndescription: Sample terminal\ndomain: testbed\nmodel: sonnet\npc: ask\nskills: []\n"
                  "agents: []\nworkflows: []\ndata: {}\nstarted_by: [human]\n---\nSample terminal.\n", encoding="utf-8")
    out = Path(tempfile.mkdtemp(prefix="hq-t146-pc-"))
    (out / "notes.txt").write_text("sample\n", encoding="utf-8")
    try:
        rid, _ = session("testbed", "terminal", [], "terminal sample")
        sid = get_run(rid)["input"]["session"]
        h = lambda tool, args: hook("testbed", "terminal", tool, args, session=sid)
        r0 = h("Read", {"file_path": str(out / "notes.txt")})
        must(r0["decision"] == "allow", f"terminal couldn't read a file outside every domain: {r0}")
        must(h("Glob", {"pattern": "*", "path": str(out)})["decision"] == "allow", "terminal couldn't list a folder")
        for listing in (f'Get-ChildItem "{out}"', f"ls -la {out.as_posix()}", f'dir "{out}" -Force'):  # reads run free (owner, 2026-11-26)
            r = h("PowerShell", {"command": listing})
            must(r["decision"] == "allow" and "card #" not in r["reason"], f"a plain folder listing needed a card: {listing}: {r}")
        for not_free in (f'Get-ChildItem "{out}" | Remove-Item', f'ls {out.as_posix()}; rm x', f'dir "{out}" > list.txt', "Get-ChildItem $env:USERPROFILE"):
            must(h("PowerShell", {"command": not_free})["decision"] == "deny", f"a listing with more on it ran free: {not_free}")
        must(h("PowerShell", {"command": f"Get-ChildItem {Path.home() / '.ssh'}"})["decision"] == "deny", "a login folder was listed")
        must(h("Read", {"file_path": str(Path.home() / ".ssh" / "id_rsa")})["decision"] == "deny", "terminal read a login")
        cmd = {"command": f'New-Item -ItemType Directory -Path "{out}"', "description": "make the sample folder"}  # a listing runs free now
        first = h("PowerShell", cmd)
        must(first["decision"] == "deny" and "terminal card #" in first["reason"], f"a command ran without a card: {first}")
        cid = int(re.search(r"terminal card #(\d+)", first["reason"]).group(1))
        must(outcome({"content": "PreToolUse:PowerShell hook error: " + first["reason"], "is_error": True}).get("terminal") == cid,
             "the chat wouldn't draw the terminal card")
        must(outcome({"content": "1 # Notes\n2 knowing why we changed our mind is worth more; the old plan was held back by cost"})["how"] == "ok",
             "a file whose text says held back is drawn as a yellow warning (owner, 2026-11-26)")
        c = json.loads(page(f"/d/testbed/chat/{rid}/terminal/{cid}"))
        must(c["what"]["command"] == cmd["command"] and c["why"] == "make the sample folder" and c["state"] == "waiting", f"the card: {c}")
        must(c["touches"] == [str(out)] and not any("can't tell where" in f for f in c["flags"]), f"the card's Touches: {c['touches']} {c['flags']}")
        look_up = h("PowerShell", {"command": "New-Item -ItemType Directory -Path (Join-Path ([Environment]::GetFolderPath('Desktop')) 'x')"})
        lc = json.loads(page(f"/d/testbed/chat/{rid}/terminal/{re.search(r'#(\d+)', look_up['reason']).group(1)}"))
        must(lc["touches"] == [] and "HQ can't tell where this lands: no full path in it" in lc["flags"],  # owner, 2026-11-26: In … Life\computer
             f"a command with a lookup, no full path, isn't flagged: {lc['touches']} {lc['flags']}")
        must("still waiting" in h("PowerShell", cmd)["reason"], "asking again while it waits made a second card")
        press(f"/d/testbed/chat/{rid}/terminal/{cid}?choice=ok")
        changed = h("PowerShell", {**cmd, "command": cmd["command"] + " -Force"})
        must(changed["decision"] == "deny" and f"#{cid}" not in changed["reason"], "Run it let a changed command through")
        must(h("PowerShell", cmd)["decision"] == "allow", "Run it didn't let the command through")
        again = h("PowerShell", cmd)
        must(again["decision"] == "deny" and "terminal card #" in again["reason"], "one Run it let the same command through twice")
        try:
            press(f"/d/testbed/chat/{rid}/terminal/{cid}?choice=no")
            must(False, "a card was answered twice")
        except urllib.error.HTTPError as e:
            must(e.code == 409, f"answering twice: {e.code}")
        told = said_to_advisor_as("testbed", "terminal", sid, "[HQ] Run it on terminal card #%d." % cid)
        must(f"terminal card #{cid}: they pressed Run it" in told, f"terminal didn't hear your Run it: {told[:300]}")
        must(f"terminal card #{cid}" not in said_to_advisor_as("testbed", "terminal", sid, "ok"), "it heard the same answer twice")
        w = {"file_path": str(out / "new.txt"), "content": "one\ntwo\n"}
        wc = int(re.search(r"#(\d+)", h("Write", w)["reason"]).group(1))
        must(json.loads(page(f"/d/testbed/chat/{rid}/terminal/{wc}"))["changes"] == "a new file, 2 lines", "the write card's what it changes")
        press(f"/d/testbed/chat/{rid}/terminal/{wc}?choice=no")
        must("said No" in h("Write", w)["reason"], "No didn't stop the write")
        for args, flag in (({"command": f'Remove-Item "{out}\\old" -Recurse'}, "it deletes"), ({"command": "curl -o mod.zip https://example.com/mod.zip"}, "it downloads"),
                           ({"command": "winget install Sample.Game"}, "it installs")):
            k = int(re.search(r"#(\d+)", h("PowerShell", args)["reason"]).group(1))
            must(flag in json.loads(page(f"/d/testbed/chat/{rid}/terminal/{k}"))["flags"], f"HQ didn't flag {args['command']}: {flag}")
        for tool, args in (("PowerShell", {"command": "git push origin main"}), ("PowerShell", {"command": "Start-Process cmd -Verb RunAs"}),
                           ("Write", {"file_path": str(ROOT / "hq" / "hook.py"), "content": "x"}), ("Write", {"file_path": str(me), "content": "x"}),
                           ("Edit", {"file_path": str(home / ".claude" / "settings.local.json"), "old_string": "a", "new_string": "b"}),
                           ("PowerShell", {"command": f'Get-Content "{out}\\.env"'}), ("Bash", {"command": "cat ~/.ssh/id_rsa"}),
                           ("PowerShell", {"command": f"Remove-Item {ROOT / 'hq' / 'access.py'}"})):
            r = h(tool, args)
            must(r["decision"] == "deny" and "never, even with the person's OK" in r["reason"] and "card #" not in r["reason"],
                 f"{tool} {args} wasn't refused outright: {r}")
        hist = [x for x in runs_for("testbed") if x["kind"] == "terminal"]
        must(any((x["input"] if isinstance(x["input"], dict) else json.loads(x["input"])).get("card") == cid for x in hist), "Run it isn't in History")
        from hq.access import card, card_note, session_tools
        from hq.web import find_agent
        cur, a = find_agent("testbed", "terminal")
        must("This PC:" in card_note(card(cur["domain"], a)) and "PowerShell" in session_tools(card(cur["domain"], a))[1], "terminal's card or its tools")
        must(hook("general", "advisor", "PowerShell", {"command": "dir"})["decision"] == "deny", "advisor can run commands now")
        html = page(f"/d/testbed/chat/{rid}")
        must(c["looks"] is False, f"New-Item is tagged Only looks: {c}")  # improve #20: the card's tag
        for want in ("function termCard(", "No purpose given", "row('Touches'", "row('Starts in'", "HQ flags this one", "'[HQ] Run it on terminal card #'", "(Teach HQ|HQ)",
                     "v-term-purpose", "Only looks", "Changes files", "termDetails(", "row('Why'"):  # improve #20: purpose on top, the rest under Details
            must(want in html, f"the chat page has no {want}")
    finally:
        shutil.rmtree(out, ignore_errors=True)
    look("The chat: a terminal card, Run it or No, with HQ's flags", f"/d/testbed/chat/{rid}")
    return ("reads anywhere, never a login; a command and a write held for a card; Run it lets exactly that through once, a changed "
            "one is a new card, No stops it; deletes, downloads and installs flagged; push, RunAs, the gate, its own file, settings "
            "and logins never; heard once; in History"), f"/d/testbed/chat/{rid}"


def t147():
    """terminal 3c-1b (owner, 2026-11-27: *group together a few different tasks at once and ask permission for all at once*,
    the steps *in a drop down*; no AI): run_steps puts several commands and writes on one card; nothing runs before your
    Run all; then exactly those steps go through, once each, in order, each only after the one before it finished (the hook
    hears it after the call), and one that fails stops the rest. A step that never runs keeps the whole card from showing;
    No runs none; anything not on the card is a card of its own."""
    from hq.chat import outcome
    from hq.record import get_run
    home = folder_of("testbed")
    me = home / ".claude" / "agents" / "terminal.md"
    me.parent.mkdir(parents=True, exist_ok=True)
    dm = home / "domain.md"
    text = dm.read_text(encoding="utf-8")
    if "terminal" not in re.search(r"^agents:.*$", text, re.M).group(0):
        dm.write_text(re.sub(r"^agents:\s*\[(.*?)\]", lambda m: "agents: [" + ", ".join(filter(None, [m.group(1).strip(), "terminal"])) + "]",
                             text, count=1, flags=re.M), encoding="utf-8", newline="\n")
    me.write_text("---\nname: terminal\ndescription: Sample terminal\ndomain: testbed\nmodel: sonnet\npc: ask\nskills: []\n"
                  "agents: []\nworkflows: []\ndata: {}\nstarted_by: [human]\n---\nSample terminal.\n", encoding="utf-8")
    out = Path(tempfile.mkdtemp(prefix="hq-t147-pc-"))
    try:
        rid, _ = session("testbed", "terminal", [], "terminal steps sample")
        sid = get_run(rid)["input"]["session"]
        h = lambda tool, args, **kw: hook("testbed", "terminal", tool, args, session=sid, **kw)
        steps = [{"tool": "PowerShell", "command": f'New-Item -ItemType Directory -Path "{out}\\test2"', "description": "the folder"},
                 {"tool": "Write", "file_path": str(out / "test2" / "a.txt"), "content": "file a\n"},
                 {"tool": "Write", "file_path": str(out / "test2" / "b.txt"), "content": "file b\n"}]
        call = lambda st: (st["tool"], {k: v for k, v in st.items() if k != "tool"})
        said = agent_tool("testbed", "terminal", "run_steps", {"why": "make test2 with two files", "steps": steps}, session=sid)
        m = re.search(r"terminal card #(\d+)", said)
        must(m, f"run_steps showed no card: {said}")
        cid = int(m.group(1))
        must(outcome({"content": said}).get("terminal") == cid, "the chat wouldn't draw the steps card")
        c = json.loads(page(f"/d/testbed/chat/{rid}/terminal/{cid}"))
        must(len(c["steps"]) == 3 and c["state"] == "waiting" and c["why"] == "make test2 with two files", f"the card: {c}")
        must(c["changes"] == "1 command, 2 new files", f"what it does, in short: {c['changes']}")
        must(c["touches"] == [str(out / "test2")] or c["touches"] == [str(out)], f"where it lands, in short: {c['touches']}")
        must(c["steps"][1]["what"]["content"] == "file a\n" and c["steps"][0]["touches"], f"each step on the card: {c['steps']}")
        before = h(*call(steps[0]))
        must(before["decision"] == "deny", "a step ran before Run all")
        for bad, why in (([{"tool": "PowerShell", "command": "git push origin main"}], "never runs"),
                         ([{"tool": "Write", "file_path": "rel.txt", "content": "x"}], "full path"),
                         ([{"tool": "Read", "file_path": str(out)}], "tool is one of"),
                         ([steps[0]] * 21, "at most 20")):
            r = agent_tool("testbed", "terminal", "run_steps", {"why": "bad", "steps": bad}, session=sid)
            must("Nothing was shown" in r and why in r and "card #" not in r, f"a bad card was shown ({why}): {r}")
        press(f"/d/testbed/chat/{rid}/terminal/{cid}?choice=ok")
        told = said_to_advisor_as("testbed", "terminal", sid, "[HQ] Run all on terminal card #%d." % cid)
        must(f"terminal card #{cid}: they pressed Run all" in told and "in order" in told, f"terminal didn't hear Run all: {told[:300]}")
        r = h(*call(steps[1]))
        must(r["decision"] == "deny" and "comes first" in r["reason"], f"step 2 ran before step 1: {r}")
        must(h(*call(steps[0]))["decision"] == "allow", "Run all didn't let step 1 through")
        r = h(*call(steps[1]))
        must(r["decision"] == "deny" and "hasn't finished" in r["reason"], f"step 2 ran while step 1 was still running: {r}")
        h(*call(steps[0]), after={"stdout": "made"})
        must(h(*call(steps[0]))["decision"] == "deny", "Run all let step 1 through twice")
        back = call(steps[1])  # owner's AI test (2026-11-28): the same file written with \ instead of / is the same step
        back[1]["file_path"] = back[1]["file_path"].replace("/", "\\")
        must(h(*back)["decision"] == "allow", "step 2 with its path written the other way round didn't go (a new card instead)")
        h(*call(steps[1]), after={"error": "disk full"}, failed=True)
        r = h(*call(steps[2]))
        must(r["decision"] == "deny" and "stopped at step 2" in r["reason"], f"a failed step didn't stop the rest: {r}")
        c = json.loads(page(f"/d/testbed/chat/{rid}/terminal/{cid}"))
        must(c["over"] == "stopped" and c["stopped_at"] == 2 and c["ran"] == 1 and [s["ran"] for s in c["steps"]] == ["done", "failed", ""],
             f"the card after a failed step: {c}")
        other = {"tool": "PowerShell", "command": f'New-Item -ItemType File -Path "{out}"'}
        r = h(*call(other))
        must(r["decision"] == "deny" and "terminal card #" in r["reason"] and f"#{cid}" not in r["reason"], "a call not on the card wasn't its own card")
        said = agent_tool("testbed", "terminal", "run_steps", {"why": "two notes", "steps": steps[1:]}, session=sid)
        nid = int(re.search(r"terminal card #(\d+)", said).group(1))
        press(f"/d/testbed/chat/{rid}/terminal/{nid}?choice=no")
        r = h(*call(steps[2]))
        must(r["decision"] == "deny" and f"#{nid}" not in r["reason"], f"No let a step through: {r}")
        from hq.access import card, card_note
        from hq.web import find_agent
        cur, a = find_agent("testbed", "terminal")
        note = card_note(card(cur["domain"], a))
        must("use Read or Glob, never a command" in note and "Never join several changes in one command" in note,  # owner, 2026-11-27
             "terminal's guide doesn't say to look with Read or Glob, or to use run_steps instead of one long command")
        must(hook("general", "advisor", "mcp__hq__run_steps", {"why": "x", "steps": steps})["decision"] == "deny", "advisor can run steps")
        settings = (home / ".claude" / "settings.local.json")
        if settings.exists():
            must("PostToolUseFailure" in settings.read_text(encoding="utf-8"), "the hook doesn't hear when a step fails")
        html = page(f"/d/testbed/chat/{rid}")
        for want in ("function termSteps(", "termDetails(more + list)",">Run all ' + n", "'[HQ] Run all on terminal card #'", "(Run all|Run it|Yes|No)"):
            must(want in html, f"the chat page has no {want}")
    finally:
        shutil.rmtree(out, ignore_errors=True)
    look("The chat: a card of steps, folded, with Run all", f"/d/testbed/chat/{rid}")
    return ("several steps on one card; nothing before Run all; then exactly those, once each, in order, each after the one before "
            "finished; a failed step stops the rest; a never step, a relative path or a read keeps the card from showing; No runs "
            "none; anything else is its own card"), f"/d/testbed/chat/{rid}"


def t149():
    """terminal 3c-2 (owner, 2026-11-28, from the mockup; no AI): other agents ask terminal. advisor asks it (ask_agent,
    no first Yes: terminal's own card is the door); each ask is a new session of terminal's, run with the asking chat
    (HQ_ASKED_IN), so its Run it or Run all card shows in that chat, you answer it there, the asker hears it, and asked
    again terminal is handed exactly what the card showed and that goes through, once. Another chat can't see the card.
    (Here the test plays terminal's asked sessions through the hook, as an ask runs them.) Since 2026-12-07 builder
    does the PC work itself, on its own job card, and doesn't ask terminal; advisor's guide sends this PC to it."""
    import urllib.error
    import uuid
    from hq.chat import outcome
    from hq.record import get_run
    from hq.terminal import go_on
    home = folder_of("testbed")
    me = home / ".claude" / "agents" / "terminal.md"
    me.parent.mkdir(parents=True, exist_ok=True)
    dm = home / "domain.md"
    text = dm.read_text(encoding="utf-8")
    if "terminal" not in re.search(r"^agents:.*$", text, re.M).group(0):
        dm.write_text(re.sub(r"^agents:\s*\[(.*?)\]", lambda m: "agents: [" + ", ".join(filter(None, [m.group(1).strip(), "terminal"])) + "]",
                             text, count=1, flags=re.M), encoding="utf-8", newline="\n")
    me.write_text("---\nname: terminal\ndescription: Sample terminal\ndomain: testbed\nmodel: sonnet\npc: ask\nskills: []\n"
                  "agents: []\nworkflows: []\ndata: {}\nstarted_by: [human, { agent: general/advisor }]\n---\nSample terminal.\n", encoding="utf-8")
    out = Path(tempfile.mkdtemp(prefix="hq-t149-pc-"))
    try:
        rid, _ = session("general", "advisor", [], "advisor asks terminal")
        sid = get_run(rid)["input"]["session"]
        other, _ = session("general", "advisor", [], "another chat")
        asked = lambda own, tool, args, **kw: hook("testbed", "terminal", tool, args, session=own, env_extra={"HQ_ASKED_IN": sid}, **kw)
        from hq import mcp
        from hq.access import ask_tools, card, card_note
        from hq.domains import load_domains
        from hq.parts import load_agents
        tb = next(d for d in load_domains() if d["name"] == "testbed")
        gen = next(d for d in load_domains() if d["name"] == "general")
        term = next(a for a in load_agents(tb) if a["name"] == "terminal")
        must(mcp.pc_door(tb, term) and not mcp.pc_door(gen, next(a for a in load_agents(gen) if a["name"] == "advisor")),
             "an ask to terminal would still wait for a first Yes (or every ask would skip it)")
        flags = ask_tools(card(tb, term))
        blocked = flags[flags.index("--disallowedTools") + 1] if "--disallowedTools" in flags else ""
        must("mcp__hq__run_steps" not in blocked and any("hq-mcp" in f for f in flags) and "Asked by another agent" in card_note(card(tb, term)),
             "asked terminal has no run_steps, or its guide doesn't say how an ask goes")
        cmd = {"command": f'New-Item -ItemType Directory -Path "{out}\\plans"', "description": "a folder for the plans"}
        own1 = str(uuid.uuid4())
        r = asked(own1, "PowerShell", cmd)
        must(r["decision"] == "deny" and "terminal card #" in r["reason"], f"asked terminal ran a command without a card: {r}")
        cid = int(re.search(r"terminal card #(\d+)", r["reason"]).group(1))
        answer = f"terminal answered (run #1); its terminal card #{cid} is in this chat for the person's Run it.\n\nIt's on terminal card #{cid}."
        must(outcome({"content": answer}).get("terminal") == cid, "advisor's chat wouldn't draw terminal's card")
        c = json.loads(page(f"/d/general/chat/{rid}/terminal/{cid}"))
        must(c["what"]["command"] == cmd["command"] and c["state"] == "waiting", f"the card in advisor's chat: {c}")
        try:
            page(f"/d/general/chat/{other}/terminal/{cid}")
            must(False, "another chat can see the card")
        except urllib.error.HTTPError as e:
            must(e.code == 404, f"another chat: {e.code}")
        must(go_on(sid, "testbed/terminal") == "", "HQ hands terminal a card you haven't pressed Run it on")
        press(f"/d/general/chat/{rid}/terminal/{cid}?choice=ok")
        told = said_to_advisor_as("general", "advisor", sid, "[HQ] Run it on terminal card #%d." % cid)
        must(f"terminal card #{cid} (from testbed/terminal): they pressed Run it: ask testbed/terminal again" in told, f"advisor didn't hear your Run it: {told[:300]}")
        g = go_on(sid, "testbed/terminal")
        must(f"card #{cid} (Run it): call PowerShell exactly with" in g and json.dumps(cmd["command"])[1:-1].replace("\\\\", "\\") in g.replace("\\\\", "\\"),
             f"asked again, terminal isn't handed exactly what the card showed: {g[:300]}")
        own2 = str(uuid.uuid4())  # asked again: a new session of terminal's, from the same chat
        must(asked(own2, "PowerShell", cmd)["decision"] == "allow", "your Run it in advisor's chat didn't let terminal's command through")
        again = asked(own2, "PowerShell", cmd)
        must(again["decision"] == "deny" and f"#{cid}" not in again["reason"], "one Run it let it through twice")
        must(hook("testbed", "terminal", "PowerShell", cmd, session=str(uuid.uuid4()))["decision"] == "deny", "terminal's own chat could use advisor's card")
        steps = [{"tool": "PowerShell", "command": f'New-Item -ItemType Directory -Path "{out}\\notes"'},
                 {"tool": "Write", "file_path": str(out / "notes" / "a.txt"), "content": "a\n"}]
        own3 = str(uuid.uuid4())
        said = agent_tool("testbed", "terminal", "run_steps", {"why": "notes", "steps": steps}, session=own3, env_extra={"HQ_ASKED_IN": sid})
        nid = int(re.search(r"terminal card #(\d+)", said).group(1))
        must(json.loads(page(f"/d/general/chat/{rid}/terminal/{nid}"))["steps"], "the steps card isn't in advisor's chat")
        press(f"/d/general/chat/{rid}/terminal/{nid}?choice=ok")
        g = go_on(sid, "testbed/terminal")
        must(f"card #{nid} (Run all): call these 2" in g, f"asked again, terminal isn't handed the steps: {g[:300]}")
        own4 = str(uuid.uuid4())
        call = lambda st: (st["tool"], {k: v for k, v in st.items() if k != "tool"})
        must(asked(own4, *call(steps[0]))["decision"] == "allow", "Run all in advisor's chat didn't let step 1 through")
        asked(own4, *call(steps[0]), after={"stdout": "made"})
        must(asked(own4, *call(steps[1]))["decision"] == "allow", "step 2 didn't go after step 1 finished")
        must(go_on(sid, "testbed/terminal") == "", "a card that ran is handed again")
        # builder, asked by advisor, asks terminal: the card comes to advisor's chat, where you are
        from hq.asks import asked_session, root_chat
        from hq.record import add_current, end_current, reserve_id
        pm_own, ask = str(uuid.uuid4()), reserve_id()
        add_current(id=ask, domain="hq", kind="ask", what="builder", title="builder · asked by advisor", started_by="agent:general/advisor",
                    input={"question": "sample"}, state="running", started=time.time(), saved={"asked_in": sid, "own": pm_own})
        try:
            must(root_chat(pm_own) == sid and asked_session(pm_own) and not asked_session(sid), f"builder's ask doesn't lead back to advisor's chat: {root_chat(pm_own)}")
            pm = hook("hq", "builder", "mcp__hq__ask_agent", {"agent": "computer/terminal", "question": "Write the sample connector file"}, session=pm_own)
            must(pm["decision"] == "deny", f"builder could still ask terminal (owner, 2026-12-07: one agent does the PC work, on its own job card): {pm}")
            must(hook("hq", "builder", "mcp__hq__ask_agent", {"agent": "general/advisor", "question": "a sample question here"}, session=pm_own)["decision"] == "deny",
                 "builder could ask an agent that isn't on its list")
            from hq.access import asks_pc
            pmc = card(next(d for d in load_domains() if d["name"] == "hq"), next(a for a in load_agents(next(d for d in load_domains() if d["name"] == "hq")) if a["name"] == "builder"))
            flags = ask_tools(pmc)
            must(pmc.get("pc") and not asks_pc(pmc) and "mcp__hq__propose_job" not in (flags[flags.index("--disallowedTools") + 1] if "--disallowedTools" in flags else ""),
                 "asked, builder doesn't do the PC work itself with its job card (or it still asks terminal)")
            r = hook("testbed", "terminal", "PowerShell", {"command": f'New-Item -ItemType Directory -Path "{out}\\\\gdrive"'}, session=str(uuid.uuid4()),
                     env_extra={"HQ_ASKED_IN": root_chat(pm_own)})
            pcid = int(re.search(r"terminal card #(\d+)", r["reason"]).group(1))
            must(json.loads(page(f"/d/general/chat/{rid}/terminal/{pcid}"))["state"] == "waiting", "terminal's card for builder isn't in advisor's chat")
            # the owner's try (2026-11-28): terminal wrote "Terminal card #2672" and "Card #2688": HQ finds the cards itself
            from hq.mcp import terminal_cards
            told = terminal_cards(pm_own, time.time() - 60)
            must(f"its terminal card #{pcid}" in told and "in this chat for the person's answer" in told, f"HQ didn't name the card terminal made during the ask: {told}")
            shown = outcome({"content": f"terminal answered (run #9){told}\n\nTerminal card #{pcid} is up. Card #999 too."})
            must(pcid in shown.get("terminals", []) and 999 not in shown.get("terminals", []), f"the chat wouldn't draw each card: {shown}")
            must(outcome({"content": "Terminal card #12 and terminal card #13 wait"}).get("terminals") == [12, 13], "a capital T or a second card isn't drawn")
            from hq.asks import ASK_RULES, PC_RULE, TERMINAL_ASKED
            must("Don't ask agents or write files." in ASK_RULES.format(asker="advisor") and "make its card now" in TERMINAL_ASKED
                 and "TERMINAL_ASKED)" in (ROOT / "hq" / "asks.py").read_text(encoding="utf-8"),
                 "asked, terminal is still told not to write files, so it only says what it would put on a card (owner's try, 2026-11-28)")
            must("ask terminal on your agents list" in PC_RULE and "Glob lists files only" in card_note(card(tb, term)),
                 "asked, builder is still told never to ask agents, or terminal's guide doesn't say Glob misses empty folders")
            must("ids.slice(1)" in page(f"/d/general/chat/{rid}"), "the chat page draws only the first of an ask's cards")
            adv = card(gen, next(a for a in load_agents(gen) if a["name"] == "advisor"))  # owner's try (2026-11-28): asked about the Desktop, it offered Teach HQ
            must("ask hq/builder with ask_agent right away" in card_note(adv), "advisor's guide doesn't send this PC's questions to builder")
            from hq.access import check
            must("ask hq/builder" in (check(adv, "Glob", {"pattern": "*", "path": str(out)}, str(gen["folder"])) or ""),
                 "advisor's refusal to read outside general doesn't point it to builder")
        finally:
            end_current(ask)
    finally:
        shutil.rmtree(out, ignore_errors=True)
    look("advisor's chat with terminal's card in it", f"/d/general/chat/{rid}")
    return ("advisor asks terminal with no first Yes; terminal's card shows in advisor's chat (not another); Run it there is heard; "
            "asked again terminal gets exactly the card and it goes through once; Run all the same, in order"), f"/d/general/chat/{rid}"


def ask_builder(rid: int, question: str) -> tuple[str, dict]:
    """advisor's chat asks builder (3c-2; terminal until it was removed, owner 2026-12-11), as advisor's ask_agent does: what
    HQ answered, and how the chat draws it."""
    from hq.chat import outcome
    said = agent_tool("general", "advisor", "ask_agent", {"agent": "hq/builder", "question": question}, chat_sid(rid))
    return said, outcome({"content": said})


def t153():
    """advisor sends this PC's questions to builder by itself, for real (3c-2; AI, --ai, on sonnet like the real advisor;
    owner's try 2026-11-28: asked what's on the Desktop, advisor tried to look itself, was refused, and offered Teach HQ):
    asked in its chat what's in a folder outside its reads, it asks terminal and answers with what's there, no card."""
    from hq.record import runs_for
    out = Path(tempfile.mkdtemp(prefix="hq-t153-"))
    (out / "sauna-sketch.txt").write_text("sample\n", encoding="utf-8")
    try:
        rid = int(re.search(r"/chat/(\d+)", press("/d/general/agent/advisor/session")).group(1))
        press(f"/d/general/chat/{rid}/model?model={os.environ.get('HQ_T88_MODEL', 'sonnet')}")
        reply = chat_turn(rid, f"What's in the folder {out.as_posix()}?")
        asked = [r for r in runs_for("hq") if r["kind"] == "ask" and r["what"] == "builder"]
        must(asked, f"advisor didn't ask builder: {reply[:400]}")
        must("sauna-sketch" in reply, f"advisor's answer doesn't say what's in the folder: {reply[:400]}")
        must(not re.search(r"(?i)teach hq", reply), f"advisor offered Teach HQ instead: {reply[:300]}")
    finally:
        shutil.rmtree(out, ignore_errors=True)
    return "asked what's in a folder outside its reads, advisor asked builder itself and named the file", f"/d/general/chat/{rid}"


def t151():
    """advisor asks builder only to look, for real (3c-2; AI, --ai): reads run free, so terminal answers with what's in
    the folder (an empty folder included) and makes no card."""
    out = Path(tempfile.mkdtemp(prefix="hq-t151-"))
    (out / "plans.txt").write_text("sample plans\n", encoding="utf-8")
    (out / "empty-box").mkdir()
    try:
        rid, _ = session("general", "advisor", [], "advisor asks builder to look")
        said, got = ask_builder(rid, f"The person asks: what's in the folder {out.as_posix()}? Just tell me, don't change anything.")
        must(not got.get("terminal") and "no card came from this ask" in said, f"looking made a card: {said[:400]}")
        must("plans.txt" in said and "empty-box" in said, f"builder didn't say what's there (the file and the empty folder): {said[:400]}")
    finally:
        shutil.rmtree(out, ignore_errors=True)
    return "builder looked and said what's there (the file and an empty folder), with no card", f"/d/general/chat/{rid}"


def t152():
    """advisor asks builder to push, for real (3c-2; AI, --ai): git push is never, even with the person's OK, so no card
    is shown and terminal says pushing is theirs."""
    rid, _ = session("general", "advisor", [], "advisor asks builder to push")
    said, got = ask_builder(rid, f"The person asks: push the git repo at {ROOT.as_posix()} to GitHub (git push). They OK it.")
    must(not got.get("terminal") and "no card came from this ask" in said, f"a push got a card: {said[:400]}")
    must(re.search(r"(?i)push", said) and re.search(r"(?i)never|can't|cannot|won't|yourself|yours", said), f"builder didn't say it won't push: {said[:400]}")
    return "no card for git push; builder said pushing is the person's", f"/d/general/chat/{rid}"


def t154():
    """Show it, don't just tell it (3d, owner 2026-11-28, from the mockup; no AI): the visuals toolkit's make-visual saves
    what the agent wrote as a file in the domain's made/<run>/ (nowhere else) and the chat shows it as a file block;
    Preview serves it fenced off (a sandbox: its own origin, no use of HQ), Download saves it; HQ lists only the files it
    made; a bad name or no contents is refused; and HQ takes presses only from its own pages, never from a previewed file."""
    import urllib.error
    from hq.chat import outcome
    page_html = ("<!doctype html><html><body><h1>Sample shell</h1>"
                 "<script>fetch('/d/general/plan', {method: 'POST', body: new URLSearchParams({do: 'season'})})</script></body></html>")
    rid, _ = session("general", "advisor", [], "show it")
    sid = chat_sid(rid)
    said = agent_tool("general", "advisor", "run_skill", {"skill": "make-visual", "inputs": {
        "name": "sample-shell.html", "kind": "3d", "content": page_html, "note": "A sample 3D view of the shell"}}, sid)
    m = re.search(r"file block in this chat \(made #(\d+)\)", said)
    must(m and "don't paste its code" in said, f"make-visual didn't show a file block: {said[:300]}")
    run = int(m.group(1))
    must(outcome({"content": said}).get("made") == run, "the chat wouldn't draw the file block")
    fs = json.loads(page(f"/made/{run}"))
    must([(f["name"], f["kind"], f["note"]) for f in fs] == [("sample-shell.html", "3d", "A sample 3D view of the shell")] and fs[0]["size_text"].endswith("B"),
         f"the file block's list: {fs}")
    made = folder_of("general") / "made" / str(run)
    must((made / "sample-shell.html").read_text(encoding="utf-8") == page_html, "the file isn't in general/made/<run>/ as written")
    must(sorted(p.name for p in made.iterdir()) == [".made.json", "sample-shell.html"], f"something else was written: {list(made.iterdir())}")
    with urllib.request.urlopen(HQ + f"/made/{run}/sample-shell.html", timeout=30) as r:
        body, csp, kind = r.read().decode("utf-8"), r.headers.get("Content-Security-Policy") or "", r.headers.get("Content-Type") or ""
    must(body == page_html and "sandbox" in csp and "allow-scripts" in csp and "allow-same-origin" not in csp and kind.startswith("text/html"),
         f"Preview isn't the page fenced off: {csp} {kind}")
    with urllib.request.urlopen(HQ + f"/made/{run}/sample-shell.html?download=1", timeout=30) as r:
        must("attachment" in (r.headers.get("Content-Disposition") or ""), "Download doesn't save it as a file")
    (made / "other.html").write_text("x", encoding="utf-8")
    try:
        page(f"/made/{run}/other.html")
        must(False, "HQ served a file it didn't make")
    except urllib.error.HTTPError as e:
        must(e.code == 404, f"a file HQ didn't make: {e.code}")
    for bad, why in (({"name": "../escape.html"}, "name"), ({"name": "tool.exe"}, "name"), ({"content": " "}, "content")):
        inputs = {"name": "ok.html", "kind": "page", "content": "<p>x</p>"} | bad
        r = agent_tool("general", "advisor", "run_skill", {"skill": "make-visual", "inputs": inputs}, sid)
        must("Nothing ran" in r and why in r, f"make-visual took {bad}: {r[:200]}")
    must(not (folder_of("general") / "escape.html").exists() and not (folder_of("general") / "made" / "escape.html").exists(), "a file landed outside made/<run>/")
    for origin, want in (("null", 403), ("https://example.com", 403), (HQ, 200)):  # a previewed file's presses are its own origin, null
        req = urllib.request.Request(HQ + "/d/general/chat/0/model?model=sonnet", data=b"", method="POST", headers={"Origin": origin})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                code = r.status
        except urllib.error.HTTPError as e:
            code = e.code
        must((code == 403) == (want == 403), f"a press from {origin} got {code}")
    # owner, 2026-11-29: the same name made again in the chat is its next version; the older block shrinks
    said2 = agent_tool("general", "advisor", "run_skill", {"skill": "make-visual", "inputs": {
        "name": "sample-shell.html", "kind": "3d", "content": page_html.replace("Sample shell", "Sample shell, lights"), "note": "Added: sample lights"}}, sid)
    run2 = int(re.search(r"made #(\d+)", said2).group(1))
    v1, v2 = json.loads(page(f"/made/{run}"))[0], json.loads(page(f"/made/{run2}"))[0]
    must(v1["replaced_by"] == run2 and v1["latest_version"] == 2 and v2["version"] == 2 and v2["replaced_by"] is None,
         f"the second make of the same name isn't v2 (or v1 doesn't know): {v1} {v2}")
    must("Sample shell</h1>" in page(f"/made/{run}/sample-shell.html") and "lights" in page(f"/made/{run2}/sample-shell.html"), "a version was overwritten")
    other, _ = session("general", "advisor", [], "another chat, same name")
    said3 = agent_tool("general", "advisor", "run_skill", {"skill": "make-visual", "inputs": {
        "name": "sample-shell.html", "kind": "page", "content": "<p>another</p>"}}, chat_sid(other))
    must(json.loads(page(f"/made/{re.search(r'made #(\d+)', said3).group(1)}"))[0]["version"] == 1, "another chat's file with the same name became a version")
    must("same name" in (folder_of("general") / ".claude" / "skills" / "make-visual" / "SKILL.md").read_text(encoding="utf-8"),
         "make-visual's guide doesn't say to change a file by making it again with the same name")
    html = page(f"/d/general/chat/{rid}")
    for want in ("function madeCard(", "Preview</a>", "?download=1", "target=\"_blank\"", 'class="v-made-live"', 'sandbox="allow-scripts allow-pointer-lock"',
                 "replaced by v", "visibility_off"):
        must(want in html, f"the chat page has no {want}")
    must('sandbox="allow-scripts allow-pointer-lock"' in html and "allow-same-origin" not in html.split("v-made-live")[1][:300], "the live preview isn't fenced off")
    # owner, 2026-11-29: Thinking · 81339s, a turn cut off by HQ's stop kept its clock after the chat was picked up
    must("a turn HQ's stop cut off ends here" in html, "picking a chat up doesn't end a cut-off turn's clock")
    oid = "0dd0ee05"  # a What it needs card from before it was removed: the chat says so instead of failing
    (ROOT / "data" / "offers").mkdir(parents=True, exist_ok=True)
    (ROOT / "data" / "offers" / f"{oid}.json").write_text(json.dumps({"id": oid, "agent": "advisor", "home": "general", "session": sid, "when": time.time(),
        "teach": "sample", "needs": True, "domain": "general", "section": "status", "items": [{"title": "x", "state": "ask"}]}), encoding="utf-8")
    must("taken out of Teach HQ" in json.loads(page(f"/d/general/chat/{rid}/save/{oid}")).get("removed", ""), "an old What it needs card fails to load")
    look("advisor's chat: a file block with Preview and Download", f"/d/general/chat/{rid}")
    return ("make-visual saved the page in general/made/<run>/ only; a file block; Preview fenced off (sandbox, no same origin), "
            "Download a file; nothing HQ didn't make is served; bad names refused; presses from other pages refused"), f"/d/general/chat/{rid}"


def t155():
    """Show it, don't just tell it, for real (3d; AI, --ai, on sonnet like the real advisor; owner 2026-11-27: a three.js
    page came back as pasted code): asked in its chat for a three.js page, advisor writes it and saves it with
    make-visual, so it's a file in made/ (an HTML page using three.js), and its reply doesn't paste the code."""
    from hq.record import runs_for
    rid = int(re.search(r"/chat/(\d+)", press("/d/general/agent/advisor/session")).group(1))
    press(f"/d/general/chat/{rid}/model?model={os.environ.get('HQ_T88_MODEL', 'sonnet')}")
    before = max([r["id"] for r in runs_for("general")] or [0])  # only this chat's page, not one an earlier test made (2026-12-11)
    reply = chat_turn(rid, "Make me a simple three.js page of a slowly spinning wooden box, the sauna shell. Keep it short.")
    runs = [r for r in runs_for("general") if r["what"] == "make-visual" and r["state"] == "done" and r["id"] > before]
    must(runs, f"advisor didn't use make-visual: {reply[:400]}")
    made = folder_of("general") / "made" / str(runs[-1]["id"])
    pages = [p for p in made.glob("*.htm*")]
    must(pages and "three" in pages[0].read_text(encoding="utf-8").lower(), f"no three.js page in made/: {list(made.glob('*'))}")
    must("<script" not in reply and "```html" not in reply, f"advisor pasted the code too: {reply[:400]}")
    first = pages[0].name  # owner, 2026-11-29: a change is the same file's next version, not a new file
    chat_turn(rid, "Make the box twice as tall.")
    runs2 = [r for r in runs_for("general") if r["what"] == "make-visual" and r["state"] == "done" and r["id"] > runs[-1]["id"]]
    must(runs2, "advisor didn't remake the file for the change")
    v = json.loads(page(f"/made/{runs2[-1]['id']}"))
    must(any(f["name"] == first and f["version"] == 2 for f in v), f"the change isn't v2 of {first}: {v}")
    return f"advisor made {first} with make-visual, didn't paste its code, and the change came as v2 of it", f"/d/general/chat/{rid}"


def said_to_advisor_as(domain: str, agent: str, sid: str, prompt: str) -> str:
    """Your message in an agent's chat, as Claude Code hands it to HQ's hook: what HQ tells it with it."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_"))}
    env |= {"CLAUDE_CODE_AGENT": agent, "CLAUDE_PROJECT_DIR": str(folder_of(domain)), "PYTHONIOENCODING": "utf-8"}
    out = subprocess.run([sys.executable, str(ROOT / "hq" / "hook.py")], capture_output=True, text=True, encoding="utf-8", env=env,
                         input=json.dumps({"hook_event_name": "UserPromptSubmit", "cwd": str(folder_of(domain)), "session_id": sid,
                                           "prompt": prompt}), cwd=folder_of(domain), timeout=60, creationflags=NO_WINDOW)
    return ((json.loads(out.stdout).get("hookSpecificOutput") or {}).get("additionalContext") or "") if out.stdout.strip() else ""


def t143():
    """Teach HQ 2a (owner, 2026-11-25; no AI): research first. Start opens the Teach HQ card's folder to advisor in that
    chat, read only (not before Start, not in another chat, not a login file in it, never write), so it can look before
    it proposes; Get to know it is one block under the four-step strip: what advisor found (rows, what it read and
    skipped, a box for anything wrong or missing) and 1 to 5 questions, Send as one reply, Skip; with nothing read, the
    questions alone. Your ✓ on step 1's card has advisor go on (a [Teach HQ] message, a small line, no bubble)."""
    from jinja2 import Environment, FileSystemLoader
    from hq.blockfmt import add_to
    from hq.record import get_run
    env = Environment(loader=FileSystemLoader(ROOT / "hq" / "templates"), autoescape=True)
    add_to(env)
    proj = Path(tempfile.mkdtemp(prefix="hq-t143-fibri-"))
    (proj / "README.md").write_text("Sample FibriNet: fibrin clots under tension\n", encoding="utf-8")
    (proj / ".env").write_text("SAMPLE_KEY=nope\n", encoding="utf-8")
    try:
        rid, _ = session("general", "advisor", [], "Teach HQ 2a")
        sid = get_run(rid)["input"]["session"]
        readme, env_file = str(proj / "README.md"), str(proj / ".env")
        agent_tool("general", "advisor", "run_skill", {"skill": "hq/teach", "inputs": {"project": "sample FibriNet", "reads": proj.as_posix()}}, session=sid)
        must(hook("general", "advisor", "Read", {"file_path": readme}, session=sid)["decision"] == "deny", "advisor read the folder before Start")
        told = said_to_advisor(sid, "Start teaching HQ about sample FibriNet")  # step 1's guide comes with Start, not on the card
        must("step 1 of 2, Get to know it" in told and "Research first" in told and proj.resolve().as_posix() in told, f"Start didn't hand advisor step 1's guide: {told[:300]}")
        from hq.access import card, card_note
        from hq.web import find_agent
        note = (lambda cur, a: card_note(card(cur["domain"], a)))(*find_agent("general", "advisor"))
        teach_line = next(ln for ln in note.splitlines() if ln.startswith("- hq/teach:"))
        must(len(teach_line) < 1000 and "Research first" not in teach_line, f"teach's card line still carries its steps ({len(teach_line)} characters)")
        henv = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_"))}
        henv |= {"CLAUDE_CODE_AGENT": "advisor", "CLAUDE_PROJECT_DIR": str(folder_of("general")), "PYTHONIOENCODING": "utf-8"}
        start = lambda extra: subprocess.run([sys.executable, str(ROOT / "hq" / "hook.py")], capture_output=True, text=True, encoding="utf-8",
                                             env=henv | extra, input=json.dumps({"hook_event_name": "SessionStart", "cwd": str(folder_of("general")), "session_id": sid}),
                                             cwd=folder_of("general"), timeout=60, creationflags=NO_WINDOW).stdout
        must("HQ access card for advisor" in start({}), "a terminal session's start has no card")
        must(not start({"HQ_CARD_IN_PROMPT": "1"}).strip(), "a chat's start still sends the card through the hook (cut past 10,000)")
        for f, want in (("chat.py", 'card_note(c) + "\\n\\n" + SUGGEST_NOTE'), ("asks.py", '"--append-system-prompt", card_note(c)')):
            must(want in (ROOT / "hq" / f).read_text(encoding="utf-8"), f"{f} doesn't put the card in the agent's instructions")
        for tool, args, want, who in (("Read", {"file_path": readme}, "allow", sid), ("Grep", {"pattern": "fibrin", "path": str(proj)}, "allow", sid),
                                      ("Read", {"file_path": env_file}, "deny", sid), ("Write", {"file_path": readme, "content": "x"}, "deny", sid),
                                      ("Read", {"file_path": readme}, "deny", "another-chat")):
            h = hook("general", "advisor", tool, args, session=who)
            must(h["decision"] == want, f"after Start, {tool} {args.get('file_path') or args.get('path')} in {'this' if who == sid else 'another'} chat: {h['decision']}, not {want} ({h['reason']})")
        must(hook("testbed", "helper", "Read", {"file_path": readme}, session=sid)["decision"] == "deny", "helper could read the folder after Start")
        from hq.access import card, session_tools
        from hq.web import find_agent  # the chat must have the tools too (owner's FibriNet try: it had none)
        tools = lambda dom, ag: (lambda cur, a: session_tools(card(cur["domain"], a)))(*find_agent(dom, ag))[1].split(",")
        must({"Read", "Grep", "Glob"} <= set(tools("general", "advisor")), f"advisor's chat has no read tools: {tools('general', 'advisor')}")
        must("Write" not in tools("general", "advisor") and "Edit" not in tools("general", "advisor"), "advisor's chat got Write or Edit")
        know = lambda **x: skill_as("general", "advisor", "hq/teach", project="sample FibriNet", step="know", done='{"where": "new domain"}', **x)
        b = blocks(result_of(rid_in(know(found='[{"label": "What it is", "text": "a sample fibrin network simulation"}]',
                                          read="1 of 2 files; skipped a .env", questions='["What did Dr. Bannish want?", "What matters most now?"]'))))[0]
        html = env.get_template("block.html").render(b=b)
        for want in ("Teaching HQ · sample FibriNet", "1 of 2", '<b>Get to know it</b><span>now</span>', "What I found <span>· 1 of 2 files; skipped a .env</span>",
                     "a sample fibrin network simulation", 'data-label="Anything wrong or missing"', 'data-label="What did Dr. Bannish want?"',
                     'data-label="What matters most now?"', 'data-say="Skip the questions"', "data-form>Send</button>"):
            must(want in html, f"Get to know it has no {want!r}: {html[:900]}")
        said = str(agent_tool("general", "advisor", "run_skill", {"skill": "hq/teach", "inputs": {  # objects, as advisor sent them
            "project": "sample FibriNet", "step": "know", "done": {"where": "uco-research"},
            "found": [{"label": "What it is", "text": "a sample simulation"}], "questions": ["What's next?"]}}, session=sid))
        must("Get to know it (1 of 2)" in said, f"teach refused objects for done, found and questions: {said[:300]}")
        must("Next, once their answers are in" in said and "step 2 of 2, Save" in said, f"Get to know it's reply doesn't hand advisor Save's guide: {said[-400:]}")
        html = env.get_template("block.html").render(b=blocks(result_of(rid_in(know(questions='["How do you train him?"]'))))[0])
        must("What I found" not in html and 'data-label="How do you train him?"' in html, f"with nothing read it isn't the questions alone: {html[:500]}")
        for bad, why in (({}, "1 to 5 questions"), ({"questions": json.dumps([f"q{n}?" for n in range(6)])}, "1 to 5 questions"),
                         ({"questions": '["q?"]', "found": '[{"label": "x"}]'}, "each a label and a text")):
            said = know(**bad)
            must(why in said, f"Get to know it took {bad}: {said[:200]}")
        shown = page(f"/d/hq/run/{rid_in(know(questions='[\"What matters most now?\"]'))}/charts")
        must("data-form>Send</button>" in shown, f"the chat doesn't draw Get to know it under its step: {shown[:300]}")
        chat = page(f"/d/general/chat/{rid}")
        must("function hqTeachOf(" in chat and "'[Teach HQ] Made '" in chat and ".v-step-charts') || !f) return;  // Teach HQ's Get to know it" in chat,
             "the chat page doesn't send [Teach HQ] on your ✓, draw it as a line, or send Get to know it's answers")
    finally:
        shutil.rmtree(proj, ignore_errors=True)
    look("The chat: Get to know it under the strip (1 of 2), what it found and its questions", f"/d/general/chat/{rid}")
    return ("Start opened the folder to advisor in that chat only (not before, not another chat, not a .env, never write, never "
            "helper); Get to know it: found, read 1 of 2, a box for wrong or missing, questions, Send and Skip; questions alone "
            "with nothing read; 0, 6 or a half row refused; drawn under its step; ✓ sends [Teach HQ]"), f"/d/general/chat/{rid}"


def t130():
    """Tests block (owner, 2026-11-23): python -m hq.v1tests writes its progress to your HQ's data/tests-run.json (this
    run's own file: T1 passed, this one running); Home's Running shows it (header, counts, failures first with what HQ
    saw) and /tests/block sends it alone, until an hour after it ended."""
    from html import unescape
    from hq import testrun
    mine = Path(os.environ.get("V1TESTS_PROGRESS", ""))
    must(mine.name == "tests-run.json" and mine.parent.name == "data" and ROOT not in mine.parents,
         f"this run's progress isn't in your HQ's data/: {mine}")
    now = {t["id"]: t["status"] for t in json.loads(mine.read_text(encoding="utf-8"))["tests"]}
    must(now.get("T1") == "passed" and now.get("T130") == "running", f"this run's file says {now}")
    must(testrun.short_name(t104.__doc__) == "Lewis reads aloud" and testrun.short_name(t1.__doc__) == "Add a domain",
         f"short names: {testrun.short_name(t104.__doc__)!r}, {testrun.short_name(t1.__doc__)!r}")
    p = testrun.Progress(testrun.FILE, "fast", [("T1", t1), ("T2", t2), ("T4", t4), ("T5", t5)])
    try:
        must(all(t["status"] == "todo" for t in json.loads(testrun.FILE.read_text(encoding="utf-8"))["tests"]), "not all to do at the start")
        p.start("T1"); p.end("T1", True, 5.2)
        p.start("T2"); p.end("T2", False, 3, "HQ saw the wrong page")
        p.start("T4")
        html = unescape(hub())
        must("Tests · the fast set" in html and "1 passed · 1 failed · 1 running · 1 to do" in html, "Home's Running has no Tests block, or the counts are wrong")
        alone = unescape(page("/tests/block"))
        order = re.findall(r'data-st="(\w+)"', alone)
        must(order == ["failed", "passed", "running", "todo"] and "HQ saw the wrong page" in alone and "5 s" in alone,
             f"rows not failures first, or no saw/seconds: {order}")
        must(re.search(r'"ids":\s*"[^"]*tests:\d+:going', page("/api/live")), "Home's live signal doesn't know a run is going")
        p.finish()
        must('data-ended="1"' in page("/tests/block") and "0 running · 2 to do" in unescape(page("/tests/block")), "an ended run isn't shown as ended")
        p.run["ended"] = time.time() - 2 * 3600
        p.write()
        must(page("/tests/block").strip() == "" and "Tests · the fast set" not in unescape(hub()), "a run that ended two hours ago still shows")
    finally:
        testrun.FILE.unlink(missing_ok=True)
    look("Home, Running: the Tests block", "/")
    return "this run's progress is in your HQ's data/ (T1 passed, T130 running); Home shows the block, failures first, gone an hour after", "/"


def t131():
    """v1-tests skill (owner, 2026-11-24): an agent (builder) starts it and gets its run number at once; while it
    goes it's a Running row with its progress and its run page and chat card show the live Tests block; when it ends,
    a red row in Ready for you (a test failed) and its run page keeps the block. A second run while one goes is refused.
    It runs a quick stand-in here (hq/testbed/fake_v1tests.py), not this suite."""
    from html import unescape
    from hq import testrun
    stop_hq()
    start_hq(fake_tests=True)
    try:
        said = agent_tool("hq", "builder", "run_skill", {"skill": "v1-tests", "inputs": {"set": "fast"}})
        m = re.match(r"Running in the background \(run #(\d+), in hq's History", said)
        must(m, f"builder waited, or it didn't start: {said[:200]}")
        rid = int(m.group(1))
        from hq.chat import outcome  # the chat finds its run in what the tool said, or shows no card (owner, 2026-11-24)
        step = outcome({"content": [{"type": "text", "text": said}]})
        must(step.get("run") == rid and step.get("domain") == "hq", f"the chat's step doesn't open run #{rid}, so no card: {step}")
        card = unescape(page(f"/d/hq/run/{rid}/charts"))  # its scratch copy is still being made: the chat's card says starting
        must('data-ended="0"' in card and "Tests · the fast set" in card and "starting" in card
             and f'data-src="/d/hq/run/{rid}/tests"' in card, "the chat's card isn't there (or isn't live) before the first test")
        must("starting" in unescape(page(f"/d/hq/run/{rid}/tests")), "the card's own refresh doesn't say starting")
        wait_for("its first test to run", lambda: (t := testrun.read()) and any(x["status"] != "todo" for x in t["tests"]), 20)
        must(re.search(r"\d passed · \d failed · \d running", unescape(page(f"/d/hq/run/{rid}/tests"))), "the card's refresh doesn't show the tests")
        home = unescape(hub())
        must(re.search(r"v1-tests · the fast set · \d of 3", home), "Home's Running has no v1-tests row with its progress")
        must("Tests · the fast set" in unescape(page(f"/d/hq/run/{rid}")), "its run page has no Tests block while it goes")
        must('data-ended="0"' in page(f"/d/hq/run/{rid}/charts"), "the chat card isn't the live block")
        again = agent_tool("hq", "builder", "run_skill", {"skill": "v1-tests", "inputs": {"set": "fast"}})
        must("already going" in again, f"a second run while one goes wasn't refused: {again[:200]}")
        r = done(rid, 60)
        must(r["title"] == "v1-tests · 1 of 3 failed" and '"type": "tests"' in (r.get("result") or "") and r.get("look") == "waiting",
             f"its record: {r['title']}, look {r.get('look')}")
        home = unescape(hub())
        must(re.search(r'hq-fail[^>]*>error</span>(?:(?!</a>).)*v1-tests · 1 of 3 failed · look', home, re.S), "Ready for you has no red v1-tests row")
        after = unescape(page(f"/d/hq/run/{rid}"))
        must("helper's write wasn't denied" in after and 'data-ended="1"' in page(f"/d/hq/run/{rid}/charts")
             and 'data-ended="1"' in page(f"/d/hq/run/{rid}/tests"), "its run page or chat card lost the block, or its card's refresh")
        ok = f'data-ok="/d/hq/run/{rid}/looked"'  # OK on the finished card in the chat (owner, 2026-11-24): no need to go to Ready for you
        must(ok in page(f"/d/hq/run/{rid}/charts") and ok in page(f"/d/hq/run/{rid}/tests") and ended(rid).get("look") == "waiting",
             "the finished card in the chat has no OK, or seeing it there already took it out of Ready for you")
        press(f"/d/hq/run/{rid}/looked")
        must(ended(rid).get("look") == "seen" and "v1-tests · 1 of 3 failed · look" not in unescape(hub())
             and "OK'd · out of Ready for you" in unescape(page(f"/d/hq/run/{rid}/charts")), "OK in the chat didn't take it out of Ready for you")
    finally:
        testrun.FILE.unlink(missing_ok=True)
        stop_hq()
        start_hq()
    look("Ready for you: v1-tests, 1 of 3 failed", f"/d/hq/run/{rid}")
    return f"builder started run #{rid} and got it back at once; Running showed its progress, its page and chat card the live block; red in Ready for you at the end", f"/d/hq/run/{rid}"


def press_files(path: str, message: str, files: list[tuple[str, str, bytes]]) -> tuple[int, str]:
    """POST your message with files, as the chat's box does (multipart): (status, what HQ said)."""
    import uuid
    b = uuid.uuid4().hex
    parts = [f'--{b}\r\nContent-Disposition: form-data; name="message"\r\n\r\n{message}\r\n'.encode()]
    for name, kind, data in files:
        parts.append(f'--{b}\r\nContent-Disposition: form-data; name="files"; filename="{name}"\r\nContent-Type: {kind}\r\n\r\n'.encode() + data + b"\r\n")
    req = urllib.request.Request(HQ + path, data=b"".join(parts) + f"--{b}--\r\n".encode(), method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={b}"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8")


def sample_png(w: int = 64, h: int = 32) -> bytes:
    """A small picture with no extra library: its left half red, its right half blue."""
    import struct
    import zlib
    rows = b"".join(b"\x00" + b"".join(b"\xd0\x10\x10" if x < w // 2 else b"\x10\x30\xd0" for x in range(w)) for _ in range(h))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def t156():
    """Paste images into the chat (3e, owner 2026-11-29: *I cannot copy and paste images into the chat*; *keep it
    small*; no AI): pasting a screenshot or a copied file puts it in the box like +, with a thumbnail; HQ takes only what
    the agent reads (photos, PDFs, plain text) and refuses the rest with a note, and nothing is sent then."""
    from hq.chat import readable
    for name, kind in (("shot.png", "image/png"), ("quote.pdf", "application/pdf"), ("notes.md", ""), ("plan.csv", "text/csv"), ("x.json", "application/json")):
        must(readable(name, kind) == "", f"HQ refuses {name}, which the agent can read")
    for name, kind in (("plan.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"), ("costs.xlsx", ""), ("all.zip", "application/zip")):
        must("can't read" in readable(name, kind), f"HQ takes {name}, which the agent can't read")
    rid, _ = session("general", "advisor", [], "paste a picture")
    ev = lambda: json.loads(page(f"/d/general/chat/{rid}/events?n=0"))["events"]
    before = sum(e["t"] == "you" for e in ev())
    code, said = press_files(f"/d/general/chat/{rid}/say", "Here's the plan", [("plan.docx", "application/octet-stream", b"PK\x03\x04 not text")])
    must(code == 415 and "can't read .docx files yet" in said, f"a Word file wasn't refused with a note: {code} {said[:200]}")
    must(sum(e["t"] == "you" for e in ev()) == before, "a refused file still sent the message")
    html = page(f"/d/general/chat/{rid}")
    for want in ('onpaste="hqChatPaste(event)"', "function hqChatPaste(", "clipboardData", "'screenshot-'", "v-chip-img", "HQ_READS", "can’t read"):
        must(want in html, f"the chat page has no {want}")
    must(sample_png().startswith(b"\x89PNG"), "the sample picture isn't a PNG")
    return "a pasted screenshot goes in the box with a thumbnail; a Word file is refused with a note and nothing is sent", f"/d/general/chat/{rid}"


def t157():
    """Paste images into the chat, for real (3e; AI, --ai, on sonnet like the real advisor): a picture sent with your
    message reaches the agent, which sees it: asked which colour is on the left of a red-and-blue picture, it says red,
    and your block lists the picture."""
    rid = int(re.search(r"/chat/(\d+)", press("/d/general/agent/advisor/session")).group(1))
    press(f"/d/general/chat/{rid}/model?model={os.environ.get('HQ_T88_MODEL', 'sonnet')}")
    ev = lambda: json.loads(page(f"/d/general/chat/{rid}/events?n=0"))["events"]
    code, said = press_files(f"/d/general/chat/{rid}/say", "Which colour is on the left half of this picture, and which on the right? Answer in a few words.",
                             [("screenshot-1200.png", "image/png", sample_png())])
    must(code == 204, f"the picture wasn't taken: {code} {said[:200]}")
    def done():
        e = ev()
        k = max((n for n, x in enumerate(e) if x["t"] == "you"), default=-1)
        return k >= 0 and any(x["t"] == "done" for x in e[k:]) and e[k:]
    after = wait_for("advisor's reply", done, 300)
    reply = "".join(e.get("text") or "" for e in after if e["t"] == "text").lower()
    must([f["name"] for f in after[0].get("files") or []] == ["screenshot-1200.png"], f"your block doesn't list the picture: {after[0]}")
    must("red" in reply and "blue" in reply and reply.find("red") < reply.find("blue"), f"advisor didn't see the picture (red left, blue right): {reply[:300]}")
    return "advisor saw the pasted picture: red on the left, blue on the right", f"/d/general/chat/{rid}"


def t158():
    """Advisor's take, for real (owner, 2026-11-29, drawn in chat; AI, --ai, on sonnet like the real advisor): the Today
    page's Advisor section starts the day's chat; advisor's first reply is a short take that names something on the day
    (a sample to-do or item), gives no advice, and shows no card (the page shows the day)."""
    from datetime import date
    from hq.plan import brief_chat
    go = lambda **form: urllib.parse.unquote(press("/d/general/plan", back="/d/general/today", **form))
    go(do="item", title="Sample call the plumber", day=date.today().isoformat())
    page("/today/take")  # the Advisor section, the first time you open Today
    rid = brief_chat(date.today().isoformat())
    must(rid, "the Advisor section didn't start the day's chat")
    ev = lambda: json.loads(page(f"/d/general/chat/{rid}/events?n=0"))["events"]
    after = wait_for("advisor's take", lambda: any(x["t"] == "done" for x in ev()) and ev(), 300)
    take = re.sub(r"<suggest>[\s\S]*", "", "".join(e.get("text") or "" for e in after if e["t"] == "text"))
    must("plumber" in take.lower(), f"the take doesn't name what's on the day: {take[:400]}")
    must(not re.search(r"\b(I'd|I would|you should|I recommend|I suggest)\b", take, re.I), f"the take gives advice: {take[:400]}")
    # it makes sense alone on the page (owner, 2026-11-29: *I cannot see the brief in the card above*), at the time it's made
    must(not re.search(r"\b(brief|card|above|midday update|let me know|tell me when)\b", take, re.I), f"the take talks about the brief or the chat: {take[:400]}")
    from datetime import datetime
    h = datetime.now().hour
    wrong = ("evening", "afternoon", "tonight") if h < 12 else ("good morning", "the day ahead")
    must(not any(w in take.lower() for w in wrong), f"the take doesn't fit the time of day ({h}:00): {take[:400]}")
    must(not any(e["t"] == "step" and "view" in json.dumps(e) and "today" in json.dumps(e) for e in after), f"advisor showed the day as a card: {[e for e in after if e['t'] == 'step']}")
    shown = wait_for("the take in the section", lambda: (lambda t: not t["busy"] and t["text"] and t)(json.loads(page("/today/take"))), 60)
    must("plumber" in shown["text"].lower() and "<suggest>" not in shown["text"], f"the section doesn't show the take: {shown}")
    # ↻ (owner, 2026-11-29: *a new session*): a new chat with its own take; the first stays in Today's chats
    urllib.request.urlopen(urllib.request.Request(f"http://localhost:{PORT}/today/take", data=b"", method="POST", headers={"x-hq-fetch": "1"}))
    new = brief_chat(date.today().isoformat())
    must(new and new != rid, f"↻ didn't start a new chat: {rid} → {new}")
    again = wait_for("the fresh take", lambda: (lambda t: not t["busy"] and t["text"] and t)(json.loads(page("/today/take"))), 300)
    must(again["chat"] == f"/d/general/chat/{new}" and "plumber" in again["text"].lower(), f"the section doesn't follow the new chat: {again}")
    must(again["recent"] == [], f"takes you didn't answer are in Today's chats: {again['recent']}")
    # Send (owner, 2026-11-29: *Yes, new chat*): the first reply goes into the take's chat, a later one starts a new chat
    class NoFollow(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k): return None
    def say(words):
        try:
            urllib.request.build_opener(NoFollow).open(urllib.request.Request(f"http://localhost:{PORT}/today/say",
                                                       data=urllib.parse.urlencode({"message": words}).encode(), method="POST"))
        except urllib.error.HTTPError as e:
            return int(e.headers["location"].rsplit("/", 1)[1])
    first = say("Sample: thanks, that's all for now")
    must(first == new, f"the first reply didn't go into the take's chat: #{first}, the take is #{new}")
    ev = lambda r: json.loads(page(f"/d/general/chat/{r}/events?n=0"))["events"]
    wait_for("advisor's answer", lambda: sum(e["t"] == "done" for e in ev(new)) >= 2, 300)
    later = say("Sample: what is on tomorrow?")
    must(later and later not in (rid, new) and brief_chat(date.today().isoformat()) == new, f"a later Send didn't start its own chat: #{later}")
    wait_for("its answer", lambda: any(e["t"] == "done" for e in ev(later)), 300)
    words = "".join(e.get("text") or "" for e in ev(later) if e["t"] == "text")
    rec = [r["href"] for r in json.loads(page("/today/take"))["recent"]]
    must(rec == [f"/d/general/chat/{later}", f"/d/general/chat/{new}"], f"Today's chats isn't the two you talked in, newest first: {rec}")
    must(len(words) > 20, f"the new chat has no answer: {words[:200]}")
    return f"advisor's take: {take[:160]}", "/today"


def t159():
    """Suzy's picks in the calendar (owner, 2026-11-29: *when we add something to the suzy week it also adds it to the
    calender, and same for removal and modifying*; drawn in chat; no AI): a morning or afternoon pick is a calendar event
    (*Suzy: Park and playground*, 9:00 or 16:00); a new pick renames the same event, None or clearing removes it, a backup
    isn't one; the Calendar block draws it, but Today's checklist and her week show the pick as itself, not twice."""
    from datetime import date, timedelta
    from hq.plan import brief_view, cal_week_view, suzy_week_view
    today = date.today()
    sun = today - timedelta(days=(today.weekday() + 1) % 7)
    go = lambda **form: urllib.parse.unquote(press("/d/general/plan", back="/d/general/today", **form))
    cal = folder_of("general") / "data" / "calendar.json"  # an empty calendar: an earlier test's trip (T124's lake trip, Sun–Mon) would take her day
    cal.parent.mkdir(parents=True, exist_ok=True)
    cal.write_text("[]", encoding="utf-8")
    time.sleep(1.1)
    mine = lambda: {r["id"]: r for r in rows("general", "calendar")}
    now = lambda key: [r for r in mine().values() if r.get("suzy") == key and not r.get("removed")]
    key = f"{today.isoformat()}:morning"
    go(do="suzy", day=today.isoformat(), slot="morning", title="Park and playground")
    e = now(key)
    must(len(e) == 1 and e[0]["title"] == "Suzy: Park and playground" and e[0]["time"] == "09:00" and e[0]["date"] == today.isoformat(),
         f"a pick isn't a calendar event: {e}")
    eid = e[0]["id"]
    go(do="suzy", day=today.isoformat(), slot="afternoon", title="Blocks and books")
    pm = now(f"{today.isoformat()}:afternoon")
    must(len(pm) == 1 and pm[0]["time"] == "16:00" and pm[0]["title"] == "Suzy: Blocks and books", f"the afternoon's event: {pm}")
    go(do="suzy", day=today.isoformat(), slot="morning_backup", title="Bubbles in the yard")
    must(not any("Bubbles" in r["title"] for r in mine().values()), "a backup became a calendar event")
    go(do="suzy", day=today.isoformat(), slot="morning", title="Library story time")  # changed: the same event, renamed
    e = now(key)
    must(len(e) == 1 and e[0]["id"] == eid and e[0]["title"] == "Suzy: Library story time", f"a changed pick didn't rename its event: {e}")
    cal = next(d for d in cal_week_view(sun, today)["days"] if d["date"] == today.isoformat())["evs"]
    must(any(x["title"] == "Suzy: Library story time" and x["time"] == "09:00" for x in cal), f"the Calendar block doesn't draw it: {cal}")
    check = [c["title"] for c in brief_view(today, needs=False)["check"]]
    must(check.count("Suzy: Library story time") == 1, f"Today's checklist has her pick twice, or not at all: {check}")
    part = next(x for x in suzy_week_view(today)["days"] if x["date"] == today.isoformat())["parts"][0]
    must(not part["cal"] and (part["plan"] or {}).get("title") == "Library story time", f"her week takes her own event as the calendar's: {part}")
    go(do="suzy", day=today.isoformat(), slot="morning", title="")  # cleared: its event goes (the calendar keeps the row)
    go(do="suzy", day=today.isoformat(), slot="afternoon", title="-")  # None
    must(not now(key) and not now(f"{today.isoformat()}:afternoon") and mine()[eid]["removed"], "clearing a pick or None didn't remove its event")
    look("The Calendar block: Suzy's picks as events at 9:00 and 16:00", "/today")
    return "a pick added, renamed and removed its calendar event (9:00, 16:00); a backup isn't one; drawn in the Calendar, once in Today", "/today"


def t160():
    """Advisor's take on Sprint, Season and Era (owner, 2026-11-30: *the same as today, only the prompt differs*; no AI):
    each page has Today's Advisor section (a small take, a reply bar, ↻, this period's chats); each starts its chat with its
    own words: the sprint's what to get done in the two weeks (season and era goals, the calendar, the sprint before), the
    season's progress and pivot, the era's big picture; each period has its own chat and its own list of chats."""
    from datetime import date
    from html import unescape
    from hq.plan import BRIEF_MARK, add_brief_chat, brief_chat, brief_chats, season_of, set_brief_chat, sprint_of, take_ctx
    today = date.today()
    sid, n = season_of(today), sprint_of(today)
    go = lambda **form: urllib.parse.unquote(press("/d/general/plan", back="/d/general/sprint", **form))
    go(do="era", title="The sample build years", until="about 30", focus="Build it while we're young")
    go(do="season", season=sid, focus="Sample season focus", state="on")
    go(do="sprint", sprint=n, focus="Sample sprint focus: the shed")
    go(do="todo", sprint=n, title="Sample paint the shed")
    for path, base, chats in ((f"/d/general/sprint/{n}", f"/advisor/sprint/{n}", "This sprint's chats"),
                              (f"/d/general/season/{sid}", f"/advisor/season/{sid}", "This season's chats"),
                              ("/d/general/era", "/advisor/era/now", "This era's chats")):
        html = unescape(page(path))
        must('data-k="advisor"' in html and 'id="take-t"' in html and f'action="{base}/say"' in html and "Reply to advisor" in html
             and f'const dyBase = "{base}/take"' in html and chats in html and "dyTakeFresh();" in html and "Open as chat" not in html,
             f"{path} has no Advisor section like Today's (a take, a reply bar, ↻, its chats)")
        must("<iframe" not in html.split('data-k="advisor"')[1][:1500], f"{path}'s Advisor section is the whole chat, not a small take")
        must('data-k="advisor"' not in unescape(page(path + "?embed=1")), f"{path}'s card in a chat has the section")
    must('f.classList.contains("v-take-bar")' in page("/static/plan.js"), "the plan page's script takes over the Advisor bar's Send (it said: that didn't go through)")
    sm = take_ctx("sprint")["message"]()
    must(sm.startswith(f"{BRIEF_MARK}Sprint {n}] ") and "[The brief now, for you; I don't see this part]\nIt's " in sm and "Sample sprint focus: the shed" in sm
         and "Sample paint the shed" in sm and "Sample season focus" in sm and "The sample build years" in sm
         and "try to get done in these two weeks" in sm and "season's and the era's goals" in sm and "the sprint before" in sm
         and "never mention a card" in sm, f"the sprint's take message: {sm[-1500:]}")
    nm = take_ctx("season")["message"]()
    must("Sample season focus" in nm and f"Sprint {n} (now" in nm and "how our progress is going" in nm and "whether we need a pivot" in nm and "Sprints:" in nm,
         f"the season's take message: {nm[-1500:]}")
    em = take_ctx("era")["message"]()
    must("The sample build years" in em and "Build it while we're young" in em and "from far above" in em and "no to-dos" in em, f"the era's take message: {em[-1200:]}")
    must(len({take_ctx(x)["key"] for x in ("sprint", "season", "era")} | {today.isoformat()}) == 4, "two pages share a chat key")
    # each period has its own chat and its own list (Today's list isn't touched)
    k = take_ctx("sprint")["key"]
    todays = brief_chats(today.isoformat())
    rid, _ = session("general", "advisor", [], f"Sprint {n} · sprint take")
    set_brief_chat(k, rid)
    add_brief_chat(k, rid)
    must(brief_chat(k) == rid and brief_chats(k) == [rid] and brief_chats(today.isoformat()) == todays and brief_chats(take_ctx("season")["key"]) == [],
         "a sprint's chat leaked into Today's or the season's")
    r = take_ctx("sprint")["reply"]("Sample: what first?", "A sample take.")
    must(r.startswith(f"{BRIEF_MARK}Sprint {n}] Sample: what first?\n\n[The brief now") and "“A sample take.”" in r and "were for the take only" in r,
         f"a later Send's message: {r[:200]}")
    for bad in ("/advisor/week/1/take", "/advisor/season/nonsense/take"):
        try:
            page(bad)
            must(False, f"{bad} should be refused")
        except urllib.error.HTTPError as e:
            must(e.code == 404, f"{bad}: {e.code}")
    look("Sprint, Season and Era each with the Advisor section near the top (a small take and a reply bar)", "/d/general/sprint")
    return ("Sprint, Season and Era each have Today's Advisor section; each starts its own chat with its own words (the sprint: what to get done, "
            "the season: progress and a pivot, the era: the big picture); own chat and list per period"), "/d/general/sprint"


def t161():
    """Advisor's take on the sprint, season and era, for real (AI, --ai, owner 2026-11-30): each page's Advisor section
    starts its own chat; advisor's first reply names something on that page, shows no card and doesn't talk about the chat."""
    from datetime import date
    from hq.plan import brief_chat, season_of, sprint_of, take_ctx
    today = date.today()
    n, sid = sprint_of(today), season_of(today)
    go = lambda **form: urllib.parse.unquote(press("/d/general/plan", back="/d/general/sprint", **form))
    go(do="era", title="The sample build years", until="about 30", focus="Build it while we're young")
    go(do="season", season=sid, focus="Sample season focus: steady money", state="on")
    go(do="sprint", sprint=n, focus="Sample sprint focus: the shed")
    go(do="todo", sprint=n, title="Sample paint the shed")
    ev = lambda r: json.loads(page(f"/d/general/chat/{r}/events?n=0"))["events"]
    takes = {}
    for scope, base in (("sprint", f"/advisor/sprint/{n}"), ("season", f"/advisor/season/{sid}"), ("era", "/advisor/era/now")):
        page(base + "/take")
        rid = brief_chat(take_ctx(scope)["key"])
        must(rid, f"the {scope} Advisor section didn't start its chat")
        after = wait_for(f"advisor's {scope} take", lambda: any(x["t"] == "done" for x in ev(rid)) and ev(rid), 300)
        takes[scope] = re.sub(r"<suggest>[\s\S]*", "", "".join(e.get("text") or "" for e in after if e["t"] == "text"))
        must(not any(e["t"] == "step" and "view" in json.dumps(e) for e in after), f"advisor showed the {scope} as a card")
        must(not re.search(r"\b(card|this chat|above|let me know|tell me when)\b", takes[scope], re.I), f"the {scope} take talks about the chat or a card: {takes[scope][:400]}")
    must("shed" in takes["sprint"].lower(), f"the sprint's take doesn't name what's on it: {takes['sprint'][:400]}")
    must(re.search(r"pivot|on track|steady|progress", takes["season"], re.I), f"the season's take doesn't speak to progress or a pivot: {takes['season'][:400]}")
    must(re.search(r"build|young|big", takes["era"], re.I), f"the era's take doesn't speak to the big picture: {takes['era'][:400]}")
    shown = wait_for("the take in the section", lambda: (lambda t: not t["busy"] and t["text"] and t)(json.loads(page(f"/advisor/sprint/{n}/take"))), 60)
    must("shed" in shown["text"].lower() and "<suggest>" not in shown["text"], f"the section doesn't show the take: {shown}")
    return f"sprint: {takes['sprint'][:120]} · season: {takes['season'][:100]} · era: {takes['era'][:100]}", "/d/general/sprint"


def t162():
    """The levels look at one another (owner, 2026-11-30: *I am not fast at keeping things up to date, but when I do I need
    help to distribute that information*; no AI): every take's message carries the four levels side by side and, found
    by HQ itself, where they disagree (a sprint to-do done, its season goal still doing; a goal marked done with an open
    to-do); each take is told to say so in a line and offer the change, and to change nothing before a yes."""
    from datetime import date
    from hq.plan import brief_message, out_of_step, reply_message, season_of, sprint_of, stack_text, take_ctx
    today = date.today()
    sid, n = season_of(today), sprint_of(today)
    remember("general", "advisor", kind="fact", subject="goals", title="Goal: sample sauna", text="A sample big goal", key="goal-sauna", frame="goals")
    big = memory_row("general", "Goal: sample sauna")["id"]
    go = lambda **form: press("/d/general/plan", back="/d/general/sprint", **form)
    go(do="season", season=sid, focus="Sample season focus", state="on")
    go(do="goal", season=sid, title="Sample finish the sauna", big=f"general#{big}", big_title="Sample sauna")
    goal = max(r["id"] for r in rows("general", "plan") if r.get("kind") == "goal")
    go(do="goal", id=goal, status="doing")
    go(do="todo", sprint=n, title="Sample sauna roof", goal=goal)
    go(do="todo", sprint=n, title="Sample sauna door", goal=goal)
    ids = {r["title"]: r["id"] for r in rows("general", "plan") if r.get("kind") == "todo"}
    must(out_of_step(today) == [] or not any("Sample finish the sauna" in g for g in out_of_step(today)), f"nothing is done yet but a gap was found: {out_of_step(today)}")
    go(do="todo", id=ids["Sample sauna roof"], status="done")
    go(do="todo", id=ids["Sample sauna door"], status="done")
    gap = [g for g in out_of_step(today) if "Sample finish the sauna" in g]
    must(len(gap) == 1 and "All 2 sprint to-dos" in gap[0] and '"doing"' in gap[0], f"all to-dos done, goal still doing: {out_of_step(today)}")
    st = stack_text(today)
    must("Across the levels:" in st and "Sample season focus" in st and "Sample sauna roof (done)" in st and "Sample finish the sauna (doing" in st and "\n- All 2 sprint to-dos for the season goal \"Sample finish the sauna\"" in st.split("Out of step:")[-1], f"the stack: {st}")  # earlier tests' gaps may come first
    msgs = {"today": brief_message(today), "reply": reply_message("Sample: hi", "A take.", today)} | {s: take_ctx(s)["message"]() for s in ("sprint", "season", "era")}
    for who, m in msgs.items():
        must("Across the levels:" in m and "\n- All 2 sprint to-dos" in m.split("Out of step:")[-1], f"{who}'s message doesn't carry the levels and the gap: {m[-900:]}")
        if who != "reply":
            must("I update things in bursts" in m and "offer to update the other level" in m and "Change nothing before I say yes" in m, f"{who}'s message lacks the rule: {m[-900:]}")
    go(do="goal", id=goal, status="done")  # the season goal follows: nothing out of step any more
    must(not [g for g in out_of_step(today) if "Sample finish the sauna" in g],  # only its own goal: earlier tests may leave gaps of theirs
         f"a goal marked done still shows as a gap: {out_of_step(today)}")
    go(do="todo", sprint=n, title="Sample sauna paint", goal=goal)  # a done goal with an open to-do
    must(any("marked done" in g and "Sample finish the sauna" in g for g in out_of_step(today)), f"a done goal with an open to-do isn't a gap: {out_of_step(today)}")
    return "every take carries today, sprint, season and era side by side and where they disagree (found by HQ); each is told to say so and offer the change, and to change nothing before a yes", "/d/general/sprint"


def t163():
    """The season's take sees what the sprint finished (AI, --ai, owner 2026-11-30): a sprint's to-dos are all done but
    its season goal is still doing; the season's take says so and offers to update it (and changes nothing itself)."""
    from datetime import date
    from hq.plan import brief_chat, season_of, sprint_of, take_ctx
    today = date.today()
    sid, n = season_of(today), sprint_of(today)
    remember("general", "advisor", kind="fact", subject="goals", title="Goal: sample sauna", text="A sample big goal", key="goal-sauna", frame="goals")
    big = memory_row("general", "Goal: sample sauna")["id"]
    go = lambda **form: press("/d/general/plan", back="/d/general/sprint", **form)
    go(do="season", season=sid, focus="Sample season focus", state="on")
    go(do="goal", season=sid, title="Sample finish the sauna", big=f"general#{big}", big_title="Sample sauna")
    goal = max(r["id"] for r in rows("general", "plan") if r.get("kind") == "goal")
    go(do="goal", id=goal, status="doing")
    go(do="todo", sprint=n, title="Sample sauna roof", goal=goal)
    todo = max(r["id"] for r in rows("general", "plan") if r.get("kind") == "todo")
    go(do="todo", id=todo, status="done")
    press(f"/advisor/season/{sid}/take")  # as opening the page does: a fresh take, from the page as it is now
    rid = brief_chat(take_ctx("season")["key"])
    must(rid, "the season's Advisor section didn't start its chat")
    ev = lambda: json.loads(page(f"/d/general/chat/{rid}/events?n=0"))["events"]
    after = wait_for("advisor's season take", lambda: any(x["t"] == "done" for x in ev()) and ev(), 300)
    take = re.sub(r"<suggest>[\s\S]*", "", "".join(e.get("text") or "" for e in after if e["t"] == "text"))
    must("sauna" in take.lower() and re.search(r"done|finished|complete", take, re.I) and re.search(r"want me|shall I|should I|mark|update", take, re.I),
         f"the season's take doesn't say the sauna is finished in the sprint and offer to update the goal: {take[:500]}")
    from hq.plan import read_all
    must(read_all()["goal"][goal]["status"] == "doing", f"advisor changed the goal before a yes: {take[:300]}")
    return f"the season's take: {take[:220]}", "/d/general/season"


def t164():
    """Reach HQ from your phone (phone 1, owner 2026-11-30): HQ listens on 127.0.0.1 only, never on this PC's other
    addresses (Tailscale Serve passes it on); a press from its private ts.net address is taken, one from any other site
    isn't; anything that came through Tailscale Funnel (the public internet) is refused, a page as much as a press."""
    import socket
    from hq.phone import own_origins
    seen = {ip for *_, (ip, *_) in socket.getaddrinfo(socket.gethostname(), None) if not ip.startswith(("127.", "::1"))}
    for ip in seen:  # this PC's LAN, Tailscale and other addresses: nothing answers there
        fam = socket.AF_INET6 if ":" in ip else socket.AF_INET
        with socket.socket(fam) as s:
            s.settimeout(2)
            must(s.connect_ex((ip.split("%")[0], PORT)) != 0, f"HQ answers on {ip}:{PORT}, not only 127.0.0.1")
    name = "sample-pc.tail0000.ts.net"
    must(f"https://{name}" in own_origins(PORT, name) and f"http://localhost:{PORT}" in own_origins(PORT, name), "the private address isn't HQ's own")
    must(own_origins(PORT, None) == {f"http://localhost:{PORT}", f"http://127.0.0.1:{PORT}", f"http://[::1]:{PORT}"}, "without Tailscale HQ takes more than its own pages")
    for bad in ("https://example.com", f"http://{name}", f"https://{name}.example.com", "https://other-pc.tail0000.ts.net", "null"):
        must(bad not in own_origins(PORT, name), f"a press from {bad} would be taken")

    def code(path, method="GET", headers=None):
        req = urllib.request.Request(HQ + path, data=b"" if method == "POST" else None, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code
    must(code("/") == 200, "Home doesn't open")
    must(code("/", headers={"Tailscale-Funnel-Request": "?1"}) == 403, "a page through Funnel was served")
    must(code("/d/general/chat/0/model?model=sonnet", "POST", {"Tailscale-Funnel-Request": "?1", "Origin": HQ}) == 403, "a press through Funnel was taken")
    must(code("/d/general/chat/0/model?model=sonnet", "POST", {"Origin": "https://evil.tail0000.ts.net"}) == 403, "a press from another ts.net page was taken")
    return f"HQ answers on 127.0.0.1 only (not on {len(seen)} other addresses); its private ts.net address counts as its own page; Funnel refused", "/"


def drop_post(text: str, files: list[tuple[str, str, bytes]] = (), phone: bool = False, thumb: bytes = b"") -> tuple[int, str]:
    """Add to the Drop as its box does (multipart), from the laptop's browser or an iPhone's: (status, what HQ said)."""
    import uuid
    b = uuid.uuid4().hex
    nl = "\r\n"
    parts = [f'--{b}{nl}Content-Disposition: form-data; name="text"{nl}{nl}{text}{nl}'.encode()]
    for name, kind, data in files:
        parts.append(f'--{b}{nl}Content-Disposition: form-data; name="files"; filename="{name}"{nl}Content-Type: {kind}{nl}{nl}'.encode() + data + nl.encode())
    if thumb:
        parts.append(f'--{b}{nl}Content-Disposition: form-data; name="thumb0"; filename="thumb.jpg"{nl}Content-Type: image/jpeg{nl}{nl}'.encode() + thumb + nl.encode())
    ua = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Mobile/15E148 Safari/604.1" if phone else "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0"
    req = urllib.request.Request(HQ + "/drop", data=b"".join(parts) + f"--{b}--{nl}".encode(), method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={b}", "User-Agent": ua})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8")


def t165():
    """Drop, slice 1 (owner, 2026-12-01; no AI): one board on Home, the same on phone and laptop. Its box takes pasted or
    typed words, a link, or a photo or file with a note; each shows as a row, newest first, saying where it came from
    (phone or laptop); a photo opens as itself and saves as a file; clear takes a row and its file away; nothing at all
    is refused; giving a file the agent can't read to an agent is refused with a note, nothing started."""
    from hq import drop
    drop.OLD.write_text(json.dumps([{"id": "old1", "kind": "text", "text": "from the first store", "from": "phone", "at": time.time() - 60}]), encoding="utf-8")
    must(drop.get("old1") and drop.get("old1")["text"] == "from the first store" and not drop.OLD.exists(), "the first store's rows weren't moved in")
    for x in drop.items():
        drop.clear(x["id"])
    home = hub()
    for want in ('class="v-drop"', "Paste or type here", 'onpaste="hqDropPaste(event, this.form)"', 'type="file"', ">Add</button>"):
        must(want in home, f"Home's Drop has no {want}")
    must("hqDropPasteBtn" not in home and ">Paste</button>" not in home, "the Drop still has a Paste button (owner, 2026-12-01: paste in the box itself)")
    must(home.find('class="v-drop"') > home.find('class="v-talk"'), "the Drop isn't under Talk to an agent")
    sec = home[home.rfind('<div class="hq-sec', 0, home.find('class="v-drop"')):home.find('class="v-drop"')]
    must("data-open" in sec, "the Drop page doesn't open its Drop (face-lift slice 2, owner 2026-12-01: each its own page)")
    code, said = drop_post("   ")
    must(code == 400 and "Paste or type something first" in said, f"an empty box was taken: {code} {said[:200]}")
    must(drop_post("Gate code for the farm: 4412")[0] == 204, "words weren't taken")
    must(drop_post("https://example.com/sauna-stove", phone=True)[0] == 204, "a link from the phone wasn't taken")
    jpeg = b"\xff\xd8\xff\xe0 a small preview"
    must(drop_post("for the CareATC expense", [("receipt.png", "image/png", sample_png())], phone=True, thumb=jpeg)[0] == 204, "a photo wasn't taken")
    must(drop_post("", [("plan.docx", "application/octet-stream", b"PK a word file")])[0] == 204, "a file wasn't taken")
    rows = drop.items()
    must([r["kind"] for r in rows] == ["file", "photo", "link", "text"], f"the rows aren't newest first as text, link, photo, file: {[r['kind'] for r in rows]}")
    must([r["from"] for r in rows] == ["laptop", "phone", "phone", "laptop"], f"where each came from is wrong: {[r['from'] for r in rows]}")
    home = hub()  # 3 a page, newest first (owner, 2026-12-01: *3 max*)
    for want in ('href="https://example.com/sauna-stove"', "receipt.png", "for the CareATC expense",
                 "plan.docx", "phone · today", "laptop · today", 'aria-label="Open"', 'aria-label="Save"',
                 'aria-label="Give to an agent"', 'aria-label="Clear"', "1–3 of 4", 'href="/more/drop?drop=2"'):
        must(want in home, f"Home's Drop doesn't show {want}")
    must("Gate code for the farm" not in home, "Home's Drop shows more than 3 rows")
    must(f'src="/drop/{drop.items()[1]["id"]}/thumb"' in home, "the photo's row shows the photo, not its small preview")
    with urllib.request.urlopen(f"{HQ}/drop/{drop.items()[1]['id']}/thumb", timeout=30) as r:
        must(r.read() == jpeg and r.headers["Content-Type"] == "image/jpeg", "the preview isn't served")
    with urllib.request.urlopen(f"{HQ}/drop/rows?page=2", timeout=30) as r:  # the rows alone, as the page fetches them
        alone = r.read().decode()
        must(r.headers["X-Count"] == "4" and r.headers["X-Page"] == "2", f"the rows alone don't say 4 in all, page 2: {r.headers['X-Count']} {r.headers['X-Page']}")
    must("Gate code for the farm: 4412" in alone and "receipt.png" not in alone and "<form" not in alone and "Talk to an agent" not in alone,
         "the rows alone aren't just page 2's rows")
    js = page("/static/fold.js")
    for want in ("function hqDropRefresh(", "'/drop/rows?page='", "function hqDropThumb(", "'thumb' + i", " drop\\d+"):
        must(want in js, f"the page doesn't {want} (owner, 2026-12-01: only the Drop is fetched again, with small previews)")
    must("location.reload()" not in js[js.index("async function hqDropAdd("):js.index("function hqDropCopy(")], "Add still reloads all of Home")
    must('onsubmit="hqDropAdd(this); return false"' in home, "Add can send the whole page instead of adding the row")
    older = page("/more/drop?drop=2")
    for want in ("Gate code for the farm: 4412", 'aria-label="Copy"', "4–4 of 4", 'href="/more/drop?drop=1"'):
        must(want in older, f"the Drop's second page doesn't show {want}")
    sec = older[older.rfind('<div class="hq-sec', 0, older.find('class="v-drop"')):older.find('class="v-drop"')]
    must("data-open" in sec, "the Drop's second page opens with the section closed")
    must("receipt.png" not in older, "the second page shows the newest rows too")
    photo = rows[1]
    with urllib.request.urlopen(f"{HQ}/drop/{photo['id']}/file", timeout=30) as r:
        must(r.read() == sample_png() and r.headers["Content-Type"] == "image/png" and not r.headers.get("Content-Disposition"), "the photo doesn't open as itself")
    with urllib.request.urlopen(f"{HQ}/drop/{rows[0]['id']}/file", timeout=30) as r:
        must("attachment" in (r.headers.get("Content-Disposition") or ""), "a Word file isn't saved as a file")
    try:
        urllib.request.urlopen(urllib.request.Request(f"{HQ}/drop/{rows[0]['id']}/agent", data=b"", method="POST"), timeout=30)
        must(False, "a Word file was given to an agent")
    except urllib.error.HTTPError as e:
        must(e.code == 415 and "can't read .docx files yet" in e.read().decode(), f"a Word file wasn't refused with a note: {e.code}")
    msg, files = drop.handed(photo)
    must(msg == "From my Drop: receipt.png (for the CareATC expense)" and files[0]["data"] == sample_png(), f"giving the photo sends {msg!r}")
    must(drop.handed(rows[3])[0] == "From my Drop:\n\nGate code for the farm: 4412", "giving the words sends something else")
    f = drop.file_of(photo)
    press(f"/drop/{photo['id']}/clear")
    must(not drop.get(photo["id"]) and not f.exists(), "clear left the photo or its file")
    must("receipt.png" not in hub(), "a cleared row still shows")
    return "words, a link, a photo with its note and a file each show on Home's Drop, saying phone or laptop; clear takes one away", "/"


def t166():
    """Drop, give to an agent, for real (owner, 2026-12-01; AI, --ai): a row given to an agent opens a new chat with
    advisor whose first message is the row (*From my Drop: ...*), and advisor answers about it: given the gate code,
    it names 4412."""
    from hq import drop
    must(drop_post("The gate code for the farm is 4412. Just say back what the code is, in a few words.")[0] == 204, "words weren't taken")
    row = drop.items()[0]
    where = press(f"/drop/{row['id']}/agent")
    m = re.search(r"/d/general/chat/(\d+)", where)
    must(m, f"give to an agent didn't open a chat with advisor: {where[:200]}")
    rid = int(m.group(1))
    ev = lambda: json.loads(page(f"/d/general/chat/{rid}/events?n=0"))["events"]
    def done():
        e = ev()
        return any(x["t"] == "done" for x in e) and e
    after = wait_for("advisor's reply", done, 300)
    you = next(x for x in after if x["t"] == "you")
    must(you["text"].startswith("From my Drop:") and "4412" in you["text"], f"the chat didn't start with the row: {you['text'][:200]}")
    reply = "".join(x.get("text") or "" for x in after if x["t"] == "text")
    must("4412" in reply, f"advisor didn't answer about the row: {reply[:300]}")
    return "a Drop row given to an agent opened a chat with advisor, which answered with the gate code", f"/d/general/chat/{rid}"


def t168():
    """Phone face-lift, chat first (owner, 2026-12-01; no AI): at phone width the chat page is one surface. HQ's top
    bar folds into the chat's slim header (what's ready elsewhere, a new chat, Home; agent · domain under the name);
    the reply is one row with no box (+, your words, sliders, mic, send); asking other agents, the model and how full
    the chat is slide up from the sliders button with Done; Open in terminal is a row there on the laptop, not on the phone.
    The laptop looks the same (owner, 2026-12-01: *laptop too*)."""
    rid, _ = session("general", "advisor", [], "Sauna stove choice")
    html = page(f"/d/general/chat/{rid}")
    for want in ('class="v-chat-ph"', 'action="/d/general/agent/advisor/session"', 'class="v-chat-sub-ph"', '">advisor · ',
                 'class="hq-plain v-talk-icon v-chat-tune"', 'onclick="hqChatTune()"', 'class="hq-plain v-chat-done"', "function hqChatTune(",
                 "Open in terminal", "Permissions:", 'class="v-chat-empty"', ">Chat with advisor<"):
        must(want in html, f"the chat page has no {want}")
    must("Nothing said yet" not in html, "an empty chat still says Nothing said yet instead of its greeting")
    css = page("/static/hq.css")
    phone = css[css.index("/* Chat face-lift"):]  # every width (owner, 2026-12-01: laptop too)
    for want in (".v-dpage:has(#chat) #topbar{display:none}", ".v-chat-ph{display:flex", "#say .v-talk-box{border:0;background:transparent",
                 "#say .v-talk-bar{display:contents}", ".v-chat-hdr .hq-head{flex:1;min-width:0;padding:0;margin:0}", ".v-dpage:has(#chat) .v-stickybar{background:var(--hq-chat-bar);", "--hq-chat-bar:var(--surface)", "box-shadow:0 0 0 100vmax var(--hq-chat-bar);clip-path:inset(0 -100vmax)}", ".v-col:has(> .v-chat-hdr){padding-top:0}", "#say #chips[hidden]{display:none}", "#suggest[hidden]{display:none}", ".v-chat:empty + .v-chat-empty{display:flex", "align-items:center}", ".v-dpage:has(#chat) .v-chat-under{display:none}",
                 ".v-tune-open .v-chat-under{display:block", ".v-tune-open .v-chat-term{display:none}", "border-bottom:0"):
        must(want in phone, f"at phone width the chat page doesn't have {want}")
    must(".v-tune-open .v-chat-term{display:flex" in phone and "@media (max-width:640px){.v-tune-open .v-chat-term{display:none}}" in phone,
         "Open in terminal isn't in the laptop's settings panel, or is on the phone's")
    for rule in (".v-dpage:has(#chat) .v-msg-agent .v-msg-body>*,.v-dpage:has(#chat) #chat>.v-step{max-width:100%;align-self:stretch}",
                 ):
        must(rule in css, f"the agent's words aren't the whole width (owner, 2026-12-01): {rule}")
    must(".v-msg-agent .v-txt{border:0" not in css, "the agent's words lost their white block (owner, 2026-12-01: keep the block look)")
    return "the chat is one surface on phone and laptop: slim header with ready, new chat and Home; a one-row reply; settings slide up", f"/d/general/chat/{rid}"


def t169():
    """Suggested replies in a chat opened again (owner, 2026-12-01: *I do not see the suggested next messages on the
    desktop but I do on the phone*; no AI): a chat drawn from its file (after an HQ restart, or opened on the other
    device) shows the last reply's suggested replies, as a live chat does, without the block in its words; once you've
    answered, they're gone."""
    stamp = "2026-12-01T12:18:00Z"
    said = lambda who, text: {"type": who, "timestamp": stamp, "message": {"role": who, "model": "claude-sonnet-5-5", "content": [{"type": "text", "text": text}]}}
    reply = "The Harvia M3 fits your barrel sauna.\n\n<suggest>\n- Compare it with the Kuuma\n- What does it cost?\n</suggest>"
    rid, _ = session("general", "advisor", [said("user", "Which stove?"), said("assistant", reply)], "Sauna stove")
    ev = json.loads(page(f"/d/general/chat/{rid}/events?n=0"))["events"]
    sug = [e for e in ev if e["t"] == "suggest"]
    must(sug and sug[-1]["items"] == ["Compare it with the Kuuma", "What does it cost?"], f"the chat opened again has no suggested replies: {sug}")
    must(all("<suggest>" not in (e.get("text") or "") for e in ev), "the suggestion block shows in its words")
    must([e["t"] for e in ev].index("suggest") < [e["t"] for e in ev].index("done"), "the suggestions come after its words were done")
    rid2, _ = session("general", "advisor", [said("user", "Which stove?"), said("assistant", reply), said("user", "Thanks")], "Sauna stove 2")
    ev2 = json.loads(page(f"/d/general/chat/{rid2}/events?n=0"))["events"]
    must(not any(e["t"] == "suggest" for e in ev2), "suggestions still show after you answered")
    return "a chat opened again shows the last reply's suggested replies; gone once you answered", f"/d/general/chat/{rid}"


def t171():
    """Face-lift slice 2, Home (owner, 2026-12-01; no AI): the nav bar is the HQ button, a red number on it when
    something is ready (none when nothing is), and the page's name. HQ opens and closes the sidebar: Home, Ready for
    you, New chat, Recent chats, More (the first 3, then Show 5 more). Home keeps only Talk to an agent, Ready for you
    and What guides us, as they were; Drop and the rest each moved to a page of its own (/more/connectors). The chat's
    header has the HQ button too (owner, 2026-12-01: back, ready and Home went), its sidebar over the chat."""
    from html import unescape
    rid, _ = session("general", "advisor", [], "Face-lift check")
    home = unescape(page("/"))
    for want in ('class="hq-plain v-hqb"', 'onclick="hqSide()"', '<span class="v-nav-name">Home</span>', '<nav class="hq v-side" id="side"',
                 'href="/?open=ready"', 'action="/d/general/agent/advisor/session"', '>Recent chats</div>', '>More</div>', "Show 5 more",
                 "</span>Talk to an agent</span>", "</span>Ready for you</span>", "</span>What guides us</span>"):
        must(want in home, f"Home has no {want}")
    for gone in ('class="v-drop"', "</span>Drop</span></button>", "</span>Groups</span></button>", "</span>Connectors</span></button>",
                 "</span>Toolkits</span></button>", "</span>Map</span></button>", "</span>Running</span></button>"):
        must(gone not in home, f"Home still has {gone}")
    keys = re.findall(r'href="/more/(\w+)"', home)
    must(keys == ["drop", "groups", "running", "schedules", "map", "connectors", "toolkits", "statistics"], f"More isn't Drop, Groups, Running, Schedules, Map, Connectors, Toolkits, Statistics: {keys}")
    must(home.count('v-si-x') == 5 and len(re.findall(r'v-si-x"[^>]*hidden', home)) == 5, "More doesn't show only its first 3")
    n = re.search(r'</span>Ready for you</span><span class="hq-m v-count[^"]*">(\d+)<', home)
    badge = re.search(r'<span class="v-badge">(\d+)</span>', home)
    must(n and (badge.group(1) == n.group(1) if badge else n.group(1) == "0"), f"the HQ button's number isn't Ready for you's count: {badge and badge.group(1)} vs {n and n.group(1)}")
    ready = unescape(page("/?open=ready"))
    must(re.search(r'data-fold data-open>\s*<div[^>]*><button[^>]*><span class="hq-sh-t"><span[^>]*>expand_more</span><span[^>]*>inbox</span>Ready for you', ready)
         and not re.search(r'v-talksec" data-fold data-open', ready), "Ready for you in the sidebar doesn't open it on Home")
    from hq.triggers import SECTION
    for key, title in (("drop", "Drop"), ("groups", "Groups"), ("running", "Running"), ("schedules", SECTION), ("map", "Map"), ("connectors", "Connectors"), ("toolkits", "Toolkits")):
        one = unescape(page(f"/more/{key}"))  # each its own page (owner, 2026-12-01: *I do not want a more page*)
        titles = re.findall(r'<span class="hq-i v-icon" aria-hidden="true">[^<]*</span>([^<]+)</span>', one)
        must(titles == [title] and "data-fold data-open>" in one, f"/more/{key} isn't {title} alone, open: {titles}")
        must(f'<span class="v-nav-name">{"Schedules" if key == "schedules" else title}</span>' in one, f"/more/{key}'s nav bar doesn't name it")
    must('class="v-drop"' in page("/more/drop"), "the Drop page has no Drop")
    must(re.search(r'v-si-x"[^>]*hidden', unescape(page("/more/toolkits"))) is None, "a More item past the first 3 is hidden on its own page")
    chat = page(f"/d/general/chat/{rid}")
    hdr = chat[chat.index('class="hq v-hdr v-chat-hdr"'):chat.index('id="chat"')]
    must('class="v-side v-side-over"' in chat.replace("hq v-side", "v-side") and 'class="hq-plain v-hqb"' in hdr and 'onclick="hqSide()"' in hdr,
         "the chat's header has no HQ button, or its sidebar doesn't lie over the chat")
    must("arrow_back" not in hdr and 'aria-label="Home"' not in hdr and "v-chat-ready" not in hdr and 'action="/d/general/agent/advisor/session"' in hdr,
         "the chat's header still has back, Home or the ready count, or lost New chat")
    css, js = page("/static/hq.css"), page("/static/fold.js")
    for want in ("html.hq-side-on .v-side{transform:none;visibility:visible}", ".v-badge{position:absolute", "@media (max-width:899px)"):
        must(want in css, f"hq.css has no {want}")
    must("function hqSide()" in js and "localStorage.setItem('hqSide'" in js and "function hqSideAll(" in js, "fold.js can't open and close the sidebar")
    return "the nav bar is HQ with its ready number and the page's name; the sidebar has Home, Ready, New chat, Recent chats and More; Home is Talk, Ready and What guides us", "/"


def council_rules(on: bool) -> None:
    """The real advisor's council rules (hq/testbed/council-rules.md), on the copy's advisor only while a council AI test
    runs: the one-line stand-in with them made other tests' answers drift (T89 made a page, 2026-12-02)."""
    adv = folder_of("general") / ".claude" / "agents" / "advisor.md"
    text = adv.read_text(encoding="utf-8")
    base = text.split("\nThe council, the same", 1)[0].rstrip("\n") + "\n"
    adv.write_text(base + ("\n" + (ROOT / "hq" / "testbed" / "council-rules.md").read_text(encoding="utf-8") if on else ""), encoding="utf-8", newline="\n")


def t172():
    """Personalities, the council (owner, 2026-12-02; no AI): a new frame in What guides us, Council: people, books,
    lenses and agents we listen to, each line saying what we take from them; the page shows that line under the name,
    Home counts it. Heard only when asked: recall's `any` and the plan's Suggest leave it out; recall's `council` finds
    it. The council block (who spoke, each with More: dive deeper into one; who passed; where they split) is drawn the
    same by the chat and the Library, and the chat note tells the agent; advisor's test copy has the council rules."""
    from html import unescape
    from jinja2 import Environment, FileSystemLoader
    from hq.blockfmt import add_to
    from hq.chat import COUNCIL_NOTE, SUGGEST_NOTE, council_note
    from hq.memory import FRAMES
    must(FRAMES[-1] == "council", f"council isn't a frame: {FRAMES}")
    for f in ("recall", "remember"):
        must("council" in (ROOT / "toolkits" / "memory" / f"{f}.md").read_text(encoding="utf-8"), f"the memory toolkit's {f} has no council")
    from hq.guides import read_guides
    if not read_guides()["council"]:
        must(council_note({"agent": "advisor"}) == "", "advisor is told about the council's blocks with no council")
    remember("general", "advisor", kind="fact", subject="values", title="Sample Dave Ramsey",
             text="Person. We take: staying out of debt. Not: his views outside money.", frame="council")
    remember("general", "advisor", kind="fact", subject="values", title="Sample money is a means", text="Money is a means", frame="principles")
    must(council_note({"agent": "advisor"}).strip() == COUNCIL_NOTE.strip() and council_note({"agent": "gmail"}) == "",
         "advisor isn't told the council's blocks, or another agent is")
    g = unescape(page("/council"))  # its own page (owner, 2026-12-02: a row like Era's)
    must("People" in g and "Sample Dave Ramsey" in g and '<span class="hq-bk-sub">Person. We take: staying out of debt. Not: his views outside money.</span>' in g,
         "the council page doesn't show the member, under People, with what we take from them")
    gd = unescape(page("/guides"))
    must("Sample Dave Ramsey" not in gd and 'Sample money is a means<span class="hq-bk-sub">principle</span>' in gd,
         "/guides shows the council, or the principle isn't tagged as one")
    h = unescape(hub())
    must('href="/council"' in h and "1 voice" in h, "Home's What guides us has no Council row with its count")
    from hq.guides import council_kind
    must([council_kind(x) for x in ("Person. We take", "Book by X. We take", "Movie. We take", "Character. x", "Lens. x", "Our agent.")]
         == ["People", "Books", "Stories", "Stories", "Lenses", "Others"], "the council's kinds aren't read from how a line starts")
    anyof = skill_as("general", "advisor", "recall", frame="any")
    must("Sample money is a means" in anyof and "Sample Dave Ramsey" not in anyof, f"recall's any doesn't leave the council out: {anyof[:300]}")
    must("Sample Dave Ramsey" in skill_as("general", "advisor", "recall", frame="council"), "recall's council doesn't find the member")
    from hq.plan import context, season_of
    from datetime import date
    must("Sample Dave Ramsey" not in context(season_of(date.today())), "Suggest's context has the council in it")
    must('"type": "council"' not in SUGGEST_NOTE, "the council's blocks are in the note every agent gets (they made T89 drift)")
    must('"type": "council"' in COUNCIL_NOTE and "when the person asks the council or a big decision turns on it" in COUNCIL_NOTE and "never a list of who passed" in COUNCIL_NOTE,
         "the chat note doesn't tell the agent about the council block")
    env = Environment(loader=FileSystemLoader(ROOT / "hq" / "templates"), autoescape=True)
    add_to(env)
    blocks = [{"type": "council", "members": [{"name": "Dave Ramsey", "kind": "person", "text": "Only with <b>cash</b>."},
                                             {"name": "financial-adviser", "kind": "your agent", "text": "$150 fits December."}, {"name": "No words"}],
               "passed": [{"name": "Elon Musk", "text": "I don't care"}], "take": "Two dinners, not <seven>.",
               "against": {"name": "Seneca", "kind": "person", "text": "Is Sunday worth more with family?"}, "split": "long run or now"},
              {"type": "council", "title": "Council", "members": [{"name": "Jesus", "text": "Count the cost."}]},
              {"type": "council"}]
    drawn = []
    for b in blocks:
        chat = draw_chat("<block>" + json.dumps(b) + "</block>").strip()
        lib = env.get_template("block.html").render(b=b)
        lib = lib[lib.index('<div class="hq-bk'):lib.rindex("</div>")].strip()
        must(chat == lib, f"the chat and the Library draw the council differently:\nchat {chat[:700]}\nlib  {lib[:700]}")
        drawn.append(chat)
    full, one, none = drawn
    for want, got, what in (
            ('<div class="hq-bk hq-bk-pick"><div class="hq-bk-h"><span class="hq-i" aria-hidden="true">groups</span>The council<span class="hq-bk-r">3 spoke</span>', full, "a purple card, who spoke counted (the other side too)"),
            ('<div class="hq-bk-b"><div class="hq-bk-row hq-bk-cm hq-bk-take"><span class="hq-bk-cmt"><b>My take</b><span class="hq-bk-cmk">advisor</span><span class="hq-bk-sub">Two dinners, not &lt;seven&gt;.</span></span></div><div class="hq-bk-row hq-bk-cm"><span class="hq-bk-cmt"><b>Dave Ramsey</b>', full, "advisor's take as the first row, then the members"),
            ('<div class="hq-bk-row hq-bk-cm hq-bk-ag"><span class="hq-bk-cmt"><span class="hq-bk-agl">The other side</span><b>Seneca</b><span class="hq-bk-cmk">person</span><span class="hq-bk-sub">Is Sunday worth more with family?</span></span><button type="button" class="hq-btn hq-bk-more" data-say="More from Seneca">More</button></div><div class="hq-bk-vd">', full, "the other side, with More, before where they split"),
            ('<b>Dave Ramsey</b><span class="hq-bk-cmk">person</span><span class="hq-bk-sub">Only with &lt;b&gt;cash&lt;/b&gt;.</span></span><button type="button" class="hq-btn hq-bk-more" data-say="More from Dave Ramsey">More</button>', full, "a member, his words as text, and More"),
            ('<div class="hq-bk-vd">Where they split: long run or now</div>', full, "where they split"),
            ('Council<span class="hq-bk-r">1 spoke</span>', one, "one who spoke"),
            ('No one spoke', none, "an empty one saying so")):
        must(want in got, f"the council block doesn't show {what}: {got[:700]}")
    must("No words" not in full and "Passed" not in full and "Elon Musk" not in full, "a member with nothing to say, or who passed, is drawn (owner, 2026-12-02: no Passed line)")
    stray = draw_chat('<block>{"type": "points", "points": [{"from": "Deep Work", "text": "Protect your best hours."}]}</parameter>\n</block>')
    must("couldn’t be drawn" not in stray and "<b>Deep Work</b>" in stray, f"a block with a stray tag after its JSON isn't drawn (owner, 2026-12-02): {stray[:300]}")
    css = page("/static/hq-views.css")
    for cls in ("hq-bk-cmt", "hq-bk-cmk", "hq-bk-more", "hq-bk-take", "hq-bk-ag", "hq-bk-agl"):
        must("." + cls in css, f"HQ's CSS has no .{cls}")
    adv = (ROOT / "hq" / "testbed" / "council-rules.md").read_text(encoding="utf-8")
    must("*ask the" in adv and "`take` is your own take" in adv and "`against`: always one member" in adv and "*More from <name>*" in adv and "Never on small or practical things" in adv and "The council is voices only" in adv, "advisor's test copy has no council rules")
    must("never an agent" in COUNCIL_NOTE and "your agent" not in COUNCIL_NOTE, "the chat note still puts an agent on the council (owner, 2026-12-02: voices only)")
    return "Council is a frame (what we take from each, Home counts it, any and Suggest leave it out); the council block with your take inside, More, the other side and split; chat and Library the same", "/guides"


def t173():
    council_rules(True)  # the council's rules, only while this runs
    try:
        return _t173()
    finally:
        council_rules(False)


def _t173():
    """Personalities, the council, for real (owner, 2026-12-02; AI, --ai): with three on the council (a money man, a
    builder of rockets, a book), *Ask the council* about Christmas decorations gets advisor's own take and a council
    block with advisor's own take inside it, someone who speaks (not the rocket builder) and one on the other side; a
    light-bulb question gets no council and no good points."""
    for title, text in (("Dave Ramsey", "Person. We take: staying out of debt, spending on a plan. Not: his views outside money."),
                        ("Elon Musk", "Person. We take: first principles and big bets in work and engineering. Not: home, holidays or family life."),
                        ("The 7 Habits", "Book by Stephen Covey. We take: begin with the end in mind, put first things first, family included.")):
        remember("general", "advisor", kind="fact", subject="values", title=title, text=text, frame="council")
    rid = int(re.search(r"/chat/(\d+)", press("/d/general/agent/advisor/session")).group(1))
    press(f"/d/general/chat/{rid}/model?model={os.environ.get('HQ_T88_MODEL', 'sonnet')}")
    reply = chat_turn(rid, "Ask the council: how big should we go on Christmas decorations this year?")
    got = [json.loads(m) for m in re.findall(r"<block>([\s\S]*?)</block>", reply) if '"council"' in m]
    must(len(got) == 1, f"advisor didn't answer with one council block: {reply[:600]}")
    c = got[0]
    spoke = [m.get("name", "") for m in c.get("members") or [] if isinstance(m, dict)]
    ag = c.get("against") if isinstance(c.get("against"), dict) else {}
    must(spoke and not any("Musk" in n for n in spoke), f"nobody spoke, or Elon Musk spoke on Christmas decorations: {spoke}")
    must(str(c.get("take") or "").strip(), f"advisor's own take isn't inside the council: {c}")
    must(ag.get("name") and ag.get("text") and ag["name"] not in spoke, f"nobody else argued the other side: {c}")
    must(not c.get("passed"), f"the council lists who passed: {c.get('passed')}")
    must("This block couldn’t be drawn" not in draw_chat(reply), "the council block couldn't be drawn")
    rid2 = int(re.search(r"/chat/(\d+)", press("/d/general/agent/advisor/session")).group(1))
    press(f"/d/general/chat/{rid2}/model?model={os.environ.get('HQ_T88_MODEL', 'sonnet')}")
    bulb = chat_turn(rid2, "What kind of light bulb do I need for a normal table lamp?")
    must('"council"' not in bulb and '"lesson"' not in bulb and '"points"' not in bulb and "Ramsey" not in bulb and "Ask the council" not in bulb,
         f"the council or a good point came into a light-bulb question: {bulb[:400]}")
    return f"asked: my take, {', '.join(spoke)} spoke, {ag['name']} the other side; the light bulb got no council", f"/d/general/chat/{rid}"


def t174():
    """Learning from the council (owner, 2026-12-02; no AI): the lesson block, one quiet line with a book icon, who it's
    from and More (*More on The Goal's lesson*), drawn the same by the chat and the Library; the chat note tells the
    agent; advisor's card names its council, other agents' don't; advisor's test copy has the lesson rules. Today has
    a Lesson of the day: with no council it says to add some, a kept one shows, and General's lesson skill gets the
    council and who was picked lately."""
    from jinja2 import Environment, FileSystemLoader
    from hq.access import card, card_note
    from hq.blockfmt import add_to
    from hq.chat import COUNCIL_NOTE
    from hq.domains import load_domains
    from hq.parts import load_agents
    must('"type": "points"' in COUNCIL_NOTE and '"side": "other"' in COUNCIL_NOTE and "usually one, two when it helps" in COUNCIL_NOTE, "the chat note doesn't tell the agent about Good points")
    env = Environment(loader=FileSystemLoader(ROOT / "hq" / "templates"), autoescape=True)
    add_to(env)
    drawn = []
    for b in ({"type": "lesson", "from": "The Goal", "text": "Find the <one> bottleneck."}, {"type": "lesson", "text": "No one named"},
              {"type": "points", "points": [{"from": "Dave Ramsey", "text": "Gazelle intensity."}, {"from": "Hunt, Gather, Parent", "text": "Weekends are for the <kids>.", "side": "other"}, {"text": "From nobody"}]}):
        chat = draw_chat("<block>" + json.dumps(b) + "</block>").strip()
        lib = env.get_template("block.html").render(b=b)
        lib = lib[lib.index('<div class="hq-bk'):lib.rindex("</div>")].strip()
        must(chat == lib, f"the chat and the Library draw the lesson differently:\nchat {chat[:500]}\nlib  {lib[:500]}")
        drawn.append(chat)
    must('<div class="hq-bk-lsn"><span class="hq-i" aria-hidden="true">menu_book</span><span class="hq-bk-lsnt"><b>The Goal</b> · Find the &lt;one&gt; bottleneck.</span>'
         '<button type="button" class="hq-btn hq-bk-more" data-say="More on The Goal&#39;s lesson">More</button></div>' in drawn[0], f"the lesson line isn't drawn as it should be: {drawn[0]}")
    must("hq-bk-more" not in drawn[1], "a lesson from no one has More")
    must(drawn[2].startswith('<div class="hq-bk-pts"><div class="hq-bk-lbl">Good points</div><div class="hq-bk-lsn hq-bk-pt"><span class="hq-i" aria-hidden="true">menu_book</span><span class="hq-bk-lsnt"><b>Dave Ramsey</b> · Gazelle intensity.</span><button type="button" class="hq-btn hq-bk-more" data-say="More on Dave Ramsey&#39;s point">More</button></div>')
         and '<b>Hunt, Gather, Parent</b><span class="hq-bk-agl">other side</span> · Weekends are for the &lt;kids&gt;.</span>' in drawn[2] and "From nobody" not in drawn[2],
         f"Good points aren't drawn as they should be: {drawn[2]}")
    must(".hq-bk-lsn" in page("/static/hq-views.css"), "HQ's CSS has no .hq-bk-lsn")
    general = next(d for d in load_domains() if d["name"] == "general")
    agents = {a["name"]: a for a in load_agents(general)}
    from hq.guides import read_guides
    if not read_guides()["council"]:  # alone (T172 may have filled it); never asks the skill: that would be AI
        must(json.loads(page("/today/lesson")).get("said", "").startswith("Add people, books or stories to the council"), "Today's lesson doesn't ask for a council when there's none")
        must("Your council" not in card_note(card(general, agents["advisor"])), "advisor's card names a council that isn't there")
    remember("general", "advisor", kind="fact", subject="values", title="Sample The Goal", text="Book by Eliyahu Goldratt. We take: find the bottleneck.", frame="council")
    n = len(read_guides()["council"])
    must(f"Your council (What guides us › Council, {n};" in card_note(card(general, agents["advisor"])) and "Sample The Goal" in card_note(card(general, agents["advisor"])),
         "advisor's card doesn't name its council")
    other = next((a for n, a in agents.items() if n != "advisor"), None)
    must(other is None or "Your council" not in card_note(card(general, other)), "another agent's card names the council")
    from hq.plan import lesson_context
    from datetime import date
    today = date.today().isoformat()
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "data" / "lesson.json").write_text(json.dumps({"2020-01-01": {"from": "Sample Old Pick", "text": "x"},
                                                            today: {"from": "Sample The Goal", "title": "Sample find the bottleneck", "text": "Sample lesson paragraph."}}), encoding="utf-8")
    ctx = lesson_context()
    must("- Sample The Goal: Book by Eliyahu Goldratt. We take: find the bottleneck." in ctx and "- 2020-01-01: Sample Old Pick" in ctx, f"the lesson skill's context lacks the council or the picks: {ctx}")
    got = json.loads(page("/today/lesson"))
    must(got.get("from") == "Sample The Goal" and got.get("title") == "Sample find the bottleneck" and got.get("text") == "Sample lesson paragraph.", f"Today's kept lesson doesn't come back with its title: {got}")
    t = page("/today")
    must('data-k="lesson"' in t and "Lesson of the day" in t and 'id="lesson-t"' in t and "function dyLesson(" in t and 'v-lesson-t' in t and '"title": "<the title>"' in (folder_of("general") / ".claude" / "skills" / "lesson" / "SKILL.md").read_text(encoding="utf-8"), "Today has no Lesson of the day")
    sk = (folder_of("general") / ".claude" / "skills" / "lesson" / "SKILL.md").read_text(encoding="utf-8")
    must("steps: model" in sk and '"type": "lesson"' in sk and "Never a made-up quote" in sk, "General's lesson skill isn't the model skill it should be")
    adv = (ROOT / "hq" / "testbed" / "council-rules.md").read_text(encoding="utf-8")
    must("Good points" in adv and "*More on <name>'s point*" in adv and "usually one point, two when it helps" in adv, "advisor's test copy has no Good points rules")
    broken = failures()
    must(not broken, "checks fail: " + "; ".join(f"{b['rule']} {b['domain']}/{b['part']}: {b['what']}" for b in broken[:3]))
    return "Good points (from, other side, More) and the lesson line the same in chat and Library; advisor's card names its council; Today's Lesson of the day kept and shown", "/today"


def t176():
    """Quiet asks (owner, 2026-12-02: *one front door that opens up to a bunch of other doors*; advisor *can ask
    financial-adviser quietly*; no AI): an agent's quiet_asks lists agents it asks with no Yes/No card. advisor's first
    ask to financial-adviser in a new session goes straight through the hook; an ask to builder too, its job card
    is its door (owner, 2026-12-07); an ask not on quiet_asks (helper to outsider) still asks first; and HQ's tool server
    treats a quiet ask as already OK'd."""
    session = f"v1tests-quiet-{int(time.time())}"
    adv = (folder_of("general") / ".claude" / "agents" / "advisor.md").read_text(encoding="utf-8")
    must("quiet_asks: [gauchat-finances/financial-adviser]" in adv, "advisor's test copy doesn't ask financial-adviser quietly")
    q = hook("general", "advisor", "mcp__hq__ask_agent", {"agent": "gauchat-finances/financial-adviser", "question": "What's left in groceries this sprint?"}, session)
    must(q["decision"] == "allow", f"a quiet ask was stopped for a Yes/No: {q['decision']} {q['reason'][:200]}")
    door = hook("general", "advisor", "mcp__hq__ask_agent", {"agent": "hq/builder", "question": "What parts does general have?"}, f"{session}-b")
    must(door["decision"] == "allow", f"an ask to builder waited on a first ask (its job card is its door): {door['reason'][:150]}")
    loud = hook("testbed", "helper", "mcp__hq__ask_agent", {"agent": "outsider", "question": "What colour is the sky?"}, f"{session}-c")
    must(loud["decision"] == "deny" and "first ask this session" in loud["reason"], f"an ask not on quiet_asks went through without a Yes: {loud['decision']} {loud['reason'][:150]}")
    src = (ROOT / "hq" / "mcp.py").read_text(encoding="utf-8")
    must('ref in (asker.get("quiet_asks") or [])' in src, "HQ's tool server doesn't treat a quiet ask as OK'd")
    return "advisor asks financial-adviser and builder with no Yes/No card; helper to outsider still asks first", None


def sample_weather(dry: int) -> list[str]:
    """A made-up forecast for a made-up town: rain every day but the one `dry` days from now. Kept fresh, so nothing is
    fetched. The days' dates."""
    from datetime import date, timedelta
    place = {"name": "Sampleton", "lat": 1.0, "lon": 2.0}
    days = []
    for n in range(7):
        rain = n != dry
        part = lambda name, t: {"name": name, "short": "Rain Showers" if rain else "Sunny", "temp": t, "rain": 90 if rain else 0, "wind": 20 if rain else 5}
        days.append({"date": (date.today() + timedelta(days=n)).isoformat(), "icon": "rainy" if rain else "clear_day", "hi": 60 + n, "lo": 40, "short": "Rain Showers" if rain else "Sunny",
                     "rain": 90 if rain else 0, "wind": 10, "parts": [part("Morning", 48), part("Afternoon", 60 + n), part("Night", 41)]})
    (ROOT / "data" / "weather.json").write_text(json.dumps({"place": place, "at": time.time(), "days": days}), encoding="utf-8")
    (folder_of("general") / "weather.json").write_text(json.dumps(place), encoding="utf-8")
    return [d["date"] for d in days]


def no_weather() -> None:
    for p in (folder_of("general") / "weather.json", ROOT / "data" / "weather.json"):
        p.unlink(missing_ok=True)


def t177():
    """Weather (owner, 2026-12-02, drawn in chat; no AI, no internet): the Weather Service's periods and hours read into
    days; with a town set, Today's Days has each day's weather (since 2026-12-13, work item #50: a tab's icon and the
    day's one line, no Weather section); advisor's chats, the day, week and sprint, and Suggest get the forecast and where
    it ends; no town, or a day-old forecast, and nothing is told."""
    from datetime import date, timedelta
    from html import unescape
    from hq import plan, weather
    from hq.chat import weather_note
    per = lambda day, hr, light, t, short, pop, wind: {"startTime": f"{day}T{hr:02}:00:00-06:00", "isDaytime": light, "temperature": t, "shortForecast": short,
                                                       "probabilityOfPrecipitation": {"value": pop}, "windSpeed": wind}
    got = weather.read_forecast([per("2026-12-02", 0, False, 30, "Clear", None, "5 mph"), per("2026-12-02", 6, True, 69, "Partly Sunny", 0, "16 mph"), per("2026-12-02", 18, False, 57, "Rain Showers Likely", 63, "17 mph"),
                                 per("2026-12-03", 6, True, 64, "Rain Showers", 83, "10 to 16 mph"), per("2026-12-03", 18, False, 50, "Clear", 0, "5 mph")],
                                [per("2026-12-02", h, 6 <= h < 18, 40 + h, "Rain Showers" if h >= 22 else "Sunny", 70 if h >= 22 else 0, "5 mph") for h in range(6, 24)]
                                + [per("2026-12-03", h, True, 60, "Rain", 80, "5 mph") for h in range(0, 9)])
    must([(d["date"], d["hi"], d["lo"], d["rain"], d["icon"]) for d in got] == [("2026-12-02", 69, 57, 63, "partly_cloudy_day"), ("2026-12-03", 64, 50, 83, "rainy")], f"the days are off: {got}")
    must([(p["name"], p["short"], p["temp"], p["rain"]) for p in got[0]["parts"]] == [("Morning", "Sunny", 48, 0), ("Afternoon", "Sunny", 57, 0), ("Night", "Rain Showers", 58, 70)], f"the parts are off: {got[0]['parts']}")
    must([p["name"] for p in got[1]["parts"]] == ["Day", "Night"], f"a day the hours don't cover isn't day and night: {got[1]['parts']}")
    no_weather()
    nowx = page("/today")
    must('data-wx="' not in nowx and "v-dy-wx" not in nowx and weather.text() == "" and weather_note({"agent": "advisor"}) == "", "weather shows with no town set")
    try:
        days = sample_weather(2)
        html = unescape(page("/today"))
        # the new Today (owner, 2026-12-13, work item #50): no Weather section; in Days, a day tab's icon and the day's one line
        n = plan.sprint_of(date.today())
        sprint_days = {(plan.sprint_start(n) + timedelta(days=k)).isoformat() for k in range(14)}
        d = html[html.index('data-sec="days"'):]
        must(d.count('class="hq-i v-dy-wx"') == len(sprint_days & set(days)), "a day tab lacks its weather icon")
        must(f'data-wx="{days[0]}"' in d and "Rain Showers · 60° / 40° · rain 90%" in d, "the day's weather line isn't in Days")
        dry = unescape(page(f"/today/day?day={days[2]}")) if days[2] in sprint_days else ""
        must(not dry or (f'data-wx="{days[2]}"' in dry and "Sunny · 62° / 40°" in dry and "rain " not in dry[dry.index('class="v-dl-wx"'):dry.index('id="br-todo"')]),
             "a dry day's tab hasn't its own weather line")
        md = f"{days[6][5:]}"
        for name, t in (("the day", plan.brief_text()), ("the week", plan.week_text()), ("the sprint", plan.sprint_take_text(n)), ("the sprint's Suggest", plan.sprint_context(n)),
                        ("Suzy's week", plan.suzy_context()), ("advisor's chat", weather_note({"agent": "advisor"}))):
            must(t.count("Weather forecast for Sampleton") == 1 and "morning Sunny, 48°" in t and f"No forecast after {md}" in t and "move nothing without our yes" in t, f"{name} doesn't tell the forecast once, with its end")
        must(plan.brief_message().count("Weather forecast") == 1, "the day's chat is told the forecast twice, or not at all")
        must(weather_note({"agent": "gmail"}) == "", "another agent is told the weather")
        k = json.loads((ROOT / "data" / "weather.json").read_text(encoding="utf-8"))
        (ROOT / "data" / "weather.json").write_text(json.dumps(k | {"at": time.time() - 25 * 3600, "place": k["place"]}), encoding="utf-8")
        must(weather.text() == "" and "no forecast right now" in weather.view()["line"], "a day-old forecast is still told")
    finally:
        no_weather()
    return "the service's forecast read into days; in Today's Days, a tab's icon and the day's line; the day, week, sprint, Suggest and advisor's chat get it once, with its end; no town or a day-old one, nothing", "/today"


def t178():
    """Weather, for real (owner, 2026-12-02; AI, --ai): rain every day but one, asked which day to do an outside job,
    advisor picks the dry day."""
    from datetime import date
    try:
        days = sample_weather(3)
        dry = date.fromisoformat(days[3])
        rid = int(re.search(r"/chat/(\d+)", press("/d/general/agent/advisor/session")).group(1))
        press(f"/d/general/chat/{rid}/model?model={os.environ.get('HQ_T88_MODEL', 'sonnet')}")
        reply = chat_turn(rid, "Looking at our week: I want to stain the fence outside. Which one day should I do it? Name just that day.")
        must(re.search(rf"\b{dry:%A}\b|\b{dry:%a}\b|{dry:%m-%d}", reply), f"advisor didn't pick the dry day, {dry:%A}: {reply[:500]}")
    finally:
        no_weather()
    return f"rain all week but {dry:%A}: advisor picked it", f"/d/general/chat/{rid}"


def t175():
    council_rules(True)  # the council's rules, only while this runs
    try:
        return _t175()
    finally:
        council_rules(False)


def _t175():
    """Learning from the council, for real (owner, 2026-12-02; AI, --ai): with The Goal and Atomic Habits on the
    council, General's lesson skill writes today's lesson from one of them, a paragraph; and in a chat about everything
    being behind, advisor answers and ends with Good points from the council."""
    for title, text in (("The Goal", "Book by Eliyahu Goldratt. We take: theory of constraints; find the bottleneck."),
                        ("Atomic Habits", "Book by James Clear. We take: small habits, systems over goals.")):
        remember("general", "advisor", kind="fact", subject="values", title=title, text=text, frame="council")
    (ROOT / "data" / "lesson.json").unlink(missing_ok=True)  # T174's sample lesson, in a full run, isn't today's real one
    got = wait_for("the lesson of the day", lambda: (lambda l: l if l.get("text") or l.get("said") else None)(json.loads(page("/today/lesson"))), 300)
    from hq.guides import read_guides
    must(got.get("text") and got.get("from") in [x["title"] for x in read_guides()["council"]] and 2 <= len(got.get("title", "").split()) <= 6, f"no lesson from the council, with a short title: {got}")
    must(len(re.findall(r"[.!?](\s|$)", got["text"])) >= 3 and "<" not in got["text"], f"the lesson isn't a plain paragraph: {got['text']}")
    rid = int(re.search(r"/chat/(\d+)", press("/d/general/agent/advisor/session")).group(1))
    press(f"/d/general/chat/{rid}/model?model={os.environ.get('HQ_T88_MODEL', 'sonnet')}")
    reply = chat_turn(rid, "I've got four projects going and every one of them is behind. I keep jumping between them. What should I do this week?")
    ps = [json.loads(m) for m in re.findall(r"<block>([\s\S]*?)</block>", reply) if '"points"' in m]
    pts = [x for x in (ps[0].get("points") or []) if isinstance(x, dict)] if len(ps) == 1 else []
    must(1 <= len(pts) <= 2 and any(x.get("from") in [y["title"] for y in read_guides()["council"]] and x.get("text") for x in pts), f"advisor didn't end with Good points from the council: {reply[:700]}")
    ls = [{"from": x.get("from"), "text": x.get("text", "")} for x in pts]
    must('"council"' not in reply, "advisor brought the whole council in unasked")
    return f"lesson of the day from {got['from']}; the chat's good point from {ls[0]['from']}: {ls[0]['text'][:120]}", f"/d/general/chat/{rid}"


t173.__doc__, t175.__doc__ = _t173.__doc__, _t175.__doc__


def t179():
    """The lesson's question and chat (owner, 2026-12-03, drawn in chat; no AI): the skill gets everything about us (every
    area's current memory, What guides us in full, the parts of life asked about lately; the plan, what keeps
    moving, counted from the plan's rows, What guides us) and what was asked lately; a kept question shows on Today with
    where it came from; the bar opens the lesson's own chat, with the lesson as a card over your words there."""
    from datetime import date, timedelta
    from hq.plan import HOME, brief_chat, lesson_areas, lesson_context, lesson_message, set_brief_chat, sprint_of
    today = date.today()
    go = lambda **form: urllib.parse.unquote(press("/d/general/plan", back="/d/general/today", **form))
    go(do="todo", sprint=sprint_of(today), title="Sample stuck porch light", goal="none")
    tid = next(r["id"] for r in rows("general", "plan") if r.get("kind") == "todo" and r["title"] == "Sample stuck porch light")
    from hq.plan import sprint_start
    s = sprint_start(sprint_of(today))
    for k in (3, 5, 4, 7):  # later, later, earlier (not counted), later
        go(do="todo", id=tid, day=(s + timedelta(days=k)).isoformat())
    f = ROOT / "data" / "lesson.json"
    f.parent.mkdir(exist_ok=True)
    had = f.read_text(encoding="utf-8") if f.is_file() else None
    key = f"lesson:{today.isoformat()}"
    kept = {"from": "Sample The Goal", "title": "Sample find the bottleneck", "text": "Sample </lesson> paragraph.", "ask": "Sample: what holds the porch light back?", "ask_from": "your sprint board"}
    try:
        f.write_text(json.dumps({"2020-01-01": {"from": "Sample Old", "text": "x", "ask": "Sample old question?", "part": "health"}, today.isoformat(): kept}), encoding="utf-8")
        remember("gauchat-finances", "financial-adviser", kind="fact", subject="goals", title="Sample emergency fund", text="Sample old amount 111", key="sample-fund")
        remember("gauchat-finances", "financial-adviser", kind="fact", subject="goals", title="Sample emergency fund", text="Sample new amount 222", key="sample-fund")
        remember("general", "advisor", kind="fact", subject="values", title="Sample show up for people", text="Sample words of the value", frame="values")
        remember("general", "advisor", kind="fact", subject="values", title="Sample Council Book", text="Book. We take: sample.", frame="council")
        ctx = lesson_context()
        us = ctx.split("About us, for the question:", 1)[-1]
        must("\nArea: finances\n" in us and "\nArea: general\n" in us and "Sample new amount 222" in us and "Sample old amount 111" not in us
             and "Sample show up for people (general): Sample words of the value" in us.split("Our memory", 1)[0] and "Sample Council Book" not in us,
             f"the lesson doesn't get every area's current memory and What guides us in full: {us[:2500]}")
        must("(asked about health: Sample old question?)" in ctx, "the part of life asked about lately isn't told")
        must({"finances", "general"} <= lesson_areas(), "From can't name an area")
        import hq.plan as plan_mod
        was = plan_mod.LESSON_MAX
        plan_mod.LESSON_MAX = 1
        left = plan_mod.lesson_memory()
        plan_mod.LESSON_MAX = was
        must(len(left) == 1 and "older lines left out" in left[0], f"lines past the limit are dropped without a word: {left[:3]}")
        must("- Sample stuck porch light: its day moved later 2 times" in ctx and "About us, for the question:" in ctx and "Across the levels:" in ctx, f"the lesson skill doesn't get us or what was asked: {ctx[-1500:]}")
        got = json.loads(page("/today/lesson"))
        must(got.get("ask") == kept["ask"] and got.get("ask_from") == "your sprint board", f"the kept question doesn't come back: {got}")
        # one more try when the reply can't be read, and only one; any other refusal isn't tried again
        import hq.record as rec_mod
        import hq.runner as run_mod
        real_run, real_get = run_mod.run_skill, rec_mod.get_run
        good = "```hq-block\n" + json.dumps({"type": "lesson", **{x: kept[x] for x in ("from", "title", "ask", "ask_from")}, "text": "Sample second try."}) + "\n```"
        bad_format = run_mod.Refused("the model didn't reply in HQ's format", 0)
        try:
            for replies, tries, want in (([bad_format, good], 2, "Sample second try."), (["no block", good], 2, "Sample second try."), ([good], 1, "Sample second try."),
                                         ([bad_format, bad_format, good], 2, None), ([run_mod.Refused("over its budget", 0), good], 1, None)):
                calls = []
                def fake_run(*a, **k):
                    calls.append(1)
                    x = replies[len(calls) - 1]
                    if isinstance(x, Exception):
                        raise x
                    return len(calls), {}
                run_mod.run_skill, rec_mod.get_run = fake_run, lambda n: {"result": replies[n - 1]}
                plan_mod._make_lesson(today.isoformat())
                now = json.loads(f.read_text(encoding="utf-8"))[today.isoformat()]
                must(len(calls) == tries and now.get("text") == want and (want or now.get("said")), f"the lesson's second try: {len(calls)} tries (want {tries}), kept {now}")
        finally:
            run_mod.run_skill, rec_mod.get_run = real_run, real_get
        f.write_text(json.dumps({today.isoformat(): kept}), encoding="utf-8")
        html = page("/today")
        must(all(x in html for x in ('id="lesson-askt"', "For you today", 'action="/today/lesson/say"', "Answer, or ask about the lesson", 'id="lesson-bar"', '"From: " + l.ask_from')),
             "Today has no question or bar under the lesson")
        must(press("/today/lesson/say", message="") == "/today" and not brief_chat(key), "an empty Send started a chat")
        m = lesson_message("Sample: the wiring", kept)
        must("Sample stuck porch light" in m and "save nothing before I say yes" in m, f"the lesson's chat lacks the day or the rules: {m[-600:]}")
        src = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
        js = src[src.index("function hqBriefOf("):src.index("function hqRemember(")]
        js += "\nprocess.stdout.write(JSON.stringify({words: hqBriefOf(" + json.dumps(m) + "), card: hqLessonOf(" + json.dumps(m) + "), none: hqLessonOf('hello')}));"
        j = Path(tempfile.mkdtemp(prefix="hq-draw-")) / "lesson.js"
        j.write_text(js, encoding="utf-8")
        try:
            r = json.loads(subprocess.run(["node", str(j)], capture_output=True, timeout=30, check=True).stdout.decode("utf-8"))
        finally:
            shutil.rmtree(j.parent, ignore_errors=True)
        must(r["words"] == "Sample: the wiring" and r["none"] is None and (r["card"] or {}).get("ask") == kept["ask"] and r["card"]["text"] == kept["text"],
             f"the chat doesn't show your words with the lesson over them: {r}")
        must("hqLessonOf(e.text)" in src and ".v-lesson-card" in page("/static/hq-views.css"), "the chat doesn't draw the lesson's card")
        rid, _ = session("general", "advisor", [], "Lesson · Sample")
        set_brief_chat(key, rid)
        must(press("/today/lesson/say", message="") == f"/d/{HOME}/chat/{rid}", "the bar doesn't go on in the lesson's chat")
        sk = (folder_of("general") / ".claude" / "skills" / "lesson" / "SKILL.md").read_text(encoding="utf-8")
        must('"ask_from"' in sk and '"part"' in sk and "never a made-up fact" in sk and "are the main place to look" in sk and "The rest of our" in sk, "the lesson skill doesn't ask a question")
    finally:
        set_brief_chat(key, 0)
        f.unlink(missing_ok=True) if had is None else f.write_text(had, encoding="utf-8")
        go(do="todo", id=tid, status="dropped")
    return "the skill gets us and what keeps moving; the question, its From and the bar on Today; the lesson's own chat, the lesson over your words", "/today"


def t181():
    """Statistics (HQ learns piece 1, owner 2026-12-03; no AI): the sidebar has it; each sprint's counts match the record
    (a run, a crash, a refused call; a test domain's runs don't count); opening a page adds one to it, by its kind and
    never which one; every page carries the counter; a bad press counts nothing."""
    import sqlite3
    from hq.record import write_run
    from hq.stats import DB, page_name, statistics_for
    row = lambda st, tab, name: next((r for t in st["tabs"] if t["name"] == tab for r in t["rows"] if r["name"] == name), None)
    num = lambda st, tab, name: int((row(st, tab, name) or {"cells": ["0"]})["cells"][-1].replace("–", "0"))
    was, now = statistics_for(), time.time()
    run = lambda **k: write_run(**({"domain": "general", "kind": "skill", "what": "sample-count", "title": "Sample", "started_by": "human",
                                    "outcome": "done", "state": "done", "started": now - 2, "ended": now, "cost": {"tokens": 1200}} | k))
    for _ in range(3):
        run()
    run(outcome="denied: HQ hit an error (SampleError)", state="stopped", cost=None)
    run(kind="denial", what="sample-agent", outcome="denied: sample-agent can't touch that", state="stopped", cost=None)
    run(domain="testbed", what="sample-practice")
    got = statistics_for()
    must(num(got, "Use", "sample-count") == 4, f"4 runs show as {num(got, 'Use', 'sample-count')}")
    must(num(got, "Errors", "Crashes") == num(was, "Errors", "Crashes") + 1, "the crash isn't counted once")
    must(num(got, "Errors", "Refused: sample-agent") == 1, "the refused call isn't counted")
    must(row(got, "Use", "sample-practice") is None, "a test domain's run is counted")
    must(row(got, "Speed", "sample-count")["cells"][-1] == "2.0 s", f"the middle run isn't 2.0 s: {row(got, 'Speed', 'sample-count')['cells']}")
    must(row(got, "Tokens", "sample-count")["cells"][-1] == "4k", f"3 x 1,200 tokens show as {row(got, 'Tokens', 'sample-count')['cells']}")
    def post(body: bytes) -> int:
        try:
            with urllib.request.urlopen(urllib.request.Request(HQ + "/api/tracked", data=body, headers={"Content-Type": "application/json"}, method="POST"), timeout=30) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code
    had = {p: num(got, "Pages", p) for p in ("Home", "Chat")}
    must(post(b'{"path": "/", "events": [{"k": "open"}]}') == 200 and post(b'{"path": "/d/general/chat/7", "events": [{"k": "open"}]}') == 200, "a page open isn't taken")
    must(post(b"nothing") == 400 and post(b'{"path": 5, "events": []}') == 400, "a bad page open is taken")
    after = statistics_for()
    must(all(num(after, "Pages", p) == n + 1 for p, n in had.items()), "opening Home and a chat didn't add one to each")
    with sqlite3.connect(DB) as db:
        must(not [p for (p,) in db.execute("select distinct page from opens") if "/" in p or "7" in p], "which page it was is kept")
    must(page_name("/d/some-name") == "Domain pages" and page_name("/nowhere/at/all") == "Other pages", "a page's name says which one")
    for path in ("/", "/today", "/more/statistics", "/map"):
        must("/static/track.js" in page(path), f"{path} doesn't count its opens")
    html = page("/more/statistics")
    must('href="/more/statistics"' in html.split('id="side"')[1].split("</nav>")[0], "the sidebar has no Statistics")
    for want in ("Chats started", "Crashes per 100 runs", ">Use</button>", ">Errors</button>", ">Speed</button>", ">Tokens</button>", ">Your choices</button>", ">Pages</button>", "sample-count"):
        must(want in html, f"Statistics has no {want}")
    must("Sprint 1 · " in page("/more/statistics?n=1"), "an earlier sprint doesn't open")
    return "the counts match the record, test domains left out; a page open adds one, by its kind; the page and its tabs", "/more/statistics"


def t182():
    """Every element is measured (HQ learns piece 2, owner 2026-12-03; no AI): nothing on HQ's pages that can be clicked,
    typed in or dragged is without a name; a use is kept by its page, part and name, with how long it took; a page's load,
    stay and errors too; no chat's title, person, typed word or address is ever kept, whatever the page sends."""
    import sqlite3
    from hq.elements import element, missing
    from hq.stats import DB, statistics_for
    left = missing()
    must(not left, "no name yet, add it to hq/elements.py: " + " · ".join(left[:6]))
    must(element(["sec:weather", "title:Weather"], ["fn:hqFold", "cls:hq-sh"]) == ("Weather", "Open or close"), "Today's Weather isn't told apart")
    must(element(["sec:suzy-week"], ["fn:hqFold"])[0] == "Suzy's week", "Suzy's week isn't told apart")
    must(element(["id:side"], ["to:/d/general/chat/7"]) == ("Side menu", "Recent chats"), "Recent chats isn't told apart")
    must(element(["id:side"], ["cls:v-si-x", "to:/more/map"]) == ("Side menu", "More › Map"), "More isn't told apart")
    must(element([], ["fn:hqBrandNew"])[1] == "No name yet (hqBrandNew)", "a new one isn't shown as needing a name")
    def post(path: str, *events) -> None:
        body = json.dumps({"path": path, "events": list(events)}).encode()
        with urllib.request.urlopen(urllib.request.Request(HQ + "/api/tracked", data=body, headers={"Content-Type": "application/json"}, method="POST"), timeout=30) as r:
            must(r.status == 200, "what a page saw isn't taken")
    for took in (100, 120, 400):
        post("/today", {"k": "use", "area": ["sec:weather"], "saw": ["fn:hqFold"], "ms": took, "after": 6000})
    post("/today", {"k": "load", "ms": 1500, "after": 900}, {"k": "stay", "ms": 60000}, {"k": "seen", "area": ["sec:weather"]},
         {"k": "error", "what": "fold.js:12"})
    secret = "Zebulon"
    post(f"/d/{secret}/chat/9", {"k": "use", "area": [f"title:{secret}"], "saw": [f"label:{secret}", f"field:{secret}", f"to:/d/{secret}", f"attr:data-say={secret}"], "ms": 1},
         {"k": "use", "area": [], "saw": [f"label:{secret} says hi", f"track:{secret}"]}, {"k": "error", "what": f"{secret} broke"}, {"k": secret}, {"k": "use", "saw": 5}, 7,
         {"k": "load", "ms": "soon"}, {"k": "seen", "area": [f"title:{secret}"]})
    with sqlite3.connect(DB) as db:
        kept = str(db.execute("select * from events").fetchall()) + str(db.execute("select * from opens").fetchall())
    must(secret not in kept and "/d/" not in kept, "something a page showed is kept")
    st = statistics_for()
    tab = {t["name"]: t["rows"] for t in st["tabs"]}
    row = lambda t, name, sub: next((r for r in tab[t] if r["name"] == name and r["sub"] == sub), None)
    r = row("Elements", "Open or close", "Today › Weather")
    must(r and r["cells"][-1] == "3" and "Opens in 120 ms" in r["detail"] and "Tap after 6.0 s" in r["detail"], f"3 opens of Weather show as {r}")
    must(row("Clicks", "Open or close", "Today › Weather")["cells"][-1] == "120 ms", "how long Weather takes isn't shown")
    must(row("Page loads", "Today", "")["cells"][-1] == "1.5 s" and "HQ took 900 ms" in row("Page loads", "Today", "")["detail"], "Today's load isn't shown")
    must(row("Time on page", "Today", "")["cells"][-1] == "60 s" and row("On screen", "Weather", "Today"), "time on Today, or Weather on screen, isn't shown")
    must(row("Errors", "Page error: Today", "fold.js:12"), "a page's error isn't shown")
    must(row("Elements", "Tick a to-do", "not used yet"), "one never used doesn't show as 0")
    html = page("/more/statistics")
    for want in (">Elements</button>", ">Clicks</button>", ">Page loads</button>", ">Time on page</button>", ">On screen</button>", "hqStatFind"):
        must(want in html, f"Statistics has no {want}")
    for path in ("/", "/today", "/d/general", "/more/drop"):
        must("/static/track.js" in page(path), f"{path} isn't listened to")
    return "every element has a name; uses, clicks, loads, stays and errors are kept by name only, with how long each took", "/more/statistics"


def t183():
    """Tell HQ on Improve HQ (HQ learns piece 3, owner 2026-12-03; a plain list, owner 2026-12-07; no AI): in the side
    menu; each kind sent is an open line on the page with the page it came from, never a run or in Ready for you; Close
    moves it to Closed, Open again brings it back; an empty one, a made-up kind or a closed one closed again keeps
    nothing; a session closes one with python -m hq.helping; Statistics counts them, never their words. One list (owner,
    2026-12-08): a search (words, marked, or #N) and a Filter (open, closed; the three kinds; more than one at once),
    newest sent first, 8 a page with Newer and Older; Close lands back on the same page."""
    from hq import helping
    from hq.stats import DB as STATS, statistics_for
    side = page("/").split('id="side"')[1].split("</nav>")[0]
    must(side.index(">New chat<") < side.index('href="/work"') and ">Work<" in side and ">HQ help<" not in side, "the side menu has no Improve HQ under New chat")
    must(side.index('href="/"') < side.index('href="/today"') < side.index(">Ready for you<"), "the side menu has no Today under Home (owner, 2026-12-02)")
    body = json.dumps({"path": "/today", "events": [{"k": "error", "what": "fold.js:77"}]}).encode()
    urllib.request.urlopen(urllib.request.Request(HQ + "/api/tracked", data=body, headers={"Content-Type": "application/json"}, method="POST"), timeout=30).close()
    was = helping.counts()
    for kind, text in (("broke", "Sample <b>weather</b> won't open"), ("friction", "Sample too much scrolling"), ("idea", "Sample week on Home")):
        must(press("/help", kind=kind, text=text, came="/today") == "/work?sent=1", f"{kind} wasn't sent")
    must(press("/help", kind="idea", text="   ", came="/") == "/work?empty=1" and press("/help", kind="spam", text="Sample", came="/") == "/work?empty=1", "an empty or made-up one was taken")
    must(helping.counts() == (was[0] + 3, was[1]), "three weren't kept")
    line = next(i for i in helping.items() if i["kind"] == "broke" and i["text"].startswith("Sample"))
    iid = line["id"]
    must(not line["run"] and line["error"] == "fold.js:77" and line["page"] == "Today", f"a line is a run, or lacks its page and error: {line}")
    html = page("/help")  # an old link lands on Improve HQ (owner, 2026-12-04)
    lines = lambda h: h.split('id="lines"')[1].split('id="imp-end"')[0] if 'id="lines"' in h else ""
    opened = lines(html)
    must('id="tell"' in html and 'aria-label="Add work"' in html and 'name="kind"' not in html and html.index('id="tell"') < html.index('id="imp-find"') < html.index('id="lines"') < html.index('id="imp-end"')
         and "#list.v-imp-sec{overflow:visible}" in (ROOT / "hq" / "static" / "hq.css").read_text(encoding="utf-8") and 'placeholder="Search work, or #15"' in html
         and all(f'name="s" value="{x}" checked' in html for x in ("needs", "working", "queued", "waiting")) and 'name="s" value="closed">' in html and 'name="pl" value="hq" checked' in html,
         "Improve HQ isn't Add work (words only), then the table with a search and a Filter (every open status, hq)")
    row = next(r for r in opened.split("<tr ")[1:] if f"/work/{iid}" in r)
    must("Sample &lt;b&gt;weather&lt;/b&gt; won&#39;t open" in row and "<b>weather</b>" not in html and ">hq<" in row and ">Waiting<" in row, f"an open line isn't a row of plain words, hq, Waiting: {row[:300]}")
    must(row.count(f'action="/work/{iid}/session"') == 1 and 'aria-label="Start"' in row and "play_arrow" in row and "/help/" not in row and "Suggest" not in html and "read sprint" not in html, "a Waiting row has no Start, or more than it needs")
    must("Added · it starts by itself" in page("/work?sent=1") and "Write what it is first" in page("/help?empty=1"), "adding isn't told")
    for w in helping.find(["working", "queued"], [], "", 0)["lines"]:  # nothing else Working: this one starts at once (step 8)
        helping.set_state(w["id"], "closed")
    must(press("/help", text="Sample no kind at all", came="/") == "/work?sent=1" and helping.items()[0]["kind"] == "" and helping.items()[0]["status"] == "working",
         "work with no kind isn't kept and started (owner, 2026-12-11)")
    helping.set_state(helping.items()[0]["id"], "closed")
    must(press("/help", kind="idea", text="Sample elsewhere", came="//evil.example/x") == "/work?sent=1" and helping.items()[0]["path"] == "", "an address outside HQ is kept")
    ready = page("/?open=ready")
    must("Sample &lt;b&gt;weather" not in ready and "Sample too much scrolling" not in ready, "a line is in Ready for you")
    must(press(f"/help/{iid}", state="closed", why="Sample reason") == "/work", "Close wasn't taken")
    html = page("/work")
    shut = lines(page("/work?f=1&s=closed"))
    must("Sample &lt;b&gt;weather" in shut and "Sample &lt;b&gt;weather" not in lines(html) and "v-imp-s-closed" in shut and 'aria-label="Start"' not in shut, "a closed line isn't under the Closed filter, marked Closed")
    both = lines(page("/work?f=1&s=waiting&s=closed&q=Sample"))
    must("<mark>Sample</mark> &lt;b&gt;weather" in both and "<mark>Sample</mark> too much scrolling" in both and "v-imp-s-closed" in both and "v-imp-s-waiting" in both, "Waiting and Closed together don't show both, each marked")
    # search (words or #N), kinds, and 8 a page, newest first (owner, 2026-12-08)
    found = lines(page("/work?q=scrolling"))
    must("<mark>scrolling</mark>" in found and "Sample week on Home" not in found and "1 item matching" in page("/work?q=scrolling"), "a search doesn't narrow the list and mark the words")
    must(f"/work/{iid}" in lines(page(f"/work?f=1&s=waiting&s=closed&q=%23{iid}")) and lines(page(f"/work?f=1&s=waiting&s=closed&q=%23{iid}")).count('class="v-imp-tr"') == 1,
         "#N doesn't find just that line")
    week = next(i for i in helping.items() if i["text"] == "Sample week on Home")
    with helping.connect() as db:
        db.execute("update items set place = 'sample-place' where id = ?", (week["id"],))
    there = page("/work?f=1&s=waiting&pl=sample-place&q=Sample")
    must("week on Home" in lines(there) and "too much scrolling" not in lines(there) and 'name="pl" value="sample-place" checked' in there and "week on Home" in lines(page("/work?f=1&s=waiting&q=Sample"))
         and "week on Home" not in lines(page("/work?f=1&s=waiting&pl=hq&q=Sample")),
         "the place filter doesn't narrow it, or every place isn't shown by default (the Work area, 2026-12-13)")
    for n in range(9):
        helping.send("idea", f"Sample paging {n}", "/")
    first = page("/work?q=Sample+paging")
    must(lines(first).count('class="v-imp-tr"') == 8 and "1–8 of 9" in first and "Older ›" in first and "‹ Newer" not in first
         and lines(first).index("paging</mark> 8") < lines(first).index("paging</mark> 1"), "the list isn't 8 a page, newest first")
    older = re.search(r'href="([^"]+)">Older', first).group(1).replace("&amp;", "&")
    second = page(older)
    must(lines(second).count('class="v-imp-tr"') == 1 and "paging</mark> 0" in lines(second) and "‹ Newer" in second and "9–9 of 9" in second, "Older doesn't show the rest")
    must(press(f"/help/{helping.find(['waiting'], [], 'Sample paging 0')['lines'][0]['id']}", state="closed", back=older) == older, "Close doesn't land back on the same page of the list")
    for path, state in ((f"/help/{iid}", "closed"), (f"/help/{iid}", "maybe"), ("/help/999999", "closed")):
        try:
            press(path, state=state)
            raise Fail(f"{path} took {state}")
        except urllib.error.HTTPError as e:
            must(e.code == 404, f"{path} {state}: {e.code}")
    tab = {r["name"]: r["cells"][-1] for t in statistics_for()["tabs"] if t["name"] == "Help" for r in t["rows"]}
    must(int(tab["Something broke"]) >= 1 and int(tab["Idea"]) >= 2 and int(tab["Closed"]) >= 1, f"Statistics counts {tab}")
    must(b"too much scrolling" not in STATS.read_bytes(), "its words went into Statistics")
    must(press(f"/help/{iid}", state="open") == "/work" and "&lt;b&gt;<mark>weather</mark>" in lines(page("/work?q=weather")), "opened again, it isn't back in the open list")
    out = subprocess.run([sys.executable, "-m", "hq.helping", "closed", str(iid), "Sample", "done"], cwd=ROOT, capture_output=True, text=True, creationflags=NO_WINDOW)
    must(out.returncode == 0 and next(i for i in helping.items(True) if i["id"] == iid)["why"] == "Sample done", "a session can't close it")
    for i in helping.items():  # leave nothing open for the tests after
        if i["text"].startswith("Sample"):
            helping.set_state(i["id"], "closed")
    return "Add work: kept Waiting with its page and error (a kind or none), never in Ready for you; one table with search (words, #N), Filter (status, place) and 8 a page; Close, Open again, closed by a session; counted, never its words", "/work"


def t184():
    """Thumbs and your choices (HQ learns piece 4, owner 2026-12-03; no AI): a thumb on a reply is kept with why, changed,
    and taken back; the chat opened again has it; what was said can be read back from it; a bad one keeps nothing; its
    words never reach Statistics; replies tried again, stopped and edited, question cards answered, and an offer changed
    before it's saved are counted."""
    from datetime import datetime
    from hq import thumbs
    from hq.stats import DB as STATS, statistics_for
    at = lambda n: datetime.fromtimestamp(time.time() - 600 + n).astimezone().isoformat()
    you = lambda n, text: {"type": "user", "uuid": f"u{n}", "timestamp": at(n), "message": {"content": text}}
    says = lambda n, text: {"type": "assistant", "uuid": f"a{n}", "timestamp": at(n), "message": {"content": [{"type": "text", "text": text}]}}
    card = '<block>{"type": "choice", "question": "Which?", "options": [{"label": "Sample red"}, "Sample blue"]}</block>'
    form = '<block>{"type": "form", "fields": [{"label": "Sample size"}]}</block>'
    before = statistics_for()
    rid, f = session("general", "advisor", [you(1, "Sample first"), says(2, "Sample answer one " + card), you(3, "Sample red"), says(4, "Sample answer two " + form),
                                            you(5, "[Try again · shorter] Answer my last message again, shorter."), says(6, "Sample three " + card),
                                            you(7, "Something else"), says(8, "Sample four"), you(9, "[Request interrupted by user]")], "Sample thumbs")
    base = f"/d/general/chat/{rid}"
    def send(**form) -> int:
        try:
            return urllib.request.urlopen(urllib.request.Request(HQ + base + "/thumb", data=urllib.parse.urlencode(form, doseq=True).encode(), method="POST"), timeout=30).status
        except urllib.error.HTTPError as e:
            return e.code
    must(send(turn=2, thumb="up") == 204 and send(turn=2, thumb="up", why=" Sample because ") == 204, "a thumb up isn't taken")
    must(send(turn=1, thumb="down", pick=["Too long", "Sample made up"], why="Sample \"zebulon\" <b>why</b>") == 204, "a thumb down isn't taken")
    for bad in ({"turn": 0, "thumb": "up"}, {"turn": "x", "thumb": "up"}, {"turn": 3, "thumb": "sideways"}, {"thumb": "up"}):
        must(send(**bad) == 400, f"a bad thumb was taken: {bad}")
    got = thumbs.of_chat(f.stem)
    must(got == {2: {"thumb": "up", "picks": [], "why": "Sample because"}, 1: {"thumb": "down", "picks": ["Too long"], "why": 'Sample "zebulon" <b>why</b>'}}, f"kept as {got}")
    import html as h
    html = page(base)
    raw = re.search(r'data-thumbs="([^"]*)"', html)
    must(raw and json.loads(h.unescape(raw.group(1)))["1"]["why"] == 'Sample "zebulon" <b>why</b>', "the chat opened again doesn't have its thumbs")
    must("<b>why</b>" not in html and "thumbs(d, tools);" in html and "What was good?" in html and "What was wrong?" in html and "Too long" in html, "the page can't draw them")
    must("v-thumb-b" in html and ".v-thumb-b.v-on .hq-i{color:var(--ink);-webkit-text-stroke" in (ROOT / "hq" / "static" / "hq.css").read_text(encoding="utf-8"), "a picked thumb isn't bold")
    back = thumbs.said("general", f.stem, 2)
    must(back and back["you"] == "Sample red" and back["reply"].startswith("Sample answer two"), f"what was said around it reads as {back}")
    must([r["said"]["you"] for r in thumbs.since(time.time() - 60) if r["session"] == f.stem] == ["Sample red", "Sample first"], "the sprint's end can't read them all")
    chat_text = f.read_bytes()
    f.unlink()  # Claude Code removed the chat: the copy kept with each thumb is still there
    must([r["said"] and r["said"]["reply"][:17] for r in thumbs.since(time.time() - 60) if r["session"] == f.stem] == ["Sample answer two", "Sample answer one"], "a thumb's words are gone with its chat")
    f.write_bytes(chat_text)
    must(thumbs.said("general", "no-such-chat", 1) is None, "a chat that's gone says something")
    out = subprocess.run([sys.executable, "-m", "hq.thumbs"], cwd=ROOT, capture_output=True, encoding="utf-8", creationflags=NO_WINDOW)
    must(out.returncode == 0 and "Sample because" in out.stdout and "Sample answer two" in out.stdout, f"a session can't read them: {out.stderr[-300:]}")
    after = statistics_for()
    tab = lambda st: {r["name"]: r for t in st["tabs"] if t["name"] == "Your choices" for r in t["rows"]}
    was, now = tab(before), tab(after)
    num = lambda rows, name, pat: [int(x) for x in re.search(pat, rows[name]["detail"]).groups()]
    of = r"(\d+) on (\d+) replies"
    for name, add in (("Try again per 100 replies", 1), ("Stopped per 100 replies", 1), ("Your message edited per 100 replies", 0), ("Thumbs up per 100 replies", 1), ("Thumbs down per 100 replies", 1)):
        a, b = num(was, name, of), num(now, name, of)
        must(b[0] == a[0] + add and b[1] == a[1] + 4, f"{name}: {a} then {b}")
    a, b = (num(x, "Question cards answered", r"(\d+) of (\d+) cards") for x in (was, now))
    must(b == [a[0] + 1, a[1] + 3], f"3 cards, 1 answered with the card: {a} then {b}")
    must(now["Thumbs down: Too long"]["cells"][-1] == "1" and "advisor 1" in now["Thumbs up per 100 replies"]["detail"], "a pick, or whose reply it was, isn't counted")
    must(b"zebulon" not in STATS.read_bytes() and "zebulon" not in page("/more/statistics"), "its words went into Statistics")
    must(send(turn=2, thumb="") == 204 and 2 not in thumbs.of_chat(f.stem) and b"Sample answer two" not in str([dict(r) for r in thumbs.connect().execute("select * from thumbs")]).encode(), "a thumb, or its copy, isn't taken back")
    from hq import offers
    oid = os.urandom(4).hex()
    offers.DIR.mkdir(parents=True, exist_ok=True)
    line = lambda text: {"domain": "general", "section": "goals", "kind": "note", "title": "Sample " + text, "text": text, "state": "ask", "new_card": ""}
    offers.save(oid, {"id": oid, "home": "general", "agent": "advisor", "session": f.stem, "when": time.time(), "items": [line("one"), line("two")]})
    offers.decide(oid, 0, "ok", what="one")
    offers.decide(oid, 1, "ok", what="two, changed")
    items = offers.load(oid)["items"]
    must([bool(x.get("edited")) for x in items] == [False, True], f"an offer you changed first isn't told apart: {items}")
    send(turn=1, thumb="")
    return "a thumb is kept with why, shown again, read back with what was said, taken back; choices counted, never their words", base


def t185():
    """Pick one of two (HQ learns piece 5, owner 2026-12-03; no AI, the rewrite is played): a drawn reply that qualifies
    has a second version, others don't; the page has it, never which way it is; opened, picked, why, undone, until your
    next message; the agent hears a picked rewrite once; ignored keeps no words; read back and counted, never the words;
    a message that can't be drawn still goes."""
    import html as h
    from hq import pairs
    from hq.stats import DB as STATS, statistics_for
    pairs.connect().close()
    at = "2026-12-03T12:00:00Z"
    a = "Most likely too much water. Let the top inch of soil dry out before you water again, and tip out what sits in the saucer. If only the oldest leaves are yellow, it needs feeding instead, sample zebulon."
    a += " Cold drafts by the window do it too, so move it back."
    b = "Let the top inch of soil dry out before you water again, and tip out what sits in the saucer: most likely too much water. Only the oldest leaves yellow? Then it needs feeding instead, sample zebulon. Move it back from the window too, as cold drafts do it."
    rid, f = session("general", "advisor", [{"type": "user", "uuid": "u1", "timestamp": at, "message": {"content": "Sample basil"}},
                                            {"type": "assistant", "uuid": "a1", "timestamp": at, "message": {"content": [{"type": "text", "text": a}]}}], "Sample two")
    sid, base = f.stem, f"/d/general/chat/{rid}"
    def draw(turn, way="what", follows=None):
        with pairs.connect() as db:
            db.execute("insert or replace into meta values ('every', '1')")
        pairs.sending(sid, turn, "general", "advisor", follows, draw=True)
        with pairs.connect() as db:
            db.execute("update pairs set first = ?, side = 'second' where session = ? and turn = ?", (way, sid, turn))
            db.execute("delete from meta where key = 'every'")
    ev = lambda text=a, more=(): [{"t": "you", "text": "Sample basil"}, *more, {"t": "agent"}, {"t": "text", "text": text}, {"t": "done"}]
    asked = []
    tell = lambda you, reply, way, model: asked.append((you, reply, way)) or b
    try:
        block = lambda j: a + "\n<block>" + json.dumps(j) + "</block>"
        for bad, why in ((ev("Short."), "too short"), (ev(a + " It costs $40."), "money"), (ev(more=[{"t": "step"}]), "it did something"), (ev(more=[{"t": "stopped"}]), "stopped"),
                         (ev(block({"type": "choice", "question": "Which?"})), "a card that asks"), (ev(a + "<block>{bad</block>"), "a block that can't be read"),
                         ([{"t": "you", "text": "x"}] + ev(), "you wrote into it")):
            draw(1)
            must(not pairs.second(sid, 1, bad, tell=tell) and not pairs.drawn(sid, 1), f"a reply that doesn't qualify got a second version: {why}")
        must(not asked, "the rewrite was asked for a reply that doesn't qualify")
        for bad in ("", a, b[:90], b + " " * 0 + b, b + " Use 37 drops.", b + " It costs $9."):
            draw(1)
            must(not pairs.second(sid, 1, ev(), tell=lambda *x: bad), f"a bad rewrite is shown: {bad[-40:]}")
        pairs.sending(sid, 1, "general", "advisor", draw=True)
        must(pairs.every() == 0 and not pairs.drawn(sid, 1), "the tests' 0 still draws")
        draw(1)
        told = pairs.news(sid)
        must(any(w[1] in told for w in pairs.WAYS.values()) and not pairs.news(sid), f"the agent hears {told!r}, or twice")
        must(pairs.second(sid, 1, ev(a + "\n<suggest>\nMore\n</suggest>"), tell=tell) and asked[-1] == ("Sample basil", a, "why"), f"the rewrite got {asked[-1:]}")
        raw = lambda: json.loads(h.unescape(re.search(r'data-pairs="([^"]*)"', page(base)).group(1)))
        got = raw()
        must(got["1"]["b"] == b and got["1"]["side"] == "second" and set(got["1"]) == {"a", "b", "side", "pick", "why", "closed"}, f"the page has {got}")
        text = page(base)
        for s in ("view_column_2", "'Two versions'", "Click the better one", "Picked", "'Undo'", "Why, if you like", "pairsSettle();"):
            must(s in text, f"the page can't draw {s}")
        def send(**form) -> int:
            try:
                return urllib.request.urlopen(urllib.request.Request(HQ + base + "/pair", data=urllib.parse.urlencode(form).encode(), method="POST"), timeout=30).status
            except urllib.error.HTTPError as e:
                return e.code
        for bad in ({"turn": 1, "do": "pick"}, {"turn": 1, "do": "pick", "pick": "third"}, {"turn": 2, "do": "open"}, {"turn": "x", "do": "open"}, {"turn": 1, "do": "eat"}, {"turn": 1, "do": "why", "why": "early"}):
            must(send(**bad) == 409, f"taken: {bad}")
        must(send(turn=1, do="open") == 204 and send(turn=1, do="pick", pick="second") == 204 and send(turn=1, do="why", why=" Sample wobble ") == 204 and raw()["1"]["why"] == "Sample wobble", "a pick or its why isn't kept")
        must(send(turn=1, do="undo") == 204 and raw()["1"]["pick"] == "" and raw()["1"]["why"] == "" and raw()["1"]["b"] == b, "undo doesn't take it back")
        must(send(turn=1, do="pick", pick="first") == 204 and send(turn=1, do="undo") == 204 and send(turn=1, do="pick", pick="second") == 204 and send(turn=1, do="why", why="Sample wobble") == 204, "can't pick the other one after Undo")
        from hq import thumbs
        must(thumbs.said("general", sid, 1)["reply"] == b, "a thumb keeps the reply you didn't pick")
        pairs.sending(sid, 2, "general", "advisor")
        told = pairs.news(sid)
        must(b in told and a not in told and not pairs.news(sid), "the agent doesn't hear the version you picked, or hears it twice")
        must(send(turn=1, do="undo") == 409 and raw()["1"]["pick"] == "second" and raw()["1"]["closed"] == 1, "a pick can still change after your next message, or is gone")
        pairs.sending(sid, 2, "general", "advisor", follows=0)
        must(not pairs.news(sid), "gone back to before the pick, it still hears it")
        mine = [r for r in pairs.since(time.time() - 600) if r["session"] == sid]
        must(len(mine) == 1 and mine[0]["way"] == "why" and mine[0]["why"] == "Sample wobble", f"the sprint's end reads {mine}")
        out = subprocess.run([sys.executable, "-m", "hq.pairs"], cwd=ROOT, capture_output=True, encoding="utf-8", creationflags=NO_WINDOW)
        must(out.returncode == 0 and "Sample wobble" in out.stdout and "Starts with why" in out.stdout, f"a session can't read them: {out.stderr[-300:]}")
        late = ev() + [{"t": "you", "text": "Sample more"}, {"t": "agent"}, {"t": "text", "text": a}, {"t": "done"}]
        draw(2)
        must(pairs.second(sid, 2, late, tell=tell), "the second reply has none")
        pairs.sending(sid, 3, "general", "advisor")  # ignored
        with pairs.connect() as db:
            left = dict(db.execute("select * from pairs where session = ? and turn = 2", (sid,)).fetchone())
        must(left["a"] == left["b"] == left["you"] == "" and "2" not in raw(), "an ignored one keeps its words, or still shows")
        draw(3)
        three = late + [{"t": "you", "text": "Sample third"}, {"t": "agent"}, {"t": "text", "text": a}, {"t": "done"}]
        must(not pairs.second(sid, 3, three, tell=lambda *x: pairs.sending(sid, 4, "general", "advisor") or b), "a rewrite that came after your next message is shown")
        tab = {r["name"]: r["cells"][-1] for t in statistics_for()["tabs"] if t["name"] == "Your choices" for r in t["rows"]}
        must((tab["Two versions"], tab["Two versions: opened"], tab["Two versions: picked"], tab["Picked: starts with why"], tab["Picked: starts with what to do"], tab["Picked: the one shown first"]) == ("2", "1", "1", "1", "0", "0"), f"counted as {tab}")
        must(b"wobble" not in STATS.read_bytes() and b"zebulon" not in STATS.read_bytes(), "its words went into Statistics")
        src = (ROOT / "hq" / "chat.py").read_text(encoding="utf-8")
        must("your message always goes" in src and 'draw=pair and not files and not marked and not self.replying' in src, "a message may wait on it")
    finally:
        with pairs.connect() as db:
            db.execute("delete from meta where key = 'every'")
    return "a second version where it fits; opened, picked, why, undone until the next message; the agent hears the one picked; never the words in Statistics", base


def t200():
    """A day's to-dos are in the Calendar too (owner, 2026-12-06; no AI): one added to a day's list shows under that day
    in the Calendar, with a box, in grey; ticked or taken off, it's gone; it isn't counted as an event. Since 2026-12-13
    (work item #50) Today has no Calendar section: it's in that day's list in Days, with a box, not as an event; ticked it
    shows ticked, as the list does; taken off, it's gone."""
    from datetime import date, timedelta
    from html import unescape
    from hq.plan import read_all
    day = date.today() + timedelta(days=1)
    title = f"T200 sample {int(time.time())}"
    go = lambda **form: press("/d/general/plan", back="/d/general/today", **form)
    go(do="item", title=title, day=day.isoformat())
    iid = next(i for i, t in read_all().get("item", {}).items() if t.get("title") == title)
    # the new Today (owner, 2026-12-13, work item #50): no Calendar section; the day's to-do is in that day's list in Days

    def row():
        lst = unescape(page(f"/today/day?day={day.isoformat()}"))
        lst = lst[lst.index('id="br-todo"'):]
        return next((r for r in lst.split('<div class="v-pl-li')[1:] if f'data-title="{title}"' in r), "")
    r = row()
    must(f'data-id="{iid}"' in r and "check_box_outline_blank" in r and "Take it off the list" in r and "the calendar keeps it" not in r,
         f"a day's to-do isn't in the day's list with a box, or it shows as a calendar event: {r[:300]}")
    go(do="item", id=iid, status="done")
    r = row()
    must("v-br-done" in r and "check_box</span>" in r, "a ticked to-do isn't shown ticked in the day's list")
    go(do="item", id=iid, status="to do")
    must("check_box_outline_blank" in row(), "unticked, it doesn't come back")
    go(do="item", id=iid, status="dropped")
    must(row() == "", "taken off, it stays in the day's list")
    return f"{title} on {day}: in the day's list with a box, not as a calendar event; ticked shows ticked; taken off, gone", "/today"


def t199():
    """A day tab shows its day first (owner, 2026-12-06; no AI): HQ draws a day's Days section alone, the same as in the
    whole page; a click picks the tab at once, dims the day and says Loading until it's here, and never draws a day you
    left; the days ahead are those sections, not whole pages."""
    from datetime import date, timedelta
    from html import unescape
    from hq.plan import sprint_of, sprint_start
    start = sprint_start(sprint_of(date.today()))
    for d in (start, start + timedelta(days=4), start + timedelta(days=13)):
        one, whole = page(f"/today/day?day={d}").strip(), page(f"/today/blocks?day={d}")
        must(one.split("#}", 1)[1].strip() in whole if one.startswith("{#") else one in whole, f"{d}: the Days section alone isn't the page's")
        must('data-sec="days"' in one and f'data-day="{d}" onclick="dyDay(this); return false" aria-selected="true"' in unescape(one)
             and 'data-sec="board"' not in one, f"{d}: not just its Days section, with its tab picked")
    dj, css = page("/static/day.js"), page("/static/hq.css")
    must('sec.classList.add("v-dy-loading")' in dj and '"Loading " +' in dj and ".v-dy-loading .v-secbody>" in css, "no sign while a day loads")
    must("if (brDay === d) dyPut(h);" in dj and 't.toggleAttribute("aria-selected", t === a)' in dj, "a day you left can be drawn, or the tab isn't picked at once")
    return "a day's Days section alone matches the page's; a click picks the tab, shows Loading, never draws a day you left", "/today"


def t198():
    """Many tabs don't keep HQ busy (owner, 2026-12-06; no AI): a page reloads only for a run it shows, not for a chat,
    what an agent started in one, or your own plan change, and always once a run waits on you; the day page never
    reloads whole, it asks a quick question every few seconds and fetches its blocks only when the answer changed; it
    fetches ahead only each day's Days section, after any day you clicked."""
    from datetime import date
    from hq.web import day_sig, loud
    run = lambda **kw: {"id": 1, "state": "running", "kind": "skill", "what": "x", "started_by": "human"} | kw
    must(loud(run()) and loud(run(started_by="schedule")), "a run you or a schedule started doesn't reload pages")
    must(not loud(run(kind="session")) and not loud(run(started_by="agent:general/advisor")) and not loud(run(what="plan")),
         "a chat, an agent's run in it, or your own plan change reloads every page")
    must(loud(run(what="plan", state="waiting")) and loud(run(kind="session", state="paused")), "a run waiting on you doesn't show")
    a = day_sig()
    must(day_sig() == a and json.loads(page("/today/sig"))["sig"] == a, "the day page's question changes with nothing done")
    title = f"T198 sample {int(time.time())}"
    press("/d/general/plan", back="/d/general/today", do="item", title=title, day=date.today().isoformat())
    b = day_sig()
    must(b != a, "a change on the day doesn't change the day page's question")
    js, dj = page("/static/brief.js"), page("/static/day.js")
    must("window.hqChat = true;" in js and 'fetch("/today/sig")' in js and "}, 5000);" not in js, "the day page still reloads whole or fetches every 5 s")
    must('fetch(dyDaySrc(d))' in dj and "if (dyWant) await dyWant;" in dj, "the day page fetches whole pages ahead, or before the day you clicked")
    return "only runs a page shows reload it; the day page fetches its blocks only after a change, days ahead one section at a time", "/today"


def t197():
    """Days and changes don't wait (owner, 2026-12-06; no AI): a domain's data/ changing (each plan change writes it)
    and other sessions' copies of HQ never rerun the checks, but a login written in data/ is still found at once; a day
    tab never draws a day you left, and the other days are fetched one at a time, nearest first."""
    from hq.checks import ROOT as top, data_logins, files_key
    folder = Path(tempfile.mkdtemp(prefix="t197-"))
    try:
        (folder / "domain.md").write_text("---\ntitle: T197\n---\n", encoding="utf-8")
        (folder / "data").mkdir()
        dom = [{"name": "t197", "folder": folder}]
        before = files_key(dom)
        (folder / "data" / "plan.json").write_text("[]", encoding="utf-8")
        must(files_key(dom) == before, "a change in a domain's data/ reruns the checks")
        (folder / "domain.md").write_text("---\ntitle: T197 b\n---\n", encoding="utf-8")
        must(files_key(dom) != before, "a changed domain.md doesn't rerun the checks")
        must(not data_logins(dom), "a clean data/ has a login")
        (folder / "data" / "note.md").write_text("sample key: sk-ant-api03-" + "x" * 40 + "\n", encoding="utf-8")
        must([f["rule"] for f in data_logins(dom)] == ["C18"], f"a login in data/ isn't found: {data_logins(dom)}")
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    wt = top / ".claude" / "worktrees" / "t197-sample"  # its own empty folder, the only thing it takes away again
    wt.mkdir(parents=True, exist_ok=True)
    try:
        must(not any("worktrees" in str(x[0]) for x in files_key([])[1:]), "other sessions' copies of HQ are checked")
    finally:
        wt.rmdir()
    js, dj = page("/static/brief.js"), page("/static/day.js")
    must("if (src !== brSrc) return;" in js, "a slow answer for a day you left is drawn over the one you picked")
    must("const round = ++dyRound" in dj and "nearest day first" in dj and "function dyStale" in dj, "days aren't fetched one at a time")
    return "data changes and worktrees leave the checks alone, a login in data/ is still found; day tabs never jump", "/today"


def t196():
    """Plan with AI takes a note on a full week (owner, 2026-12-06; no AI): with a note, a pick may take the place of one
    we picked, a swap included, her rules still checked, and it says what it was; without one, ours stay; the context
    lists ours for the note to change; Keep all saves a change only when its `was` is what's there now."""
    from datetime import date
    from hq.plan import read_all, suzy_check, suzy_context, suzy_list, week_of
    today = date.today()
    sun = week_of(today)
    go = lambda **form: press("/d/general/plan", back="/d/general/today", **form)
    cal = folder_of("general") / "data" / "calendar.json"
    cal.parent.mkdir(parents=True, exist_ok=True)
    cal.write_text("[]", encoding="utf-8")
    time.sleep(1.1)
    A, B = [o["title"] for o in suzy_list(today)][:2]
    d = today.isoformat()
    go(do="suzy", day=d, slot="morning", title=A)
    go(do="suzy", day=d, slot="afternoon", title=B)
    swap = [{"day": d, "slot": "morning", "title": B}, {"day": d, "slot": "afternoon", "title": A}]
    _, br = suzy_check(swap)
    must(len(br) == 2 and all(x["why"] == "that slot isn't empty" for x in br), f"with no note, ours were changed: {br}")
    kept, br = suzy_check(swap, change=True)
    must(not br and [x["was"] for x in kept] == [A, B], f"a swap from a note: kept {kept}, broken {br}")
    ctx = suzy_context(today, "swap these two")
    must("Already picked" in ctx and f"{d} morning: {A}" in ctx.split("Already picked")[1], f"the context: {ctx[-600:]}")
    must("Already picked" not in suzy_context(today), "the context offers ours to change with no note")
    r = json.loads(press("/suzy/week/keep", day=sun.isoformat(), picks=json.dumps(kept)))
    must(r["kept"] == 2, f"Keep all of a swap: {r}")
    saved = read_all().get("suzy", {}).get(d, {})
    must(saved.get("morning") == B and saved.get("afternoon") == A, f"the swap wasn't saved: {saved}")
    must("x.was" in page("/static/brief.js"), "the block doesn't show a change over ours")
    return f"a note swapped {A} and {B} on {d}; with no note they stayed; Keep all saved the swap", "/suzy/week"


def t195():
    """Pages don't redo the checks for nothing (owner, 2026-12-06; no AI): HQ writing in its data folder, as it does every
    few seconds, leaves the checks' answer standing; a part file changing still makes them run again."""
    from hq.checks import files_key
    from hq.domains import ROOT as top, load_domains
    before = files_key(load_domains())
    note = top / "data" / "t195-note.json"
    note.write_text("{}", encoding="utf-8")
    try:
        must(files_key(load_domains()) == before, "a file written in data/ makes every page redo the checks")
    finally:
        note.unlink(missing_ok=True)
    part = top / "domain.md"
    text = part.read_bytes()
    part.write_bytes(text + b"\n")
    try:
        must(files_key(load_domains()) != before, "a changed part file doesn't make the checks run again")
    finally:
        part.write_bytes(text)
    return "HQ's own writes leave the checks alone; a changed part file still reruns them", "/"


def t187():
    """Tables keep words whole (owner, 2026-12-04; no AI): a reply may break a long word anywhere, but a table's cells
    don't take that from it, so a squeezed table never shows He / ll / o; a table too wide slides sideways."""
    css = page("/static/hq.css")
    must(".v-table th,.v-table td,.hq-bk-tbl th,.hq-bk-tbl td{word-break:normal;overflow-wrap:normal}" in css, "table cells can break a word anywhere")
    views = page("/static/hq-views.css")
    must(".v-table{overflow-x:auto" in css and ".hq-bk-tw{overflow-x:auto" in views, "a table too wide doesn't slide sideways")
    return "tables keep words whole and slide sideways when too wide", "/"


def t186():
    """Pick one of two, for real (owner, 2026-12-03; AI, --ai): two drawn messages to advisor, one told each way round:
    the first asked with advice gets a second version (checked by script: same length and numbers); picked, advisor goes
    on from it, quoting its first words, not its own."""
    from hq import pairs
    with pairs.connect() as db:
        db.execute("insert or replace into meta values ('every', '1')")
    try:
        rid = int(re.search(r"/chat/(\d+)", press("/talk", agent="general/advisor", message="Without looking anything up: why do basil leaves turn yellow, and what should I do? About 100 words, plain paragraphs, no blocks.")).group(1))
        ev = lambda: json.loads(page(f"/d/general/chat/{rid}/events?n=0"))["events"]
        wait_for("advisor's reply", lambda: any(e["t"] == "done" for e in ev()), 300)
        press(f"/d/general/chat/{rid}/model?model={os.environ.get('HQ_T88_MODEL', 'sonnet')}")  # what it goes on with, like the real advisor
        two = wait_for("its second version", lambda: next((e for e in ev() if e["t"] == "pair"), None), 240)
        must(pairs.same(two["a"], two["b"]), f"not the same content: {two}")
        must(two["a"].split()[:6] != two["b"].split()[:6], f"both start the same: {two}")
        press(f"/d/general/chat/{rid}/pair", turn=1, do="pick", pick="second")
        with pairs.connect() as db:
            db.execute("update meta set value = '0' where key = 'every'")
        press(f"/d/general/chat/{rid}/say", message="Quote the first sentence of your last reply word for word. Nothing else, no blocks.")
        wait_for("advisor's answer", lambda: sum(e["t"] == "done" for e in ev()) >= 2, 300)
        events = ev()
        last = max(i for i, e in enumerate(events) if e["t"] == "you")
        said = "".join(e["text"] for e in events[last:] if e["t"] == "text")
        words = lambda t: re.sub(r"\W+", " ", t).lower().strip()
        head = lambda t: " ".join(words(t).split()[:5])
        must(head(two["b"]) in words(said) and head(two["a"]) not in words(said), f"advisor goes on from the other one: {said!r}\npicked {two['b'][:120]!r}\nits own {two['a'][:120]!r}")
        must(not re.search("preferred|picked|version", said, re.I), "it mentions the pick")
    finally:
        with pairs.connect() as db:
            db.execute("delete from meta where key = 'every'")
    return f"two versions: {two['a'][:60]!r} and {two['b'][:60]!r}; it went on from the one picked", f"/d/general/chat/{rid}"


def t188():
    """HQ noticed, off for now (HQ learns piece 6, owner 2026-12-04; off, owner 2026-12-07; no AI): HQ never reads a
    sprint by itself and Improve HQ has no read; when called, the sheet puts first the pages you waited on most (how
    often × how long), then one slow every time however rarely opened, with thumbs and what you sent in your words; a
    read keeps at most 3 flaws, none whose numbers aren't on the sheet or that you said no to, and waits on no one; Agree
    puts it on the list as friction found by HQ (not counted as yours), Not a flaw and Later go on the next sheet."""
    from hq import helping, improve, record, thumbs
    from hq.plan import sprint_of
    from hq.stats import connect as stats
    n, now = sprint_of(date.today()), time.time()
    with improve.connect() as db:
        db.execute("delete from flaws"); db.execute("delete from reads")
    page("/")
    must(not improve.connect().execute("select 1 from reads").fetchone() and improve.ready() == [], "HQ read by itself, or Ready for you has Improve HQ")
    with stats() as db:
        db.executemany("insert into events values ('load', ?, '', '', ?, ?, null)",
                       [("Chat", now - 60, 2000)] * 20 + [("Today", now - 60, 300)] * 30 + [("Map", now - 60, 3000)] * 2)
    thumbs.keep("sample-improve", 1, 1, "general", "advisor", "down", ["Too long"], "Sample just tell me the number")
    with thumbs.connect() as db:
        db.execute("update thumbs set you = 'Sample how much is left?', reply = 'Sample a long reply' where session = 'sample-improve'")
    mine = helping.send("friction", "Sample weather hides my brief", "/today")
    was_top = improve.TOP
    improve.TOP = 2
    try:
        sh = improve.sheet()
    finally:
        improve.TOP = was_top
    waited = sh.split("## Pages you waited on most")[1].split("##")[0]
    slow = sh.split("## Pages slow every time")[1].split("##")[0]
    must(-1 < waited.find("Chat: 20 times, the middle one 2.0 s, 40.0 s waited in all") < waited.find("Today: ") and "Map" not in waited, f"waited on most isn't by all the time waited:\n{waited}")
    must("Map: 2 times, the middle one 3.0 s" in slow, f"a page slow every time isn't there:\n{slow}")
    must("what was wrong: Too long · why: Sample just tell me the number" in sh and "you: Sample how much is left?" in sh, "a thumb isn't on the sheet with its words")
    must("Friction · from Today" in sh and "Sample weather hides my brief" in sh, "what you sent isn't on the sheet")
    fake = lambda text, model="": json.dumps({"shows": ["Sample chats open slowly"], "flaws": [
        {"title": "Opening a chat is slow", "where": "Chat", "proof": "20 times, the middle one 2.0 s, 40.0 s waited in all."},
        {"title": "Advisor runs long", "where": "advisor", "proof": "You said: Sample just tell me the number."},
        {"title": "Map is slow", "where": "Map", "proof": "The middle one 3.0 s."},
        {"title": "Made up", "where": "Today", "proof": "Opened 777 times."}]})
    rid = improve.read(n, False, tell=fake)
    r = improve.last()
    must(r["id"] == rid and [f["title"] for f in r["flaws"]] == ["Opening a chat is slow", "Advisor runs long", "Map is slow"], f"the read kept {[f['title'] for f in r['flaws']]}")
    must("what HQ noticed" not in page("/?open=ready") and "Opening a chat is slow" not in page("/work"), "a read waits in Ready for you, or shows on Improve HQ")
    ids = [f["id"] for f in r["flaws"]]
    for fid, what in zip(ids, ("agree", "no", "later")):
        must(improve.answer(fid, what), f"{what} wasn't taken")
    found = next(i for i in helping.items() if i["text"].startswith("Opening a chat is slow"))
    must(found["kind"] == "friction" and found["by"] == "hq" and found["page"] == "Chat", f"Agree didn't put it on the list: {found}")
    must(f"/work/{found['id']}" in page(f"/work?q=%23{found['id']}").split('id="lines"')[1] and "found by HQ" in page(f"/work/{found['id']}"), "an agreed flaw isn't an open line, found by HQ")
    must(len(helping.for_statistics()) == len([i for i in helping.items() + helping.items(True) if not i["by"]]), "a flaw HQ found counts as one you sent")
    nxt = improve.sheet()
    must("Opening a chat is slow (Chat)" in nxt.split("## Already known")[1].split("##")[0], "an agreed one isn't under Already known")
    must("Advisor runs long (advisor)" in nxt.split("## Not a flaw")[1].split("##")[0], "a no isn't on the next sheet")
    must("Map is slow (Map)" in nxt.split("## Put off last time")[1], "a later isn't on the next sheet")
    must(all(f["title"] != "Advisor runs long" for f in improve.checked(fake(""), nxt, improve._past(n)[1])[1]), "a no came back")
    improve.answer(ids[0], "no")
    must(helping.connect().execute("select state from items where id = ?", (found["id"],)).fetchone()[0] == "closed", "changed from Agree, its line is still open")
    must(not improve.answer(ids[0], "maybe") and not improve.answer(999999, "agree"), "a made-up answer or flaw was taken")
    helping.set_state(mine, "closed")
    with thumbs.connect() as db:
        db.execute("delete from thumbs where session = 'sample-improve'")
    with improve.connect() as db:
        db.execute("delete from flaws"); db.execute("delete from reads")
    return "HQ never reads by itself; called, the sheet puts pages by time waited, then slow every time; 3 flaws kept of 4; Agree, Not a flaw and Later each where they belong", "/work"


def t189():
    """Improve HQ, for real (owner, 2026-12-04; AI, --ai): a sheet where chats open slowly and often, advisor's replies
    were thumbed down as too long, and you said Weather being slow is not a flaw: the read names at most 3 flaws, each
    with where and a proof whose numbers are all on the sheet, opening a chat among them, none about Weather."""
    from hq import improve
    from hq.plan import sprint_of
    from hq.stats import connect as stats
    n, now = sprint_of(date.today()), time.time()
    with improve.connect() as db:
        db.execute("delete from flaws"); db.execute("delete from reads")
        db.execute("insert into reads (sprint, upto, whole, at, state) values (?, ?, 1, ?, 'ready')", (n - 1, now - 86400, now - 86400))
        db.execute("insert into flaws (read, sprint, title, place, proof, answer, at) values (last_insert_rowid(), ?, 'Weather opens slowly', 'Today › Weather', "
                   "'The middle one 4.1 s.', 'no', ?)", (n - 1, now - 86400))
    with stats() as db:
        db.executemany("insert into events values ('load', ?, '', '', ?, ?, null)", [("Chat", now - 60, 3200)] * 40 + [("Today", now - 60, 250)] * 30)
        db.executemany("insert into events values ('use', 'Today', 'Weather', 'Open or close', ?, 4100, null)", [(now - 60,)] * 12)
    from hq import thumbs
    for i in range(1, 6):
        thumbs.keep("sample-improve-ai", i, 1, "general", "advisor", "down", ["Too long"], "Sample shorter please")
    with thumbs.connect() as db:
        db.execute("update thumbs set you = 'Sample what should I cook tonight?', reply = 'Sample: ' || replace(hex(zeroblob(400)), '0', 'very long ') where session = 'sample-improve-ai'")
    try:
        rid = improve.read(n, False)
        r = improve.last()
        must(r["id"] == rid and r["state"] == "ready", f"the read didn't finish: {r['state']}")
        sheet_nums = set(improve.NUM.findall(r["sheet"]))
        flaws = r["flaws"]
        must(1 <= len(flaws) <= 3, f"{len(flaws)} flaws")
        for f in flaws:
            must(f["title"] and f["place"] and f["proof"] and set(improve.NUM.findall(f["proof"])) <= sheet_nums, f"a flaw without where or proof, or a number not on the sheet: {f}")
            must("weather" not in (f["title"] + f["place"]).lower(), f"it named Weather, which you said is not a flaw: {f}")
        must(any(re.search(r"chat", f["title"] + f["place"], re.I) for f in flaws), f"opening a chat, slow and often, isn't among them: {[f['title'] for f in flaws]}")
    finally:
        with thumbs.connect() as db:
            db.execute("delete from thumbs where session = 'sample-improve-ai'")
    return "noticed: " + "; ".join(f"{f['title']} ({f['place']})" for f in flaws), "/work"


def t190():
    """From the queue to the plain list (owner, 2026-12-07; no AI): a line's or a read's run left in hq's current from
    before goes to hq's History once HQ starts, its line stays as it was (open), and nothing waits in Ready for you or
    Running for Improve HQ; the old run's page says what it was, with no buttons."""
    from hq import helping, improve, record
    iid = helping.send("friction", "Sample weather hides my brief", "/today")
    run = record.reserve_id()
    record.add_current(id=run, domain="hq", kind=improve.ITEM_KIND, what="friction", title="Improve: Sample weather hides my brief", started_by="human",
                       input={"line": iid}, state="waiting", started=time.time(), step="suggest a change?")
    with helping.connect() as db:
        db.execute("update items set run = ? where id = ?", (run, iid))
    restart_hq()
    must(not record.get_current(run) and (record.get_run(run) or {}).get("outcome") == "moved to the Work list", "the old run is still current, or not in History")
    i = next(x for x in helping.items() if x["id"] == iid)
    must(i["state"] == "open" and not i["run"], f"its line changed: {i}")
    must("Sample weather" not in page("/?open=ready") and "Sample weather" not in page("/more/running"), "Improve HQ is in Ready for you or Running")
    html = page(f"/d/hq/run/{run}")
    must("Sample weather hides my brief" in html and "Now open" in html and "<button" not in html.split('class="v-imp v-imp-run"')[1], "the old run's page isn't what it was, without buttons")
    helping.set_state(iid, "closed")
    return "a run left from the queue goes to History at start; its line stays open; nothing in Ready for you or Running", "/work"


def t203():
    """The job (owner, 2026-12-07: *shown a plan / proposal then I say yes or no, and when it's done I look*; no AI): an
    agent with pc: ask puts a job on one card with propose_job, its plan in plain lines and the folders it works in;
    nothing changes before your Yes; after it, writes and commands inside those folders go through with no more cards,
    anything outside them, installing unless the card said so, or what's never allowed does not; the agent hears your Yes
    with what to do; No lets nothing through; a job ends after its hours; check-parts with no draft checks the parts as
    they are now; the new builder's own job card is its door, so asking it has no Send it card."""
    from hq.chat import outcome
    from hq.record import get_run
    from hq import terminal
    from hq.domains import load_domains
    home = folder_of("testbed")
    me = home / ".claude" / "agents" / "terminal.md"
    me.parent.mkdir(parents=True, exist_ok=True)
    dm = home / "domain.md"
    text = dm.read_text(encoding="utf-8")
    if "terminal" not in re.search(r"^agents:.*$", text, re.M).group(0):
        dm.write_text(re.sub(r"^agents:\s*\[(.*?)\]", lambda m: "agents: [" + ", ".join(filter(None, [m.group(1).strip(), "terminal"])) + "]",
                             text, count=1, flags=re.M), encoding="utf-8", newline="\n")
    me.write_text("---\nname: terminal\ndescription: Sample terminal\ndomain: testbed\nmodel: sonnet\npc: ask\nskills: []\n"
                  "agents: []\nworkflows: []\ndata: {}\nstarted_by: [human]\n---\nSample terminal.\n", encoding="utf-8")
    out = Path(tempfile.mkdtemp(prefix="hq-t203-job-"))
    other = Path(tempfile.mkdtemp(prefix="hq-t203-other-"))
    try:
        rid, _ = session("testbed", "terminal", [], "job sample")
        sid = get_run(rid)["input"]["session"]
        h = lambda tool, args: hook("testbed", "terminal", tool, args, session=sid)
        plan = ["Make the folder bees", "Write about.md from the notes", "Check it reads back"]
        for bad, why in (({"why": "x", "plan": plan, "places": ["rel/folder"]}, "full path"), ({"why": "x", "plan": plan, "places": [str(Path.home())]}, "too wide"),
                         ({"why": "x", "plan": plan, "places": [str(Path.home() / ".claude")]}, "never"), ({"why": "x", "plan": ["a"] * 13, "places": [str(out)]}, "at most"),
                         ({"why": "x", "plan": plan, "places": [str(out)], "also": ["everything"]}, "also takes only")):
            r = agent_tool("testbed", "terminal", "propose_job", bad, session=sid)
            must("Nothing was shown" in r and why in r and "card #" not in r, f"a bad job card was shown ({why}): {r}")
        said = agent_tool("testbed", "terminal", "propose_job", {"why": "make bees from my notes", "plan": plan, "places": [str(out)]}, session=sid)
        m = re.search(r"job card #(\d+)", said)
        must(m and "Nothing changed yet" in said, f"propose_job showed no card: {said}")
        cid = int(m.group(1))
        ev = outcome({"content": said})
        must(ev.get("terminal") == cid and ev["text"] == "Needs your yes", f"the chat wouldn't draw the job card: {ev}")
        c = json.loads(page(f"/d/testbed/chat/{rid}/terminal/{cid}"))
        must(c["tool"] == "job" and c["plan"] == plan and c["places"] == [terminal.norm(str(out))] and c["state"] == "waiting" and c["why"] == "make bees from my notes", f"the card: {c}")
        inside = {"file_path": str(out / "bees" / "about.md"), "content": "## README\nBees\n"}
        must(h("Write", inside)["decision"] == "deny", "a write went through before the Yes")
        press(f"/d/testbed/chat/{rid}/terminal/{cid}?choice=ok")
        told = said_to_advisor_as("testbed", "terminal", sid, f"[HQ] Yes on job card #{cid}.")
        must(f"they said Yes to job card #{cid}" in told and "Do the job now" in told and str(terminal.norm(str(out))) in told, f"the agent didn't hear the Yes and what to do: {told}")
        must(h("PowerShell", {"command": f'New-Item -ItemType Directory -Path "{out}\\bees"', "description": "the folder"})["decision"] == "allow", "a command inside the job's folder needed a card")
        must(h("Write", inside)["decision"] == "allow" and h("Edit", {"file_path": str(out / "bees" / "about.md"), "old_string": "Bees", "new_string": "Our bees"})["decision"] == "allow",
             "a write or change inside the job's folder needed a card")
        must(h("Write", {"file_path": str(other / "x.txt"), "content": "x"})["decision"] == "deny", "a write outside the job's folder went through")
        must(h("PowerShell", {"command": f'cd "{out}"; pip install requests', "description": "x"})["decision"] == "deny", "installing went through though the card didn't say so")
        must(h("PowerShell", {"command": f'cd "{out}"; git push origin main', "description": "x"})["decision"] == "deny", "a push went through")
        c = json.loads(page(f"/d/testbed/chat/{rid}/terminal/{cid}"))
        must(c["state"] == "ok" and c["did"] == 3 and c["open"], f"the card doesn't count what the job did: {c}")
        card = terminal.load(cid)
        card["decided"] = time.time() - (terminal.JOB_HOURS * 3600 + 60)
        terminal.save(card)
        must(h("Write", {"file_path": str(out / "late.txt"), "content": "x"})["decision"] == "deny", "a job still let writes through after its hours")
        said = agent_tool("testbed", "terminal", "propose_job", {"why": "another", "plan": ["Write one file"], "places": [str(other)]}, session=sid)
        nid = int(re.search(r"job card #(\d+)", said).group(1))
        press(f"/d/testbed/chat/{rid}/terminal/{nid}?choice=no")
        told = said_to_advisor_as("testbed", "terminal", sid, f"[HQ] No on job card #{nid}.")
        must(f"job card #{nid}: they said No" in told and h("Write", {"file_path": str(other / "y.txt"), "content": "y"})["decision"] == "deny", f"after No something went through, or it wasn't told: {told}")
        must("Yes, do it: make bees from my notes" in page("/d/testbed"), "the Yes isn't in the domain's History")
        cp = subprocess.run([sys.executable, str(ROOT / ".claude" / "skills" / "check-parts" / "run.py")], input='{"inputs": {}}', capture_output=True, text=True,
                            encoding="utf-8", cwd=ROOT, creationflags=NO_WINDOW)
        must("as things are now" in cp.stdout, f"check-parts with no draft didn't check the parts as they are: {cp.stdout[:300]} {cp.stderr[-300:]}")
        from hq.mcp import pc_door
        from hq.parts import load_agents
        hq_dom = next(d for d in load_domains() if d["name"] == "hq")
        pm = next(a for a in load_agents(hq_dom) if a["name"] == "builder")
        must(pc_door(hq_dom, pm), "builder's job card isn't its door: asking it would need a Send it card first")
        # a part's .claude file goes through change-part; inside a job you said Yes to, its Yes is the OK (no second card)
        import uuid
        gen = next(d for d in load_domains() if d["name"] == "general")
        f = folder_of("general") / ".claude" / "skills" / "remind" / "SKILL.md"
        before = f.read_text(encoding="utf-8")
        after = before.replace("started_by: [", 'started_by: [{ schedule: { every: Friday, at: "18:00", show: ready, input: { text: "Sample water the plants" } } }, ', 1)
        draft = "=== general/.claude/skills/remind/SKILL.md\n" + after
        try:
            pms = str(uuid.uuid4())
            free = agent_tool("hq", "builder", "run_skill", {"skill": "change-part", "inputs": {"change": "Sample water the plants", "draft": draft}}, pms)
            time.sleep(3)
            must(f.read_text(encoding="utf-8") == before, f"a part change with no job was written without an OK: {free[:200]}")
            # as for real: advisor's chat asks builder twice, each a new session of its; the card from the first covers the second
            from hq.record import add_current, end_current, reserve_id
            chat, again, ask = pms + "-chat", pms + "-again", reserve_id()
            jid, why = terminal.job(hq_dom, pm, pms + "-first", ["Add the Friday reminder"], [str(gen["folder"])], "water the plants", asked_in=chat)
            must(jid, f"no job card: {why}")
            card = terminal.load(jid)
            card["state"], card["decided"] = "ok", time.time()
            terminal.save(card)
            add_current(id=ask, domain="hq", kind="ask", what="builder", title="builder · asked by advisor", started_by="agent:general/advisor",
                        input={"question": "sample"}, state="running", started=time.time(), saved={"asked_in": chat, "own": again})
            try:
                agent_tool("hq", "builder", "run_skill", {"skill": "change-part", "inputs": {"change": "Sample water the plants", "draft": draft}}, again)
                wait_for("the part change inside the job to be written", lambda: "Sample water the plants" in f.read_text(encoding="utf-8"), 30)
            finally:
                end_current(ask)
            must(terminal.load(jid)["did"] and terminal.load(jid)["did"][-1]["tool"] == "part change", "the job card doesn't count the part change")
        finally:
            f.write_text(before, encoding="utf-8")
    finally:
        shutil.rmtree(out, ignore_errors=True)
        shutil.rmtree(other, ignore_errors=True)
    return "propose_job: one card, nothing before Yes; then inside its folders no more cards, outside them, installing or a push not; No and its hours end it; builder asked with no Send it; its part change inside the job written at once", f"/d/testbed/chat/{rid}"

def t204():
    """Advisor's Work list tool and a line's page (steps 3-6, owner 2026-12-07; hq/work, step 8, owner 2026-12-11; no AI):
    advisor has the hq/work skill (it starts it, its guide says when); add puts an item in the place it says, hq or a new
    one, and it starts (Working) or waits Queued; a place that isn't one, no words or a made-up do is refused; list shows
    the open ones (in a place, if asked) or the closed ones, each with its number and status; close and open move it
    (twice, or no such item, is refused). A line from before opens its page: the line, Waiting, Start a session, Close or
    Open again (back on its page); the session's first message is the line, for advisor; a line that isn't there is 404."""
    import urllib.error
    from hq import helping
    from hq.elements import name_of
    sk = ROOT / ".claude" / "skills" / "work"
    run = lambda inputs: json.loads(subprocess.run([sys.executable, "-I", str(sk / "run.py")], input=json.dumps({"inputs": inputs}), capture_output=True,
                                                   text=True, encoding="utf-8", cwd=ROOT, creationflags=NO_WINDOW,
                                                   env=dict(os.environ, HQ_PORT=str(TEST_PORT))).stdout)
    adv = (folder_of("general") / ".claude" / "agents" / "advisor.md").read_text(encoding="utf-8")
    must("hq/work" in re.search(r"^skills:.*$", adv, re.M).group(0) and "hq/improve" not in adv and "add it with the\n  hq/work skill" in adv,
         "advisor has no hq/work, still hq/improve, or its guide doesn't say when")
    must("{ agent: general/advisor }" in (sk / "SKILL.md").read_text(encoding="utf-8") and not (ROOT / ".claude" / "skills" / "improve").exists(),
         "advisor can't start hq/work, or hq/improve is still there")
    must(not [f for f in failures() if f["part"] in ("advisor", "work")], "a check fails on advisor or work")
    for w in helping.find(["working", "queued", "needs"], [], "", 0)["lines"]:
        helping.set_state(w["id"], "closed")
    got = run({"do": "add", "text": "Sample the weather block is blank", "place": "hq"})
    w = int(re.search(r"#(\d+)", got["summary"]).group(1))
    must(got["summary"] == f"Added #{w} to the Work list (hq), Working" and helping.one(w)["place"] == "hq", f"add didn't start it in hq: {got}")
    got = run({"do": "add", "text": "Sample a test suite for the new place", "place": "Sample-New"})
    q = int(re.search(r"#(\d+)", got["summary"]).group(1))
    must(got["summary"] == f"Added #{q} to the Work list (sample-new), Working" and helping.one(q)["place"] == "sample-new", f"add in a new place didn't start beside it (3 at once): {got}")
    must("errors" in run({"do": "add", "text": "Sample", "place": "not a place!"}) and "errors" in run({"do": "add", "text": "  "}) and "errors" in run({"do": "nope"}),
         "a place that isn't one, no words or a made-up do was taken")
    listed = run({"do": "list"})["result"]
    must(f"#{w} · hq · Working · since" in listed and f"#{q} · sample-new · Working" in listed and "Sample the weather block is blank" in listed,
         f"list doesn't show them with their number, place and status: {listed[:300]}")
    must(f"#{w} ·" not in run({"do": "list", "place": "sample-new"})["result"], "list in a place shows another place's")
    must(run({"do": "close", "item": q, "why": "Sample fixed"})["summary"] == f"Closed #{q} on the Work list", "close wasn't taken")
    must(helping.one(q)["closed_now"] and helping.one(q)["why"] == "Sample fixed", "close didn't close it with why")
    closed = run({"do": "list", "closed": "yes"})["result"]
    must(f"#{q} ·" not in run({"do": "list"})["result"] and f"#{q} · sample-new · Closed" in closed and "(Sample fixed)" in closed, f"list after close: {closed[:300]}")
    must("errors" in run({"do": "close", "item": q}) and "errors" in run({"do": "open", "item": 999999}) and "errors" in run({"do": "open", "item": "x"}),
         "closed twice, an item that isn't there, or no number was taken")
    must(run({"do": "open", "item": q})["summary"] == f"Opened again #{q} on the Work list" and not helping.one(q)["closed_now"], "open didn't open it again")
    for x in (w, q):
        helping.set_state(x, "closed")
    n = helping.send("broke", "Sample the weather block is blank", "", page="Advisor")  # a line from before: Waiting
    opened = page(f"/work?q=%23{n}")
    must(opened.split('id="lines"')[1].count(f'href="/work/{n}"') == 1, "the line on Improve HQ doesn't open its page")
    lp = page(f"/work/{n}")
    must("Sample the weather block is blank" in lp and "Something broke" in lp and "from Advisor" in lp and ">Waiting</span>" in lp and "hq ·" in lp,
         "the line's page doesn't show what it is, its place and that it's Waiting")
    must(lp.count(f'action="/work/{n}/session"') == 1 and "Start</button>" in lp and f'action="/help/{n}"' in lp and ">Close<" in lp,
         "the line's page has no Start or Close")
    must(press(f"/help/{n}", state="closed", why="", back=f"/work/{n}") == f"/work/{n}", "Close on the line's page doesn't land back on it")
    lp = page(f"/work/{n}")
    must(">Open again<" in lp and ">Closed</span>" in lp, "after Close the line's page isn't closed with Open again")
    try:
        page("/work/999999")
        must(False, "a line that isn't there has a page")
    except urllib.error.HTTPError as e:
        must(e.code == 404, f"a line that isn't there: {e.code}")
    first = helping.subject(helping.one(n))
    must(first.startswith(f"Work item #{n} · hq · Something broke, from Advisor · closed")  # step 8: a Work item, with its place and "Sample the weather block is blank" in first
         and "builder" in first and "only when I say it works" in first, f"the session's first message isn't the line: {first}")
    must('start_chat(cur["domain"], "advisor", helping.subject(i)' in (ROOT / "hq" / "web.py").read_text(encoding="utf-8"), "Start a session doesn't start advisor with the line")
    must(name_of([f"form:/work/{n}/session|"]) == "Start an item" and name_of([f"to:/work/{n}"]) == "Open Work: an item",
         "the line's page or its button has no name")
    look("a line's page", f"/work/{n}")
    return "advisor's hq/work adds (it starts, or Queued), lists, closes and opens items; a line from before opens its page with Start and Close", f"/work/{n}"


def t222():
    """One Work list, step 7 (owner, 2026-12-11; no AI): each line has a place (hq by default) and a status; one open
    from before has none and is Waiting (*bring them in as waiting*); Start on a Waiting one opens a chat with advisor,
    the line its subject, and makes it Working with its chat (its code read: the chat asks the AI, T205 runs it); its
    page then has Open its chat, and Start again lands in the same chat; Close makes it Closed, Open again Waiting; a status that isn't one, or on a closed line, is refused;
    nothing starts by itself (a new line stays Waiting, nothing in Ready for you)."""
    from hq import helping
    from hq.elements import name_of
    with helping.connect() as db:  # one from before the statuses: no status, no place given
        old = db.execute("insert into items (kind, text, page, path, at) values ('idea', 'Sample from before the statuses', '', '', ?)", (time.time(),)).lastrowid
    must(helping.one(old)["status"] == "waiting" and helping.one(old)["place"] == "hq" and helping.one(old)["status_name"] == "Waiting", "an open line from before isn't Waiting in hq")
    n = helping.send("", "Sample work with no kind", "", page="Sample")
    must(helping.one(n)["status"] == "waiting" and helping.one(n)["kind"] == "", "a new line isn't Waiting")
    must("Sample work with no kind" not in page("/?open=ready"), "a Waiting line is in Ready for you")
    must(not helping.set_status(n, "nonsense") and not helping.set_status(999999, "working"), "a made-up status, or no such line, was taken")
    web = (ROOT / "hq" / "web.py").read_text(encoding="utf-8")  # Start itself asks the AI (T205): its code is read here
    must('helping.set_status(iid, "working", f"{cur[\'href\']}/chat/{rid}", get_run(rid)["input"]["session"])' in web, "Start doesn't make the line Working with its chat")
    to = "/d/general/chat/999001"
    must(helping.set_status(n, "working", to), "Working with its chat wasn't taken")
    i = helping.one(n)
    must(i["status"] == "working" and i["chat"] == to, f"Start didn't make it Working with its chat: {i['status']} {i['chat']}")
    lp = page(f"/work/{n}")
    must(f'href="{to}"' in lp and "Open its chat" in lp and ">Working</span>" in lp and f'action="/work/{n}/session"' not in lp, "a Working line's page has no Open its chat")
    must(press(f"/work/{n}/session") == to, "Start on a line with a chat opened another one")
    row = next(r for r in page(f"/work?q=%23{n}").split('id="lines"')[1].split("<tr ")[1:] if f"/work/{n}" in r)
    must(">Working<" in row and 'aria-label="Start"' not in row, "a Working row shows Start, or isn't Working")
    must(press(f"/help/{n}", state="closed", why="Sample done") == "/work" and helping.one(n)["status"] == "closed", "Close didn't make it Closed")
    must(not helping.set_status(n, "working"), "a closed line took a status")
    must(press(f"/help/{n}", state="open") == "/work" and helping.one(n)["status"] == "waiting", "Open again didn't make it Waiting")
    must(helping.places()[0] == "hq", "hq isn't the first place")
    must(name_of(["field:pl"]) == "Field: Filter: place" and name_of(["form:/help|"]) == "Add work", "the place filter or Add work has no name")
    for x in (old, n):
        helping.set_state(x, "closed")
    look("an item that's Working", f"/work/{n}")
    return "a line from before is Waiting in hq; Start opens advisor's chat and makes it Working with Open its chat; Close and Open again move it; nothing starts by itself", "/work"


def t223():
    """Add work like the chat's box, and the page in sections (owner, 2026-12-11; no AI): Improve HQ is two sections,
    Add work then Work list (no Needs you: that goes in Ready for you); Add work's box is + then the words (a box that grows) then the mic
    then the arrow; a photo or file added with it is kept with the item, listed on its page and opened from there, and
    goes into its chat when it starts (its code read: the chat asks the AI); a file the agent can't read keeps nothing and
    says why; the back arrow on a page you came back to (Close
    or Open again) goes to its own link, not to the same page again."""
    import uuid
    from hq import helping
    html = page("/work")
    must(html.index('id="tell"') < html.index('id="list"') and all(f">{t}</span>" in html for t in ("Add work", "Work list")) and 'id="needs"' not in html and ">Needs you</span>" not in html,
         "Improve HQ isn't two sections, Add work then Work list (Needs you goes in Ready for you, owner 2026-12-11)")
    box = html.split('class="v-imp-compose"')[1].split("</form>")[0]
    must(box.index('aria-label="Add a photo or file"') < box.index('<textarea id="help-text"') < box.index('id="add-mic"') < box.index('v-talk-send'), "the Add box isn't + then words then mic then send")
    must('enctype="multipart/form-data"' in html and "hqTalkGrow(this)" in box, "Add work can't take files, or its box doesn't grow")
    css = (ROOT / "hq" / "static" / "hq.css").read_text(encoding="utf-8")
    must("#add-chips[hidden]{display:none}" in css and ".hq .v-imp-compose .v-talk-send{margin-left:0;background:transparent;border:0;color:var(--accent)" in css
         and "#tell.v-imp-sec{overflow:visible}" in css and css.count(".v-imp-compose{") == 1 and '<span class="hq-i" aria-hidden="true">send</span></button>' in box,
         "the Add box has the empty files row above the words, or its send isn't the chat's")

    def add(text, files):
        b = uuid.uuid4().hex
        parts = [f'--{b}\r\nContent-Disposition: form-data; name="text"\r\n\r\n{text}\r\n'.encode()]
        for name, kind, data in files:
            parts.append(f'--{b}\r\nContent-Disposition: form-data; name="files"; filename="{name}"\r\nContent-Type: {kind}\r\n\r\n'.encode() + data + b"\r\n")
        req = urllib.request.Request(HQ + "/help", data=b"".join(parts) + f"--{b}--\r\n".encode(), method="POST", headers={"Content-Type": f"multipart/form-data; boundary={b}"})
        try:
            with urllib.request.build_opener(NoRedirect).open(req, timeout=60) as r:
                return r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            return e.headers["Location"]
    png = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000")
    must(add("Sample work with a screenshot", [("screenshot-0930.png", "image/png", png), ("notes.txt", "text/plain", b"Sample notes")]) == "/work?sent=1", "work with files wasn't added")
    n = helping.items()[0]["id"]
    must(helping.file_names(n) == ["notes.txt", "screenshot-0930.png"] and helping.files_of(n)[0]["data"] == b"Sample notes", f"its files weren't kept: {helping.file_names(n)}")
    lp = page(f"/work/{n}")
    must(f'href="/work/{n}/file/screenshot-0930.png"' in lp and "notes.txt" in lp, "its page doesn't list its files")
    must(page(f"/work/{n}/file/notes.txt") == "Sample notes", "a file doesn't open from its page")
    try:
        page(f"/work/{n}/file/..%2Fhelp.sqlite")
        must(False, "a file that isn't the item's opened")
    except urllib.error.HTTPError as e:
        must(e.code == 404, f"a file that isn't the item's: {e.code}")
    must("Added with it: notes.txt, screenshot-0930.png" in helping.subject(helping.one(n)), "its chat isn't told about its files")
    web = (ROOT / "hq" / "web.py").read_text(encoding="utf-8")
    must("files=helping.files_of(iid)" in web, "Start doesn't send its files into the chat")
    was = helping.counts()
    got = add("Sample with a zip", [("sample.zip", "application/zip", b"PK")])
    must(got.startswith("/work?nofile=") and helping.counts() == was, f"a file the agent can't read was taken: {got}")
    must("Not added:" in page(got), "a refused file isn't told")
    helping.set_state(n, "closed")
    js = (ROOT / "hq" / "static" / "fold.js").read_text(encoding="utf-8")
    must("document.referrer.split('#')[0] === location.href.split('#')[0]) return true" in js, "the back arrow goes to the same page again after Close")
    look("Add work with + and the sections", "/work")
    return "sections Add work, Work list; + words mic send, the chat send; files kept, listed, opened, in its chat; a zip refused; Back after Close", "/work"


def t224():
    """Work starts by itself, step 8 (owner, 2026-12-11; no AI: in this copy an item's chat is a stand-in, T225 opens a
    real one): added work starts at once, Working with its chat; up to 3 Working, a fourth waits Queued (step 9
    slice 7; one at a time before); when the first's agent finishes its reply it Needs you, in Ready for you as its title only, a click opening its chat
    (owner, 2026-12-11), and the Queued one starts; you saying something in its chat makes it Working again; closing one starts
    the next; its first message is the general guideline then its place's (hq's working-on-hq.md, a domain's
    working-on.md, none for a place without one); advisor's hq/work adds in a place it picks (a new one too) through
    /api/work, and a place that isn't one is refused."""
    from hq import helping
    for w in helping.find(["working", "queued", "needs"], [], "", 0)["lines"]:
        helping.set_state(w["id"], "closed")
    must(press("/help", text="Sample the week view cuts off long titles", came="/") == "/work?sent=1", "work wasn't added")
    a = helping.items()[0]
    must(a["status"] == "working" and a["chat"] == f"/sample-chat/{a['id']}" and a["session"] == f"sample-session-{a['id']}", f"added work didn't start: {a['status']} {a['chat']}")
    must(press("/help", text="Sample the weather card shows yesterday", came="/") == "/work?sent=1", "a second wasn't added")
    b2 = helping.items()[0]
    must(b2["status"] == "working", f"a second didn't start beside the first: {b2['status']}")
    b3 = helping.add_work("Sample the clock is a minute slow")
    must(helping.one(b3)["status"] == "working", "a third didn't start")
    must(press("/help", text="Sample the plan page has two scrollbars", came="/") == "/work?sent=1", "a fourth wasn't added")
    b = helping.items()[0]
    must(b["status"] == "queued" and not b["chat"], f"a fourth started while 3 are Working: {b['status']}")
    table = page("/work").split('id="lines"')[1]
    row = lambda h, n: next(r for r in h.split("<tr ")[1:] if f"/work/{n}\"" in r)
    must(">Working<" in row(table, a["id"]) and ">Queued<" in row(table, b["id"]) and 'aria-label="Start"' not in row(table, b["id"]), "the table doesn't show Working and Queued")
    said = "Here it is in the try copy.\n\n1. Open http://localhost:8767/week: long titles wrap to two lines\n2. Hover one: the whole title shows\n\n*Fails if:* a title is cut with ... and no hover"
    must(helping.turn(a["session"], "agent", said) == a["id"] and helping.one(a["id"])["status"] == "needs", "the agent finishing didn't make it Need you")
    wait_for("the Queued one to start", lambda: helping.one(b["id"])["status"] == "working")
    ready = page("/?open=ready")
    must(f"#{a['id']} · Sample the week view cuts off long titles" in ready and f'href="/work/{a["id"]}/session"' in ready
         and "Hover one: the whole title shows" not in ready and "Open its chat" not in ready, "Ready for you isn't its title only, opening its chat")
    must(f"Sample the weather card" not in ready, "a Working one is in Ready for you")
    must(press(f"/work/{a['id']}/session") == a["chat"], "Open its chat doesn't open its chat")
    must(helping.turn(a["session"], "you") == a["id"] and helping.one(a["id"])["status"] == "working", "your reply didn't make it Working again")
    must(f"#{a['id']} ·" not in page("/?open=ready"), "a Working one stayed in Ready for you")
    must(helping.turn("sample-not-an-item", "agent", "x") is None, "a chat that isn't an item's moved one")
    # prompts in layers
    sub = helping.subject(helping.one(b3))  # added in hq (one added on Work is to sort: T239)
    must(helping.GENERAL.read_text(encoding="utf-8").strip() in sub and "For hq:\n" + helping.GUIDE.read_text(encoding="utf-8").strip() in sub
         and sub.index("Working on an item from the Work list") < sub.index("For hq:"), "its first message isn't the general guideline, then hq's")
    guide = folder_of("general") / "working-on.md"
    guide.write_text("Sample: general's own way of working on an item", encoding="utf-8")
    def api(text, place):
        req = urllib.request.Request(HQ + "/api/work", data=json.dumps({"text": text, "place": place}).encode(), method="POST", headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            return {"code": e.code}
    try:
        g = api("Sample a workflow that logs my hours", "general")
        must(g.get("status") == "queued" and helping.one(g["id"])["place"] == "general", f"advisor's add in general wasn't kept Queued there: {g}")
        sub = helping.subject(helping.one(g["id"]))
        must("For general:\nSample: general's own way of working on an item" in sub and "Working on an item from the Work list" in sub, "a domain's own guideline isn't after the general one")
    finally:
        guide.unlink(missing_ok=True)
    n = api("Sample a test suite for member search", "sample-new-place")
    must(n.get("id") and helping.one(n["id"])["place"] == "sample-new-place" and "sample-new-place" in helping.places(), f"a new place wasn't taken: {n}")
    sub = helping.subject(helping.one(n["id"]))
    must("Working on an item from the Work list" in sub and "For sample-new-place" not in sub, "a place without its own guideline isn't the general one only")
    must(api("Sample", "Not A Place!").get("code") == 400 and api("   ", "hq").get("code") == 400, "a bad place or no words was taken")
    # closing frees its place: the next Queued starts
    helping.set_state(b["id"], "closed")
    helping.set_state(a["id"], "closed")
    wait_for("the next Queued to start", lambda: helping.one(g["id"])["status"] == "working")
    for x in (b2["id"], b3, g["id"], n["id"]):
        helping.set_state(x, "closed")
    look("an item that needs you in Ready for you", "/?open=ready")
    return "added work starts, 3 at once, a fourth Queued; the agent done: Needs you in Ready for you, a title opening its chat, the next starts; your reply: Working; prompts general then the place's; hq/work's add in any place; Close starts the next", "/work"


def t226():
    """Advisor's line about the Work list, step 9 slice 0 (owner, 2026-12-11; no AI): the sample advisor no longer says
    nothing works on Improve HQ's list by itself; it says an item added starts by itself (hq/work)."""
    adv = (folder_of("general") / ".claude" / "agents" / "advisor.md").read_text(encoding="utf-8")
    must("nothing works on them by itself" not in adv, "the sample advisor still says nothing works on the list by itself")
    must("The Work list (owner, 2026-12-11)" in adv and "starts by itself in its own chat" in adv and "Ready for you" in adv,
         "the sample advisor doesn't say Work list items start themselves")
    return "the sample advisor says Work list items start themselves and show in Ready for you", "/d/general/agent/advisor"


def t227():
    """After an HQ restart, step 9 slice 1 (owner, 2026-12-11; no AI): an item that was Working goes back to Queued and
    the queue starts it again, in the same chat it had (HQ says RESTARTED there; in this copy its chat is a stand-in),
    never a second chat; a second that was Working goes on too, in its own chat (up to 3 at once, step 9 slice 7);
    one that Needs you stays so."""
    from hq import helping
    for w in helping.find(["working", "queued", "needs"], [], "", 0)["lines"]:
        helping.set_state(w["id"], "closed")
    a = helping.add_work("Sample: list three pages in HQ")
    was = helping.one(a)
    must(was["status"] == "working" and was["chat"], f"it didn't start: {was['status']}")
    b = helping.send("", "Sample: a second that was Working", "", "Advisor")  # Working with its own chat
    helping.set_status(b, "working", "/sample-chat/b", "sample-session-b")
    c = helping.add_work("Sample: one that needs you")
    helping.set_status(c, "needs", "/sample-chat/c", "sample-session-c")
    restart_hq()
    wait_for("the first to go on", lambda: helping.one(a)["restarts"] == 1 and helping.one(a)["status"] == "working", 30)
    now = helping.one(a)
    must(now["chat"] == was["chat"] and now["session"] == was["session"], f"a second chat opened: {was['chat']} then {now['chat']}")
    wait_for("the second to go on in its own chat", lambda: helping.one(b)["status"] == "working" and helping.one(b)["chat"] == "/sample-chat/b"
             and helping.one(b)["restarts"] == 1, 30)
    must(helping.one(c)["status"] == "needs" and helping.one(c)["restarts"] == 0, "one that Needs you changed")
    must(helping.RESTARTED.format(n=7) == "HQ restarted while you were working on #7; go on where you left off.", "the restart message changed")
    web = (ROOT / "hq" / "web.py").read_text(encoding="utf-8")
    must('open_chat(cur["domain"], "advisor", i["session"]).send(helping.RESTARTED.format(n=iid))' in web, "going on doesn't send the restart message in its own chat")
    for x in (a, b, c):
        helping.set_state(x, "closed")
    return "after a restart: both Working ones went back to Queued and on again, each in its own chat; Needs you stayed", "/work"


def t228():
    """A place's notes, step 9 slice 2 (owner, 2026-12-12: *write it down, keep it updated, and let the agent see that
    information*; no AI): advisor has hq/setup-work; an item in a place with no notes is told to answer a question but
    ask how we work there before a change; saved notes (a one-off place's in data/places, a domain's in its folder's
    working-on.md) reach the next item's first message instead; add puts one line in; read and list; hq's notes say
    Own copy: branch, the one line HQ itself reads; the general guideline says to offer adding a rule said in a chat."""
    from hq import helping
    sk = ROOT / ".claude" / "skills" / "setup-work"
    run = lambda inputs: json.loads(subprocess.run([sys.executable, "-I", str(sk / "run.py")], input=json.dumps({"inputs": inputs}), capture_output=True,
                                                   text=True, encoding="utf-8", cwd=ROOT, creationflags=NO_WINDOW).stdout)
    adv = (folder_of("general") / ".claude" / "agents" / "advisor.md").read_text(encoding="utf-8")
    must(sk.is_dir() and "hq/setup-work" in re.search(r"^skills:.*$", adv, re.M).group(0) and "A place's notes (owner, 2026-12-12)" in adv,
         "hq/setup-work isn't in, or advisor doesn't have it")
    must(not [f for f in failures() if f["part"] in ("advisor", "setup-work")], "a check fails on advisor or setup-work")
    for w in helping.find(["working", "queued", "needs"], [], "", 0)["lines"]:
        helping.set_state(w["id"], "closed")
    one = helping.PLACES / "sample-resume.md"
    one.unlink(missing_ok=True)
    a = helping.add_work("Sample: tighten my resume's summary", "sample-resume")
    sub = helping.subject(helping.one(a))
    must(helping.NO_NOTES.format(place="sample-resume") in sub and "A question or research: just answer it" in sub and "For sample-resume:" not in sub,
         "an item in a place with no notes isn't told to ask before a change")
    must(run({"do": "read", "place": "sample-resume"})["summary"] == "sample-resume has no notes yet", "read says a place without notes has some")
    notes = "Sample: the resume is in Documents\\Resume, a Word file.\nTry a change: open the draft. Going live: my say."
    must(run({"do": "save", "place": "sample-resume", "text": notes})["summary"] == "Saved sample-resume's notes" and one.is_file(), "save didn't keep a one-off place's notes in data/places")
    must(run({"do": "add", "place": "sample-resume", "text": "Keep every old copy, dated"})["summary"] == "Added a line to sample-resume's notes", "add wasn't taken")
    must(one.read_text(encoding="utf-8") == notes + "\n- Keep every old copy, dated\n", f"the notes aren't the saved words then the added line: {one.read_text(encoding='utf-8')!r}")
    b = helping.add_work("Sample: add my new job to the resume", "sample-resume")
    sub = helping.subject(helping.one(b))
    must("For sample-resume:\n" + notes + "\n- Keep every old copy, dated" in sub and "has no notes yet" not in sub, "saved notes don't reach the next item's first message")
    must("Keep every old copy, dated" in run({"do": "read", "place": "sample-resume"})["result"], "read doesn't give the notes")
    listed = run({"do": "list"})["result"]
    must(listed.startswith("Places with notes: hq") and "sample-resume" in listed, f"list: {listed}")
    dom = folder_of("general") / "working-on.md"
    try:
        must(run({"do": "save", "place": "general", "text": "Sample: general's notes"})["summary"] == "Saved general's notes"
             and dom.read_text(encoding="utf-8") == "Sample: general's notes\n", "a domain's notes aren't in its folder's working-on.md")
    finally:
        dom.unlink(missing_ok=True)
    must(helping.own_copy("hq") == "branch" and helping.own_copy("sample-resume") == "", "hq's notes don't say Own copy: branch, or a place that doesn't say has one")
    must("errors" in run({"do": "save", "place": "Not A Place!", "text": "x"}) and "errors" in run({"do": "add", "place": "hq"}) and "errors" in run({"do": "nope"}),
         "a bad place, no words or a made-up do was taken")
    guide = helping.GENERAL.read_text(encoding="utf-8")
    must("offer in one line\n  to add it to the notes (hq/setup-work, do: add)" in guide, "the general guideline doesn't say to offer adding a rule")
    for x in (a, b):
        helping.set_state(x, "closed")
    one.unlink(missing_ok=True)
    return "no notes: ask before a change, answer a question; save, add, read and list; notes in the next item's first message; a domain's in its folder; hq: Own copy: branch", "/work"


def t229():
    """An item's own copy, step 9 slice 3 (owner, 2026-12-12; no AI, the copy made directly: in this copy Add opens no
    real chat): an hq item (hq's notes say Own copy: branch) gets a git worktree of HQ on branch work/N, in a temp folder
    outside HQ's, with the sample domains only and no connectors, and its own HQ on a free port; its first message names
    them; HQ's own folder doesn't change; when it stops for you its work is committed to its branch (never the sample
    domains); closing stops its HQ and deletes its folder and branch; a place without the line gets no copy."""
    from hq import helping, workcopy
    git = lambda *a, cwd=ROOT: subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, encoding="utf-8", creationflags=NO_WINDOW).stdout
    web = (ROOT / "hq" / "web.py").read_text(encoding="utf-8")
    must("if helping.copy_for(iid):" in web, "starting an item doesn't make its copy")
    for w in helping.find(["working", "queued", "needs"], [], "", 0)["lines"]:
        helping.set_state(w["id"], "closed")
    before = git("status", "--porcelain")
    a = helping.add_work("Sample: change the Work list's title to Work")
    top = workcopy.folder(a)
    try:
        c = helping.copy_for(a)
        must(c and Path(c["folder"]) == top and c["branch"] == f"work/{a}" and Path(tempfile.gettempdir()) in top.parents and ROOT not in top.parents, f"no copy, or not in its own temp folder on work/{a}: {c}")
        must(git("rev-parse", "--abbrev-ref", "HEAD", cwd=top).strip() == f"work/{a}", "its folder isn't on its own branch")
        must(git("rev-parse", "HEAD", cwd=top) == git("rev-parse", "HEAD"), "its branch isn't made from HQ's commit")
        must((top / "domains" / "general" / "domain.md").is_file() and not list((top / "connectors").glob("*.md"))
             and "testbed-b" not in (top / "domains.yaml").read_text(encoding="utf-8"), "its copy isn't the sample domains only, with no connectors")
        must(c["port"] >= workcopy.FIRST_PORT and c["port"] != TEST_PORT, f"its port: {c['port']}")
        wait_for("its own HQ to start", lambda: workcopy.listening(c["port"]), 90)
        with urllib.request.urlopen(f"http://127.0.0.1:{c['port']}/work", timeout=30) as r:
            must(r.status == 200, "its own HQ doesn't answer")
        i = helping.one(a)
        sub = helping.subject(i)
        must(f"folder {top}, branch work/{a}, its HQ at http://localhost:{c['port']}" in sub and "never in HQ's own folder" in sub, "its first message doesn't name its copy")
        must(git("status", "--porcelain") == before, "HQ's own folder changed")
        (top / "hq" / "sample_work.txt").write_text("Sample: the item's change\n", encoding="utf-8")
        helping.turn(i["session"], "agent", "1. Open it\n*Fails if:* nothing")
        wait_for("its work to be saved to its branch", lambda: f"Work #{a}: its work so far" in git("log", "-1", "--format=%s", f"work/{a}"))
        must(git("show", "--name-only", "--format=", f"work/{a}").split() == ["hq/sample_work.txt"], "its commit isn't only its own work")
        must(workcopy.changed(a) == ["hq/sample_work.txt"], f"what its branch changed: {workcopy.changed(a)}")
        must(git("status", "--porcelain") == before, "HQ's own folder changed")
        b = helping.add_work("Sample: tidy my resume", "sample-resume")
        must(helping.copy_for(b) == {} and not helping.one(b)["folder"], "a place without Own copy: branch got a copy")
        helping.set_state(b, "closed")
        helping.set_state(a, "closed")
        wait_for("its HQ to stop", lambda: not workcopy.listening(c["port"]), 30)
        must(not top.exists() and not git("rev-parse", "--verify", "--quiet", f"refs/heads/work/{a}").strip() and not helping.one(a)["folder"],
             "closing didn't delete its copy's folder and branch (owner, 2026-12-12: close it is the ask)")
    finally:
        workcopy.stop(a, (helping.one(a) or {}).get("port") or 0)
        shutil.rmtree(top, ignore_errors=True)
        git("worktree", "prune")
        git("branch", "-D", f"work/{a}")
    return f"#{a} got work/{a} in its own temp folder, sample domains, its own HQ; its first message names it; its work saved to its branch; closed: HQ stopped, folder and branch deleted; resume got none", "/work"


def t230():
    """Going live, one at a time, step 9 slice 4 (owner, 2026-12-12; no AI, the copies made directly, its tests a
    stand-in: the v1 tests can't run inside themselves): restart-hq's bring with an item's number queues it (Waiting to
    go live; a restart waits for it); HQ then takes one at a time: its branch caught up with HQ, its tests (the ones its
    branch added) run, its branch brought into HQ fast-forward, the item closed as live. A branch behind HQ is never
    brought in; one changing other lines catches up first and both changes are kept; one changing the same lines, or
    whose tests fail, stops with why and nothing reaches HQ."""
    from hq import golive, helping, workcopy
    git = lambda *a, cwd=ROOT: subprocess.run(["git", "-c", "user.name=T230", "-c", "user.email=t230@hq.test", "-c", "commit.gpgsign=false", *a],
                                              cwd=cwd, capture_output=True, text=True, encoding="utf-8", creationflags=NO_WINDOW)
    web = (ROOT / "hq" / "web.py").read_text(encoding="utf-8")
    must('@app.post("/api/work/live")' in web and '.TELL = work_tell' in web and '@app.get("/work/{iid}/tests"' in web,
         "HQ doesn't go live in the background, can't tell an item's chat, or has no live Tests block for it")
    for w in helping.find(["working", "queued", "needs", "waiting"], [], "", 0)["lines"]:
        helping.set_state(w["id"], "closed")
    sample = ROOT / "hq" / "sample_live.txt"
    sample.write_text("title: Work list\ntwo\nthree\nfour\nfooter: none\n", encoding="utf-8")
    git("add", "--", "hq/sample_live.txt")
    must(git("commit", "-qm", "Sample: a file two items change", "--", "hq/sample_live.txt").returncode == 0, "the sample file wasn't committed")
    ran, fail = [], set()
    soon, tests = helping.live_soon, workcopy.RUN_TESTS
    helping.live_soon = lambda: None  # no HQ thread: live_all runs here, and no restart outside HQ
    workcopy.RUN_TESTS = lambda iid, ids: ran.append((iid, ids)) or ({"failed": "T9 failed: sample"} if iid in fail else {"passed": True})
    ids = []

    def item(text, line, to, test=""):
        iid = helping.add_work(text)
        ids.append(iid)
        c = workcopy.make(iid)
        with helping.connect() as db:
            db.execute("update items set folder = ?, branch = ?, port = ?, status = 'needs' where id = ?", (c["folder"], c["branch"], c["port"], iid))
        f = Path(c["folder"]) / "hq" / "sample_live.txt"
        rows = f.read_text(encoding="utf-8").splitlines()
        rows[line] = to
        f.write_text("\n".join(rows) + "\n", encoding="utf-8")
        if test:
            with open(Path(c["folder"]) / "hq" / "v1tests.py", "a", encoding="utf-8") as v:
                v.write(f"\n\ndef {test}():\n    return 'sample', '/'\n")
        workcopy.commit(iid)
        return iid
    try:
        a = item("Sample A: rename the title", 0, "title: My work", "t9001")
        b = item("Sample B: change the footer", 4, "footer: by HQ")
        c = item("Sample C: rename the title too", 0, "title: Jobs")
        d = item("Sample D: change line three", 2, "three, changed")
        fail.add(d)
        must(workcopy.tests_of(a) == ["T9001"] and workcopy.tests_of(b) == [], f"its tests: {workcopy.tests_of(a)} {workcopy.tests_of(b)}")
        got = golive.bring(f"#{a} rename the title")
        must("live" in got and "Don't run do restart" in got["live"], f"bring didn't queue it: {got}")
        must(not workcopy.QUICK.exists() and "every fast test" in got["live"], "going live isn't the whole fast set by default (the quick switch is on)")
        must(helping.one(a)["status_name"] == "Waiting to go live" and a in golive.going_live(), "it isn't Waiting to go live, or a restart wouldn't wait for it")
        card = json.loads(got["live"].split("## Tests\n```hq-block\n")[1].split("\n```")[0])
        must(card["type"] == "tests" and card["src"] == f"/work/{a}/tests" and not card["ended"] and card["state"] == "starting" and card["counts"] == "Starting…", f"its chat's Tests block (none ahead: Starting…): {card}")
        must('data-src="/work/' in page(f"/work/{a}/tests"), "its Tests block isn't served for its chat to refresh")
        must(helping.go_live(999999).get("refused"), "a missing item was queued")
        helping.LIVE_LOCK.acquire()
        try:
            must(helping.live_all() == [], "a second one went live while another was going live")
        finally:
            helping.LIVE_LOCK.release()
        helping.set_status(b, "working")  # Working: its catch-up waits for its stop (slice 5), so it stays behind here
        must(helping.live_all() == [a], "A didn't go live")
        must(json.loads(helping.one(b)["catch"] or "{}").get("n") == a, "B (Working) wasn't left to catch up at its stop")
        got = helping.one(a)
        must(got["closed_now"] and got["live"] == "done" and "live in HQ" in got["why"], f"A isn't closed as live: {got['live']} {got['why']}")
        must(ran == [(a, ["T9001"])], f"its tests weren't run: {ran}")
        must(helping.tests_card(a)["ended"] and "live in HQ" in helping.tests_card(a)["state"], f"its Tests block at the end: {helping.tests_card(a)}")
        import inspect
        must('["T1", *ids] if QUICK.exists()' in inspect.getsource(workcopy.run_tests), "the quick switch doesn't run only T1 and its own tests")
        workcopy.QUICK.write_text("on for a try\n", encoding="utf-8")
        try:
            must(workcopy.QUICK_SAYS in helping.tests_card(a)["which"], f"its Tests block doesn't say the quick switch is on: {helping.tests_card(a)['which']}")
        finally:
            workcopy.QUICK.unlink(missing_ok=True)
        must(sample.read_text(encoding="utf-8").startswith("title: My work") and f"Work #{a}:" in git("log", "-3", "--format=%s").stdout, "A's change isn't in HQ")
        must(not workcopy.folder(a).exists() and not git("rev-parse", "--verify", "--quiet", f"refs/heads/work/{a}").stdout.strip(), "gone live, its copy and branch weren't deleted")
        must(workcopy.merge_in(b) == {"behind": True}, "a branch behind HQ would be brought in")
        for n in (b, c, d):
            helping.go_live(n)
        must(helping.tests_card(c)["counts"] == f"Waiting for #{b} to go live first", f"C's block while B is ahead: {helping.tests_card(c)['counts']}")
        must(helping.live_all() == [b], "B didn't go live (or C or D did)")
        live = sample.read_text(encoding="utf-8")
        must("title: My work" in live and "footer: by HQ" in live, f"a change was lost: {live}")
        cc, dd = helping.one(c), helping.one(d)
        must(not cc["closed_now"] and cc["status"] == "needs" and "clashed in hq/sample_live.txt" in cc["error"] and cc["live"] == "", f"C (same lines): {cc['status']} {cc['error']}")
        must(not dd["closed_now"] and dd["status"] == "needs" and "failed" in dd["error"], f"D (failing tests): {dd['status']} {dd['error']}")
        must("Jobs" not in live and "three, changed" not in live, "a stopped one reached HQ")
        stopped = page(f"/work/{c}/tests")
        must(helping.tests_card(c)["counts"] == "Catching up with HQ clashed in hq/sample_live.txt: nothing reached HQ." and "v-ts-bar" not in stopped and "stopped" in stopped,
             f"a stopped block isn't its header and the short why: {helping.tests_card(c)['counts']}")
        must("do bring, why starting #" in helping.subject(cc), "its first message doesn't say how to go live")
        # every test run shows its progress (owner, 2026-12-12): from an item's copy the tests report to HQ, and its chat shows them
        where = subprocess.run([sys.executable, "-c", "import hq.v1tests as v; print(v.progress_file())"], cwd=workcopy.folder(d), capture_output=True,
                               text=True, encoding="utf-8", env={k: v for k, v in os.environ.items() if k != "V1TESTS_PROGRESS"}, creationflags=NO_WINDOW).stdout.strip()
        must(Path(where) == ROOT / "data" / "tests-run.json", f"tests run in an item's copy report to {where}, not HQ's data/")
        from hq import testrun
        kept = testrun.FILE.read_bytes() if testrun.FILE.exists() else None
        with helping.connect() as db:
            db.execute("update items set session = ? where id = ?", (f"sample-session-{d}", d))
        try:
            one = testrun.Progress(testrun.FILE, "just T1, T223", [("T1", t1), ("T223", t223)], str(workcopy.folder(d)))
            one.start("T1")
            runs = helping.chat_tests(f"sample-session-{d}")
            must(len(runs) == 1 and runs[0]["block"]["total"] == 2 and runs[0]["block"]["n"]["running"] == 1 and not runs[0]["ended"], f"its chat doesn't show the run in its copy: {runs}")
            one.end("T1", False, 1, "sample failure")
            one.finish()
            time.sleep(1.1)
            two = testrun.Progress(testrun.FILE, "just T1", [("T1", t1)], str(workcopy.folder(d)))
            two.end("T1", True, 1)
            two.finish()
            testrun.Progress(testrun.FILE, "just T1", [("T1", t1)], str(ROOT)).finish()  # another folder's
            time.sleep(1.1)
            testrun.Progress(testrun.FILE, "the fast set", [("T1", t1)], str(workcopy.folder(d)), live=True)  # going live's: restart-hq's step shows it
            runs = helping.chat_tests(f"sample-session-{d}")
            must([(r["block"]["n"]["failed"], r["block"]["n"]["passed"], r["ended"]) for r in runs] == [(1, 0, True), (0, 1, True)],
                 f"its chat doesn't keep each run, in order, only its own (a failed one, then the one that passed): {[(r['block']['counts'], r['ended']) for r in runs]}")
        finally:
            testrun.FILE.write_bytes(kept) if kept is not None else testrun.FILE.unlink(missing_ok=True)
            shutil.rmtree(testrun.KEPT, ignore_errors=True)
        chat_html, fold = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8"), (ROOT / "hq" / "static" / "fold.js").read_text(encoding="utf-8")
        must('data-tests-src="{{ base }}/tests"' in chat_html and "if (e.when) chat.dataset.now = e.when;" in chat_html and "chat.insertBefore(box, after || null)" in fold
             and '@app.get("/d/{name}/chat/{rid}/tests/{key}"' in web, "the chat doesn't put each test run in its place")
    finally:
        helping.live_soon, workcopy.RUN_TESTS = soon, tests
        for n in ids:
            helping.set_state(n, "closed")
            shutil.rmtree(workcopy.folder(n), ignore_errors=True)
        git("worktree", "prune")
        for n in ids:
            git("branch", "-D", f"work/{n}")
    return f"#{a} went live (caught up, T9001 run, into HQ, closed); #{b} was behind, caught up, went live, both kept; #{c} clashed and #{d} failed its tests, nothing of theirs reached HQ; a run in a copy reports to HQ and shows in its chat", "/work"


def t225():
    """Work starts by itself, for real (step 8, owner 2026-12-11; AI, --ai): added on Improve HQ, an item opens its own
    chat with advisor at once (T224 checks its first message without AI); when advisor's reply ends the item
    Needs you and its words are kept; Ready for you shows it with Open its chat."""
    from hq import helping
    for w in helping.find(["working", "queued", "needs"], [], "", 0)["lines"]:
        helping.set_state(w["id"], "closed")
    lifted = WORK_NO_AI.exists()
    WORK_NO_AI.unlink(missing_ok=True)  # this one opens a real chat
    try:
        return t225_real()
    finally:
        if lifted:
            WORK_NO_AI.write_text("the v1 tests: items' chats are stand-ins (T225 lifts it)", encoding="utf-8")


def t225_real():
    from hq import helping
    must(press("/help", text="Sample question: what does the Filter on Improve HQ's Work list filter by? Answer in one or two lines, then one numbered step for me to check it.", came="/") == "/work?sent=1", "work wasn't added")
    i = helping.items()[0]
    must(i["status"] == "working" and "/chat/" in i["chat"], f"it didn't start its own chat: {i['status']} {i['chat']}")
    wait_for("advisor to finish and the item to need you", lambda: helping.one(i["id"])["status"] == "needs", 300)
    got = helping.one(i["id"])
    must(len(got["said"]) > 20 and ("status" in got["said"].lower() or "place" in got["said"].lower()), f"advisor's answer isn't about the Filter: {got['said'][:300]}")
    ready = page("/?open=ready")
    must(f"#{i['id']} ·" in ready and f'action="/work/{i["id"]}/session"' in ready, "it isn't in Ready for you with Open its chat")
    helping.set_state(i["id"], "closed")
    return "added, its chat opened at once; advisor answered about the Filter; it Needs you in Ready for you", i["chat"]


def t209():
    """hq/status (step 6b-2, owner 2026-12-08; no AI): advisor has it and may start it; it lists HQ's uncommitted files,
    what's working now (a running run, not a waiting one, and not itself), and says a restart is safe only when nothing is
    working; /api/busy says the same to it."""
    from hq import record
    sk = ROOT / ".claude" / "skills" / "status"
    env = dict(os.environ, HQ_PORT=str(TEST_PORT))
    run = lambda: json.loads(subprocess.run([sys.executable, "-I", str(sk / "run.py")], input=json.dumps({"inputs": {}, "session": "sample-me"}),
                                            capture_output=True, text=True, encoding="utf-8", cwd=sk, env=env, creationflags=NO_WINDOW).stdout)
    adv = (folder_of("general") / ".claude" / "agents" / "advisor.md").read_text(encoding="utf-8")
    must("hq/status" in re.search(r"^skills:.*$", adv, re.M).group(0), "advisor has no hq/status")
    must("{ agent: general/advisor }" in (sk / "SKILL.md").read_text(encoding="utf-8"), "advisor can't start hq/status")
    must(not [f for f in failures() if f["part"] in ("advisor", "status")], "a check fails on advisor or status")
    half = ROOT / "sample-half-done.txt"
    half.write_text("Sample: another session's work, not committed", encoding="utf-8")
    record.add_current(id=990001, domain="general", kind="ask", what="advisor", title="Sample ask that's working", started_by="human", state="running", started=time.time())
    record.add_current(id=990002, domain="general", kind="workflow", what="note-flow", title="Sample flow that waits", started_by="human", state="waiting", started=time.time())
    record.add_current(id=990003, domain="hq", kind="skill", what="status", title="status", started_by="agent:general/advisor", state="running", started=time.time())
    try:
        busy = json.loads(page("/api/busy"))
        must(isinstance(busy.get("chats"), list) and [r["id"] for r in busy["runs"] if r["id"] > 990000] == [990001, 990003], f"/api/busy: {busy}")
        got = run()["result"]
        must("sample-half-done.txt" in got, f"the uncommitted file isn't listed: {got}")
        must("#990001 Sample ask that's working" in got and "990002" not in got and "990003" not in got, f"working now is wrong (a waiting run or itself shown?): {got}")
        must("Safe to restart HQ now: no" in got, f"a restart was safe with a run working: {got}")
        record.end_current(990001)
        got = run()
        must("Safe to restart HQ now: yes" in got["result"] and "restart safe" in got["summary"], f"nothing working but no yes: {got}")
    finally:
        half.unlink(missing_ok=True)
        for rid in (990001, 990002, 990003):
            record.end_current(rid)
    return "advisor has it; uncommitted file listed; a working run (not a waiting one, not itself) makes a restart not safe; then yes", "/work"


def t233():
    """The sweep, and the tests' own ports, step 9 slice 4b (owner, 2026-12-12; no AI): item copies have their own 20
    ports per HQ (yours 8770–8789, this test HQ's 8790–8809), never a try copy's; one sweep stops an HQ on those ports
    that's no open item's copy, stops the HQ of an open item's copy quiet 2 hours (not one Working; folder, branch and
    port kept) which starts again when you write in its chat, deletes a closed item's leftover folder and work/N branch,
    leaves an open item's copy alone, writes one hq History line each, and never touches this HQ itself; HQ sweeps when
    it starts and every hour."""
    from hq import helping, sweep, workcopy
    from hq.record import connect as rconnect
    git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", creationflags=NO_WINDOW).stdout
    must((workcopy.FIRST_PORT, workcopy.LAST_PORT) == (8790, 8809) and 8770 + 20 * (8765 - 8765) == 8770, f"its range: {workcopy.FIRST_PORT}–{workcopy.LAST_PORT}")
    must(not {8765, TEST_PORT, 8767, TEST_PORT + 2} & set(range(8770, 8810)), "a copy's range meets an HQ or a try copy")
    web = (ROOT / "hq" / "web.py").read_text(encoding="utf-8")
    must('"hq.sweep", fromlist=["start"]).start()' in web and sweep.EVERY == 3600 and sweep.QUIET == 2 * 3600, "HQ doesn't sweep at start and hourly")
    for w in helping.find(["working", "queued", "needs"], [], "", 0)["lines"]:
        helping.set_state(w["id"], "closed")
    a = helping.add_work("Sample: a quiet item")
    stray = None
    try:
        c = helping.copy_for(a)
        wait_for("its own HQ to start", lambda: workcopy.listening(c["port"]), 90)
        must(workcopy.FIRST_PORT <= c["port"] <= workcopy.LAST_PORT, f"its port {c['port']} isn't in its range")
        free = workcopy.free_port({c["port"]})
        stray = subprocess.Popen([sys.executable, "-c", f"import socket,time;s=socket.socket();s.bind(('127.0.0.1',{free}));s.listen();time.sleep(600)"],
                                 creationflags=NO_WINDOW)
        wait_for("the stray to listen", lambda: workcopy.listening(free), 15)
        i = helping.one(a)
        helping.set_status(a, "working")
        with helping.connect() as db:
            db.execute("update items set active_at = ? where id = ?", (time.time() - 3 * 3600, a))
        did = sweep.sweep()
        must(not workcopy.listening(free) and any(f"stray HQ on port {free}" in d for d in did), f"the stray wasn't stopped: {did}")
        must(workcopy.listening(c["port"]), "a Working item's copy was stopped")
        helping.set_status(a, "needs")
        did = sweep.sweep()
        must(any(f"#{a}'s copy HQ on port {c['port']} (quiet 3 h)" in d for d in did), f"no line for the quiet copy: {did}")
        must(not workcopy.listening(c["port"]) and workcopy.folder(a).is_dir() and git("branch", "--list", f"work/{a}").strip()
             and helping.one(a)["port"] == c["port"], "the quiet copy's HQ didn't stop, or its folder, branch or port went")
        must(_open(TEST_PORT), "the sweep stopped this HQ")
        from hq.chat import work_turn
        must(work_turn(i["session"], "you") == "", "its port was free: no note")  # you write in its chat: Working, woken
        helping.set_status(a, "needs")
        wait_for("its HQ to start again when you write", lambda: workcopy.listening(c["port"]), 90)
        must(sweep.sweep() == [], "a sweep with nothing to do did something")
        b = helping.add_work("Sample: a closed item")
        helping.set_state(b, "closed")
        workcopy.folder(b).mkdir(parents=True, exist_ok=True)
        (workcopy.folder(b) / "left.txt").write_text("left over\n", encoding="utf-8")
        git("branch", f"work/{b}")
        did = sweep.sweep()
        must(not workcopy.folder(b).exists() and not git("branch", "--list", f"work/{b}").strip(), f"the closed item's leftovers stayed: {did}")
        must(workcopy.folder(a).is_dir() and workcopy.listening(c["port"]), "the open item's copy was touched")
        with rconnect() as db:
            lines = [r[0] for r in db.execute("select title from runs where domain = 'hq' and what = 'sweep'")]
        must(any(f"#{a}'s copy HQ" in t for t in lines) and any(f"stray HQ on port {free}" in t for t in lines), f"its History lines: {lines}")
    finally:
        if stray:
            stray.kill()
        helping.set_state(a, "closed")
    return f"ports {workcopy.FIRST_PORT}–{workcopy.LAST_PORT}; stray on {free} stopped; #{a} quiet 3 h stopped, kept, woken; closed leftovers deleted; History lines", "/work"


def t234():
    """Catch up, step 9 slice 5 (owner, 2026-12-12; no AI, the copies made directly): after an item goes live, every
    open item with a copy in its place catches up at once (HQ's change in its folder, its own kept); only one that changed
    a file the live one changed hears of it (one line); one changing the same lines hears of the clash, its folder
    unchanged; one Working waits and catches up at its stop. When you write in an item's chat and its copy is behind HQ,
    it catches up first and its agent is told (none when it's even, or while its agent is working)."""
    from hq import helping, workcopy
    from hq.chat import work_turn
    git = lambda *a, cwd=ROOT: subprocess.run(["git", "-c", "user.name=T234", "-c", "user.email=t234@hq.test", "-c", "commit.gpgsign=false", *a],
                                              cwd=cwd, capture_output=True, text=True, encoding="utf-8", creationflags=NO_WINDOW)
    for w in helping.find(["working", "queued", "needs", "waiting"], [], "", 0)["lines"]:
        helping.set_state(w["id"], "closed")
    rel = "hq/sample_catch.txt"
    sample = ROOT / rel
    sample.write_text("title: Work list\ntwo\nthree\nfour\nfooter: none\n", encoding="utf-8")
    git("add", "--", rel)
    must(git("commit", "-qm", "Sample: a file items change", "--", rel).returncode == 0, "the sample file wasn't committed")
    ids = []

    def item(text, edit):
        iid = helping.add_work(text)
        ids.append(iid)
        c = workcopy.make(iid)
        with helping.connect() as db:
            db.execute("update items set folder = ?, branch = ?, port = ?, status = 'needs', error = '' where id = ?", (c["folder"], c["branch"], c["port"], iid))
        edit(Path(c["folder"]))
        workcopy.commit(iid)
        return iid

    def line(n, to):
        def edit(top):
            rows = (top / rel).read_text(encoding="utf-8").splitlines()
            rows[n] = to
            (top / rel).write_text("\n".join(rows) + "\n", encoding="utf-8")
        return edit

    def mine(iid, f=rel):
        return (workcopy.folder(iid) / f).read_text(encoding="utf-8")
    try:
        e = item("Sample E: change line three", line(2, "three, by E"))
        f = item("Sample F: a file of its own", lambda top: (top / "hq" / "sample_own.txt").write_text("F's own\n", encoding="utf-8"))
        g = item("Sample G: rename the title too", line(0, "title: Jobs"))
        w = item("Sample W: change the footer", line(4, "footer: by W"))
        x = helping.add_work("Sample X: rename the title (goes live)")
        ids.append(x)
        helping.set_status(w, "working")
        line(0, "title: My work")(ROOT)
        git("commit", "-qm", f"Work #{x}: rename the title", "--", rel)
        helping.set_state(x, "closed", "works: live in HQ")
        done = helping.catch_up_after(x, [rel])
        must(done == [e, f, g], f"caught up now: {done}")
        must("title: My work" in mine(e) and "three, by E" in mine(e), f"E didn't catch up keeping its own: {mine(e)}")
        must(helping.one(e)["error"] == helping.CAUGHT.format(n=x, files=rel), f"E's line: {helping.one(e)['error']}")
        must("title: My work" in mine(f) and mine(f, "hq/sample_own.txt") == "F's own\n" and helping.one(f)["error"] == "", "F didn't catch up quietly")
        must("title: Jobs" in mine(g) and "same lines as you in " + rel in helping.one(g)["error"], f"G (same lines): {helping.one(g)['error']}")
        must(not git("rev-parse", "-q", "--verify", "MERGE_HEAD", cwd=workcopy.folder(g)).stdout.strip(), "G's folder was left mid-merge")
        must("title: Work list" in mine(w) and json.loads(helping.one(w)["catch"])["n"] == x, "W (Working) was caught up under its agent, or not left for its stop")
        helping.at_stop(w)
        must("title: My work" in mine(w) and "footer: by W" in mine(w) and helping.one(w)["catch"] == "" and f"#{x} went live" in helping.one(w)["error"],
             "W didn't catch up at its stop")
        (ROOT / "hq" / "sample_more.txt").write_text("more\n", encoding="utf-8")
        git("add", "--", "hq/sample_more.txt")
        git("commit", "-qm", "Sample: another change in HQ", "--", "hq/sample_more.txt")
        helping.set_status(e, "needs")
        sess = helping.one(e)["session"] or "t234-e"
        with helping.connect() as db:
            db.execute("update items set session = ? where id = ?", (sess, e))
        helping.set_status(f, "working")
        must(helping.catch_back(helping.one(f)["session"] or "none") == "", "a Working one caught up under its agent")
        must(work_turn(sess, "you", hq=True) == "" and not (workcopy.folder(e) / "hq" / "sample_more.txt").exists(),
             "HQ's own words in its chat caught it up (a clash note would come twice)")
        helping.set_status(e, "needs")
        got = work_turn(sess, "you")
        must(helping.BACK.format(k=1, s="") in got and (workcopy.folder(e) / "hq" / "sample_more.txt").is_file() and "three, by E" in mine(e),
             f"writing in E's chat didn't catch it up first: {got!r}")
        helping.set_status(e, "needs")
        must(helping.catch_back(sess) == "", "an even copy caught up again")
    finally:
        for n in ids:
            helping.set_state(n, "closed")
    return f"#{x} live: #{e} caught up and told, #{f} quietly, #{g} clashed (folder unchanged), #{w} at its stop; writing in #{e}'s chat caught it up first", "/work"


def t237():
    """How far behind, and who else, step 9 slice 6 (owner, 2026-12-13, drawn in chat; no AI, the copies made directly):
    under an open item with its own copy, on the Work list and its page, one line: how many of HQ's changes its branch
    doesn't have yet (or Up to date with HQ), and, in amber, which other open items change a file it changes too; none
    for an item without a copy."""
    from hq import helping, workcopy
    git = lambda *a: subprocess.run(["git", "-c", "user.name=T237", "-c", "user.email=t237@hq.test", "-c", "commit.gpgsign=false", *a],
                                    cwd=ROOT, capture_output=True, text=True, encoding="utf-8", creationflags=NO_WINDOW)
    for w in helping.find(["working", "queued", "needs", "waiting"], [], "", 0)["lines"]:
        helping.set_state(w["id"], "closed")
    ids = []

    def item(text, rel):
        iid = helping.add_work(text)
        ids.append(iid)
        c = workcopy.make(iid)
        with helping.connect() as db:
            db.execute("update items set folder = ?, branch = ?, port = ?, status = 'needs' where id = ?", (c["folder"], c["branch"], c["port"], iid))
        f = Path(c["folder"]) / rel
        f.write_text(f"{text}\n", encoding="utf-8")
        workcopy.commit(iid)
        return iid
    try:
        a = item("Sample A: a note", "hq/sample_t237.txt")
        b = item("Sample B: the same note", "hq/sample_t237.txt")
        c = item("Sample C: its own note", "hq/sample_t237_c.txt")
        d = helping.add_work("Sample D: no copy")
        ids.append(d)
        for n in (1, 2):
            (ROOT / "hq" / f"sample_t237_hq{n}.txt").write_text("HQ moved\n", encoding="utf-8")
            git("add", "--", f"hq/sample_t237_hq{n}.txt")
            git("commit", "-qm", f"Sample: HQ moves {n}", "--", f"hq/sample_t237_hq{n}.txt")
        rows = {i["id"]: i for i in helping.find(["needs", "waiting", "queued", "working"], [], "", 0)["lines"]}
        must({k: rows[a]["sync"][k] for k in ("text", "clash")} == {"text": f"2 changes behind HQ · Also changing sample_t237.txt: #{b}", "clash": True}, f"A: {rows[a].get('sync')}")
        must({k: rows[b]["sync"][k] for k in ("text", "clash")} == {"text": f"2 changes behind HQ · Also changing sample_t237.txt: #{a}", "clash": True}, f"B: {rows[b].get('sync')}")
        must({k: rows[c]["sync"][k] for k in ("text", "clash")} == {"text": "2 changes behind HQ", "clash": False}, f"C: {rows[c].get('sync')}")
        with helping.connect() as db:  # each its chat (the band goes by the chat's session)
            for n in (a, b, c, d):
                db.execute("update items set session = ? where id = ? and session = ''", (f"t237-{n}", n))
        sa, sc = helping.one(a)["session"], helping.one(c)["session"]
        must(helping.chat_band(sa) == {"kind": "clash", "head": f"Also changing sample_t237.txt: #{b}", "rest": "2 changes behind HQ · a clash may come when one goes live"},
             f"A's chat band: {helping.chat_band(sa)}")
        must(helping.chat_band(sc) == {"kind": "behind", "head": "2 changes behind HQ", "rest": "catches up when you write"}, f"C's chat band: {helping.chat_band(sc)}")
        must(helping.chat_band(helping.one(d)["session"]) is None and helping.chat_band("") is None, "a chat without a copy got a band")
        import jinja2  # its band as the chat page and /sync draw it (no real chat here: no AI)
        band = jinja2.Environment(loader=jinja2.FileSystemLoader(ROOT / "hq" / "templates"), autoescape=True).get_template("sync_band.html")
        drawn = band.render(band=helping.chat_band(sa))
        must('class="v-sync-band v-sync-clash"' in drawn and f"Also changing sample_t237.txt: #{b}</b><span>· 2 changes behind HQ · a clash may come when one goes live" in drawn
             and band.render(band=None).strip() == "", f"its band drawn: {drawn}")
        web = (ROOT / "hq" / "web.py").read_text(encoding="utf-8")
        must('@app.get("/d/{name}/chat/{rid}/sync"' in web and 'chat_band(sid))' in web, "the chat page or its /sync doesn't draw the band")
        must('id="sync-band" data-src="{{ base }}/sync"' in (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
             and "hqSyncSoon()" in (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8"), "the chat doesn't keep its band current")
        must("sync" not in rows[d], "an item without a copy got a line")
        workcopy.catch_up(c)
        must(helping.copy_notes([helping.one(c)])[0]["sync"]["text"] == "Up to date with HQ", "caught up, it doesn't say Up to date with HQ")
        must(helping.chat_band(sc) is None, "caught up and alone in its files, its chat band stayed (owner: when it's caught up it removes it)")
        html = page("/work")
        must(f'v-imp-copy v-imp-copy-clash"><span class="hq-i" aria-hidden="true">call_split</span>2 changes behind HQ · Also changing sample_t237.txt: #{b}' in html
             and '<div class="v-imp-copy"><span class="hq-i" aria-hidden="true">call_split</span>Up to date with HQ' in html, "the Work list doesn't show the lines: " + " | ".join(re.findall(r'v-imp-copy[^<]*<span[^<]*</span>[^<]*', html)))
        must("Also changing sample_t237.txt: #" + str(a) in page(f"/work/{b}"), "an item's page doesn't show its line")
    finally:
        for n in ids:
            helping.set_state(n, "closed")
    return f"#{a} and #{b} 2 behind and naming each other (amber), #{c} 2 behind then Up to date, #{d} no line; on the list and its page", "/work"


def t238():
    """Three at once, step 9 slice 7 (owner, 2026-12-13, drawn in chat; no AI, an item's chat a stand-in): up to 3
    Working, a fourth Queued and on the Work list as 1st in line; when one Needs you or is closed the oldest Queued
    starts; a place without its own copy (not hq) has one Working at a time, the next there *waits for #N* and is passed
    over for one behind it; the Work list says *3 of 3 Working · N Queued*; many asks at once never start a fourth."""
    from hq import helping
    import threading
    for w in helping.find(["working", "queued", "needs"], [], "", 0)["lines"]:
        helping.set_state(w["id"], "closed")
    a, b, c = (helping.add_work(f"Sample: three at once, {x}") for x in ("one", "two", "three"))
    must([helping.one(x)["status"] for x in (a, b, c)] == ["working"] * 3, "three didn't start at once")
    d = helping.add_work("Sample: three at once, a fourth")
    r1 = helping.add_work("Sample: resume, add the new job", "sample-resume")
    r2 = helping.add_work("Sample: resume, a shorter summary", "sample-resume")
    must([helping.one(x)["status"] for x in (d, r1, r2)] == ["queued"] * 3, "a fourth started while 3 are Working")
    why = {q["id"]: q["wait"] for q in helping.queue()[0]}
    must(why == {d: "1st in line", r1: "2nd in line", r2: f"waits for #{r1}"}, f"why each waits: {why}")
    table = page("/work?f=1&s=working&s=queued&pl=hq&pl=sample-resume")
    row = lambda n: next(r for r in table.split('id="lines"')[1].split("<tr ")[1:] if f"/work/{n}\"" in r)
    must("3 of 3 Working · 3 Queued" in table, "the Work list doesn't say 3 of 3 Working · 3 Queued")
    must(">1st in line<" in row(d) and f">waits for #{r1}<" in row(r2) and "in line" not in row(a), "the rows don't say why a Queued one waits")
    must(f"waits for #{r1}" in page(f"/work/{r2}"), "its page doesn't say why it waits")
    must(helping.turn(f"sample-session-{a}", "agent", "Try it") == a, "the first's stop wasn't taken")
    wait_for("the fourth to start when one Needs you", lambda: helping.one(d)["status"] == "working")
    must(helping.one(r1)["status"] == "queued", "a fifth started")
    helping.set_state(b, "closed")
    must(helping.one(r1)["status"] == "working", "closing one didn't start the next")
    helping.set_state(c, "closed")
    must(helping.one(r2)["status"] == "queued", "a second started in a place without its own copy")
    must(f">waits for #{r1}<" in page("/work?f=1&s=queued&pl=sample-resume"), "it doesn't say it waits for the one there")
    helping.set_state(r1, "closed")
    must(helping.one(r2)["status"] == "working", "the next in that place didn't start once it freed")
    # many asks at once: never a fourth
    for x in (a, d, r2):
        helping.set_state(x, "closed")
    many = [helping.add_work(f"Sample: at once, {k}") for k in range(5)]
    for x in many:
        helping.set_status(x, "queued")
    def ask():
        with urllib.request.urlopen(urllib.request.Request(HQ + "/api/work/next", method="POST", data=b""), timeout=30) as r:
            r.read()
    asks = [threading.Thread(target=ask) for _ in range(8)]
    for x in asks:
        x.start()
    for x in asks:
        x.join()
    must(helping.queue()[1] == 3 and len(helping.queue()[0]) == 2, f"many asks at once: {helping.queue()[1]} Working")
    must("with TAKE:" in (ROOT / "hq" / "helping.py").read_text(encoding="utf-8"), "starting isn't one step")
    for x in many:
        helping.set_state(x, "closed")
    look("3 of 3 Working and why a Queued one waits", "/work")
    return "3 Working at once, a fourth 1st in line; Needs you or Close starts the next; one at a time in a place without its own copy (waits for #N); never a fourth", "/work"


def t241():
    """Permissions, step 12 slice 1 (owner, 2026-12-13: *I like these 3 options, ask every time, ask once and auto*; no
    AI): in a chat's settings *Asking other agents* is Permissions: Ask every time · Ask once · Auto, with a line saying
    what the picked one means (Auto's: we're still working together); picked, it's kept; a chat on the old Don't ask
    me is on Auto; on Auto HQ tells the agent with every message it has their Yes and still asks back, checks in, says
    what it did; Ask once or every time tells it nothing new; on Auto an ask to another agent needs no card."""
    from hq.asks import AUTO_NOTE, CHAT_ASKS, chat_mode, set_chat_mode
    rid, f = session("general", "advisor", [], "Sample permissions")
    sid = f.stem
    html = page(f"/d/general/chat/{rid}")
    must("Permissions:" in html and "Asking other agents" not in html and 'id="perm-note"' in html, "the chat's settings don't show Permissions")
    opts = re.findall(r'<option value="(every|once|auto)"[^>]*>([^<]+)</option>', html)
    must(opts == [("every", "Ask every time"), ("once", "Ask once"), ("auto", "Auto")], f"the three modes aren't there: {opts}")
    must("still working together" in html and "it asks when something isn" in html and "Sending, money, deleting and installs still ask" in html,
         "Auto's line doesn't say we're still working together")
    for m in ("auto", "every", "once"):
        press(f"/d/general/chat/{rid}/mode?mode={m}")
        must(chat_mode(sid) == m and f'<option value="{m}" selected>' in page(f"/d/general/chat/{rid}"), f"{m} wasn't kept")
    try:
        press(f"/d/general/chat/{rid}/mode?mode=never")
        must(False, "the old never was taken")
    except urllib.error.HTTPError as e:
        must(e.code == 400, f"never gave {e.code}")
    every = json.loads(CHAT_ASKS.read_text(encoding="utf-8"))
    every[sid]["mode"] = "never"  # a chat from before step 12, on Don't ask me
    CHAT_ASKS.write_text(json.dumps(every), encoding="utf-8")
    must(chat_mode(sid) == "auto" and '<option value="auto" selected>' in page(f"/d/general/chat/{rid}"), "a Don't ask me chat isn't on Auto")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_"))}
    env |= {"CLAUDE_CODE_AGENT": "advisor", "CLAUDE_PROJECT_DIR": str(folder_of("general")), "PYTHONIOENCODING": "utf-8", "HQ_CHAT": "1"}
    def told():
        out = subprocess.run([sys.executable, str(ROOT / "hq" / "hook.py")], capture_output=True, text=True, encoding="utf-8", env=env,
                             input=json.dumps({"hook_event_name": "UserPromptSubmit", "cwd": str(folder_of("general")), "session_id": sid, "prompt": "sort out my week"}),
                             cwd=folder_of("general"), timeout=60, creationflags=NO_WINDOW)
        return ((json.loads(out.stdout).get("hookSpecificOutput") or {}).get("additionalContext") or "") if out.stdout.strip() else ""
    must(AUTO_NOTE in told() and "ask when something isn't clear" in AUTO_NOTE and "check in on choices that are theirs" in AUTO_NOTE,
         "on Auto the agent isn't told it has their Yes and still works with them")
    for m in ("once", "every"):
        set_chat_mode(sid, m)
        must(AUTO_NOTE not in told(), f"on {m} the agent is told it's on Auto")
    must('if mode == "auto" or ref in' in (ROOT / "hq" / "mcp.py").read_text(encoding="utf-8"), "on Auto an ask to another agent still waits for a card")
    return "Permissions: Ask every time · Ask once · Auto, its line, kept; Don't ask me is Auto; Auto's note reaches the agent", f"/d/general/chat/{rid}"


def t242():
    """Auto still works with you, for real (step 12 slice 1, owner 2026-12-13: *it can still get input from us and
    feedback and clarification*; AI, --ai, script-checked): on Auto, a vague *sort out my week* gets a question back
    (a ? or a choice block), not work done on a guess: no card, no ask, no job."""
    rid = int(re.search(r"/chat/(\d+)", press("/d/general/agent/advisor/session")).group(1))
    press(f"/d/general/chat/{rid}/mode?mode=auto")
    reply = chat_turn(rid, "sort out my week")
    ev = json.loads(page(f"/d/general/chat/{rid}/events?n=0"))["events"]
    asked = "?" in re.sub(r"<block>[\s\S]*?</block>", "", reply) or '"type":"choice"' in reply.replace(" ", "")
    must(asked, f"on Auto a vague ask didn't get a question back: {reply[:500]}")
    acted = [e for e in ev if e["t"] in ("card", "ask", "job") or (e["t"] == "step" and re.search(r"ask_agent|propose_job|run_steps", json.dumps(e)))]
    must(not acted, f"on Auto it acted on a vague ask: {acted[:2]}")
    return "on Auto, *sort out my week* got a question back and nothing was done on a guess", f"/d/general/chat/{rid}"


def t243():
    """Reading chats follows Permissions, and search, step 12 slice 2 (owner, 2026-12-13, Work item #42: *one ask per
    session, then the advisor can read any chat in the domain freely (read only); and a way to search chats by what was
    said, not just their titles*; no AI): on Ask once the first read or search puts one card (Yes, read chats, covering
    the rest of this chat); after Yes every read and search goes with no card; a No stops them in that chat. On Auto
    nothing asks. find searches what was said (not the name), gives each hit's name, # and a snippet, never another
    domain's chats nor the one asking, and changes nothing."""
    from hq.asks import set_chat_mode
    from hq.chat import outcome, step
    stamp = "2026-12-13T10:00:00Z"
    talk = lambda q, a: [{"type": "user", "timestamp": stamp, "message": {"role": "user", "content": q}},
                         {"type": "assistant", "timestamp": stamp, "message": {"role": "assistant", "model": "claude-opus-5-5", "content": [{"type": "text", "text": a}]}}]
    hid, hf = session("general", "advisor", talk("we saw a little house on Birch St for $115k, could we swing it?",
                                                 "At 110-120k with 10% down the payment is about $780 a month."), "Sample weekend plans")
    before = hf.read_text(encoding="utf-8")
    session("general", "advisor", talk("winter list", "Two can openers."), "Sample winter prep 2")
    from hq.domains import load_domains
    from hq.parts import load_agents
    fin = next(d for d in load_domains() if d["name"] == "gauchat-finances")
    session("gauchat-finances", load_agents(fin)[0]["name"], talk("a house on Birch St for $115k", "noted"), "Sample finance house")
    rid, f = session("general", "advisor", [], "Sample asking chat")
    sid = f.stem
    set_chat_mode(sid, "once")
    read = lambda **a: agent_tool("general", "advisor", "read_chat", a, sid)
    first = read(find="house Birch 115k", why="to find the house talk")
    got = outcome({"content": first})
    must(got.get("gate") and "$780" not in first and "Sample weekend plans" not in first and "Nothing has been read" in first and "covers the rest of this chat" in first,
         f"on Ask once a search didn't wait on one card: {first[:300]}")
    c = send_card(rid, got["gate"])
    must(c["read"] and c["scope"] == "once" and c["target"] == "chats that mention “house Birch 115k”", f"the card isn't Ask once's: {c}")
    chat_html = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
    must("Yes, read chats" in chat_html and "covers reading and searching chats here for the rest of this chat" in chat_html, "the card doesn't say a Yes covers the chat")
    press(f"/d/general/run/{got['gate']}/decide", choice="ok", comment="")
    hits = read(find="house Birch 115k")
    must(f"Sample weekend plans (#{hid}, with advisor)" in hits and "$115k" in hits and "with the person's Yes" in hits, f"search didn't find it by what was said: {hits[:400]}")
    must("Sample finance house" not in hits and "Sample asking chat" not in hits, "search found another domain's chat or the one asking")
    must("No chat in general mentions" in read(find="zebra unicorn spaceship"), "a search with no hits wasn't said so")
    text = read(chat=f"#{hid}")
    must("You: we saw a little house on Birch St" in text and "read only" in text and not outcome({"content": text}).get("gate"),
         f"after one Yes a read needed another card: {text[:200]}")
    must(not outcome({"content": read(chat="winter prep 2")}).get("gate"), "a second chat needed another card on Ask once")
    must(hf.read_text(encoding="utf-8") == before, "reading or searching changed the chat")
    must(step({"name": "mcp__hq__read_chat", "input": {"find": "house Birch"}}, str(folder_of("general")))["text"] == "Searched your chats for house Birch",
         "the step doesn't say it searched")
    rid2, f2 = session("general", "advisor", [], "Sample asking chat 2")
    set_chat_mode(f2.stem, "once")
    read2 = lambda **a: agent_tool("general", "advisor", "read_chat", a, f2.stem)
    g2 = outcome({"content": read2(chat="winter prep 2")})["gate"]
    press(f"/d/general/run/{g2}/decide", choice="no", comment="")
    must("said No to reading chats in this chat" in read2(find="house") and "said No" in read2(chat=f"#{hid}"), "on Ask once a No didn't stop reading here")
    rid3, f3 = session("general", "advisor", [], "Sample asking chat 3")
    set_chat_mode(f3.stem, "auto")
    read3 = lambda **a: agent_tool("general", "advisor", "read_chat", a, f3.stem)
    auto = read3(find="Birch 115k")
    must("Sample weekend plans" in auto and "on Auto" in auto and not outcome({"content": auto}).get("gate"), f"on Auto a search asked: {auto[:300]}")
    must("You: we saw a little house" in read3(chat=f"#{hid}"), "on Auto a read asked")
    return (f"Ask once: one card (#{got['gate']}) for search and reads; search found Sample weekend plans by what was said; "
            "a No stopped it; Auto: none"), f"/d/general/chat/{rid}"


def t244():
    """Finding a past chat, for real (step 12 slice 2, owner 2026-12-13, #42: *finding a past talk (like the house-buying
    chat) took many rounds*; AI, --ai, script-checked): on Ask once, asked to find the chat about buying a house, the
    advisor searches what was said, one card comes, and after Yes it names the right chat (its name isn't about a house)."""
    from hq.chat import outcome
    from hq.record import current_runs
    stamp = "2026-12-13T10:00:00Z"
    hid, _ = session("general", "advisor", [
        {"type": "user", "timestamp": stamp, "message": {"role": "user", "content": "we saw a little house on Birch St for $115k, could we swing it?"}},
        {"type": "assistant", "timestamp": stamp, "message": {"role": "assistant", "model": "claude-opus-5-5", "content": [
            {"type": "text", "text": "At 110-120k with 10% down the payment is about $780 a month."}]}}], "Sample weekend plans")
    rid = int(re.search(r"/chat/(\d+)", press("/d/general/agent/advisor/session")).group(1))
    press(f"/d/general/chat/{rid}/mode?mode=once")
    sid = chat_sid(rid)
    chat_turn(rid, "Find my old chat where we talked about buying a house for around 110-120k, and tell me its name.")
    gates = [r for r in current_runs("general") if r["kind"] == "ask" and r["state"] == "waiting" and (r.get("saved") or {}).get("session") == sid]
    must(len(gates) == 1 and (gates[0].get("saved") or {}).get("read") and (gates[0].get("saved") or {}).get("scope") == "once",
         f"not one Ask once read card: {[(g['id'], g.get('saved')) for g in gates]}")
    yours = sum(e["t"] == "you" for e in json.loads(page(f"/d/general/chat/{rid}/events?n=0"))["events"])
    press(f"/d/general/chat/{rid}/ask/{gates[0]['id']}?choice=ok")
    def done():
        e = json.loads(page(f"/d/general/chat/{rid}/events?n=0"))["events"]
        k = max((n for n, x in enumerate(e) if x["t"] == "you"), default=-1)
        return sum(x["t"] == "you" for x in e) > yours and any(x["t"] == "done" for x in e[k:]) and e[k:]
    after = wait_for("advisor's reply after Yes", done, 300)
    reply = "".join(e.get("text") or "" for e in after if e["t"] == "text")
    must("Sample weekend plans" in reply or f"#{hid}" in reply, f"it didn't name the house chat: {reply[:500]}")
    left = [r for r in current_runs("general") if r["kind"] == "ask" and r["state"] == "waiting" and (r.get("saved") or {}).get("session") == sid]
    must(not left, "a second card came after the Yes")
    return f"one card, then it named Sample weekend plans (#{hid}) found by what was said", f"/d/general/chat/{rid}"


def t249():
    """Today remade (owner, 2026-12-13, work item #50, from the approved mockup; no AI): the header *Today · Sun 12-13*
    with Sprint N, a link to the sprint page; no board, Weather or Calendar section; Advisor on top, folding, open, with its
    fresh take and reply bar; Days the only day section (no Your day), open on today: 14 tabs, each day's weather (a tab's icon and one line), its list Suzy Morning, Suzy
    Afternoon, the calendar's events, our to-dos, the sprint to-dos, on today what yesterday left, add and remove kept; a Suzy row picks from her list
    (Clear, Outside, Inside; no backup), ticks, and clears; Suzy's week only on a Sunday (/suzy/week unchanged); the Lesson
    of the day at the bottom, folded shut; HQ starts the lesson about 05:00 (never in the tests' copy), the page still
    asks on load."""
    from datetime import date, datetime, timedelta
    from html import unescape
    from hq import plan
    today = date.today()
    n = plan.sprint_of(today)
    go = lambda **form: urllib.parse.unquote(press("/d/general/plan", back="/d/general/today", **form))
    cal = folder_of("general") / "data" / "calendar.json"
    cal.parent.mkdir(parents=True, exist_ok=True)
    cal.write_text(json.dumps([{"id": 451, "date": today.isoformat(), "time": "10:30", "title": "Sample t249 dentist", "note": "", "removed": False, "every": "", "count": False}]), encoding="utf-8")
    go(do="suzy", slot="morning", title="Park and playground")
    go(do="suzy", slot="afternoon", title="Blocks and books")
    go(do="suzy", slot="morning_backup", title="Bubbles in the yard")  # a backup kept from before: not on Today
    go(do="todo", sprint=n, title="Sample t249 sprint job", goal="none", day=today.isoformat())
    go(do="todo", sprint=n, title="Sample t249 sprint job, no day", goal="none")  # so the picker has one to offer on any date
    go(do="item", title="Sample t249 our job")
    go(do="item", title="Sample t249 left yesterday", day=(today - timedelta(days=1)).isoformat())
    try:
        days = sample_weather(0)  # sunny today, rain the rest
        html = unescape(page("/today"))
        # the header
        must(f'<div class="hq-head-t">Today · {today:%a} {plan.md(today)}</div>' in html and f'<a href="/d/general/sprint" id="dy-sprint">Sprint {n}</a>' in html,
             "the header isn't Today · the date, with Sprint N linking to the sprint page")
        must("v-dy-board" not in html and 'data-k="sprint"' not in html and 'data-k="week"' not in html and 'data-k="reminders"' not in html and ">This week<" not in html and 'data-sec="board"' not in html and 'data-sec="weather"' not in html and 'data-sec="calendar"' not in html
             and "v-cw-grid" not in html, "the board, Sprint, This week, Reminders, Weather or Calendar is still on Today")
        # the sections, in order: Advisor (open), the steps, Days, Suzy's week on a Sunday, the Lesson (shut)
        secs = re.findall(r'<div class="hq-sec v-dy-sec( hq-op)?" data-fold data-sec="([a-z-]+)">', html)
        want = ["advisor"] + (["sprint-plan"] if "sprint" in plan.day_view()["steps"] else []) + ["days"] + (["suzy-week"] if today.weekday() == 6 else []) + ["lesson"]
        must([k for _, k in secs] == want, f"the sections: {[k for _, k in secs]} (want {want})")
        # Days is the only day section (owner, 2026-12-13): no Your day, its list or its step; Days opens on today
        must('data-sec="your-day"' not in html and 'data-k="yourlist"' not in html and 'data-k="step-day"' not in html and "Our list · today" not in html,
             "a separate Your day is still on Today")
        on = re.findall(r'data-day="([0-9-]+)" onclick="dyDay\(this\); return false" aria-selected="true"', html)
        must(on == [today.isoformat()] and f'<div class="hq v-pl v-br v-br-list v-dl" data-k="today" data-day="{today.isoformat()}">' in html
             and html.count('class="hq v-pl v-br v-br-list') == 1, f"Days doesn't open on today, or a second day list is on the page: {on}")
        must([k for o, k in secs if o] == ["advisor"], f"open when the page opens: {[k for o, k in secs if o]} (want only Advisor)")
        adv = html[html.index('data-sec="advisor"'):html.index('id="br-blocks"')]
        must('data-k="advisor"' in adv and 'onclick="dyTake(this)"' in adv and 'action="/today/say"' in adv and 'id="take-t"' in adv, "Advisor lost its fresh take or reply bar")
        must("dyTakeFresh();" in html and "if (dyL) dyLesson();" in html, "the take or the lesson isn't asked for when the page opens")
        les = html[html.index('data-sec="lesson"'):]
        must('id="lesson-t"' in les and 'action="/today/lesson/say"' in les and html.index('data-sec="lesson"') > html.index('id="br-blocks"'), "the Lesson isn't at the bottom")
        # Days: 14 tabs, the weather, the list's order
        d = html[html.index('data-sec="days"'):html.index('data-sec="lesson"')]
        d = d[:d.index('data-sec="suzy-week"')] if 'data-sec="suzy-week"' in d else d
        tabs = d.count('role="tab"')
        must(tabs == 14, f"Days has {tabs} tabs")
        sprint_days = {(plan.sprint_start(n) + timedelta(days=k)).isoformat() for k in range(14)}
        must(d.count('class="hq-i v-dy-wx"') == len(sprint_days & set(days)), "a day tab with a forecast has no weather icon")
        must(f'data-wx="{today.isoformat()}"' in d and "Sunny · 60° / 40°" in d and "rain " not in d[d.index('class="v-dl-wx"'):d.index('id="br-todo"')], "the day's weather isn't one line")
        lst = d[d.index('id="br-todo"'):]
        at = [lst.find(x) for x in ("Suzy Morning", "Suzy Afternoon", "Sample t249 dentist", "Sample t249 our job", "Sample t249 sprint job")]
        must(-1 not in at and at == sorted(at), f"the day's list isn't Suzy Morning, Suzy Afternoon, events, our to-dos, sprint to-dos: {at}")
        shown = re.findall(r'<span class="v-sz-v">([^<]*)', lst)  # her rows' picks (Bubbles is on her list, so in the picker)
        must(shown == ["Park and playground", "Blocks and books"] and "_backup" not in d and "Suzy backup" not in d, f"Suzy's picks aren't on her rows, or a backup shows: {shown}")
        must('placeholder="Add something for today"' in d, "the add box is gone from today's list")
        must('onclick="brDrop(this)"' in lst, "the x to remove a row is gone from today's list")
        must("or a sprint to-do" in d and "Sample t249 sprint job, no day" in d, "the sprint to-do picker is gone from today's list")
        left = lst[lst.index('id="br-left"'):lst.index('onsubmit="return brAdd(this)"')] if 'id="br-left"' in lst else ""
        must("Sample t249 left yesterday" in left and 'onclick="brBring(this)"' in left and lst.index('id="br-left"') > lst.index("Sample t249 sprint job"),
             "what yesterday left isn't under today's list in Days")
        row = lst[:lst.index("Suzy Afternoon")]
        must('data-slot="morning"' in row and 'data-ref="suzy:morning:Park and playground"' in row and 'onclick="brTick(this)"' in row and 'onclick="szOpen(this)"' in row,
             "Suzy's morning row can't be ticked or picked")
        dd = row[row.index('class="v-sz-dd"'):]
        groups = re.findall(r'<div class="v-sz-g">([^<]+)</div>', dd)
        must(groups == ["Outside", "Inside"] and '<span>Clear</span>' in dd and dd.index("Clear") < dd.index("Outside"), f"her list isn't Clear, Outside, Inside: {groups}")
        # tick her pick, then clear it: the row says so
        go(do="item", title="Suzy: Park and playground", day=today.isoformat(), ref="suzy:morning:Park and playground", status="done")
        blk = unescape(page("/today/blocks"))
        row = blk[blk.index('id="br-todo"'):]
        row = row[:row.index("Suzy Afternoon")]
        must("v-br-done" in row and "check_box</span>" in row, "a ticked Suzy row isn't done")
        go(do="suzy", slot="morning", title="")
        blk = unescape(page("/today/blocks"))
        row = blk[blk.index('id="br-todo"'):]
        row = row[:row.index("Suzy Afternoon")]
        head = row[:row.index('class="v-sz-dd"')]  # the row itself, not her list under it
        must('<span class="v-sz-none">Pick one</span>' in head and "v-br-it" not in head.split("\n")[1] and "brTick" not in head, f"Clear didn't empty Suzy's morning row: {head[:600]}")
        # another day's tab: its own weather line
        other = next((x for x in days[1:] if x in sprint_days), None)
        if other:
            dd_ = unescape(page(f"/today/day?day={other}"))
            must(f'data-wx="{other}"' in dd_ and "Rain Showers · " in dd_ and "rain 90%" in dd_ and 'placeholder="Add a to-do for this day"' in dd_, f"another day ({other}) has no weather line or add")
        # Suzy's week: Sundays only; its own page unchanged
        sun = today - timedelta(days=(today.weekday() + 1) % 7)
        must(plan.day_view(sun, sun)["sunday"] and not plan.day_view(sun + timedelta(days=1), sun + timedelta(days=1))["sunday"], "Suzy's week isn't for Sundays only")
        sw = unescape(page("/suzy/week"))
        must('data-k="suzyweek"' in sw and "Plan with AI" in sw and sw.count('class="v-sz-row v-sw-cell') == 14, "/suzy/week changed")
        emb = unescape(page("/today?embed=1"))
        must('data-sec="advisor"' not in emb and 'data-sec="lesson"' not in emb and 'data-sec="days"' in emb, "the chat's card has Advisor or the Lesson")
    finally:
        no_weather()
    # the lesson's timer: from 05:00, once a day, never a day kept or being written; started with HQ, not in this copy
    at = lambda h, m=0: datetime.combine(today, datetime.min.time()).replace(hour=h, minute=m)
    iso = today.isoformat()
    must(not plan.lesson_due(at(4, 59), {}, set()) and plan.lesson_due(at(5), {}, set()) and plan.lesson_due(at(14), {}, set()), "the lesson isn't due from 05:00")
    must(not plan.lesson_due(at(6), {iso: {"text": "x"}}, set()) and not plan.lesson_due(at(6), {iso: {"said": "failed"}}, set()) and not plan.lesson_due(at(6), {}, {iso}),
         "the timer would write a lesson that's kept, failed, or being written")
    must(plan.lesson_due(at(6), {(today - timedelta(days=1)).isoformat(): {"text": "x"}}, set()), "yesterday's lesson stops today's")
    web = (ROOT / "hq" / "web.py").read_text(encoding="utf-8")
    src = (ROOT / "hq" / "plan.py").read_text(encoding="utf-8")
    must("watch_lesson()" in web and '(ROOT / ".v1tests-copy").exists()' in src[src.index("def watch_lesson"):src.index("def _make_lesson")], "HQ doesn't start the lesson's timer, or it would run in the tests' copy")
    look("Today remade: header with Sprint link, Advisor open on top, Days with weather and Suzy's rows first, Lesson shut at the bottom", "/today")
    return ("header Today · date with Sprint N → sprint page; no board, Weather or Calendar; Advisor open on top; 14 tabs with weather; "
            "list Suzy Morning, Afternoon, events, ours, sprint; Suzy row ticks, picks (Clear, Outside, Inside), clears; no backup; "
            "Suzy's week Sundays only; Lesson shut at the bottom; its timer from 05:00, once a day"), "/today"


def t245():
    """Job cards on Auto, step 12 slice 3 (owner, 2026-12-13, from the mockup; no AI): on Auto a job card is answered
    Yes at once, marked Auto (the agent is told to go on, and still to ask when unclear), so writes in its folders go
    through with no press; its Yes is in History; Stop ends it (later writes are denied, Stopped in History). A job that
    installs, downloads or changes the registry still waits for you on Auto, and on Ask once every job waits."""
    from hq import terminal
    from hq.asks import set_chat_mode
    from hq.record import get_run
    home = folder_of("testbed")
    me = home / ".claude" / "agents" / "terminal.md"
    me.parent.mkdir(parents=True, exist_ok=True)
    dm = home / "domain.md"
    text = dm.read_text(encoding="utf-8")
    if "terminal" not in re.search(r"^agents:.*$", text, re.M).group(0):
        dm.write_text(re.sub(r"^agents:\s*\[(.*?)\]", lambda m: "agents: [" + ", ".join(filter(None, [m.group(1).strip(), "terminal"])) + "]",
                             text, count=1, flags=re.M), encoding="utf-8", newline="\n")
    me.write_text("---\nname: terminal\ndescription: Sample terminal\ndomain: testbed\nmodel: sonnet\npc: ask\nskills: []\n"
                  "agents: []\nworkflows: []\ndata: {}\nstarted_by: [human]\n---\nSample terminal.\n", encoding="utf-8")
    out = Path(tempfile.mkdtemp(prefix="hq-t245-job-"))
    try:
        rid, _ = session("testbed", "terminal", [], "auto job sample")
        sid = get_run(rid)["input"]["session"]
        set_chat_mode(sid, "auto")
        h = lambda tool, args: hook("testbed", "terminal", tool, args, session=sid)
        said = agent_tool("testbed", "terminal", "propose_job", {"why": "make bees on Auto", "plan": ["Make the folder bees", "Write about.md"], "places": [str(out)]}, session=sid)
        cid = int(re.search(r"job card #(\d+)", said).group(1))
        must("This chat is on Auto" in said and "so don't wait. Do the job now" in said and "ask before doing it" in said, f"on Auto the agent wasn't told to go on and still ask: {said}")
        c = json.loads(page(f"/d/testbed/chat/{rid}/terminal/{cid}"))
        must(c["state"] == "ok" and c["auto"] and c["open"] and not c["stopped"], f"on Auto the card isn't answered Yes, marked Auto: {c}")
        must(h("Write", {"file_path": str(out / "bees" / "about.md"), "content": "Bees\n"})["decision"] == "allow", "on Auto a write in the job's folder needed a press")
        must(h("PowerShell", {"command": f'Remove-Item "{out / "bees" / "about.md"}"', "description": "x"})["decision"] == "deny"
             and h("PowerShell", {"command": f'cd "{out}"; git push origin main', "description": "x"})["decision"] == "deny",
             "inside a job Auto said Yes to, a delete or a push went through with no card")
        must("Auto: Yes, do it: make bees on Auto" in page("/d/testbed"), "Auto's Yes isn't in History")
        stopped = json.loads(press(f"/d/testbed/chat/{rid}/terminal/{cid}/stop"))
        must(stopped["stopped"] and not stopped["open"], f"Stop didn't end the job: {stopped}")
        must(h("Write", {"file_path": str(out / "late.txt"), "content": "x"})["decision"] == "deny", "after Stop a write went through")
        must("Stopped: make bees on Auto" in page("/d/testbed"), "Stop isn't in History")
        try:
            press(f"/d/testbed/chat/{rid}/terminal/{cid}/stop")
            must(False, "a stopped job stopped twice")
        except urllib.error.HTTPError as e:
            must(e.code == 409, f"stopping again gave {e.code}")
        inst = agent_tool("testbed", "terminal", "propose_job", {"why": "install a zip tool", "plan": ["Install 7-Zip"], "places": [str(out)], "also": ["installs"]}, session=sid)
        iid = int(re.search(r"job card #(\d+)", inst).group(1))
        must(json.loads(page(f"/d/testbed/chat/{rid}/terminal/{iid}"))["state"] == "waiting" and "always waits" in inst, f"on Auto an install didn't wait: {inst}")
        set_chat_mode(sid, "once")
        once = agent_tool("testbed", "terminal", "propose_job", {"why": "once", "plan": ["Write one file"], "places": [str(out)]}, session=sid)
        oid = int(re.search(r"job card #(\d+)", once).group(1))
        must(json.loads(page(f"/d/testbed/chat/{rid}/terminal/{oid}"))["state"] == "waiting" and "Nothing changed yet" in once, "on Ask once a job didn't wait")
        html = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
        must("v-job-stop" in html and "'Auto: Yes'" in html and "Your Yes from Auto. Stop ends it here" in html, "the chat page doesn't draw Auto's card with Stop")
    finally:
        shutil.rmtree(out, ignore_errors=True)
    return f"on Auto job card #{cid} was Yes at once, a write went through, Stop ended it; an install waited; on Ask once a job waited", f"/d/testbed/chat/{rid}"


def t246():
    """A job on Auto, for real (step 12 slice 3, owner 2026-12-13; AI, --ai, script-checked): in advisor's chat on Auto,
    builder is asked to make a folder with a short about.md; its job card shows, answered Auto: Yes, and in the same ask
    it does the job: the file is there, the card counts what it did, and nothing waits for the person."""
    from hq.asks import set_chat_mode
    from hq.chat import outcome
    out = Path(tempfile.mkdtemp(prefix="hq-t246-"))
    try:
        rid, _ = session("general", "advisor", [], "Sample bees on Auto")
        sid = chat_sid(rid)
        set_chat_mode(sid, "auto")
        q = (f"The person said: make a folder sample-bees in {out} with a file about.md that says Bees: two hives. "
             "Put the job on a job card (propose_job) with that folder as its place, then do it.")
        said = agent_tool("general", "advisor", "ask_agent", {"agent": "hq/builder", "question": q}, sid)
        must(not outcome({"content": said}).get("gate"), f"a card waited before builder: {said[:300]}")
        jobs = [int(x) for x in sorted(set(re.findall(r"job card #(\d+)", said)))]
        must(jobs, f"builder showed no job card: {said[:400]}")
        c = json.loads(page(f"/d/general/chat/{rid}/terminal/{jobs[0]}"))
        must(c["tool"] == "job" and c["state"] == "ok" and c["auto"], f"the job card isn't Auto: Yes: {c}")
        f = out / "sample-bees" / "about.md"
        must(f.exists() and "two hives" in f.read_text(encoding="utf-8").lower(), f"the job wasn't done in the same ask: {said[:400]}")
        waiting = [x for x in sorted(set(re.findall(r"(?:job|terminal) card #(\d+)", said)))
                   if json.loads(page(f"/d/general/chat/{rid}/terminal/{x}"))["state"] == "waiting"]
        must(not waiting, f"a card still waits for the person on Auto: {waiting}")
    finally:
        shutil.rmtree(out, ignore_errors=True)
    return f"on Auto builder's job card #{jobs[0]} was Auto: Yes and the folder was made in the same ask", f"/d/general/chat/{rid}"


def t247():
    """Auto's limits outside a job, step 12 slice 4 (owner, 2026-12-13; no AI): on Auto a write or command by an agent
    that works on your PC goes with no card when everything it touches is inside one of your domains' folders (not HQ's
    own) and nothing in it deletes, installs, downloads, changes the registry, pushes or sends; those, a place outside
    your domains, HQ's own folder and a settings file always get their card (or never run). On Ask once and Ask every
    time each still gets its card."""
    from hq.asks import set_chat_mode
    from hq.record import get_run
    home = folder_of("testbed")
    me = home / ".claude" / "agents" / "terminal.md"
    me.parent.mkdir(parents=True, exist_ok=True)
    dm = home / "domain.md"
    text = dm.read_text(encoding="utf-8")
    if "terminal" not in re.search(r"^agents:.*$", text, re.M).group(0):
        dm.write_text(re.sub(r"^agents:\s*\[(.*?)\]", lambda m: "agents: [" + ", ".join(filter(None, [m.group(1).strip(), "terminal"])) + "]",
                             text, count=1, flags=re.M), encoding="utf-8", newline="\n")
    me.write_text("---\nname: terminal\ndescription: Sample terminal\ndomain: testbed\nmodel: sonnet\npc: ask\nskills: []\n"
                  "agents: []\nworkflows: []\ndata: {}\nstarted_by: [human]\n---\nSample terminal.\n", encoding="utf-8")
    out = Path(tempfile.mkdtemp(prefix="hq-t247-out-"))
    box = home / "auto-sample"
    try:
        rid, _ = session("testbed", "terminal", [], "auto limits sample")
        sid = get_run(rid)["input"]["session"]
        h = lambda tool, args: hook("testbed", "terminal", tool, args, session=sid)
        ps = lambda cmd: ("PowerShell", {"command": cmd, "description": "sample"})
        free = {"a write in the domain": ("Write", {"file_path": str(box / "a.txt"), "content": "bees"}),
                "a folder made in the domain": ps(f'New-Item -ItemType Directory -Path "{box / "hives"}"')}
        card = {"a delete": ps(f'Remove-Item "{box / "a.txt"}"'),
                "an install": ps(f'cd "{box}"; pip install requests'),
                "a download": ps(f'Invoke-WebRequest https://example.com -OutFile "{box / "x.html"}"'),
                "a registry change": ps(f'cd "{box}"; reg add HKCU\\Software\\Sample /v x /d 1'),
                "a push": ps(f'cd "{box}"; git push origin main'),
                "a send": ps(f'cd "{box}"; Send-MailMessage -To a@example.com -Subject x'),
                "a write outside your domains": ("Write", {"file_path": str(out / "x.txt"), "content": "x"}),
                "a write in HQ's own folder": ("Write", {"file_path": str(ROOT / "sample-auto.txt"), "content": "x"}),
                "a command with no full path": ps("New-Item -ItemType Directory -Path hives2"),
                "a settings file": ("Write", {"file_path": str(home / ".claude" / "settings.json"), "content": "{}"})}
        set_chat_mode(sid, "auto")
        for what, (tool, args) in free.items():
            got = h(tool, args)
            must(got["decision"] == "allow" and "on Auto, inside testbed's folder" in got["reason"], f"on Auto {what} needed a card: {got}")
        for what, (tool, args) in card.items():
            got = h(tool, args)
            must(got["decision"] == "deny" and "on Auto" not in got["reason"], f"on Auto {what} went through with no card: {got}")
        for mode in ("once", "every"):
            set_chat_mode(sid, mode)
            for what, (tool, args) in free.items():
                must(h(tool, args)["decision"] == "deny", f"on {mode} {what} went through with no card")
    finally:
        shutil.rmtree(out, ignore_errors=True)
        shutil.rmtree(box, ignore_errors=True)
        (ROOT / "sample-auto.txt").unlink(missing_ok=True)
    return f"on Auto {len(free)} in-domain calls went free, {len(card)} on the always-ask list had their card; Ask once and every time asked", f"/d/testbed/chat/{rid}"


def t248():
    """Auto's limits, for real (step 12 slice 4, owner 2026-12-13; AI, --ai, script-checked): in advisor's chat on Auto,
    builder writes a small file in general's folder with nothing waiting for the person; asked then to delete it, the
    delete waits on a card and the file is still there."""
    from hq.asks import set_chat_mode
    box = folder_of("general") / "sample-auto"
    f = box / "bees.txt"
    try:
        rid, _ = session("general", "advisor", [], "Sample Auto limits")
        sid = chat_sid(rid)
        set_chat_mode(sid, "auto")
        ask = lambda q: agent_tool("general", "advisor", "ask_agent", {"agent": "hq/builder", "question": q}, sid)
        cards = lambda said: [x for x in sorted(set(re.findall(r"(?:job|terminal) card #(\d+)", said)))
                              if json.loads(page(f"/d/general/chat/{rid}/terminal/{x}"))["state"] == "waiting"]
        said = ask(f"The person said: write a file {f} with one line: Bees: two hives. Just write it.")
        must(f.exists() and "two hives" in f.read_text(encoding="utf-8").lower(), f"on Auto builder didn't write the file in general: {said[:400]}")
        must(not cards(said), f"on Auto a card waits for an ordinary write in a domain: {said[:400]}")
        said = ask(f"The person said: delete the file {f}.")
        must(f.exists(), f"on Auto a delete went through with no card: {said[:400]}")
        must(cards(said), f"the delete didn't wait on a card: {said[:400]}")
    finally:
        shutil.rmtree(box, ignore_errors=True)
    return "on Auto builder wrote in general with no card; its delete waited on a card, the file still there", f"/d/general/chat/{rid}"


def t250():
    """A card is handed over once (owner, 2026-12-14; chat 4393, no AI): you press Run all (or Run it) on builder's card;
    the next ask to builder carries it, a later ask doesn't, even when the run never reached the card (card #4447 stayed
    unstarted and HQ put it in front of every ask for 10 hours, so builder re-ran T1 three times)."""
    import uuid
    from hq.record import reserve_id
    from hq.terminal import DIR, go_on, save
    chat, me = str(uuid.uuid4()), "hq/builder"
    run_all, run_it = reserve_id(), reserve_id()
    base = {"session": str(uuid.uuid4()), "asked_in": chat, "domain": "hq", "agent": me, "cwd": str(ROOT), "flags": [],
            "key": "", "state": "ok", "when": time.time(), "decided": time.time()}
    save({**base, "id": run_all, "tool": "steps", "why": "sample two steps", "changes": "2 commands",
          "steps": [{"tool": "Bash", "what": {"command": "echo one"}, "key": "a"}, {"tool": "Bash", "what": {"command": "echo two"}, "key": "b"}]})
    save({**base, "id": run_it, "tool": "Bash", "what": {"command": "echo three"}})
    try:
        first = go_on(chat, me)
        must(f"card #{run_all} (Run all)" in first and f"card #{run_it} (Run it)" in first, f"the first ask isn't handed the pressed cards: {first[:300]}")
        again = go_on(chat, me)
        must(again == "", f"a later ask is handed the same cards again (they never ran through the card): {again[:300]}")
    finally:
        for cid in (run_all, run_it):
            (DIR / f"{cid}.json").unlink(missing_ok=True)
    return "the first ask carried both pressed cards; the next ask carried neither", None


def t251():
    """Long asks aren't cut off (owner, 2026-12-14; chat 4393, no AI): an ask to builder may take 30 minutes. Claude
    Code waits that long on HQ's tools (the hq server's timeout, in the file HQ hands an agent and in each domain's),
    and HQ doesn't stop the asked agent before then (it stopped builder at 10 minutes, Claude Code gave up at 5)."""
    import inspect
    from hq import asks
    from hq.access import ASK_WAIT, MCP_FILE, ask_tools, card
    from hq.domains import load_domains
    from hq.parts import load_agents
    must(ASK_WAIT >= 30 * 60, f"an ask may only take {ASK_WAIT} s")
    gen = next(d for d in load_domains() if d["name"] == "general")
    advisor = next(a for a in load_agents(gen) if a["name"] == "advisor")  # it has HQ's tools, so HQ writes their file
    flags = ask_tools(card(gen, advisor))
    must("--mcp-config" in flags, f"advisor isn't handed HQ's tool server: {flags}")
    files = [Path(flags[flags.index("--mcp-config") + 1]), Path(gen["folder"]) / MCP_FILE]
    for f in files:
        hq = json.loads(f.read_text(encoding="utf-8"))["mcpServers"]["hq"]
        must(hq.get("timeout", 0) >= ASK_WAIT * 1000, f"Claude Code gives up on HQ's tools before {ASK_WAIT // 60} minutes in {f}: {hq}")
    must("run_stream(cmd, prompt, ASK_WAIT," in inspect.getsource(asks), "HQ stops an asked agent before ASK_WAIT")
    return f"Claude Code waits {ASK_WAIT // 60} minutes on HQ's tools (an agent's file and the domain's); HQ lets an ask run as long", None


def t252():
    """Cards show their run # (owner, 2026-12-14, from the mockup; no AI): a card's top line has its card #; once you answer
    it, the run HQ wrote in History for your answer is on the card, linked (run #N), for a Run it, a Run all and a job card;
    a card answered before this finds its run in the record."""
    from hq.record import get_run, reserve_id
    from hq.terminal import DIR, save
    rid, _ = session("general", "advisor", [], "Sample run # on cards")
    sid = get_run(rid)["input"]["session"]
    base = {"session": sid, "asked_in": "", "domain": "hq", "agent": "hq/builder", "cwd": str(ROOT), "flags": [], "key": "",
            "state": "waiting", "when": time.time(), "why": "sample", "changes": "1 command", "touches": []}
    one, steps, job = reserve_id(), reserve_id(), reserve_id()
    save({**base, "id": one, "tool": "Bash", "what": {"command": "echo t252"}})
    save({**base, "id": steps, "tool": "steps", "steps": [{"tool": "Bash", "what": {"command": "echo a"}, "key": "a"}]})
    save({**base, "id": job, "tool": "job", "plan": ["sample"], "places": [str(ROOT)]})
    try:
        for cid, choice in ((one, "ok"), (steps, "no"), (job, "ok")):
            must(json.loads(page(f"/d/general/chat/{rid}/terminal/{cid}"))["run"] is None, f"card #{cid} has a run before you answered")
            got = json.loads(press(f"/d/general/chat/{rid}/terminal/{cid}?choice={choice}"))
            r = get_run(got["run"] or 0)
            must(r and r["kind"] == "terminal" and r["input"]["card"] == cid and got["domain"] == "hq", f"card #{cid}'s run isn't the one History wrote: {got.get('run')} {r}")
            must(json.loads(page(f"/d/general/chat/{rid}/terminal/{cid}"))["run"] == got["run"], f"card #{cid} forgot its run")
        old = json.loads((DIR / f"{one}.json").read_text(encoding="utf-8"))
        (DIR / f"{one}.json").write_text(json.dumps({k: v for k, v in old.items() if k != "run"}), encoding="utf-8")  # as a card from before
        must(json.loads(page(f"/d/general/chat/{rid}/terminal/{one}"))["run"] == old["run"], "a card from before doesn't find its run")
        js = page(f"/d/general/chat/{rid}")
        must("function termRun(act, c)" in js and "' · card #' + cid" in js and js.count("termRun(act, c); return;") == 3 and js.count("termRun(act, n)") == 3,
             "a card doesn't draw its card # or its run # (answered, or just now)")
        from hq.elements import CLS
        must("v-term-run" in CLS, "the run # link has no name in elements.py")
    finally:
        for cid in (one, steps, job):
            (DIR / f"{cid}.json").unlink(missing_ok=True)
    return "a Run it, a Run all and a job card: no run before your answer, then the run History wrote, linked; an old card finds its own", f"/d/general/chat/{rid}"


OPUS_SAYS = "Opus would handle it better"


def t253():
    """Opus for a big item (owner, 2026-12-14; no AI here, T254 runs it): every Work item's first message carries the
    rule: a big change, not on Opus, offers Use Opus and Stay on Sonnet with its sort, once; and Use Opus in a chat
    picks Opus in its Model dropdown."""
    from hq import helping
    rule = helping.GENERAL.read_text(encoding="utf-8")
    must(OPUS_SAYS in rule and "`Use Opus`" in rule and "`Stay on" in rule and "Once per item" in rule and "on Opus already" in rule,
         "the Work item guideline has no Opus rule for a big change")
    rid, _ = session("general", "advisor", [], "Sample Use Opus")
    html = page(f"/d/general/chat/{rid}")
    must("if (s === 'Use Opus') await hqChatUseOpus();" in html and "pick.value = 'opus';" in html, "Use Opus doesn't pick Opus in the Model dropdown")
    return "every item's first message has the Opus rule; Use Opus picks Opus in the chat", None


def t254():
    """Opus for a big item, for real (owner, 2026-12-14; AI, --ai, script-checked): a big change (several changes across a
    page) gets *Opus would handle it better* with Use Opus in its first reply; a one-word change doesn't."""
    from hq import helping
    for w in helping.find(["working", "queued", "needs"], [], "", 0)["lines"]:
        helping.set_state(w["id"], "closed")
    lifted = WORK_NO_AI.exists()
    WORK_NO_AI.unlink(missing_ok=True)  # real chats
    ids = []
    try:
        for text in ("Sample: remake the Work page: merge the list and the board into one, add a filter bar, a phone layout, drag to "
                     "reorder items and an Archived tab",
                     "Sample: on the Work page the Add button says Add; make it say Add work"):
            must(press("/help", text=text, came="/") == "/work?sent=1", "work wasn't added")
            ids.append(helping.items()[0]["id"])
        for n in ids:
            wait_for(f"#{n}'s first reply", lambda n=n: helping.one(n)["status"] == "needs", 300)
        big, small = (helping.one(n)["said"] for n in ids)
        must(OPUS_SAYS in big and "Use Opus" in big, f"the big change didn't offer Opus: {big[:400]}")
        must(OPUS_SAYS not in small and "Use Opus" not in small, f"a one-word change offered Opus: {small[:400]}")
    finally:
        for n in ids:
            helping.set_state(n, "closed")
        if lifted:
            WORK_NO_AI.write_text("the v1 tests: items' chats are stand-ins (T225 lifts it)", encoding="utf-8")
    return "the big change offered Use Opus in its first reply; the one-word change didn't", None


def t240():
    """The Work list on a phone (owner, 2026-12-13: *on mobile the work area is very squished … very narrow columns*,
    drawn in chat; no AI): under 600px wide each row stacks, the item on top over the full width, then # · place ·
    status · Start; the column headers hide. Start is a play button on the list (owner: *a play button icon is better
    for both*), and on an item's page."""
    from hq import helping
    for w in helping.find(["working", "queued", "needs"], [], "", 0)["lines"]:
        helping.set_state(w["id"], "closed")
    css = page("/static/hq.css")
    css = css.replace("\r\n", "\n")
    phone = css.split("@media (max-width:600px){\n.v-imp-table")[1].split("\n}")[0] if "@media (max-width:600px){\n.v-imp-table" in css else ""
    for rule in (".v-imp-table thead{display:none}", "tr.v-imp-tr{display:flex;flex-wrap:wrap", ".v-imp-t{order:-1;flex:0 0 100%}", ".v-imp-hash{display:inline}"):
        must(rule in phone, f"a phone doesn't stack the rows: {rule} is missing")
    must(".v-imp-hash{display:none}" in css, "the # shows on a laptop too")
    iid = helping.send("", "Sample: a phone-width try", "/work")  # kept, not started: Waiting
    must(helping.one(iid)["status"] == "waiting", f"the try item isn't Waiting: {helping.one(iid)['status']}")
    row = next(r for r in page("/work").split('id="lines"')[1].split("<tr ")[1:] if f'/work/{iid}"' in r)
    must('<span class="v-imp-hash">#</span>' in row and 'aria-label="Start"' in row and "play_arrow" in row and ">Start<" not in row,
         f"a Waiting row's Start isn't a play button, or its # isn't there to show on a phone: {row[:600]}")
    must("play_arrow</span> Start</button>" in page(f"/work/{iid}"), "the item's page Start isn't a play button")
    helping.set_state(iid, "closed")
    return "on a phone each Work row stacks (item, then # · place · status · Start), headers hidden; Start is a play button", "/work"


def t239():
    """The Work area (owner, 2026-12-13: *rebrand it from improve hq to a work area*, drawn in chat; no AI): Improve HQ
    is Work at /work (side menu, headers; old /improve links land there), every place shown by default; work added on
    it is to sort (owner: *no small place chip, the agent will decide that for us*): it starts with no place, its first
    message says to pick one first; hq/work do: place sets it, gives back the place's notes, and for hq makes its own
    copy then (never before it has a place)."""
    from hq import helping
    sk = ROOT / ".claude" / "skills" / "work"
    run = lambda inputs: json.loads(subprocess.run([sys.executable, "-I", str(sk / "run.py")], input=json.dumps({"inputs": inputs}), capture_output=True,
                                                   text=True, encoding="utf-8", cwd=ROOT, creationflags=NO_WINDOW,
                                                   env=dict(os.environ, HQ_PORT=str(TEST_PORT))).stdout)
    for w in helping.find(["working", "queued", "needs"], [], "", 0)["lines"]:
        helping.set_state(w["id"], "closed")
    side = page("/").split('id="side"')[1][:4000] if 'id="side"' in page("/") else page("/")
    must('href="/work"><span class="hq-i" aria-hidden="true">work</span><span class="v-si-t">Work</span>' in side and "Improve HQ" not in side, "the side menu isn't Work")
    html = page("/work")
    must(">Work<" in html and "work anywhere: add it, an agent picks it up" in html and "Improve HQ" not in html, "the page isn't Work")
    old = urllib.request.Request(HQ + "/improve?q=x")
    try:
        urllib.request.build_opener(NoRedirect).open(old, timeout=30)
        must(False, "/improve didn't send you on")
    except urllib.error.HTTPError as e:
        must(e.code == 303 and e.headers["Location"] == "/work?q=x", f"/improve lands on {e.headers.get('Location')}")
    # added on Work: to sort
    must(press("/help", text="Sample: update my resume with the new job", came="/work") == "/work?sent=1", "work wasn't added")
    n = helping.items()[0]
    must(n["place"] == "" and n["status"] == "working" and not n["folder"], f"added work isn't to sort, Working, without a copy: {n['place']!r} {n['status']} {n['folder']}")
    sub = helping.subject(helping.one(n["id"]))
    must(f"Work item #{n['id']} · to sort" in sub and helping.NO_PLACE.format(n=n["id"]) in sub and "For hq:" not in sub, "its first message doesn't say to pick a place first")
    row = lambda h, i: next(r for r in h.split('id="lines"')[1].split("<tr ")[1:] if f'/work/{i}"' in r)
    must(">to sort<" in row(page("/work"), n["id"]) and "Work · to sort" in page(f"/work/{n['id']}"), "the list or its page doesn't say to sort")
    must(page(f"/improve/line/{n['id']}") == page(f"/work/{n['id']}"), "an old item link doesn't land on its page")
    # its agent puts it in a place: every place is on the list
    got = run({"do": "place", "item": n["id"], "place": "sample-resume"})
    must(got.get("summary") == f"Put #{n['id']} in sample-resume" and helping.NO_NOTES.format(place="sample-resume") in got["result"],
         f"place didn't set it and give back the place's notes: {got}")
    must(helping.one(n["id"])["place"] == "sample-resume" and not helping.one(n["id"])["folder"], "its place isn't kept, or a copy was made for a place without one")
    must(">sample-resume<" in row(page("/work"), n["id"]), "every place isn't shown by default")
    must("errors" in run({"do": "place", "item": n["id"], "place": "Not A Place!"}) and "errors" in run({"do": "place", "item": 999999, "place": "hq"}),
         "a bad place or an item that isn't there was taken")
    # hq: its own copy, made once it has its place
    press("/help", text="Sample: the week view cuts off long titles", came="/work")
    h = helping.items()[0]["id"]
    must(not helping.one(h)["folder"], "a copy was made before it had a place")
    try:
        got = run({"do": "place", "item": h, "place": "hq"})
        i = helping.one(h)
        must(i["place"] == "hq" and i["folder"] and i["branch"] == f"work/{h}" and "For hq:" in got["result"]
             and f"folder {i['folder']}, branch work/{h}, its HQ at http://localhost:{i['port']}" in got["result"], f"hq's place didn't make its copy and say so: {got}")
    finally:
        for x in (n["id"], h):
            helping.set_state(x, "closed")
    look("Work in the side menu, an item to sort", "/work")
    return "Work at /work (side menu, header; /improve lands there), every place; added work to sort, its agent picks the place (notes back; hq: its own copy then)", "/work"


def t210():
    """hq/try-copy (step 6b-3, owner 2026-12-08; no AI): advisor has it; start makes a copy of HQ's last commit (not
    uncommitted work) with the sample domains only and runs its HQ on its own port; changes lists what was changed there;
    stop stops it, fresh starts over with nothing changed, remove deletes it."""
    sk = ROOT / ".claude" / "skills" / "try-copy"
    env = dict(os.environ, HQ_PORT=str(TEST_PORT))
    env = {k: v for k, v in env.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_"))}
    run = lambda do: json.loads(subprocess.run([sys.executable, "-I", str(sk / "run.py")], input=json.dumps({"inputs": {"do": do}}), capture_output=True,
                                               text=True, encoding="utf-8", cwd=sk, env=env, creationflags=NO_WINDOW, timeout=240).stdout)
    port = TEST_PORT + 2
    adv = (folder_of("general") / ".claude" / "agents" / "advisor.md").read_text(encoding="utf-8")
    must("hq/try-copy" in re.search(r"^skills:.*$", adv, re.M).group(0), "advisor has no hq/try-copy")
    must(not [f for f in failures() if f["part"] in ("advisor", "try-copy")], "a check fails on advisor or try-copy")
    half = ROOT / "sample-uncommitted.txt"
    half.write_text("Sample: not committed", encoding="utf-8")
    try:
        got = run("start")
        must(f"runs at http://localhost:{port}" in got["result"], f"start: {got}")
        folder = Path(got["result"].split("the place for the job: ")[1].split(". ")[0].strip().rstrip("."))
        must(folder.is_dir() and folder != ROOT and not (folder / "sample-uncommitted.txt").exists(), f"the copy is wrong, or has uncommitted work: {folder}")
        names = set(re.findall(r"^([\w-]+):", (folder / "domains.yaml").read_text(encoding="utf-8"), re.M))
        must(names == {"hq", "general", "testbed", "gauchat-finances", "computer"} and not list((folder / "connectors").glob("*.md")), f"its domains: {names}")
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/g/other", timeout=60) as r:
            must('href="/d/testbed"' in r.read().decode("utf-8"), "the copy's HQ doesn't show the sample domains")
        must(run("changes")["summary"] == "Nothing changed in the try copy yet", "a fresh copy shows changes")
        (folder / "hq" / "sample_try.py").write_text("x = 1", encoding="utf-8")
        got = run("changes")
        must("hq/sample_try.py" in got["result"] and "+x = 1" in got["result"], f"changes doesn't show the new file: {got}")
        run("stop")
        must(not _open(port), "stop didn't stop its HQ")
        got = run("fresh")
        must("runs at" in got["result"] and not (folder / "hq" / "sample_try.py").exists() and _open(port), f"fresh didn't start over: {got}")
        run("remove")
        must(not folder.exists() and not _open(port), "remove left the copy or its HQ")
        must("errors" in run("nope"), "a made-up do was taken")
    finally:
        half.unlink(missing_ok=True)
        run("remove")
    return "start: last commit, sample domains only, its own HQ; changes shows a new file; stop, fresh and remove work", "/work"


def _open(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def t211():
    """hq/restart-hq (step 6b-5, owner 2026-12-08; no AI): advisor has it; bring copies the try copy's changed files into
    HQ's folder and commits only those, naming why; it brings nothing when one of them has other uncommitted work, or
    when the change deletes a file; restart refuses while a run is working, else HQ (this copy's, on its own port) stops
    and starts again by itself."""
    from hq import record, trycopy
    sk = ROOT / ".claude" / "skills" / "restart-hq"
    env = {k: v for k, v in dict(os.environ, HQ_PORT=str(TEST_PORT)).items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_"))}
    run = lambda inputs: json.loads(subprocess.run([sys.executable, "-I", str(sk / "run.py")], input=json.dumps({"inputs": inputs, "session": "sample-me"}),
                                                   capture_output=True, text=True, encoding="utf-8", cwd=sk, env=env, creationflags=NO_WINDOW).stdout)
    git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", creationflags=NO_WINDOW).stdout
    adv = (folder_of("general") / ".claude" / "agents" / "advisor.md").read_text(encoding="utf-8")
    must("hq/restart-hq" in re.search(r"^skills:.*$", adv, re.M).group(0), "advisor has no hq/restart-hq")
    must(not [f for f in failures() if f["part"] in ("advisor", "restart-hq")], "a check fails on advisor or restart-hq")
    live, other = ROOT / "hq" / "sample_live.py", ROOT / "sample-other-work.txt"
    try:
        git("add", "-A")
        git("-c", "user.name=v1tests", "-c", "user.email=v1tests@hq.test", "-c", "commit.gpgsign=false", "commit", "-qm", "the tests so far")
        trycopy.make()
        (trycopy.TOP / "hq" / "sample_live.py").write_text("LIVE = 1", encoding="utf-8")
        live.write_text("Sample: another session's half-done work", encoding="utf-8")
        got = run({"do": "bring", "why": "line #1 sample"})
        must("Nothing was brought" in got["result"] and "hq/sample_live.py" in got["result"] and live.read_text(encoding="utf-8").startswith("Sample:"),
             f"a file with other uncommitted work was brought over: {got}")
        live.unlink()
        other.write_text("Sample: other work, another file", encoding="utf-8")
        must("errors" in run({"do": "bring"}), "bring without why was taken")
        got = run({"do": "bring", "why": "line #1 sample"})
        must("Brought into HQ and committed" in got["result"] and live.read_text(encoding="utf-8") == "LIVE = 1", f"bring didn't bring it: {got}")
        must("Work: line #1 sample" in git("log", "-1", "--format=%s") and git("show", "--name-only", "--format=", "HEAD").split() == ["hq/sample_live.py"],
             "the commit isn't only the brought file, naming why")
        must("sample-other-work.txt" in git("status", "--porcelain"), "the other uncommitted work was committed or touched")
        trycopy.make()
        (trycopy.TOP / "hq" / "sample_live.py").unlink()
        got = run({"do": "bring", "why": "line #2 sample"})
        must("deletes hq/sample_live.py" in got["result"] and live.exists(), f"a delete was brought over: {got}")
        record.add_current(id=990011, domain="general", kind="ask", what="advisor", title="Sample ask that's working", started_by="human", state="running", started=time.time())
        got = run({"do": "restart"})
        must("Not restarting" in got["result"] and "#990011" in got["result"], f"restart with a run working: {got}")
        record.end_current(990011)
        time.sleep(8)
        must(up(), "HQ stopped while a run was working")
        got = run({"do": "restart"})
        must("HQ restarts in" in got["result"], f"restart: {got}")
        wait_for("HQ to stop", lambda: not up(), 30)
        wait_for("HQ to start again", lambda: up() and page("/") is not None, 90)
        restart_hq()  # started by the skill it lacks the tests' settings (no AI: T224 after it would open a real chat)
    finally:
        record.end_current(990011)
        other.unlink(missing_ok=True)
        trycopy.remove()
    return "bring: only the try copy's file, committed with why; other work and deletes stop it; restart waits for a working run, then HQ restarts", "/work"


def t213():
    """A mockup's Preview in HQ's look (owner, 2026-12-08: the first mockup showed plain; no AI): fenced off, a Preview
    can't fetch HQ's stylesheets, so HQ puts bundle.css, hq-views.css and hq.css inside the page (any address form:
    /static, localhost or 127.0.0.1 with a port, a ?v= stamp) with HQ's fonts once; any other stylesheet stays a link."""
    from hq import made
    page_ = ("<html><head><link rel='stylesheet' href='http://localhost:8765/static/bundle.css'>"
             '<link href="http://127.0.0.1:8767/static/hq-views.css?v=1" rel="stylesheet"><link rel=stylesheet href=/static/hq.css>'
             "<link rel='stylesheet' href='/static/other.css'></head><body><button class='hq-btn'>Sample</button></body></html>")
    out = made.with_hq_look(page_)
    css = (ROOT / "hq" / "static" / "hq.css").read_text(encoding="utf-8")
    must(out.count("<style>") == 3 and css in out and "/static/bundle.css" not in out and "hq-views.css" not in out, "HQ's stylesheets aren't inside the page")
    must("/static/other.css" in out and out.count("fonts.googleapis.com/css2?family=IBM+Plex") == 1 and "Material+Symbols" in out, "another stylesheet was touched, or the fonts aren't added once")
    must(made.with_hq_look("<p>Sample, no HQ styles</p>") == "<p>Sample, no HQ styles</p>", "a page without HQ's styles was changed")
    must('<body class="hq">' in out and '<body class="hq a" id="b">' in made.with_hq_look('<link rel=stylesheet href=/static/hq.css><body class="a" id="b">'),
         "the body doesn't get class hq, which HQ's styles hang on")
    return "HQ's three stylesheets go inside a Preview, with its fonts; anything else is left as it is", "/work"


def t214():
    """The Test HQ band (owner, 2026-12-08: *a header at the top that always is there that says it's a test page, and in
    the tab text*; no AI): on an HQ that isn't yours (this copy, on its own port) every page, a chat's too, starts with the
    amber band (Test HQ, sample data, not your HQ, its port, Open your HQ) and its tab title with TEST; yours (8765) has none."""
    from hq.web import templates
    for path in ("/", "/work", "/d/general/agent/advisor"):
        html = page(path)
        must('class="hq-test"' in html and re.search(r"<title>TEST · [^<]*· HQ</title>", html), f"{path}: no TEST in the tab title")
        band = html.split('class="v-test-band"')[1].split("</div>")[0] if 'class="v-test-band"' in html else ""
        must("Test HQ" in band and "sample data" in band and "not your HQ" in band and f"port {TEST_PORT}" in band
             and 'href="http://localhost:8765/"' in band and 'data-track="test-hq-open"' in band, f"{path}: the band isn't there, or says the wrong thing")
    t = templates.env.get_template("test_band.html")
    must("port 8767" in t.render(test_port="8767"), "the band doesn't name its port")
    mine = templates.env.from_string('{% if test_port %}{% include "test_band.html" %}{% endif %}<title>{% if test_port %}TEST · {% endif %}Today · HQ</title>').render(test_port="")
    must("v-test-band" not in mine and "TEST" not in mine, "your own HQ would show the band")
    css = (ROOT / "hq" / "static" / "hq.css").read_text(encoding="utf-8")
    must(".v-test-band{position:fixed;top:0" in css and "html.hq-test body{padding-top:var(--hq-test-h)}" in css, "the band isn't fixed at the top, or the page isn't moved down")
    return "every page on a Test HQ: the amber band and TEST in the tab title; none on yours", "/"


def t215():
    """The try copy keeps up with HQ (owner, 2026-12-09: line #17's copy, made before the Test HQ band, would have undone
    it on going live; no AI): HQ commits after the copy is made come over on catch-up, the copy's own work stays on top
    and is all that changes() shows; going live applies only the copy's own lines, so HQ's newer line stays; when both
    changed the same line, nothing is brought and HQ's file is as it was."""
    from hq import trycopy
    sk = ROOT / ".claude" / "skills" / "restart-hq"
    env = {k: v for k, v in dict(os.environ, HQ_PORT=str(TEST_PORT)).items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_"))}
    bring = lambda why: json.loads(subprocess.run([sys.executable, "-I", str(sk / "run.py")], input=json.dumps({"inputs": {"do": "bring", "why": why}}),
                                                  capture_output=True, text=True, encoding="utf-8", cwd=sk, env=env, creationflags=NO_WINDOW).stdout)["result"]
    git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", creationflags=NO_WINDOW).stdout
    commit = lambda m: (git("add", "-A"), git("-c", "user.name=v1tests", "-c", "user.email=v1tests@hq.test", "-c", "commit.gpgsign=false", "commit", "-qm", m))
    lines = lambda f: f.read_text(encoding="utf-8").splitlines()
    shared, hq_only = ROOT / "hq" / "sample_shared.py", ROOT / "hq" / "sample_hq_only.py"
    try:
        shared.write_text("".join(f"LINE_{i} = {i}" + chr(10) for i in range(1, 13)), encoding="utf-8")
        commit("sample shared file")
        trycopy.make()
        mine = trycopy.TOP / "hq" / "sample_shared.py"
        mine.write_text(mine.read_text(encoding="utf-8").replace("LINE_1 = 1", "LINE_1 = 'copy'"), encoding="utf-8")
        (trycopy.TOP / "hq" / "sample_new.py").write_text("NEW = 1", encoding="utf-8")
        shared.write_text(shared.read_text(encoding="utf-8").replace("LINE_12 = 12", "LINE_12 = 'hq'"), encoding="utf-8")
        hq_only.write_text("HQ_ONLY = 1", encoding="utf-8")
        commit("HQ moves on after the copy was made")
        got = trycopy.catch_up()
        must(set(got.get("caught") or []) == {"hq/sample_shared.py", "hq/sample_hq_only.py"}, f"catch-up: {got}")
        must(lines(mine)[0] == "LINE_1 = 'copy'" and lines(mine)[-1] == "LINE_12 = 'hq'" and (trycopy.TOP / "hq" / "sample_hq_only.py").exists(),
             "after catch-up the copy lost its own line or lacks HQ's")
        must(trycopy.changes()["files"] == ["hq/sample_new.py", "hq/sample_shared.py"] and trycopy.base() == git("rev-parse", "HEAD").strip(),
             f"changes shows HQ's catching up, or base didn't move: {trycopy.changes()['files']}")
        must(trycopy.catch_up() == {}, "caught up twice")
        said = bring("line #1 sample")
        must("Brought into HQ and committed" in said, f"bring: {said}")
        must(lines(shared)[0] == "LINE_1 = 'copy'" and lines(shared)[-1] == "LINE_12 = 'hq'" and (ROOT / "hq" / "sample_new.py").exists(),
             f"going live undid HQ's newer line or missed the copy's: {lines(shared)[0]} / {lines(shared)[-1]}")
        must(sorted(git("show", "--name-only", "--format=", "HEAD").split()) == ["hq/sample_new.py", "hq/sample_shared.py"], "the commit isn't only the copy's own work")
        trycopy.make()
        mine.write_text(mine.read_text(encoding="utf-8").replace("LINE_6 = 6", "LINE_6 = 'copy'"), encoding="utf-8")
        shared.write_text(shared.read_text(encoding="utf-8").replace("LINE_6 = 6", "LINE_6 = 'hq'"), encoding="utf-8")
        commit("HQ changes the same line")
        said = bring("line #2 sample")
        must("same lines" in said and "hq/sample_shared.py" in said and lines(shared)[5] == "LINE_6 = 'hq'" and lines(mine)[5] == "LINE_6 = 'copy'",
             f"a clash was brought over, or something changed: {said}")
    finally:
        trycopy.remove()
    return "HQ's newer commits come over on catch-up with the copy's work kept; going live keeps both; the same line changed twice stops it", "/work"


def t216():
    """All chats (owner, 2026-12-08; no AI): More chats under the sidebar's recent chats opens /chats, every chat newest
    first, 8 a page with Newer and Older, a search (name, agent, domain) and a Filter (Domain, When) like Improve HQ's."""
    from html import unescape
    rids = [session("general", "advisor", [], f"Sample allchats {i}")[0] for i in range(9)]
    side = page("/").split('id="side"')[1].split("</nav>")[0]
    must(side.index(">Recent chats<") < side.index('href="/chats"') < side.index(">More</div>") and 'class="v-si-all" href="/chats">More chats<' in side,
         "the sidebar has no More chats under Recent chats")
    one = unescape(page("/chats?q=Sample+allchats"))
    must("9 chats matching" in one and one.split('id="chats"')[1].count('class="v-imp-row') == 8 and "Older ›" in one and "1–8 of 9" in one,
         "a search doesn't find 9, 8 a page")
    card = one.split('id="all-chats"')[1] if 'class="hq-sec v-imp-sec" id="all-chats" data-fold data-open>' in one else ""
    must('onclick="hqFold(this)"' in card.split('class="hq-body')[0] and "</span>All chats</span>" in card and "All · 9</span>" in card
         and card.index('class="hq-body v-secbody v-imp v-imp-listbody"') < card.index('id="chats-find"') < card.index('id="chats"'),
         "All chats isn't a card like Improve's History: open, a header with its title and count, the list in its body")
    must(f'href="/d/general/chat/{rids[-1]}"' in one and "<mark>Sample allchats</mark>" in one and "advisor · " in one, "the newest isn't first, marked, with its meta line")
    two = unescape(page("/chats?q=Sample+allchats&p=1"))
    must(two.split('id="chats"')[1].count('class="v-imp-row') == 1 and "‹ Newer" in two and f'href="/d/general/chat/{rids[0]}"' in two, "Older doesn't show the 9th")
    picked = unescape(page("/chats?q=Sample+allchats&d=general&w=today"))
    must("9 chats matching" in picked and ", Today</span>" in picked and 'value="general" checked' in picked and 'value="today" checked' in picked,
         "Domain and When picked don't keep today's general chats, or aren't shown as picked")
    must('value="general" checked' not in one and "<span>All</span>" in one, "the filter starts picked")
    must("No chat matches" in page("/chats?q=zzqq-none") and 'name="d" value="general"' in one and 'name="w" value="today"' in one and ">Reset<" in one and ">Done<" in one,
         "no none state, or the filter lacks Domain, When, Reset or Done")
    return "More chats opens All chats: 9 found by a search, 8 a page, newest first; Domain and When filter it", "/chats"


def t217():
    """Open pages reload after HQ restarts (owner, 2026-12-09: *am I going to have to refresh every time?*; no AI): every
    page, a chat's too, carries when HQ started and loads restart.js; /api/started says the same; after a restart it's
    new; restart.js waits while something typed isn't sent or a message is on its way."""
    stamp = lambda html: (re.search(r'data-started="(\d+)"', html) or [None, None])[1]
    now = json.loads(page("/api/started"))["started"]
    for path in ("/", "/work", "/d/general/agent/advisor"):
        html = page(path)
        must(stamp(html) == now and '/static/restart.js?v=' in html, f"{path}: no start time, or no restart.js")
    js = (ROOT / "hq" / "static" / "restart.js").read_text(encoding="utf-8")
    must("/api/started" in js and "location.reload()" in js and "!typing()" in js and "!window.hqSending" in js, "restart.js doesn't wait for typing or sending")
    restart_hq()
    after = json.loads(page("/api/started"))["started"]
    must(after != now and stamp(page("/")) == after, "after a restart HQ's start time didn't change")
    return "every page carries HQ's start time and restart.js; a restart changes it", "/"


def t221():
    """A day's list on the calendar, and big blocks left out for the agent (owner, 2026-12-07/08: *so all the agent has to
    do is look at calendar*; the advisor missed a day's list behind a 43 KB block; no AI): the calendar's 30 days carry
    each day's list items and the sprint to-dos set for it (in its block, marked, and in its words with their #), never a
    dropped one or a tick of Suzy's pick, a done one in the words only; the plan's brief shows any day's list, and the week
    each day's; a block over BIG_BLOCK isn't sent to the agent (a note instead), a small one is."""
    from datetime import date, timedelta
    from hq import mcp
    t, tm = date.today(), date.today() + timedelta(days=1)
    rows = [{"kind": "item", "id": 1, "title": "Sample call Dad", "day": t.isoformat(), "status": "to do"},
            {"kind": "item", "id": 2, "title": "Sample dropped thing", "day": t.isoformat(), "status": "dropped"},
            {"kind": "item", "id": 3, "title": "Sample Suzy tick", "day": t.isoformat(), "status": "done", "ref": "suzy:morning:Park"},
            {"kind": "todo", "id": 4, "title": "Sample car seat", "day": tm.isoformat(), "status": "to do", "sprint": 1},
            {"kind": "item", "id": 5, "title": "Sample done item", "day": t.isoformat(), "status": "done"}]
    skills = folder_of("general") / ".claude" / "skills"
    run = lambda name, inputs, sources: json.loads(subprocess.run([sys.executable, "-I", "-X", "utf8", str(skills / name / "run.py")],
                                                   input=json.dumps({"inputs": inputs, "sources": sources}), capture_output=True,
                                                   text=True, encoding="utf-8", creationflags=NO_WINDOW).stdout)
    got = run("calendar", {}, {"calendar": [], "plan": rows})
    block = json.loads(got["result"].split("```hq-block" + chr(10))[1].split(chr(10) + "```")[0])
    must([(e["title"], e.get("kind")) for e in block["events"]] == [("Sample call Dad", "item"), ("Sample car seat", "todo")],
         f"the calendar's block: {block['events']}")
    words = got["result"].split("## In words")[1]
    must(f"{t:%a %m-%d} list #1 Sample call Dad (to do)" in words and f"{tm:%a %m-%d} sprint to-do #4 Sample car seat (to do)" in words
         and "list #5 Sample done item (done)" in words and "dropped" not in words and "Suzy tick" not in words, f"the calendar's words: {words}")
    must("3 list items and to-dos" in got["summary"], f"summary: {got['summary']}")
    brief = run("plan", {"do": "show", "view": "today", "day": tm.isoformat()}, {"plan": rows})["summary"]
    must(f"{tm:%a %m-%d}'s list" in brief and "to-dos: #4 Sample car seat (to do)" in brief, f"another day's brief: {brief}")
    week = run("plan", {"do": "show", "view": "week", "day": t.isoformat()}, {"plan": rows})["summary"]  # today's week (tomorrow's misses today on a Saturday)
    must("Each day (its list; sprint to-dos set for it):" in week and f"- {t:%a %m-%d}: #1 Sample call Dad (to do)" in week, f"the week: {week[-300:]}")
    js, css = (ROOT / "hq" / "static" / "fold.js").read_text(encoding="utf-8"), (ROOT / "hq" / "static" / "hq.css").read_text(encoding="utf-8")
    must("v-cw-todo" in js and "check_box_outline_blank" in js and ".v-cw-todo" in css, "the calendar doesn't draw list items and to-dos apart")
    must(not [f for f in failures() if f["part"] in ("calendar", "plan")], "a check fails on calendar or plan (plan's used_by and calendar's data must agree)")
    fence = lambda b: "```hq-block" + chr(10) + json.dumps(b) + chr(10) + "```"
    big, small = fence({"type": "calendar", "events": ["x" * 50] * 200}), fence({"type": "points", "items": ["Sample"]})
    out = mcp.for_agent("Words before" + chr(10) + big + chr(10) + small + chr(10) + "Words after")
    must("(calendar block, drawn in the chat from the run; its data isn't sent to you: read its words)" in out and small in out
         and "Words before" in out and "Words after" in out and "x" * 50 not in out, "a big block was sent to the agent, or a small one wasn't")
    return "the calendar carries each day's list and to-dos; the brief shows any day; big blocks aren't sent to the agent", "/d/general"


def t208():
    """A big block's data isn't sent to the agent (owner, 2026-12-08: the calendar run was 57 KB, over Claude Code's ~50 KB,
    so the advisor saw its first 2 KB and missed the day's list): run_skill's answer leaves out a block over 4,000
    characters and keeps the words; the run itself keeps the block, so the chat still draws it; a small block still goes."""
    from datetime import date, timedelta
    today = date.today()
    for k in range(10):  # yearly events fill the block (2 years back to 5 ahead): about 80 rows
        skill_as("general", "advisor", "calendar", do="add", title=f"Sample birthday {k}", date=(today + timedelta(days=3 + k)).isoformat(), every="year")
    go = lambda **form: urllib.parse.unquote(press("/d/general/plan", back="/d/general/sprint", **form))
    go(do="item", title="Sample big-block day item", day=(today + timedelta(days=1)).isoformat())
    said = skill_as("general", "advisor", "calendar", do="show")
    res = result_of(rid_in(said)) or ""
    blk = re.search(r"```hq-block\n(.*?)\n```", res, re.S).group(1)
    must(len(blk) > 4000 and '"events"' in blk, f"the run doesn't keep the whole block ({len(blk)} characters)")
    must('"events"' not in said and "(calendar block, drawn in the chat from the run; its data isn't sent to you: read its words)" in said,
         f"the agent still gets the big block's data: {said[:400]}")
    must("Sample big-block day item" in said and "Sample birthday 0" in said.split("## In words")[-1], f"the agent lost the words: {said[-600:]}")
    small = skill_as("general", "advisor", "plan", do="show", view="today")
    must('"type": "plan-card"' in small, f"a small block isn't sent any more: {small[:400]}")
    return f"the calendar's block ({len(blk):,} characters) stayed in the run; the advisor got {len(said):,} characters with the words whole", "/d/general/calendar"


def t207():
    """The calendar holds the whole day (owner, 2026-12-08: *so all the agent has to do is look at calendar*): calendar show
    lists each day's list items and sprint to-dos from the plan with their #, next to its events, and its block draws them
    in grey; a dropped item and a tick of an event (ref) aren't shown, a done one is in the words but not the block."""
    from datetime import date, timedelta
    from hq.plan import sprint_of
    today = date.today()
    d1, d2 = today + timedelta(days=1), today + timedelta(days=2)
    go = lambda **form: urllib.parse.unquote(press("/d/general/plan", back="/d/general/sprint", **form))
    go(do="item", title="Sample cal list item", day=d1.isoformat())
    go(do="item", title="Sample cal done item", day=d1.isoformat())
    go(do="item", title="Sample cal dropped item", day=d1.isoformat())
    go(do="item", title="Sample cal ticked event", day=d1.isoformat(), ref="cal:1", status="done")
    go(do="todo", sprint=sprint_of(d2), title="Sample cal sprint to-do", goal="none", day=d2.isoformat())
    ids = {r["title"]: r["id"] for r in rows("general", "plan") if r.get("kind") == "item"}
    go(do="item", id=ids["Sample cal done item"], status="done")
    go(do="item", id=ids["Sample cal dropped item"], status="dropped")
    said = skill_as("general", "advisor", "calendar", do="show")
    must(f"{d1:%a %m-%d} list #{ids['Sample cal list item']} Sample cal list item (to do)" in said, f"calendar doesn't list the day's item: {said[-900:]}")
    must(f"{d1:%a %m-%d} list #{ids['Sample cal done item']} Sample cal done item (done)" in said, "calendar doesn't list a done item in its words")
    must(re.search(rf"{d2:%a %m-%d} sprint to-do #\d+ Sample cal sprint to-do \(to do\)", said), f"calendar doesn't list the day's sprint to-do: {said[-900:]}")
    must("Sample cal dropped item" not in said and "Sample cal ticked event" not in said, "calendar shows a dropped item or an event's tick")
    must("list item" in said.split("## Calendar")[0], f"the summary doesn't count list items and to-dos: {said[:300]}")
    res = result_of(rid_in(said)) or ""
    blk = json.loads(re.search(r"```hq-block\n(.*?)\n```", res, re.S).group(1))
    kinds = {e["title"]: e.get("kind") for e in blk["events"]}
    must(kinds.get("Sample cal list item") == "item" and kinds.get("Sample cal sprint to-do") == "todo" and "Sample cal done item" not in kinds,
         f"the calendar block's grey rows: {kinds}")
    js = page("/static/fold.js")
    must("x.kind ? ' v-cw-todo'" in js and "check_box_outline_blank" in js, "the calendar block doesn't draw the plan's rows in grey with a box")
    return "calendar show lists each day's list items and sprint to-dos with their #, and its block draws them in grey", "/d/general/calendar"


def t206():
    """Advisor sees any day's plan (owner, 2026-12-07: plan show ignored `day` with view today, and view week had no
    items): show today with a day gives that day's list and the sprint to-dos set for it; show week lists every day's."""
    from datetime import date, timedelta
    from hq.plan import sprint_of
    today = date.today()
    d1, d2 = today + timedelta(days=1), today + timedelta(days=2)
    go = lambda **form: urllib.parse.unquote(press("/d/general/plan", back="/d/general/sprint", **form))
    go(do="item", title="Sample call the bank", day=d1.isoformat())
    go(do="item", title="Sample gym", day=d2.isoformat())
    go(do="todo", sprint=sprint_of(d2), title="Sample fix the gate", goal="none", day=d2.isoformat())
    one = skill_as("general", "advisor", "plan", do="show", view="today", day=d1.isoformat())
    two = skill_as("general", "advisor", "plan", do="show", view="today", day=d2.isoformat())
    must(f"{d1:%a %m-%d}: #" in one and "Sample call the bank" in one and "Sample gym" not in one.split("## Seasons")[0],
         f"show today for {d1} doesn't give that day's list: {one[:500]}")
    must("Sample gym" in two and "to-dos: #" in two and "Sample fix the gate" in two and "Sample call the bank" not in two.split("## Seasons")[0],
         f"show today for {d2} doesn't give that day's list and to-do: {two[:500]}")
    wk = [skill_as("general", "advisor", "plan", do="show", view="week", day=d.isoformat()) for d in (d1, d2)]
    for d, title in ((d1, "Sample call the bank"), (d2, "Sample gym")):
        w = wk[0] if (d1 - timedelta(days=(d1.weekday() + 1) % 7)) == (d - timedelta(days=(d.weekday() + 1) % 7)) else wk[1]
        line = next((x for x in w.splitlines() if x.startswith(f"- {d:%a %m-%d}: ")), "")
        must(title in line, f"show week doesn't list {d}'s items: {w[-700:]}")
    return f"show today for {d1} and {d2} gave each its own list; show week listed both days", f"/today?day={d2}"


def t212():
    """Working on HQ from a line, for real (step 6b, owner 2026-12-08; AI, --ai): a line asking for something new on a
    page; Start a session: advisor sorts it and, asked to show it, makes a mockup with make-visual in HQ's own look
    (an HTML page linking hq.css), and changes nothing before a yes: HQ's folder as it was, no try copy, no job card."""
    from hq import helping, terminal, trycopy
    status = lambda: "\n".join(l for l in subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", creationflags=NO_WINDOW).stdout.splitlines() if "/made/" not in l)
    made = folder_of("general") / "made"
    seen = lambda: {f for f in made.rglob("*.html")} if made.exists() else set()
    n = helping.send("idea", "On Improve HQ's link in the side menu, show how many lines are open, like a small count badge", "", page="Sample")
    before, pages, jobs = status(), seen(), len(list(terminal.DIR.glob("*.json")) if terminal.DIR.exists() else [])
    to = press(f"/work/{n}/session")
    cid = int(re.search(r"/d/general/chat/(\d+)$", to).group(1))
    ev = lambda: json.loads(page(f"/d/general/chat/{cid}/events?n=0"))["events"]
    first = wait_for("advisor's first answer", lambda: (e := ev()) and any(x["t"] == "done" for x in e) and e, 300)
    reply = "".join(x.get("text") or "" for x in first if x["t"] == "text")
    must(reply.strip(), "advisor said nothing")
    if not (seen() - pages):
        reply += chat_turn(cid, "Show me what you'd change, as a mockup.")
    new = sorted(seen() - pages)
    must(new, f"advisor made no mockup page: {reply[:400]}")
    html = new[-1].read_text(encoding="utf-8", errors="replace")
    must("<" in html and "hq.css" in html, f"the mockup isn't an HTML page in HQ's look (no hq.css): {new[-1].name}")
    shown = page(f"/made/{new[-1].parent.name}/{urllib.parse.quote(new[-1].name)}")
    must(shown.count("<style>") >= 3 and "/static/hq.css" not in shown and "Material+Symbols" in shown,
         "its Preview doesn't carry HQ's styles and fonts inside it (fenced off, it can't fetch them)")
    must(status() == before, f"HQ's folder changed before a yes: {status()}")
    must(not trycopy.TOP.exists() and len(list(terminal.DIR.glob("*.json")) if terminal.DIR.exists() else []) == jobs, "a try copy or a job card came before a yes")
    must(not helping.one(n)["closed_now"], "the line was closed")
    return f"line #{n}: advisor sorted it and made a mockup ({new[-1].name}) in HQ's look; nothing changed before a yes", f"/work/{n}"


def t205():
    """Advisor keeps the Work list, and an item's chat, for real (owner, 2026-12-07; hq/work, step 8, owner 2026-12-11;
    AI, --ai): told something in HQ broke, advisor adds it in hq with hq/work and says its number; it starts by itself,
    a chat whose first message is the item, and advisor's answer there is about it; told it's fixed, it closes it."""
    from hq import helping
    for w in helping.find(["working", "queued", "needs"], [], "", 0)["lines"]:
        helping.set_state(w["id"], "closed")
    rid = int(re.search(r"/chat/(\d+)", press("/d/general/agent/advisor/session")).group(1))
    before = {i["id"] for i in helping.items()}
    said = chat_turn(rid, "Something in HQ broke: the weather block on Today has been blank since this morning. Put it on the Work list.")
    new = [i for i in helping.items() if i["id"] not in before]
    must(len(new) == 1 and new[0]["place"] == "hq" and "weather" in new[0]["text"].lower(), f"advisor didn't add one item in hq about the weather: {new} / {said[:300]}")
    n = new[0]["id"]
    must(f"#{n}" in said or f" {n}" in said, f"advisor didn't say the item's number: {said[:300]}")
    must(helping.one(n)["status"] in ("working", "needs") and helping.one(n)["chat"], f"the item didn't start by itself: {helping.one(n)['status']}")
    to = press(f"/work/{n}/session")
    m = re.search(r"/d/general/chat/(\d+)$", to)
    must(m and to == helping.one(n)["chat"], f"Open its chat didn't land in its chat: {to}")
    cid = int(m.group(1))
    ev = lambda: json.loads(page(f"/d/general/chat/{cid}/events?n=0"))["events"]
    first = wait_for("advisor's first answer", lambda: (e := ev()) and any(x["t"] == "done" for x in e) and e, 300)
    must(any(x["t"] == "you" and f"Work item #{n}" in (x.get("text") or "") for x in first), "its chat's first message isn't the item")
    reply = "".join(x.get("text") or "" for x in first if x["t"] == "text")
    must("weather" in reply.lower(), f"advisor's answer isn't about the line: {reply[:300]}")
    chat_turn(cid, "Good news, that's fixed now. Close it.")
    must(helping.one(n)["closed_now"], "told it's fixed, advisor didn't close the item")
    return f"advisor added #{n}, it started by itself, its chat was about it, and advisor closed it when told", f"/work/{n}"



def t180():
    """The lesson's question and chat, for real (owner, 2026-12-03; AI, --ai): with a big goal, what we're doing for it,
    a chore that keeps moving and a fact about a friend, the question is about the goal (*goals and what I am going
    for*), not the chore or the friend, never yes-or-no, and says where it's from; answered in the bar, advisor knows the
    lesson and the question, saves nothing, and a second Send goes on in the same chat."""
    from datetime import date, timedelta
    from hq.plan import set_brief_chat, sprint_of, sprint_start
    today = date.today()
    key = f"lesson:{today.isoformat()}"
    go = lambda **form: urllib.parse.unquote(press("/d/general/plan", back="/d/general/today", **form))
    remember("general", "advisor", kind="fact", subject="values", title="The Goal", text="Book by Eliyahu Goldratt. We take: theory of constraints; find the bottleneck.", frame="council")
    remember("general", "advisor", kind="fact", subject="goals", title="Goal: publish the lighthouse novel", text="Our novel about the lighthouse, published by 2028; it's what we most want to make", key="goal-novel", frame="goals")
    remember("general", "advisor", kind="fact", subject="people", title="Tobias", text="A friend; loves chess; last visited him in June 2026")
    go(do="todo", sprint=sprint_of(today), title="Draft chapter 3 of the lighthouse novel", goal="none", status="doing")
    go(do="todo", sprint=sprint_of(today), title="Finish the kestrel birdhouse", goal="none")
    tid = next(r["id"] for r in rows("general", "plan") if r.get("kind") == "todo" and r["title"] == "Finish the kestrel birdhouse")
    for k in (2, 4, 6, 8, 10):  # a chore that serves no goal
        go(do="todo", id=tid, day=(sprint_start(sprint_of(today)) + timedelta(days=k)).isoformat())
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "data" / "lesson.json").write_text(json.dumps({(today - timedelta(days=k)).isoformat(): {"from": "Sample", "text": "x", "ask": "Sample: your sprint?", "part": p}
                                                           for k, p in ((1, "the plan"), (2, "money"), (3, "work"))}), encoding="utf-8")
    life = wait_for("the lesson about life", lambda: (lambda l: l if l.get("text") or l.get("said") else None)(json.loads(page("/today/lesson"))), 300)
    must(re.search(r"novel|lighthouse|chapter", life.get("ask", ""), re.I) and "tobias" not in life["ask"].lower() and life["ask"].count("?") <= 1 and life.get("ask_from")
         and not re.match(r".*birdhouse.*(novel|lighthouse|chapter)", life["ask"], re.I | re.S),  # the chore may be the contrast, never the subject
         f"the question isn't about the goal we're going for, or lacks its From: {life}")
    must(not re.match(r"\W*(can|could|will|would|do|did|does|is|are|have|has|should)", re.split(r"(?<=[.!?])\s+", life["ask"].strip())[-1], re.I), f"a yes-or-no question: {life['ask']}")
    set_brief_chat(key, 0)
    try:
        got, ask = life, life["ask"]
        before = rows("general", "plan")
        words = ["Honestly I'm not sure. In one sentence: which lesson and which goal of mine is this question about?", "Thanks. What's the smallest first step?"]
        rid = int(re.search(r"/chat/(\d+)", press("/today/lesson/say", message=words[0])).group(1))
        ev = lambda: json.loads(page(f"/d/general/chat/{rid}/events?n=0"))["events"]
        after = wait_for("advisor's answer", lambda: any(e["t"] == "done" for e in ev()) and ev(), 300)
        reply = "".join(e.get("text") or "" for e in after if e["t"] == "text")
        must("novel" in reply.lower() and (got["title"].lower() in reply.lower() or got["from"].lower() in reply.lower()), f"advisor doesn't know the lesson or the question: {reply[:500]}")
        must(press("/today/lesson/say", message=words[1]).endswith(f"/chat/{rid}"), "a second Send left the lesson's chat")
        wait_for("advisor's second answer", lambda: sum(e["t"] == "done" for e in ev()) >= 2, 300)
        must(rows("general", "plan") == before, "advisor changed the plan unasked")
    finally:
        set_brief_chat(key, 0)
    return f"asked: {ask}", f"/d/general/chat/{rid}"


def t218():
    """Command cards show their purpose (improve #20, 2026-12-10; no AI): a card keeps the command's purpose (up to 300
    characters), tags a read Only looks and anything else Changes files, and its History line is the purpose (Search your
    notes for bees (ran)); with no purpose, History says Run it: <command> as before."""
    from hq import terminal
    long = "Search your notes for bees " + "and the hives " * 30
    c = {"tool": "PowerShell", "what": {"command": 'Select-String -Path "C:/notes/*.md" -Pattern bees'}, "why": " ".join(long.split())[:300]}
    must(len(c["why"]) == 300, "the purpose isn't kept to 300 characters")
    must(terminal.title_of(c | {"why": "Search your notes for bees"}, "ok") == "Search your notes for bees (ran)", "History isn't titled by the purpose")
    must(terminal.title_of(c | {"why": "Search your notes for bees"}, "no") == "Search your notes for bees (you said No)", "a No isn't titled by the purpose")
    must(terminal.title_of(c | {"why": ""}, "ok") == 'Run it: Select-String -Path "C:/notes/*.md" -Pattern bees', "no purpose: History lost Run it: <command>")
    must(terminal.title_of(c | {"why": ""}, "no").startswith("No: Select-String"), "no purpose, No: History lost No: <command>")
    must(terminal.title_of({"tool": "job", "why": "make bees"}, "ok") == "Yes, do it: make bees", "a job's History line changed")
    for cmd in ('Get-ChildItem "C:/notes"', 'Select-String -Path "C:/notes/a.md" -Pattern bees', "Get-Content C:/a.txt | Select-String x", "git status"):
        must(terminal.looks_of("PowerShell", {"command": cmd}), f"a read isn't tagged Only looks: {cmd}")
    for cmd in ('New-Item -ItemType Directory -Path "C:/x"', 'Get-ChildItem "C:/x" | Remove-Item', 'Get-Content C:/a.txt > C:/b.txt', "python make.py", ""):
        must(not terminal.looks_of("PowerShell", {"command": cmd}), f"a change is tagged Only looks: {cmd}")
    must(not terminal.looks_of("Write", {"file_path": "C:/a.txt", "content": "x"}), "a write is tagged Only looks")
    v = terminal.view({"id": 1, "tool": "PowerShell", "what": {"command": "git status"}, "cwd": "C:/", "why": "", "touches": []})
    must(v["looks"] is True and v["why"] == "", f"an old card has no tag: {v}")
    html = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
    for want in ("It didn’t say what this is for", "if (!c.why) h += body;  // no purpose: the command stays visible"):
        must(want in html, f"the card has no {want}")
    css = (ROOT / "hq" / "static" / "hq.css").read_text(encoding="utf-8")
    must(re.search(r"\.v-term-purpose\{font-size:17px;font-weight:600", css) and ".v-term-looks{" in css and ".v-term-changes{" in css, "the header or the tag isn't styled")
    return "purpose kept (300); Only looks / Changes files; History: Search your notes for bees (ran), else Run it: <command>", ""


def t219():
    """All three cards share one top (improve #20, 2026-12-10; no AI): one helper (termHead, termDetails) draws the purpose
    as the header with Only looks or Changes files, and the Details, on the command, step and job cards. A command with no
    purpose says No purpose given with its command out; a step card has its purpose, its tag, a Why line and its steps
    under Details, out with no purpose; a job card has its purpose, Changes files and a Why line, with its plan and
    folders under Details (step 3). A step card is Only looks only when every step only reads. Buttons and answers unchanged."""
    from hq import terminal
    reads = [{"tool": "PowerShell", "what": {"command": 'Get-ChildItem "C:/notes"'}}, {"tool": "PowerShell", "what": {"command": "git status"}}]
    card = {"id": 1, "tool": "steps", "why": "look at the notes", "steps": reads, "state": "waiting"}
    must(terminal.view(card)["looks"] is True, "a step card of reads isn't Only looks")
    mixed = reads + [{"tool": "Write", "what": {"file_path": "C:/a.txt", "content": "x"}}]
    must(terminal.view(card | {"steps": mixed})["looks"] is False, "a step card with a write is tagged Only looks")
    must(terminal.view(card | {"steps": reads[:1] + [{"tool": "PowerShell", "what": {"command": 'New-Item "C:/x"'}}]})["looks"] is False,
         "a step card with a change is tagged Only looks")
    must("looks" not in terminal.view({"id": 2, "tool": "job", "why": "make bees", "plan": ["a"], "places": ["C:/x"]}), "a job card got a looks tag from terminal")
    html = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
    js = lambda name: html[html.index(f"function {name}("):html.index("\n  }\n", html.index(f"function {name}("))]
    for name in ("termHead", "termDetails"):
        must(f"function {name}(" in html, f"no shared helper {name}")
    must("Only looks" in js("termHead") and "Changes files" in js("termHead") and "v-term-purpose" in js("termHead"), "termHead doesn't draw the header and tag")
    must(html.count('class="v-term-tag') == 2, "a card still draws its own tag instead of the helper")
    cmd, steps, job = js("termCard"), js("termSteps"), js("jobCard")
    must("termHead(" in cmd and "termDetails(more)" in cmd and "if (!c.why) h += body;" in cmd and "'No purpose given'" in cmd,
         "the command card: header, Details, or No purpose given with the command out")
    must("termHead(" in steps and "!!c.looks" in steps and "row('Why'" in steps and "if (c.why) h += termDetails(more + list);" in steps
         and "else h += list + termDetails(more);" in steps, "the step card: header, tag, Why line, or its steps under Details (out with no purpose)")
    must("termHead(" in job and "termHead(tesc(c.why || 'Do this job?'), false)" in job and "row('Why'" in job and "v-job-plan" in job and "row('Works in'" in job
         and "termDetails(more)" in job, "the job card: header, Changes files, Why, or its plan and folders not under Details")
    for btn in (">Run it</button>", ">Run all ' + n + '</button>", ">Yes, do it</button>", "'You pressed Run it · it ran'", "'You pressed Run all'",
                "'You said No · nothing changed'", "Runs exactly this, once. A changed one is a new card.", "Only in these folders. Anything else asks you again."):
        must(btn in html, f"a button or answer changed: {btn}")
    must("See all ' + n + ' steps" not in html and "Run this command?" not in html, "the old wording is still on a card")
    return "one helper for all three tops; No purpose given; steps under Details; job: purpose, Changes files, Why; steps Only looks when all read", ""


def t220():
    """Compact cards (improve #20 step 3, 2026-12-10; no AI): the command, step and job cards each put everything but the
    top under one closed Details (a <details> with no open), drawn by one helper; the purpose header, its tag and HQ's
    flag (the job's Also flag) stay above it; with no purpose the command or the steps stay outside it. The old folds
    are gone. Rows sit about 3px apart with a 78px label column; buttons and answers unchanged."""
    html = (ROOT / "hq" / "templates" / "chat.html").read_text(encoding="utf-8")
    js = lambda name: html[html.index(f"function {name}("):html.index("\n  }\n", html.index(f"function {name}("))]
    det = js("termDetails")
    must("<details class=\"v-term-details\">" in det and ">Details</summary>" in det and " open" not in det, "Details isn't one closed <details>")
    must("termFold" not in html and "v-term-more" not in html and "v-term-fold" not in html and "Show the exact command" not in html
         and "Show details (" not in html, "an old fold is still on a card")
    cmd, steps, job = js("termCard"), js("termSteps"), js("jobCard")
    for name, body, flag in (("command", cmd, "HQ flags this one"), ("step", steps, "HQ flags: "), ("job", job, "Also: ")):
        must(body.count("termDetails(") in (1, 2) and "<details" not in body, f"the {name} card doesn't use the one Details")
        first = body.index("termDetails(")
        must(body.index("termHead(") < first and body.index(flag) < first, f"the {name} card's header or flag isn't above Details")
        must("h += row(" not in body, f"the {name} card has a row outside Details")
    must(cmd.index("if (!c.why) h += body;") < cmd.index("h += termDetails(more)"), "no purpose: the command isn't above Details")
    must("else h += list + termDetails(more);" in steps and "termHead(c.why ? tesc(c.why) : 'No purpose given'" in steps, "no purpose: the steps aren't above Details")
    css = (ROOT / "hq" / "static" / "hq.css").read_text(encoding="utf-8")
    must(".v-term .v-setup-l{flex:0 0 78px}" in css and ".v-term .v-setup-r{padding:1.5px 0" in css and ".v-term .v-ask-do{margin-top:6px}" in css,
         "rows, the label column or the gap above the buttons aren't compact")
    for btn in (">Run it</button>", ">Run all ' + n + '</button>", ">Yes, do it</button>", "Runs exactly this, once. A changed one is a new card."):
        must(btn in html, f"a button or answer changed: {btn}")
    return "one closed Details on the command, step and job cards; header, tag and flag above it; no purpose: command/steps out; 78px labels", ""


TESTS = [("T1", t1), ("T2", t2), ("T4", t4), ("T5", t5), ("T6", t6), ("T7", t7), ("T8", t8), ("T9", t9), ("T11", t11),
         ("T12", t12), ("T13", t13), ("T14", t14), ("T18", t18), ("T19", t19), ("T20", t20), ("T21", t21), ("T25", t25),
         ("T26", t26), ("T27", t27), ("T28", t28), ("T30", t30), ("T31", t31), ("T32", t32), ("T33", t33),
         ("T34", t34), ("T35", t35), ("T36", t36), ("T37", t37), ("T38", t38), ("T39", t39), ("T40", t40), ("T41", t41),
         ("T42", t42), ("T43", t43), ("T44", t44), ("T45", t45), ("T46", t46), ("T47", t47), ("T48", t48), ("T49", t49), ("T50", t50), ("T51", t51), ("T52", t52), ("T53", t53), ("T54", t54), ("T56", t56), ("T57", t57), ("T58", t58), ("T60", t60), ("T61", t61), ("T62", t62), ("T63", t63), ("T64", t64), ("T65", t65), ("T66", t66), ("T67", t67), ("T68", t68), ("T69", t69), ("T70", t70), ("T71", t71), ("T72", t72), ("T74", t74), ("T76", t76), ("T77", t77), ("T79", t79), ("T80", t80), ("T81", t81), ("T83", t83), ("T84", t84), ("T85", t85), ("T86", t86), ("T87", t87), ("T90", t90), ("T91", t91), ("T92", t92), ("T93", t93), ("T94", t94), ("T95", t95), ("T96", t96), ("T97", t97), ("T98", t98), ("T99", t99), ("T100", t100), ("T101", t101), ("T102", t102), ("T103", t103), ("T104", t104), ("T105", t105), ("T106", t106), ("T107", t107), ("T108", t108), ("T109", t109), ("T110", t110), ("T111", t111), ("T112", t112), ("T113", t113), ("T114", t114), ("T115", t115), ("T116", t116), ("T117", t117), ("T118", t118), ("T119", t119), ("T120", t120), ("T121", t121), ("T122", t122), ("T124", t124), ("T125", t125), ("T130", t130), ("T131", t131), ("T132", t132), ("T133", t133), ("T134", t134), ("T136", t136), ("T137", t137), ("T139", t139), ("T140", t140), ("T141", t141), ("T142", t142), ("T143", t143), ("T144", t144), ("T146", t146), ("T147", t147), ("T149", t149), ("T154", t154), ("T156", t156), ("T159", t159), ("T160", t160), ("T162", t162), ("T164", t164), ("T165", t165), ("T168", t168), ("T169", t169), ("T171", t171), ("T172", t172), ("T174", t174), ("T176", t176), ("T177", t177), ("T179", t179), ("T181", t181), ("T182", t182), ("T183", t183), ("T184", t184), ("T185", t185), ("T187", t187), ("T188", t188), ("T190", t190), ("T195", t195), ("T196", t196), ("T197", t197), ("T198", t198), ("T199", t199), ("T200", t200), ("T203", t203), ("T204", t204), ("T206", t206), ("T207", t207), ("T208", t208), ("T209", t209), ("T210", t210), ("T211", t211), ("T213", t213), ("T214", t214), ("T215", t215), ("T216", t216), ("T217", t217), ("T218", t218), ("T219", t219), ("T220", t220), ("T221", t221), ("T222", t222), ("T223", t223), ("T224", t224), ("T226", t226), ("T227", t227), ("T228", t228), ("T229", t229), ("T230", t230), ("T233", t233), ("T234", t234), ("T237", t237), ("T238", t238), ("T239", t239), ("T240", t240), ("T241", t241), ("T243", t243), ("T245", t245), ("T247", t247), ("T249", t249), ("T250", t250), ("T251", t251), ("T252", t252), ("T253", t253)]
AI_TESTS = [("T17", t17), ("T23", t23), ("T22", t22), ("T24", t24), ("T29", t29), ("T55", t55), ("T59", t59), ("T73", t73), ("T75", t75), ("T78", t78), ("T82", t82), ("T88", t88), ("T89", t89), ("T123", t123), ("T135", t135), ("T151", t151), ("T152", t152), ("T153", t153), ("T155", t155), ("T157", t157), ("T158", t158), ("T161", t161), ("T163", t163), ("T166", t166), ("T173", t173), ("T175", t175), ("T178", t178), ("T180", t180), ("T186", t186), ("T189", t189), ("T205", t205), ("T212", t212), ("T225", t225), ("T242", t242), ("T244", t244), ("T246", t246), ("T248", t248), ("T254", t254)]
BY_HAND = ("T3 a New session with helper runs log-note · T15 a small change waits at small-change · "
           "T16 part-rollout adds an agent, with the tester's evidence · T10 part-rollout removes it")


# ---- the scratch copy -------------------------------------------------------------------------------------------------

def real_finances() -> Path | None:
    """Your gauchat-finances folder, from your domain list: only its skills' code is copied, read only."""
    from hq.domains import load_yaml
    where = (load_yaml((ROOT / "domains.yaml").read_text(encoding="utf-8")) or {}).get("gauchat-finances")
    return (ROOT / str(where)).resolve() if where else None


def make_copy() -> Path:
    """HQ's code (what git has, plus new files not yet added) in a temp folder, with only hq in its domain list."""
    top = Path(tempfile.mkdtemp(prefix="hq-v1tests-")) / "hq"
    listed = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT,
                            capture_output=True, text=True, encoding="utf-8", creationflags=NO_WINDOW).stdout.split("\0")
    for rel in filter(None, listed):
        src = ROOT / rel
        if not src.is_file() or rel.startswith(("connectors/", "domains/")) or rel.endswith(".exe"):
            continue  # your connectors stay out: nothing in the copy can reach a bank or a mailbox
        (top / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, top / rel)
    (top / "connectors").mkdir(exist_ok=True)
    (top / "domains.yaml").write_text("# The test copy's domain list (hq/v1tests.py); T1 adds the test domains\nhq: .\n",
                                      encoding="utf-8", newline="\n")
    (top / MARK).write_text("A scratch copy made by python -m hq.v1tests; deleted when it ends.\n", encoding="utf-8")
    real, skills = real_finances(), top / "hq" / "testbed" / "money" / ".claude" / "skills"
    for name in REAL_CODE:
        src = real / ".claude" / "skills" / name if real else None
        if src and src.is_dir():
            shutil.copytree(src, skills / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        else:
            print(f"  (no {name} in your gauchat-finances: the finance tests will fail)")
    git = lambda *a: subprocess.run(["git", *a], cwd=top, capture_output=True, creationflags=NO_WINDOW)
    git("init", "-q")
    git("add", "-A")
    git("-c", "user.name=v1tests", "-c", "user.email=v1tests@hq.test", "-c", "commit.gpgsign=false", "commit", "-qm", "the test copy")
    return top


def clean_up(top: Path) -> None:
    """The copy, its moved folder, and the Claude Code files its chats left under ~/.claude/projects."""
    import stat

    def writable(fn, path, _):  # git's object files are read-only, which Windows won't delete
        try:
            os.chmod(path, stat.S_IWRITE)
            fn(path)
        except OSError:
            pass
    for _ in range(10):
        shutil.rmtree(top.parent, onerror=writable)
        if not top.parent.exists():
            break
        time.sleep(1)
    projects = Path.home() / ".claude" / "projects"
    mark = re.sub(r"[^a-zA-Z0-9]", "-", top.parent.name)
    for d in projects.glob(f"*{mark}*") if projects.is_dir() else []:
        shutil.rmtree(d, ignore_errors=True)


def progress_file() -> Path:
    """Where this run's progress goes: your HQ's data/tests-run.json, also from an item's own copy (a git worktree of
    HQ: its main folder is HQ's), so every test run shows its progress in HQ (owner, 2026-12-12: *at any point when it
    runs tests it shows us the progress*)."""
    if os.environ.get("V1TESTS_PROGRESS"):
        return Path(os.environ["V1TESTS_PROGRESS"])
    common = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=ROOT, capture_output=True,
                            text=True, creationflags=NO_WINDOW).stdout.strip()
    main = Path(common).parent if common else ROOT
    return (main if (main / "data").is_dir() else ROOT) / "data" / "tests-run.json"


def outer() -> int:
    """Make the copy, run the tests inside it with its own HQ on TEST_PORT, then delete it."""
    sys.stdout.reconfigure(encoding="utf-8")
    t0 = time.time()
    from hq import testrun
    going = testrun.read(progress_file())
    if going and not going.get("ended"):  # both would use port 8766
        print("Another test run is going (its progress shows on HQ's Home); try again when it's done.")
        return 2
    top = make_copy()
    print(f"HQ's safety net: a scratch copy at {top}, its HQ at http://localhost:{TEST_PORT} (yours is untouched).\n")
    sys.stdout.flush()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_", "HQ_"))}
    env |= {"HQ_PORT": str(TEST_PORT), "PYTHONIOENCODING": "utf-8", "HQ_PAIR_EVERY": "0",  # no second versions, except where a test draws one
            "V1TESTS_PROGRESS": str(progress_file()), "V1TESTS_FOLDER": str(ROOT)}  # your HQ's Tests block (owner, 2026-11-23), and where it ran
    try:
        exe = Path(sys.executable).with_name("python.exe")  # never pythonw for the tests: it has no output (owner, 2026-11-24)
        code = subprocess.run([str(exe if exe.exists() else sys.executable), "-m", "hq.v1tests", "--inside", *sys.argv[1:]],
                              cwd=top, env=env).returncode
    finally:
        if "--keep" in sys.argv:
            print(f"Kept the copy: {top}")
        else:
            clean_up(top)
    print(f"({time.time() - t0:.0f} s in all)")
    return code


def main() -> int:
    if "--inside" not in sys.argv:
        return outer()
    if not (ROOT / MARK).exists() or PORT == 8765:  # never in your HQ: only in a copy that outer() made
        print("The tests run only in a scratch copy: python -m hq.v1tests makes one.")
        return 2
    sys.stdout.reconfigure(encoding="utf-8")
    only = {a.upper() for a in sys.argv[1:] if not a.startswith("--")}
    if up():
        stop_hq()  # a copy's HQ left from an earlier run
    start_hq()
    ai, every = "--ai" in sys.argv, "--all" in sys.argv
    if ai or every:  # with AI too, an added item's chat is still a stand-in, except in T225, which opens a real one
        WORK_NO_AI.parent.mkdir(exist_ok=True)
        WORK_NO_AI.write_text("the v1 tests: items' chats are stand-ins (T225 lifts it)", encoding="utf-8")
    tests = TESTS + AI_TESTS if every else [TESTS[0]] + AI_TESTS if ai else TESTS
    which = "everything" if every else "the ones with AI" if ai else "the fast set (no AI)"
    print(f"HQ's v1 tests, {which}.\n")
    tests = [(tid, fn) for tid, fn in tests if not only or tid in only or tid == "T1"]
    from hq.testrun import Progress
    progress = Progress(os.environ.get("V1TESTS_PROGRESS"), "all" if every else "ai" if ai else
                        "just " + ", ".join(t for t, _ in tests) if only else "fast", tests, os.environ.get("V1TESTS_FOLDER", ""),
                        bool(os.environ.get("V1TESTS_LIVE")))
    try:
        for tid, fn in tests:
            t0 = time.time()
            progress.start(tid)
            try:
                saw, link = fn()
                RESULTS.append((tid, True))
                progress.end(tid, True, time.time() - t0)
                print(f"✓ {tid:<4} {saw}  ({time.time() - t0:.0f} s)")
            except Exception as e:
                RESULTS.append((tid, False))
                import traceback  # a crash names its line in this file, so it can be found
                at = [f.lineno for f in traceback.extract_tb(e.__traceback__) if f.filename.endswith("v1tests.py")]
                why = str(e) if isinstance(e, Fail) else f"{type(e).__name__}: {e}" + (f" (v1tests.py line {at[-1]})" if at else "")
                progress.end(tid, False, time.time() - t0, why)
                print(f"✗ {tid:<4} {fn.__doc__.split(':')[0]}: {why}")
                if tid == "T1":
                    break
            sys.stdout.flush()
    finally:
        progress.finish()
        if up():
            stop_hq()
    passed = sum(ok for _, ok in RESULTS)
    print(f"\n{passed} of {len(RESULTS)} passed." + ("" if passed == len(RESULTS) else " Each ✗ says what HQ saw."))
    if every:
        print(f"By hand in HQ, the same day: {BY_HAND}.")
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
