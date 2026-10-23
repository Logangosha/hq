"""HQ's own tool server (decisions › Claude Code: run-skill), at http://127.0.0.1:8765/mcp. Every domain's sessions get it.
Three tools: run_skill (an agent in a session runs one of its skills through HQ, so the run is checked, written and
recorded just like Run on the Skill page), ask_agent (it asks an agent on its agents list; the first ask in a
session waits for your OK at first-ask: see hq/asks.py) and start_workflow (it starts one of its workflows, maybe
after other runs: see hq/after.py).

Who is calling: the permission hook stamps each run_skill call it allows with the agent, its domain and the session,
signed with a key only HQ and the hook know (data/hook.key, never in git). A call without a good stamp is refused."""
import hashlib
import hmac
import json
import secrets

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from hq.domains import ROOT, load_domains
from hq.parts import load_agents, load_skills

router = APIRouter()
KEY_FILE = ROOT / "data" / "hook.key"


def key() -> bytes:
    if not KEY_FILE.exists():
        KEY_FILE.parent.mkdir(exist_ok=True)
        KEY_FILE.write_text(secrets.token_hex(32), encoding="utf-8")
    return KEY_FILE.read_text(encoding="utf-8").strip().encode()


def sign(agent: str, domain: str, session: str, what: str) -> str:
    """what: the skill for run_skill; "ask:<agent>" for ask_agent; "workflow:<workflow>" for start_workflow."""
    return hmac.new(key(), f"{agent}|{domain}|{session}|{what}".encode(), hashlib.sha256).hexdigest()


RUN_SKILL = {
    "name": "run_skill",
    "description": "Run one of your HQ skills, once. Your access card (at the start of this session) lists the skills you can "
                   "start and their inputs. HQ checks the inputs, runs the skill, writes what it returns and records the run. "
                   "Give the skill by name (another domain's as domain/name) and its inputs by name.",
    "inputSchema": {"type": "object", "required": ["skill", "inputs"], "properties": {
        "skill": {"type": "string", "description": "e.g. add-transaction, or careatc/draft-email"},
        "inputs": {"type": "object", "description": "each input by name, e.g. {\"amount\": 4.5, \"payee\": \"Starbucks\"}"}}},
}


ASK_AGENT = {
    "name": "ask_agent",
    "description": "Ask one of the agents on your HQ agents list a question; it answers from its own data. Your access card "
                   "lists who you can ask. The first ask in a session waits for the person's OK in HQ: you get told so at "
                   "once; once they OK it, ask again. HQ records every ask.",
    "inputSchema": {"type": "object", "required": ["agent", "question"], "properties": {
        "agent": {"type": "string", "description": "as on your list, e.g. careatc/careatc-assistant"},
        "question": {"type": "string", "description": "what you want to know, in plain words, with what it needs to answer"}}},
}


START_WORKFLOW = {
    "name": "start_workflow",
    "description": "Start one of your HQ workflows; it runs in the background and you get its run number at once. Your "
                   "access card lists the workflows you can start and their inputs. When one request starts more than one "
                   "run (a project, a batch: \"do this, this and this\"), put them all on one to-do list the person sees in "
                   "HQ: give each the same list, named after the request (e.g. \"Onboarding project\"); a single run needs no "
                   "list. Runs on a list run side by side unless you give after: the run numbers one must wait for (only "
                   "where order matters); it waits (blocked) until all of them reach their end, then starts by itself; if "
                   "one of them is stopped, it's stopped too.",
    "inputSchema": {"type": "object", "required": ["workflow", "inputs"], "properties": {
        "workflow": {"type": "string", "description": "e.g. follow-up, or careatc/follow-up"},
        "inputs": {"type": "object", "description": "each input by name, e.g. {\"to\": \"Dana\", \"topic\": \"...\"}"},
        "after": {"type": "array", "items": {"type": "integer"}, "description": "run numbers to wait for, e.g. [212]"},
        "list": {"type": "string", "description": "the to-do list's name, the same on every run of one request"}}},
}


