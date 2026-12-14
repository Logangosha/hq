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

from hq.record import add_current, current_runs, end_current, get_current, get_run, reserve_id, runs_for, update_current, write_run


def first_ask(home: str, session: str) -> tuple[str | None, int | None]:
    """Where this session stands at first-ask: (None | "waiting" | "ok" | "no", the run that says so). A send to
    builder (12c-7) has its own card each time and never counts here."""
    for r in current_runs(home):
        s = r.get("saved") or {}
        if r["kind"] == "ask" and r["state"] == "waiting" and s.get("session") == session and not s.get("send") and not s.get("read"):
            return "waiting", r["id"]
    for r in runs_for(home):  # newest first
        if r["kind"] == "gate" and r["what"] == "first-ask":
            inp = json.loads(r["input"]) if isinstance(r["input"], str) else r["input"] or {}
            if inp.get("session") == session and not inp.get("send") and not inp.get("read"):  # a read (hq/readchat.py) has its own
                return r["outcome"], r["id"]
    return None, None


def changes_parts(agent: dict) -> bool:
    """An agent that changes HQ's parts (builder): asking it is sending it a change to make (12c-7)."""
    return "change-part" in (agent.get("skills") or []) or "part-rollout" in (agent.get("workflows") or [])


def send_state(home: str, session: str, target: str) -> tuple[str | None, int | None]:
    """A send to builder (12c-7, owner 2026-11-17): every one needs its own Send it on a card, whatever the chat's
    asking mode. (None: not asked yet | "waiting" | "ok" | "no", the run that says so); an answer covers one send."""
    for r in current_runs(home):
        s = r.get("saved") or {}
        if r["kind"] == "ask" and r["state"] == "waiting" and s.get("session") == session and s.get("send"):
            return "waiting", r["id"]
    used = set((_chat_asks().get(session) or {}).get("sent") or [])
    for r in runs_for(home):  # newest first
        if r["kind"] == "gate" and r["what"] == "first-ask":
            inp = json.loads(r["input"]) if isinstance(r["input"], str) else r["input"] or {}
            if inp.get("session") == session and inp.get("send") and inp.get("who it asks") == target:
                return (None, None) if r["id"] in used else (r["outcome"], r["id"])
    return None, None


def use_send(session: str, rid: int) -> None:
    """Your Send it (or No) covered this one send."""
    every = _chat_asks()
    mine = every.get(session) or {}
    mine["sent"] = sorted(set(mine.get("sent") or []) | {rid})
    every[session] = mine
    CHAT_ASKS.parent.mkdir(exist_ok=True)
    CHAT_ASKS.write_text(json.dumps(every), encoding="utf-8")


def open_first_ask(home: str, asker: str, target: str, question: str, session: str, send: bool = False) -> int:
    """The session's first ask: it waits in Ready for you (the asker's domain) until you choose. send: a change sent
    to builder, its own card (12c-7)."""
    rid, now = reserve_id(), time.time()
    show = {"who asks": f"{asker} ({home}), in one of your sessions", "who it asks": target, "the question": question}
    name = target.rpartition('/')[2]
    add_current(id=rid, domain=home, kind="ask", what=asker,
                title=f"{asker} wants to send this to {name}" if send else f"{asker} asks {name}",
                started_by=f"agent:{asker}", input={"question": question}, state="waiting", started=now, step="first-ask",
                saved={"since": now, "rule": "first-ask", "session": session, "target": target, "show": show,
                       **({"send": True} if send else {})})
    return rid


HELD = Path(__file__).resolve().parent.parent / "data" / "first-ask-held.json"  # a first ask waiting for your answer (19b)
CHAT_ASKS = HELD.with_name("chat-asks.json")  # 22h: each chat's asking mode, and the answers its asks have used
MODES = ("every", "once", "auto")  # Permissions (step 12, owner 2026-12-13): Ask every time · Ask once · Auto (was Don't ask me, "never")
AUTO_NOTE = ("HQ: this chat is on Auto: the person has given you their Yes for this chat's work, so don't wait for cards. "
             "You're still working together: ask when something isn't clear, check in on choices that are theirs, and say "
             "in a few words what you did.")  # owner, 2026-12-13: *not do whatever you want … we are still working together*


