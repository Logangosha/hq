"""Agent asks agent (P9, step 14c). An agent in a session asks another agent on its `agents` list with HQ's ask_agent
tool (hq/mcp.py). The first ask in a session shows you one Yes/No question in the session's own terminal (23b slice 19b; HQ's
hook sends the agent to ask it and reads your answer); a first ask without that answer waits at HQ's first-ask rule gate in Ready for you, and the tool answers at once, so the
session never hangs on you. Your OK lets that session ask agents on its list from then on without asking
you again; No means no asking in that session.

An ask runs the asked agent once, headless, in its own domain's folder with only the tools its access card can use
(like a workflow agent step), within its own token budget. It may run its own skills through HQ's run_skill (23b slice 21:
general hands money work to the adviser), each recorded as started by it; a review still waits in Ready for you. It can't
ask on. The ask is recorded in the asked agent's domain (started by the asker), with the question and the answer."""
import json
import re
import threading
import time
import uuid
from pathlib import Path

from hq.record import add_current, current_runs, end_current, get_current, reserve_id, runs_for, write_run


def first_ask(home: str, session: str) -> tuple[str | None, int | None]:
    """Where this session stands at first-ask: (None | "waiting" | "ok" | "no", the run that says so)."""
    for r in current_runs(home):
        if r["kind"] == "ask" and r["state"] == "waiting" and (r.get("saved") or {}).get("session") == session:
            return "waiting", r["id"]
    for r in runs_for(home):  # newest first
        if r["kind"] == "gate" and r["what"] == "first-ask":
            inp = json.loads(r["input"]) if isinstance(r["input"], str) else r["input"] or {}
            if inp.get("session") == session:
                return r["outcome"], r["id"]
    return None, None


def open_first_ask(home: str, asker: str, target: str, question: str, session: str) -> int:
    """The session's first ask: it waits in Ready for you (the asker's domain) until you choose."""
    rid, now = reserve_id(), time.time()
    show = {"who asks": f"{asker} ({home}), in one of your sessions", "who it asks": target, "the question": question}
    add_current(id=rid, domain=home, kind="ask", what=asker, title=f"{asker} asks {target.rpartition('/')[2]}",
                started_by=f"agent:{asker}", input={"question": question}, state="waiting", started=now, step="first-ask",
                saved={"since": now, "rule": "first-ask", "session": session, "target": target, "show": show})
    return rid


HELD = Path(__file__).resolve().parent.parent / "data" / "first-ask-held.json"  # a first ask waiting for your answer (19b)
CHAT_ASKS = HELD.with_name("chat-asks.json")  # 22h: each chat's asking mode, and the answers its asks have used
MODES = ("never", "once", "every")  # Don't ask me · Ask me once · Ask me every time