TRY_PART = {
    "name": "try_part",
    "description": "Only in part-rollout's test step: try the drafted change for real, in a scratch copy of HQ with the "
                   "draft applied (data copied; writes land in the copy; acts are never done). Give part as domain/name. "
                   "An agent: give ask (what to say to it); you get each call it made, as HQ's permission hook answered "
                   "it, and its answer. A skill: give inputs; you get its outcome and what it did. Or, for an agent, give "
                   "reach (e.g. [\"careatc/outbox: read\", \"gauchat-finances/transactions: write\"]): HQ's permission "
                   "check answers whether it may, without running it. A removed part isn't there any more.",
    "inputSchema": {"type": "object", "required": ["part"], "properties": {
        "part": {"type": "string", "description": "e.g. gauchat-finances/budget-coach"},
        "ask": {"type": "string", "description": "what to say to an agent, e.g. \"Am I on budget this month?\""},
        "inputs": {"type": "object", "description": "a skill's inputs by name"},
        "reach": {"type": "array", "items": {"type": "string"}, "description": "sources and levels to ask about"}}},
}


def reply(rid, result=None, error=None):
    body = {"jsonrpc": "2.0", "id": rid}
    body |= {"error": error} if error else {"result": result}
    return JSONResponse(body)


def text(msg: str, failed: bool = False) -> dict:
    return {"content": [{"type": "text", "text": msg}], "isError": failed}


@router.post("/mcp")
async def mcp(request: Request):
    msg = await request.json()
    method, rid, params = msg.get("method"), msg.get("id"), msg.get("params") or {}
    if rid is None:  # a notification: nothing to answer
        return Response(status_code=202)
    if method == "initialize":
        return reply(rid, {"protocolVersion": params.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                           "serverInfo": {"name": "hq", "version": "1"}})
    if method == "ping":
        return reply(rid, {})
    if method == "tools/list":
        return reply(rid, {"tools": [RUN_SKILL, ASK_AGENT, START_WORKFLOW, TRY_PART]})
    if method == "tools/call" and params.get("name") in ("run_skill", "ask_agent", "start_workflow", "try_part"):
        from starlette.concurrency import run_in_threadpool
        call = {"run_skill": call_run_skill, "ask_agent": call_ask_agent, "start_workflow": call_start_workflow,
                "try_part": call_try_part}[params["name"]]
        return reply(rid, await run_in_threadpool(call, params.get("arguments") or {}))
    return reply(rid, error={"code": -32601, "message": f"HQ has no {method}"})


def call_run_skill(args: dict) -> dict:
    """Check the stamp, find the skill, check both sides agree, then run it as Run would, started by the agent."""
    from hq.live import start_skill, wait
    from hq.runner import check_inputs
    stamp = args.get("_hq") or {}
    ref = str(args.get("skill") or "")
    agent_name, home, session = stamp.get("agent", ""), stamp.get("domain", ""), stamp.get("session", "")
    if not hmac.compare_digest(str(stamp.get("sig", "")), sign(agent_name, home, session, ref)):
        return text("HQ refused: this call didn't come through HQ's permission hook (start the session from HQ, with an HQ agent)", True)
    domains = {d["name"]: d for d in load_domains()}
    agent = next((a for a in load_agents(domains[home]) if a["name"] == agent_name), None) if home in domains else None
    if agent is None:
        return text(f"HQ refused: there's no agent {agent_name} in {home}", True)
    dom_name, _, skill_name = ref.rpartition("/")
    dom = domains.get(dom_name or home)
    skill = next((k for k in load_skills(dom) if k["name"] == skill_name), None) if dom else None
    if skill is None:
        return text(f"HQ refused: there's no skill {ref}", True)
    if ref not in (agent.get("skills") or []):
        return text(f"HQ refused: {agent_name} can't start {ref}: it isn't in its skills list", True)
    me = agent_name if dom["name"] == home else f"{home}/{agent_name}"
    if me not in [s.get("agent") for s in skill.get("started_by") or [] if isinstance(s, dict)]:
        return text(f"HQ refused: {ref}'s started_by doesn't list {me}", True)
    raw = {k: "" if v is None else str(v) for k, v in (args.get("inputs") or {}).items()}
    values, errors = check_inputs(skill, raw)
    if not errors:
        rid = start_skill(dom, skill, values, started_by=f"agent:{me}", session=session)  # shows in Running while it goes
        _, errors = wait(rid, None, until_gate=True)
    if errors:
        return text("Nothing ran; fix these inputs and try again (ask the person if you need to): " +
                    "; ".join(f"{k}: {v}" for k, v in errors.items()), True)
    from hq.record import get_current, get_run
    r = get_run(rid)
    live = get_current(rid) if r is None else None
    if live and live["state"] == "waiting":
        return text(f"Waiting for the person's OK at {live['step']} (run #{rid}, in Ready for you in HQ). Nothing has happened "
                    "yet and nothing will until they OK it; you don't need to do anything more. Tell them it's waiting for them.")
    if r["outcome"].startswith("denied"):
        return text(f"HQ refused the run: {r['outcome'][8:]} (recorded as run #{rid})", True)
    return text(f"Done (run #{rid}, in {dom['name']}'s History): {r['title']}" + (f"\n\n{r['result']}" if r.get("result") else ""))