def _chat_asks() -> dict:
    try:
        return json.loads(CHAT_ASKS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def chat_mode(session: str) -> str | None:
    """A chat's asking mode (22h); None: not a chat in HQ (a terminal session asks you its own way, 19b)."""
    mode = (_chat_asks().get(session) or {}).get("mode")
    return "auto" if mode == "never" else mode  # a chat on Don't ask me is on Auto (step 12)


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
    if saved.get("read"):  # one chat reads another (owner, 2026-11-18): its own card each time
        title = (f"You chose Yes: {r['what']} reads chats here for the rest of this chat" if choice == "ok" and saved.get("scope") == "once" else
                 f"You chose Yes: {r['what']} reads the chat {saved['target']} once" if choice == "ok" else
                 f"You chose No: {r['what']} doesn't read the chat {saved['target']}{said}")
    elif saved.get("send"):
        title = (f"You chose Send it: {r['what']} sends this to {target}" if choice == "ok" else
                 f"You chose No: {r['what']} doesn't send this to {target}{said}")
    else:
        title = (f"You chose OK: {r['what']} may ask {target} this session" if choice == "ok" else
                 f"You chose No: {r['what']} may not ask other agents this session{said}")
    end_current(rid)
    write_run(id=rid, domain=r["domain"], kind="gate", what="first-ask", title=title[:90], started_by=r["started_by"],
              input={"session": saved["session"], **saved.get("show", {}), **({"send": True} if saved.get("send") else {}),
                     **({"read": saved["read"]} if saved.get("read") else {}), **({"scope": saved["scope"]} if saved.get("scope") else {})}, did=[{"decided": choice, "by": "you", "comment": comment}],
              outcome=choice, state="done", started=saved.get("since") or r["started"])
    return True


RUNNING: dict[tuple, dict] = {}  # asks running now, by (session, domain, agent, question)
RUNNING_LOCK = threading.Lock()


def root_chat(session: str) -> str:
    """The chat you're in (3c-2): an asked agent's session (builder, asked by advisor) leads back to the chat that
    asked it, so terminal's card for it shows where you are."""
    from hq.record import current_runs
    for _ in range(5):
        up = next(((r.get("saved") or {}).get("asked_in") for r in current_runs() if r["kind"] == "ask"
                   and (r.get("saved") or {}).get("own") == session and (r.get("saved") or {}).get("asked_in")), None)
        if not up:
            break
        session = up
    return session


def asked_session(session: str) -> bool:
    """Whether this session is an asked agent's, not a chat of yours."""
    return root_chat(session) != session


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
        job["result"] = ask_once(home, asker, dom, agent, question, session, job)
        return job["result"]
    except Exception as e:
        job["result"] = (False, f"{agent['name']} didn't answer ({type(e).__name__})", 0)
        raise
    finally:
        job["done"].set()
        with RUNNING_LOCK:
            RUNNING.pop(key, None)


STOPPED_WHY = ("the person pressed Stop on it in the chat, so nothing more comes from it. Say so in one short line and go "
               "on; don't ask again unless they ask")


def stop_ask(session: str, dom: str, agent: str, question: str) -> bool:
    """Stop on its step in the chat (owner, 2026-11-22): the asked agent's process ends now and the ask is recorded as
    stopped by you. False if no such ask is running."""
    with RUNNING_LOCK:
        job = RUNNING.get((session, dom, agent, question))
    if job is None:
        return False
    job["stopped"] = True
    p = job.get("proc")
    if p is not None:
        try:
            p.kill()
        except OSError:
            pass
    return True


ASK_RULES = """Another HQ agent, {asker}, asks you the question below. Answer it once, on your own: no one will answer
questions. Read what you need with what your HQ access card allows, and run your own skills with HQ's run_skill when the
question needs one (a run waiting in Ready for you: say so in your answer). Save or log only when the question passes on the
person's own words asking for it (*log $5 cash…*, *save this*). Don't ask agents or write files.
Reply with JSON only, no other text:
{{"summary": "<one plain sentence: what you answered>", "answer": "<your answer to {asker}, in plain words>"}}"""


TERMINAL_ASKED = ("Don't ask agents. A command or a file change the question needs: make its card now, in this answer (call the "
                  "command or write for one, run_steps for several, propose_job for a job: the plan and its folders): saying what you'd put on a card shows the person nothing. "
                  "HQ shows the card in their chat; then answer in one line and stop.")
PC_RULE = ("\nOne exception (3c-2): when the work needs a command or a file on this PC (outside HQ's definitions, like a connector "
           "file), ask terminal on your agents list with ask_agent; its card shows in the person's chat for their Run it. Ask "
           "it for what your work needs, nothing else.")


def paused_ask(session: str, dom: str, agent: str, question: str) -> dict | None:
    """An ask of this session's, to this agent with this question, paused at its token limit (owner, 2026-11-13)."""
    for r in current_runs(dom):
        s = r.get("saved") or {}
        if (r["kind"] == "ask" and r["state"] == "paused" and r.get("step") == "over-budget" and s.get("asked_in") == session
                and r["what"] == agent and (r.get("input") or {}).get("question") == question):
            return r
    return None


def paused_state(rid: int) -> dict | None:
    """The over-budget card in the chat: what the paused ask used, and your choice ("waiting": not chosen yet)."""
    live = get_current(rid)
    if live is not None and live["kind"] == "ask":
        s = live.get("saved") or {}
        if live.get("step") == "over-budget":
            return {"state": s.get("choice") or "waiting", "agent": live["what"], "used": s.get("used"), "limit": s.get("limit")}
        return {"state": "going", "agent": live["what"]}  # you chose; it's working again
    r = get_run(rid)
    if r is None or r["kind"] != "ask":
        return None
    step = next((d for d in reversed(r.get("did") or []) if d.get("over_budget")), {})
    return {"state": step.get("over_budget") or "done", "agent": r["what"], "used": step.get("at"), "limit": step.get("limit")}


def decide_paused(rid: int, choice: str) -> bool:
    """Keep going or Stop on the card. False if it isn't paused any more, or you already chose."""
    live = get_current(rid)
    s = (live or {}).get("saved") or {}
    if live is None or live.get("step") != "over-budget" or live["state"] != "paused" or s.get("choice"):
        return False
    update_current(rid, saved=s | {"choice": choice, "chosen": time.time()})
    return True


USAGE = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")


def watch(lines, limit: int | None, stop) -> tuple[dict | None, int, bool]:
    """Read an agent's stream as it works (owner, 2026-11-13: a budget checked only at the end can't stop the spending).
    Returns (its result, tokens used, paused). Each model call counts once (by its message ID). Past the limit it's
    stopped at once: paused, no result. One that finished keeps its answer, even if its last call took it past the
    limit: nothing done is thrown away."""
    seen, result = {}, None
    for line in lines:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "result":
            result = ev
            break
        m = ev.get("message") or {}
        if ev.get("type") == "assistant" and m.get("id") and m.get("usage"):
            seen[m["id"]] = sum(m["usage"].get(k) or 0 for k in USAGE)
            if limit is not None and sum(seen.values()) > limit:
                stop()
                return None, sum(seen.values()), True
    used = sum(seen.values())
    if result is not None:
        used = max(used, sum((result.get("usage") or {}).get(k) or 0 for k in USAGE))
    return result, used, False


def run_stream(cmd: list, prompt: str, timeout: int, limit: int | None, job: dict | None = None, **kw) -> tuple[dict | None, int, bool, str]:
    """Run the agent with stream-json, watching its tokens: (result, used, paused, what it said on stderr)."""
    import subprocess
    from hq.runner import NO_WINDOW
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         encoding="utf-8", creationflags=NO_WINDOW, **kw)
    if job is not None:  # Stop in the chat ends this process (stop_ask)
        job["proc"] = p
        if job.get("stopped"):
            p.kill()
    timer, err = threading.Timer(timeout, p.kill), []
    timer.start()
    threading.Thread(target=lambda: err.append(p.stderr.read()), daemon=True).start()
    try:
        p.stdin.write(prompt)
        p.stdin.close()
        result, used, paused = watch(p.stdout, limit, p.kill)
        if not paused and result is None and not timer.is_alive():
            raise TimeoutError()
    finally:
        timer.cancel()
        try:
            p.wait(timeout=10)
        except Exception:
            p.kill()
    return result, used, paused, "".join(err)


