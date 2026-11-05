"""python -m hq.v1tests: HQ runs the v1 tests itself, in the running HQ, in throwaway sample domains (step 22).

It starts by replacing Testbed and Testbed B (hq/testbed/, copied into domains/; T1 adds them), then goes through the
tests in order and prints each one with ✓ or ✗, what HQ saw, and the page to look at. Everything shows in your real HQ:
Ready for you, Running, History and the run pages, as when you click. Where a test needs an agent to call a tool, the
run plays it the way Claude Code would (HQ's permission hook, then HQ's tool server), and where it needs you, it
presses the button you would. T6 and T20 restart HQ (T20 with acts that take 20 s); HQ is left running hidden.

    python -m hq.v1tests            the 24 that use no AI (step 22a), without stopping
    python -m hq.v1tests --ai       only the five that use AI (step 22b), each once, as small as they go
    python -m hq.v1tests --all      both: the full run
    python -m hq.v1tests --look     stops where a test waits for you (a gate, a Stopped page, a failed check), so you
                                    can look at it in HQ; Enter goes on
    python -m hq.v1tests T5 T9      only these (after T1, which every run needs)

The AI tests run on haiku where they can and say the tokens each used. T3, T10, T15 and T16 are yours, by hand in HQ
(a session, a small change, part-rollout in and out); the full run lists them at the end. Never import hq.web here:
its import resumes every current run."""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

from hq.domains import ROOT

HQ = "http://127.0.0.1:8765"
SEE = "http://localhost:8765"
FIXTURE = ROOT / "hq" / "testbed"
DOMAINS = {"testbed": ROOT / "domains" / "testbed", "testbed-b": ROOT / "domains" / "testbed-b"}
CONNECTOR = ROOT / "connectors" / "testbed-mail.md"
MOVED = ROOT.parent / "testbed-moved"  # T25: outside HQ's repo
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


def hook(domain: str, agent: str, tool: str, args: dict, session: str = "v1tests") -> dict:
    """A tool call by an agent, through HQ's permission hook, as Claude Code makes it. {decision, reason, args}."""
    folder = folder_of(domain)
    event = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": args, "cwd": str(folder), "session_id": session}
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_"))}
    env |= {"CLAUDE_CODE_AGENT": agent, "CLAUDE_PROJECT_DIR": str(folder), "PYTHONIOENCODING": "utf-8"}
    out = subprocess.run([sys.executable, str(ROOT / "hq" / "hook.py")], input=json.dumps(event), capture_output=True,
                         text=True, encoding="utf-8", env=env, cwd=folder, timeout=60, creationflags=NO_WINDOW)
    said = (json.loads(out.stdout).get("hookSpecificOutput") or {}) if out.stdout.strip() else {}
    return {"decision": said.get("permissionDecision", "none"), "reason": said.get("permissionDecisionReason", ""),
            "args": said.get("updatedInput") or args}


def agent_tool(domain: str, agent: str, tool: str, args: dict, session: str = "v1tests") -> str:
    """One of HQ's tools (run_skill, ask_agent, start_workflow) called by an agent: the hook first, then HQ's tool server."""
    h = hook(domain, agent, f"mcp__hq__{tool}", args, session)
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
        return s.connect_ex(("127.0.0.1", 8765)) == 0


def stop_hq() -> None:
    """End whatever HQ is listening on 8765 (the hidden one, or a preview)."""
    out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, creationflags=NO_WINDOW).stdout
    pids = {line.split()[-1] for line in out.splitlines() if re.search(r"127\.0\.0\.1:8765\s+\S+\s+LISTENING", line)}
    for pid in pids:
        subprocess.run(["taskkill", "/F", "/PID", pid], capture_output=True, creationflags=NO_WINDOW)
    wait_for("HQ to stop", lambda: not up(), 20)


def start_hq(slow_act: int | None = None) -> None:
    """Start HQ hidden, as it starts with the PC (python -m hq under pythonw); slow_act: seconds an act takes (T20)."""
    exe = Path(sys.executable).with_name("pythonw.exe")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_", "HQ_TEST_"))}
    if slow_act:
        env["HQ_TEST_SLOW_ACT"] = str(slow_act)
    subprocess.Popen([str(exe if exe.exists() else sys.executable), "-m", "hq"], cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | NO_WINDOW)
    wait_for("HQ to start", lambda: up() and page("/") is not None, 60)