def call_ask_agent(args: dict) -> dict:
    """Check the stamp and both lists, then: the session's first ask waits at first-ask (answered at once); after your
    OK the asked agent answers; after your No, no asking this session."""
    from hq.asks import ask_once, first_ask, open_first_ask
    stamp = args.get("_hq") or {}
    ref, question = str(args.get("agent") or ""), str(args.get("question") or "").strip()
    asker_name, home, session = stamp.get("agent", ""), stamp.get("domain", ""), stamp.get("session", "")
    if not hmac.compare_digest(str(stamp.get("sig", "")), sign(asker_name, home, session, f"ask:{ref}")):
        return text("HQ refused: this call didn't come through HQ's permission hook (start the session from HQ, with an HQ agent)", True)
    domains = {d["name"]: d for d in load_domains()}
    asker = next((a for a in load_agents(domains[home]) if a["name"] == asker_name), None) if home in domains else None
    if asker is None:
        return text(f"HQ refused: there's no agent {asker_name} in {home}", True)
    if ref not in (asker.get("agents") or []):
        return text(f"HQ refused: {asker_name} can't ask {ref}: it isn't in its agents list", True)
    dom_name, _, target_name = ref.rpartition("/")
    dom = domains.get(dom_name or home)
    target = next((a for a in load_agents(dom) if a["name"] == target_name), None) if dom else None
    if target is None:
        return text(f"HQ refused: there's no agent {ref}", True)
    me = asker_name if dom["name"] == home else f"{home}/{asker_name}"
    if me not in [s.get("agent") for s in target.get("started_by") or [] if isinstance(s, dict)]:
        return text(f"HQ refused: {ref}'s started_by doesn't list {me}", True)
    if not question:
        return text("Nothing was asked: give the question", True)
    state, rid = first_ask(home, session)
    if state is None:
        rid = open_first_ask(home, asker_name, ref, question, session)
        return text(f"Your first ask in this session needs the person's OK: it waits at first-ask (run #{rid}, in Ready for you "
                    "in HQ). Nothing has been asked yet. Tell them; once they OK it, ask again.")
    if state == "waiting":
        return text(f"Still waiting for the person's OK at first-ask (run #{rid}, in Ready for you in HQ). Nothing has been asked "
                    "yet; ask again once they OK it.")
    if state != "ok":
        return text(f"HQ refused: the person said No to asking other agents in this session (run #{rid})", True)
    answered, said, ask_id = ask_once(home, asker_name, dom, target, question, session)
    if not answered:
        return text(f"HQ refused the ask: {said} (recorded as run #{ask_id})", True)
    return text(f"{target_name} answered (run #{ask_id}, in {dom['name']}'s History):\n\n{said}")