GO_ON = "Go on with the question from where you stopped. Reply in the same JSON as before."
STOP_NOW = ("Stop searching now and use no more tools. Answer with what you have found so far, and say plainly what you "
            "didn't get to. Reply in the same JSON as before.")


def ask_once(home: str, asker: str, dom: dict, agent: dict, question: str, session: str, job: dict | None = None) -> tuple[bool | None, str, int]:
    """Run the asked agent on the question. Returns (answered, the answer or why not, the run's ID); answered None: it
    paused at its token limit and waits for your Keep going or Stop on the chat's card (owner, 2026-11-13). Asked again
    after you chose, it picks up its same session: Keep going gives it its budget again, Stop has it answer with what it
    found so far, using no more tools. It shows in Running in its own domain while it works."""
    from hq.access import ASK_WAIT, agent_env, agent_flags, ask_tools, asks_pc, card, card_note
    from hq.runner import parse_tokens
    name, me = agent["name"], f"{home}/{asker}" if home != dom["name"] else asker
    budget = parse_tokens((agent.get("budget") or {}).get("tokens"))
    live = paused_ask(session, dom["name"], name, question)
    if live is not None:
        rid, s = live["id"], live.get("saved") or {}
        if not s.get("choice"):
            return None, (f"{name} is still paused at its limit (run #{rid}): the person hasn't picked Keep going or Stop on "
                          "the card yet. Say so in one short line; ask again once they pick."), rid
        own, used, started, stop = s["own"], s["used"], live["started"], s["choice"] == "stop"
        limit = None if stop or budget is None else used + budget
        prompt, resume = (STOP_NOW if stop else GO_ON), ["--resume", own]
        did = (s.get("did") or []) + [{"over_budget": s["choice"], "by": "you", "at": s["used"], "limit": s["limit"]}]
        update_current(rid, state="running", step=None, saved=None)
    else:
        rid, started, used, did, limit, stop = reserve_id(), time.time(), 0, [], budget, False
        own = str(uuid.uuid4())
        add_current(id=rid, domain=dom["name"], kind="ask", what=name, title=f"{name} · asked by {asker}", started_by=f"agent:{me}",
                    input={"question": question}, state="running", started=started,
                    saved={"asked_in": session, "own": own})  # 3c-2: whose chat this ask came from (root_chat)
        mine = card(dom, agent)
        rules = ASK_RULES.format(asker=asker)
        if mine.get("pc"):  # terminal asked (owner's try, 2026-11-28: told "don't write files", it only said what it would put on a card)
            rules = rules.replace("Don't ask agents or write files.", TERMINAL_ASKED)
        prompt, resume = f"{question}\n\n{rules}" + (PC_RULE if asks_pc(mine) else ""), ["--session-id", own]
    record = dict(id=rid, domain=dom["name"], kind="ask", what=name, started_by=f"agent:{me}", input={"question": question},
                  started=started)
    cost, keep = None, False

    def refuse(why: str):
        write_run(**record, title=f"{asker} asked {name}: not answered", did=did, outcome=f"denied: {why}", state="stopped", cost=cost)
        return False, why, rid

    try:
        c = card(dom, agent)
        cmd = ["claude", "-p", "--agent", name, *resume, "--output-format", "stream-json", "--verbose", *ask_tools(c), *agent_flags(),
               "--append-system-prompt", card_note(c)]  # the card in its instructions, not the hook's note (cut past 10,000)
        if agent.get("model"):
            cmd += ["--model", str(agent["model"])]
        if stop:
            cmd += ["--max-turns", "1"]
        try:
            res, more, paused, err = run_stream(cmd, prompt, ASK_WAIT, None if limit is None else limit - used,
                                                cwd=dom["folder"], env=agent_env(c) | {"HQ_CARD_IN_PROMPT": "1", "HQ_ASKED_IN": root_chat(session)}, job=job)  # 3c-2: terminal's cards show in your chat
        except FileNotFoundError:
            return refuse("Claude Code isn't installed on this PC (no claude command)")
        except Exception as e:  # a timeout, or anything else: never leave it in Running
            return refuse(STOPPED_WHY if (job or {}).get("stopped") else f"{name} didn't answer ({type(e).__name__})")
        if (job or {}).get("stopped"):  # you pressed Stop on its step: whatever it had is dropped
            return refuse(STOPPED_WHY)
        used += more
        cost = {"tokens": used, "budget": budget, "model": agent.get("model")}
        if paused:
            keep = True
            update_current(rid, state="paused", step="over-budget", saved={"asked_in": session, "own": own, "used": used,
                                                                            "limit": limit, "did": did})
            return None, (f"{name} paused at its limit (run #{rid}): it used {used:,} tokens of {limit:,} and hasn't answered "
                          "yet. A card in this chat asks the person: Keep going or Stop (Stop: it answers with what it found "
                          "so far). Say in one short line that it needs their pick on the card; once they pick, ask again "
                          "with the same question."), rid
        if res is None:
            return refuse(f"Claude Code didn't reply: {err.strip()[:200]}")
        text = (res.get("result") or "").strip()
        if not text and stop:
            text = f"{name} stopped before it wrote anything down."
        try:
            reply = json.loads(text[text.index("{"):text.rindex("}") + 1])
        except ValueError:
            reply = {"answer": text}
        answer = str(reply.get("answer") or text or "(no answer)")
        summary = str(reply.get("summary") or answer.splitlines()[0])
        if stop:
            answer = f"(The person stopped it at its limit: this is what it found so far.)\n\n{answer}"
        write_run(**record, title=f"{asker} asked: {question}"[:90], did=did + [{"session": own, "asked_in": session}],
                  outcome="done", state="done", cost=cost, result=f"## Summary\n{summary}\n\n## Answer\n{answer}\n")
        return True, answer, rid
    finally:
        if not keep:
            end_current(rid)
