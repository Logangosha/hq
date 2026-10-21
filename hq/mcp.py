"""HQ's own tool server (decisions › Claude Code: run-skill), at http://127.0.0.1:8765/mcp. Every domain's sessions get it.
So far one tool, run_skill: an agent in a session runs one of its skills through HQ, so the run is checked, written
and recorded just like Run on the Skill page.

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


def sign(agent: str, domain: str, session: str, skill: str) -> str:
    return hmac.new(key(), f"{agent}|{domain}|{session}|{skill}".encode(), hashlib.sha256).hexdigest()


RUN_SKILL = {
    "name": "run_skill",
    "description": "Run one of your HQ skills, once. Your access card (at the start of this session) lists the skills you can "
                   "start and their inputs. HQ checks the inputs, runs the skill, writes what it returns and records the run. "
                   "Give the skill by name (another domain's as domain/name) and its inputs by name.",
    "inputSchema": {"type": "object", "required": ["skill", "inputs"], "properties": {
        "skill": {"type": "string", "description": "e.g. add-transaction, or careatc/draft-email"},
        "inputs": {"type": "object", "description": "each input by name, e.g. {\"amount\": 4.5, \"payee\": \"Starbucks\"}"}}},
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
        return reply(rid, {"tools": [RUN_SKILL]})
    if method == "tools/call" and params.get("name") == "run_skill":
        from starlette.concurrency import run_in_threadpool
        return reply(rid, await run_in_threadpool(call_run_skill, params.get("arguments") or {}))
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
        rid = start_skill(dom, skill, values, started_by=f"agent:{me}")  # shows in Running while it goes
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