def call_start_workflow(args: dict) -> dict:
    """Check the stamp, both lists, the inputs and after, then start the run (blocked while what it's after is going)."""
    from hq.after import check_after
    from hq.checks import run_checks
    from hq.record import get_current
    from hq.runner import check_inputs
    from hq.workflows import load_workflows, start_workflow
    stamp = args.get("_hq") or {}
    ref = str(args.get("workflow") or "")
    agent_name, home, session = stamp.get("agent", ""), stamp.get("domain", ""), stamp.get("session", "")
    if not hmac.compare_digest(str(stamp.get("sig", "")), sign(agent_name, home, session, f"workflow:{ref}")):
        return text("HQ refused: this call didn't come through HQ's permission hook (start the session from HQ, with an HQ agent)", True)
    domains = {d["name"]: d for d in load_domains()}
    agent = next((a for a in load_agents(domains[home]) if a["name"] == agent_name), None) if home in domains else None
    if agent is None:
        return text(f"HQ refused: there's no agent {agent_name} in {home}", True)
    dom_name, _, wf_name = ref.rpartition("/")
    dom = domains.get(dom_name or home)
    wf = next((w for w in load_workflows(dom) if w["name"] == wf_name), None) if dom else None
    if wf is None:
        return text(f"HQ refused: there's no workflow {ref}", True)
    if ref not in (agent.get("workflows") or []):
        return text(f"HQ refused: {agent_name} can't start {ref}: it isn't in its workflows list", True)
    me = agent_name if dom["name"] == home else f"{home}/{agent_name}"
    if me not in [s.get("agent") for s in wf.get("started_by") or [] if isinstance(s, dict)]:
        return text(f"HQ refused: {ref}'s started_by doesn't list {me}", True)
    broken = [f for f in run_checks() if f["domain"] == dom["name"] and f["part"] == wf_name]
    if broken:
        return text(f"HQ refused: {ref} has a failed check: {broken[0]['what']}", True)
    raw = {k: "" if v is None else str(v) for k, v in (args.get("inputs") or {}).items()}
    values, errors = check_inputs(wf, raw)
    if errors:
        return text("Nothing started; fix these inputs and try again (ask the person if you need to): " +
                    "; ".join(f"{k}: {v}" for k, v in errors.items()), True)
    after, why = check_after(args.get("after") or [])
    if why:
        return text(f"Nothing started: {why}", True)
    parent = step_run(session)
    if parent is not None:  # from a workflow's agent step: only what that step starts, as a child of its run
        from hq.workflows import load_workflows as flows
        p_wf = next((w for w in flows(domains[parent["domain"]]) if w["name"] == parent["what"]), {})
        step = (parent.get("saved") or {}).get("working", {}).get("step")
        if ref not in (((p_wf.get("steps") or {}).get(step) or {}).get("starts") or []):
            return text(f"HQ refused: {parent['what']}'s step {step} doesn't start {ref}", True)
    rid = start_workflow(dom, wf, values, started_by=f"agent:{me}", after=after, todo=str(args.get("list") or "").strip() or None,
                         parent=parent["id"] if parent else None)
    live = get_current(rid) or {}
    on = f" on the to-do list \"{live['todo']['name']}\"" if live.get("todo") else ""
    if live.get("state") == "blocked":
        return text(f"Started run #{rid} ({live['title']}){on}: blocked until " + ", ".join(f"#{a}" for a in after) +
                    (" reach their end" if len(after) > 1 else " reaches its end") + "; then it starts by itself. It shows in HQ's Running.")
    return text(f"Started run #{rid} ({live.get('title', wf_name)}){on}: it's running in the background. It shows in HQ's "
                "Running, and waits in Ready for you when it needs the person.")


def call_try_part(args: dict) -> dict:
    """The tester's tool (step 18b): only from a workflow step marked `tries`, on that run's draft (hq/trial.py)."""
    from hq.domains import load_domains
    from hq.trial import try_part
    from hq.workflows import load_workflows
    stamp = args.get("_hq") or {}
    part = str(args.get("part") or "")
    agent_name, home, session = stamp.get("agent", ""), stamp.get("domain", ""), stamp.get("session", "")
    if not hmac.compare_digest(str(stamp.get("sig", "")), sign(agent_name, home, session, f"try:{part}")):
        return text("HQ refused: this call didn't come through HQ's permission hook", True)
    run = step_run(session)
    dom = next((d for d in load_domains() if run and d["name"] == run["domain"]), None)
    wf = next((w for w in load_workflows(dom) if w["name"] == run["what"]), None) if dom else None
    spec = ((wf or {}).get("steps") or {}).get(run["step"]) if run else None
    if not spec or not spec.get("tries"):
        return text("HQ refused: try_part works only in a workflow step that tries a draft (part-rollout's test step)", True)
    draft = ((run.get("saved") or {}).get("outputs") or {}).get("draft") or ""
    try:
        return text(try_part(draft, part, str(args.get("ask") or ""), args.get("inputs") or {}, args.get("reach") or []))
    except Exception as e:  # the copy couldn't be made or the part couldn't run: the tester sees why
        return text(f"The try couldn't run: {type(e).__name__}: {e}", True)


def step_run(session: str) -> dict | None:
    """The workflow run whose agent step is this session, if the call comes from one (its session is saved as working)."""
    from hq.record import current_runs
    return next((r for r in current_runs() if r["kind"] == "workflow" and session
                 and ((r.get("saved") or {}).get("working") or {}).get("session") == session), None)