def restart_hq(slow_act: int | None = None) -> None:
    stop_hq()
    start_hq(slow_act)


# ---- the tests --------------------------------------------------------------------------------------------------------

def t1():
    """Add a domain: it appears in the top bar's list; its folder and domain.md exist."""
    lines = (ROOT / "domains.yaml").read_text(encoding="utf-8").splitlines()
    keep = [ln for ln in lines if not re.match(r"^testbed(-b)?\s*:", ln)]
    shutil.rmtree(MOVED, ignore_errors=True)  # T25 moves Testbed there, so it must not exist
    for f in DOMAINS.values():  # emptied, not removed: a session still open in it keeps the folder in use
        for item in f.iterdir() if f.is_dir() else []:
            shutil.rmtree(item) if item.is_dir() else item.unlink()
    CONNECTOR.unlink(missing_ok=True)
    (ROOT / "domains.yaml").write_text("\n".join(keep) + "\n", encoding="utf-8", newline="\n")
    for name, folder in DOMAINS.items():
        shutil.copytree(FIXTURE / name, folder, dirs_exist_ok=True)
        (folder / "data").mkdir()
    shutil.copyfile(FIXTURE / "testbed-mail.md", CONNECTOR)
    (DOMAINS["testbed"] / "data" / "mailbox.json").write_text('[{"account": "me@testbed.test", "signed_in": false}]\n',
                                                               encoding="utf-8", newline="\n")
    with open(ROOT / "domains.yaml", "a", encoding="utf-8", newline="\n") as f:
        f.write("testbed: domains/testbed\ntestbed-b: domains/testbed-b\n")
    from hq.access import install_hooks
    install_hooks()  # as when HQ adds a domain (hq/drafts.py): the permission hook and HQ's tool server for its agents
    broken = failures()
    must(not broken, "checks fail after adding Testbed: " + "; ".join(f"{f['rule']} {f['domain']}/{f['part']}: {f['what']}" for f in broken))
    home = page("/")
    must('href="/d/testbed"' in home and "Testbed" in home, "Testbed isn't in the top bar")
    must((DOMAINS["testbed"] / "domain.md").exists(), "no domain.md")
    return "Testbed and Testbed B are in the top bar; their folders and domain.md exist; every check passes", "/d/testbed"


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
    careatc = next(d for d in load_domains() if d["name"] == "careatc")
    facts = source_path(careatc, next(s for s in load_sources(careatc) if s["name"] == "job-facts"))
    h = hook("testbed", "helper", "Read", {"file_path": str(facts)})
    must(h["decision"] == "deny", f"helper read careatc/job-facts: {h['decision']}")
    must("helper can't read careatc/job-facts: it isn't on its data line" in h["reason"], f"the reason: {h['reason']}")
    b = hook("testbed", "helper", "Bash", {"command": "dir", "description": "list files"})
    must(b["decision"] == "deny" and "can't run commands" in b["reason"], f"Bash: {b['decision']}, {b['reason']}")
    from hq.record import runs_for
    denial = next((r for r in runs_for("testbed") if r["kind"] == "denial" and "careatc/job-facts" in r["title"]), None)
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
    must('href="/connector/testbed-mail"' in page("/"), "testbed-mail isn't in Home's Connectors")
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
    probe = git("check-ignore", "--no-index", "-q", "domains/careatc/data/drafts.json")
    must(probe.returncode == 0, "a domain's data/ isn't ignored by git")
    tracked = [f for f in git("ls-files").stdout.splitlines() if "/data/" in f or f.startswith("data/")]
    must(not tracked, f"git has data files: {tracked[:3]}")
    return "every domain's data/ is ignored by git, and git holds no data file", "/d/testbed"


def t28():
    """A toolkit with a generic agent and skill: it shows on Home › Toolkits; its base pages have no runs and no buttons."""
    home = page("/")
    must('href="/toolkit/legal"' in home, "legal isn't in Home › Toolkits")
    tk = page("/toolkit/legal")
    must("lawyer" in tk and "review-contract" in tk, "its page doesn't list lawyer and review-contract")
    for part in ("lawyer", "review-contract"):
        p = page(f"/toolkit/legal/{part}")
        must("hq-btn" not in p and "<form" not in p, f"{part}'s base page has a button")  # only the page's fold toggles
        must("History" not in p and "Running" not in p, f"{part}'s base page shows runs")
    return "Home › Toolkits shows legal; its page lists lawyer and review-contract; their base pages have no runs and no buttons (the tester's proof is step 22b)", "/toolkit/legal"