def _chat_asks() -> dict:
    try:
        return json.loads(CHAT_ASKS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def chat_mode(session: str) -> str | None:
    """A chat's asking mode (22h); None: not a chat in HQ (a terminal session asks you its own way, 19b)."""
    return (_chat_asks().get(session) or {}).get("mode")


def set_chat_mode(session: str, mode: str) -> None:
    every = _chat_asks()
    every[session] = (every.get(session) or {"used": []}) | {"mode": mode}
    CHAT_ASKS.parent.mkdir(exist_ok=True)
    CHAT_ASKS.write_text(json.dumps(every), encoding="utf-8")


MODELS = ("opus", "sonnet", "haiku")  # the Model dropdown under a chat's box (22i)


def chat_model(session: str) -> str | None:
    """The model you picked for a chat; None: the agent's own."""
    return (_chat_asks().get(session) or {}).get("model")


def set_chat_model(session: str, model: str) -> None:
    every = _chat_asks()
    every[session] = (every.get(session) or {"mode": "once", "used": []}) | {"model": model}
    CHAT_ASKS.parent.mkdir(exist_ok=True)
    CHAT_ASKS.write_text(json.dumps(every), encoding="utf-8")


def use_answer(session: str, rid: int) -> bool:
    """On Ask me every time, each of your answers covers one ask: True the first time this one is used."""
    every = _chat_asks()
    mine = every.get(session) or {"mode": "every", "used": []}
    if rid in mine["used"]:
        return False
    mine["used"].append(rid)
    every[session] = mine
    CHAT_ASKS.write_text(json.dumps(every), encoding="utf-8")
    return True


def permission_question(asker: str, ref: str) -> str:
    """The one question the session shows you at its first ask (AskUserQuestion, options Yes and No)."""
    return f"Do you give {asker} permission to ask {ref.rpartition('/')[2]}?"


def hold_first_ask(session: str, ref: str, question: str) -> None:
    """The hook, sending the agent to ask you: keep what it wanted to ask, for the record of your answer."""
    try:
        held = json.loads(HELD.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        held = {}
    held = {k: v for k, v in held.items() if time.time() - v.get("at", 0) < 86400} | {
        session: {"ref": ref, "question": question, "at": time.time()}}
    HELD.parent.mkdir(exist_ok=True)
    HELD.write_text(json.dumps(held), encoding="utf-8")


def held_first_ask(session: str) -> dict:
    try:
        return json.loads(HELD.read_text(encoding="utf-8")).get(session) or {}
    except (OSError, ValueError):
        return {}


def answers_in(tool_input: dict, response) -> dict:
    """What you picked in an AskUserQuestion, by question. Claude Code writes it, never the agent."""
    got = {}
    src = response.get("answers") if isinstance(response, dict) else None  # what you picked; never the agent's input
    if isinstance(src, dict):
        got |= {str(k): str(v) for k, v in src.items()}
    text = response if isinstance(response, str) else json.dumps(response)
    for q, a in re.findall(r'"([^"]+\?)"\s*=\s*"([^"]*)"', text or ""):
        got.setdefault(q, a)
    return got


def ok_in_session(home: str, asker: str, target: str, question: str, session: str, choice: str = "ok") -> int:
    """Your answer to the first ask, given in the session's terminal (23b slice 19b): recorded at first-ask."""
    rid, now = reserve_id(), time.time()
    show = {"who asks": f"{asker} ({home}), in one of your sessions", "who it asks": target, "the question": question}
    write_run(id=rid, domain=home, kind="gate", what="first-ask",
              title=(f"You chose OK, in the session: {asker} may ask {target.rpartition('/')[2]} this session" if choice == "ok"
                     else f"You chose No, in the session: {asker} may not ask other agents this session")[:90],
              started_by=f"agent:{asker}", input={"session": session, **show},
              did=[{"decided": choice, "by": "you", "comment": "in the session"}], outcome=choice, state="done", started=now)
    return rid


def decide_first_ask(rid: int, choice: str, comment: str) -> bool:
    """Your choice at first-ask, recorded under the waiting run's ID. False if it isn't waiting any more."""
    r = get_current(rid)
    if r is None or r["kind"] != "ask" or r["state"] != "waiting":
        return False
    saved = r.get("saved") or {}
    target = saved["target"].rpartition("/")[2]
    said = f" ({comment})" if comment else ""
    title = (f"You chose OK: {r['what']} may ask {target} this session" if choice == "ok" else
             f"You chose No: {r['what']} may not ask other agents this session{said}")
    end_current(rid)
    write_run(id=rid, domain=r["domain"], kind="gate", what="first-ask", title=title[:90], started_by=r["started_by"],
              input={"session": saved["session"], **saved.get("show", {})}, did=[{"decided": choice, "by": "you", "comment": comment}],
              outcome=choice, state="done", started=saved.get("since") or r["started"])
    return True


RUNNING: dict[tuple, dict] = {}  # asks running now, by (session, domain, agent, question)
RUNNING_LOCK = threading.Lock()


def ask_shared(home: str, asker: str, dom: dict, agent: dict, question: str, session: str) -> tuple[bool, str, int]:
    """ask_once, but the same ask repeated while it runs (a session that gave up waiting and asked again) waits for the
    first one and gets its answer, so the asked agent's work happens once (23b slice 21)."""
    key = (session, dom["name"], agent["name"], question)
    with RUNNING_LOCK:
        job, mine = RUNNING.get(key), False
        if job is None:
            job, mine = {"done": threading.Event()}, True
            RUNNING[key] = job
    if not mine:
        job["done"].wait()
        return job["result"]
    try:
        job["result"] = ask_once(home, asker, dom, agent, question, session)
        return job["result"]
    except Exception as e:
        job["result"] = (False, f"{agent['name']} didn't answer ({type(e).__name__})", 0)
        raise
    finally:
        job["done"].set()
        with RUNNING_LOCK:
            RUNNING.pop(key, None)


ASK_RULES = """Another HQ agent, {asker}, asks you the question below. Answer it once, on your own: no one will answer
questions. Read what you need with what your HQ access card allows, and run your own skills with HQ's run_skill when the
question needs one (a run waiting in Ready for you: say so in your answer). Save or log only when the question passes on the
person's own words asking for it (*log $5 cash…*, *save this*). Don't ask agents or write files.
Reply with JSON only, no other text:
{{"summary": "<one plain sentence: what you answered>", "answer": "<your answer to {asker}, in plain words>"}}"""


def ask_once(home: str, asker: str, dom: dict, agent: dict, question: str, session: str) -> tuple[bool, str, int]:
    """Run the asked agent once on the question. Returns (answered, the answer or why not, the run's ID).
    It shows in Running in its own domain while it works."""
    from hq.access import agent_env, agent_flags, ask_tools, card
    from hq.runner import clean_env, parse_tokens, run_proc
    name, me = agent["name"], f"{home}/{asker}" if home != dom["name"] else asker
    rid, started = reserve_id(), time.time()
    add_current(id=rid, domain=dom["name"], kind="ask", what=name, title=f"{name} · asked by {asker}", started_by=f"agent:{me}",
                input={"question": question}, state="running", started=started)
    record = dict(id=rid, domain=dom["name"], kind="ask", what=name, started_by=f"agent:{me}", input={"question": question},
                  started=started)
    budget = parse_tokens((agent.get("budget") or {}).get("tokens"))
    cost = None

    def refuse(why: str):
        write_run(**record, title=f"{asker} asked {name}: not answered", did=[], outcome=f"denied: {why}", state="stopped", cost=cost)
        return False, why, rid

    try:
        own = str(uuid.uuid4())
        c = card(dom, agent)
        cmd = ["claude", "-p", "--agent", name, "--session-id", own, "--output-format", "json", *ask_tools(c), *agent_flags()]
        if agent.get("model"):
            cmd += ["--model", str(agent["model"])]
        prompt = f"{question}\n\n{ASK_RULES.format(asker=asker)}"
        try:
            out = run_proc(cmd, prompt, 600, cwd=dom["folder"], env=agent_env(c))
        except FileNotFoundError:
            return refuse("Claude Code isn't installed on this PC (no claude command)")
        except Exception as e:  # a timeout, or anything else: never leave it in Running
            return refuse(f"{name} didn't answer ({type(e).__name__})")
        try:
            res = json.loads(out.stdout)
        except json.JSONDecodeError:
            return refuse(f"Claude Code didn't reply: {(out.stderr or out.stdout).strip()[:200]}")
        u = res.get("usage") or {}
        used = sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"))
        cost = {"tokens": used, "budget": budget, "model": agent.get("model")}
        if budget is not None and used > budget:
            return refuse(f"{name} used {used:,} tokens answering, over its {agent['budget']['tokens']} budget; the answer was held back")
        text = (res.get("result") or "").strip()
        try:
            reply = json.loads(text[text.index("{"):text.rindex("}") + 1])
        except ValueError:
            reply = {"answer": text}
        answer = str(reply.get("answer") or text or "(no answer)")
        summary = str(reply.get("summary") or answer.splitlines()[0])
        write_run(**record, title=f"{asker} asked: {question}"[:90], did=[{"session": own, "asked_in": session}], outcome="done",
                  state="done", cost=cost, result=f"## Summary\n{summary}\n\n## Answer\n{answer}\n")
        return True, answer, rid
    finally:
        end_current(rid)