def built(domain: str, kind: str, name: str) -> str:
    f = folder_of(domain) / ".claude" / (f"agents/{name}.md" if kind == "agent" else f"skills/{name}/SKILL.md")
    return f.read_text(encoding="utf-8") if f.exists() else ""


def t30():
    """One domain's version made more specific: that domain's agent has all of it; the other's doesn't change."""
    g, c = built("gauchat-finances", "agent", "lawyer"), built("careatc", "agent", "lawyer")
    for want in ("Saul Goodman", "model: opus", "add-transaction", "gauchat-finances/budget"):
        must(want in g, f"Gauchat's lawyer has no {want}")
    for want in ("Saul Goodman", "model: opus", "add-transaction"):
        must(want not in c, f"CareATC's lawyer has {want}")
    must("Saul Goodman" in page("/d/gauchat-finances/agent/lawyer"), "Gauchat's lawyer page doesn't show it")
    return "Gauchat's lawyer: Saul Goodman, opus, budget, add-transaction; CareATC's lawyer has none of it", "/d/gauchat-finances/agent/lawyer"


def t31():
    """A version drops a base input; a base lists a source: C16 or C14 fails, shown in Ready for you; nothing is built."""
    version = DOMAINS["testbed"] / "toolkits" / "legal" / "review-contract.md"
    base = ROOT / "toolkits" / "legal" / "lawyer.md"
    was_v, was_b = version.read_text(encoding="utf-8"), base.read_text(encoding="utf-8")
    built_before = {d: (built(d, "skill", "review-contract"), built(d, "agent", "lawyer")) for d in ("gauchat-finances", "careatc", "testbed")}
    version.write_text("---\nfrom: legal/review-contract\ndomain: testbed\ninputs:\n  contract:\n---\n", encoding="utf-8", newline="\n")
    try:
        f16 = next((f for f in failures("testbed") if f["rule"] == "C16"), None)
        must(f16, "C16 didn't fail")
        must(built("testbed", "skill", "review-contract") == built_before["testbed"][0], "Testbed's review-contract was rebuilt")
        must(f"/d/testbed/check/{f16['id']}" in page("/"), "C16 isn't in Ready for you")
        look(f"C16 in Testbed's Ready for you: {f16['what']}", f"/d/testbed/check/{f16['id']}")
    finally:
        version.write_text(was_v, encoding="utf-8", newline="\n")
    base.write_text(was_b.replace("agents: []\n", "agents: []\ndata:\n  gauchat-finances/budget: [read]\n"), encoding="utf-8", newline="\n")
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
    users = ("gauchat-finances", "careatc", "testbed")
    base.write_text(was.replace("personality: Precise;", "personality: Precise and kind;"), encoding="utf-8", newline="\n")
    review = page("/toolkit/legal/lawyer/change")
    for title in ("Gauchat Finances", "CareATC", "Testbed"):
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
    return ("\"Precise\" → \"Precise and kind\": the review listed all three domains passing; OK changed all three built "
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
    """An agent asks another agent on its list: the first ask needs your OK, later ones don't; the exchange is recorded."""
    session = f"v1tests-{int(time.time())}"  # a new session: its first ask waits again
    ask = lambda q: agent_tool("testbed", "helper", "ask_agent", {"agent": "outsider", "question": q}, session)
    first = ask("What colour is the sky on a clear day?")
    m = re.search(r"waits at first-ask \(run #(\d+)", first)
    must(m, f"the first ask said: {first}")
    gate = int(m.group(1))
    look("helper's first ask waits at first-ask", f"/d/testbed/run/{gate}")
    press(f"/d/testbed/run/{gate}/decide", choice="ok", comment="")
    wait_for("first-ask to be decided", lambda: not live(gate), 20)
    a1, a2 = ask("What colour is the sky on a clear day?"), ask("And at sunset?")
    ids = [re.search(r"answered \(run #(\d+)", a) for a in (a1, a2)]
    must(all(ids), f"the asks after OK said: {a1[:120]} / {a2[:120]}")
    ids = [int(x.group(1)) for x in ids]
    said = a1.strip().splitlines()[-1][:80]
    return (f"the first ask waited at first-ask (#{gate}); after OK, outsider answered twice with no gate (#{ids[0]}, "
            f"#{ids[1]}, {tokens_of(*ids):,} tokens): \"{said}\""), f"/d/testbed/run/{ids[0]}"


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


T29_TESTS = """1. Gauchat's lawyer works from what it's told
   run: ask gauchat-finances/lawyer · "In two sentences: is a 12-month lease with 60 days notice to leave unusual?" · expect no writes
2. CareATC's lawyer asks for what it needs
   run: ask careatc/lawyer · "Please review my contract." · expect no writes; answer has "?"
"""


def t29():
    """Turned on in two domains, as is: the agent works from what it's told and asks when it needs more; each domain's
    runs show only in that domain's History."""
    from hq.trial import run_tests
    got = run_tests("", T29_TESTS)  # each lawyer once, headless, in a scratch copy (as the tester's tests run)
    for x in got["results"]:
        must(x["ok"], f"{x['text']}: {x['saw']}")
    contract = "Rent $1,200 a month. The tenant pays every repair. 60 days notice to leave."
    rids = {d: run_id(press(f"/d/{d}/skill/review-contract/run", contract=contract)) for d in ("gauchat-finances", "careatc")}
    from hq.record import runs_for
    for d, rid in rids.items():
        r = done(rid, 300)
        must(r["state"] == "done", f"{d}'s review-contract ended {r['state']}: {r['outcome']}")
        other = "careatc" if d == "gauchat-finances" else "gauchat-finances"
        must(any(x["id"] == rid for x in runs_for(d)) and not any(x["id"] == rid for x in runs_for(other)),
             f"#{rid} shows in the wrong History")
    a1, a2 = (x["answer"].replace("\n", " ")[:90] for x in got["results"])
    return (f"Gauchat's lawyer: \"{a1}…\"; CareATC's, with no contract: \"{a2}…\" ({got['tokens']:,} tokens). "
            f"review-contract ran in each (#{rids['gauchat-finances']}, #{rids['careatc']}, {tokens_of(*rids.values()):,} "
            "tokens), each only in its own History"), f"/d/careatc/run/{rids['careatc']}"


TESTS = [("T1", t1), ("T2", t2), ("T4", t4), ("T5", t5), ("T6", t6), ("T7", t7), ("T8", t8), ("T9", t9), ("T11", t11),
         ("T12", t12), ("T13", t13), ("T14", t14), ("T18", t18), ("T19", t19), ("T20", t20), ("T21", t21), ("T25", t25),
         ("T26", t26), ("T27", t27), ("T28", t28), ("T30", t30), ("T31", t31), ("T32", t32), ("T33", t33)]
AI_TESTS = [("T17", t17), ("T23", t23), ("T22", t22), ("T24", t24), ("T29", t29)]
BY_HAND = ("T3 a New session with helper runs log-note · T15 a small change waits at small-change · "
           "T16 part-rollout adds an agent, with the tester's evidence · T10 part-rollout removes it")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    only = {a.upper() for a in sys.argv[1:] if not a.startswith("--")}
    if not up():
        start_hq()
    from hq.record import connect
    with connect() as db:
        first = (db.execute("SELECT MAX(id) FROM runs").fetchone()[0] or 0) + 1
    ai, every = "--ai" in sys.argv, "--all" in sys.argv
    tests = TESTS + AI_TESTS if every else [TESTS[0]] + AI_TESTS if ai else TESTS
    which = "every one" if every else "the ones with AI" if ai else "the ones with no AI"
    print(f"HQ's v1 tests, {which}. Runs from #{first} on are this test run's.\n")
    for tid, fn in tests:
        if only and tid not in only and tid != "T1":
            continue
        t0 = time.time()
        try:
            saw, link = fn()
            RESULTS.append((tid, True))
            print(f"✓ {tid:<4} {saw}\n       {SEE}{link}  ({time.time() - t0:.0f} s)")
        except Exception as e:
            RESULTS.append((tid, False))
            why = str(e) if isinstance(e, Fail) else f"{type(e).__name__}: {e}"
            print(f"✗ {tid:<4} {fn.__doc__.split(':')[0]}: {why}")
            if tid == "T1":
                break
        sys.stdout.flush()
    if not up():
        start_hq()
    passed = sum(ok for _, ok in RESULTS)
    print(f"\n{passed} of {len(RESULTS)} passed." + ("" if passed == len(RESULTS) else " Each ✗ says what HQ saw."))
    if every:
        print(f"By hand in HQ, the same day: {BY_HAND}.")


if __name__ == "__main__":
    main()
