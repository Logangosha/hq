"""Workflows (decisions › Workflow, Runner). A workflow file lives in its domain's workflows/ folder. The runner moves a
run from step to step along its paths in the background, saves where it is after every step, and obeys Pause, Resume
and Stop (Runner › Human controls). Each step's skill or agent run is recorded as a child of the workflow run.

A skill step runs like Run (its inputs are the step's input). An agent step runs the agent once, headless, in its own
domain's folder, with only the tools its access card can use, and the permission hook still checks every call; it
replies with an outcome and the step's outputs.
A gate step (step 14a) waits in Ready for you until you choose: the run sits in Running's table as "waiting", the
gate's page is its run page, and your choice and comment are recorded as a child run.
A run past its budget (the workflow's, or an agent step's own) waits the same way at HQ's over-budget rule gate
(step 14c): Stop ends it; Extend raises that limit by the amount you write and the run goes on.
A step that fails (refused, no path for its outcome, too many loops, an error) doesn't end the run (step 15a): it waits
in Ready for you on a Stopped page until you Try again (the step you send it back to runs again, with your comment) or
Stop run."""
import json
import threading
import time
import uuid
from collections import Counter

from hq.domains import front_matter, load_domains
from hq.live import first_value
from hq.parts import load_agents, load_skills
from hq.record import add_current, end_current, get_current, get_run, reserve_id, update_current, write_run
from hq.runner import Ctl, Refused, StoppedRun, check_inputs, clean_env, parse_tokens, run_proc, run_skill

RUNS: dict[int, Ctl] = {}  # the controls of every workflow run that's going


def load_workflows(domain: dict) -> list[dict]:
    """Every workflow domain.md lists, from workflows/<name>.md."""
    listed = front_matter(domain["folder"] / "domain.md").get("workflows") or []
    out = []
    for name in listed:
        info = front_matter(domain["folder"] / "workflows" / f"{name}.md")
        if info:
            out.append(info | {"name": name})
    return out


def load_gate(domain: dict, name: str) -> dict | None:
    """A gate the domain lists, from gates/<name>.md."""
    if name not in (front_matter(domain["folder"] / "domain.md").get("gates") or []):
        return None
    info = front_matter(domain["folder"] / "gates" / f"{name}.md")
    return info | {"name": name} if info else None


def sections_of(result: str | None) -> dict:
    """A result's `## Heading` sections, by lower-case heading."""
    out, cur = {}, None
    for line in (result or "").splitlines():
        if line.startswith("## "):
            cur = line[3:].strip().lower()
            out[cur] = []
        elif cur is not None:
            out[cur].append(line)
    return {k: "\n".join(v).strip() for k, v in out.items()}


def doer(spec: dict) -> tuple[str, str]:
    """A step's kind (agent · skill · gate) and who does it."""
    kind = next((k for k in ("agent", "skill", "gate") if k in (spec or {})), "?")
    return kind, str((spec or {}).get(kind, ""))


class Stop(Exception):
    """A step can't go on: the run waits for you on a Stopped page, with this reason."""


class Ended(Exception):
    """You ended the run (Stop at over-budget, Stop run on a Stopped page): it ends stopped, with this reason."""


def start_workflow(domain: dict, wf: dict, values: dict, started_by: str = "human") -> int:
    rid = reserve_id()
    lead = first_value(values)
    first = next(iter(wf.get("steps") or {}), None)
    add_current(id=rid, domain=domain["name"], kind="workflow", what=wf["name"],
                title=f"{wf['name']} · {lead}" if lead else wf["name"], started_by=started_by, input=values,
                state="running", started=time.time(), step=first)
    ctl = Ctl()
    ctl.resume = threading.Event()
    ctl.decided = threading.Event()  # a gate step waits on it; decide() or Stop sets it
    ctl.decision = None
    RUNS[rid] = ctl
    threading.Thread(target=drive, args=(rid, domain, wf, values, started_by, ctl), daemon=True).start()
    return rid


def pause(rid: int) -> None:
    """The current step finishes, then the run holds."""
    if rid in RUNS:
        RUNS[rid].pause = True
        RUNS[rid].resume.clear()
        update_current(rid, state="pausing")  # shows at once; it becomes paused when the working step is done


def resume(rid: int) -> None:
    if rid in RUNS:
        RUNS[rid].pause = False
        update_current(rid, state="running")
        RUNS[rid].resume.set()


def stop(rid: int) -> None:
    """Ends it now: the current step is cut off and writes nothing; a waiting gate is cancelled."""
    if rid in RUNS:
        RUNS[rid].stop()
        RUNS[rid].resume.set()
        RUNS[rid].decided.set()


def decide(rid: int, choice: str, comment: str, to: str | None = None) -> bool:
    """Your choice at the gate or Stopped page the run waits at (to: the step Try again sends it back to).
    False if it isn't waiting any more."""
    ctl = RUNS.get(rid)
    if ctl is None or ctl.decided.is_set():
        return False
    ctl.decision, ctl.to = (choice, comment), to
    ctl.decided.set()
    return True


def drive(rid: int, domain: dict, wf: dict, values: dict, started_by: str, ctl: Ctl) -> None:
    steps, paths = wf.get("steps") or {}, wf.get("paths") or {}
    budget = parse_tokens((wf.get("budget") or {}).get("tokens"))
    loops = int((wf.get("budget") or {}).get("loops", 0) or 0)
    outputs, taken, visits, tokens = dict(values), [], Counter(), 0
    extra = Counter()  # tokens you added at over-budget to an agent's own per-step limit, by agent
    started = time.time()
    step, result = next(iter(steps), "end"), None
    chosen = False  # reached by your choice at a gate: a loop back you chose doesn't count against the loop limit

    def finish(state: str, why: str | None = None):
        name = wf["name"]
        lead = first_value(values)
        write_run(id=rid, domain=domain["name"], kind="workflow", what=name, title=f"{name} · {lead}" if lead else name,
                  started_by=started_by, input=values, did=taken, outcome=f"denied: {why}" if why else "done",
                  state=state, started=started, cost={"tokens": tokens, "budget": budget, "model": "all steps"}, result=result)

    try:
        while step != "end":
            if ctl.pause and not ctl.stopped:
                update_current(rid, state="paused", step=step)
                ctl.resume.wait()
            if ctl.stopped:
                raise StoppedRun()
            mark = len(taken)
            try:
                visits[step] += 0 if chosen else 1
                if visits[step] > 1 + loops:
                    raise Stop(f"{step} came round more than its {loops} allowed loop{'s' if loops != 1 else ''}")
                update_current(rid, state="pausing" if ctl.pause else "running", step=step)
                spec = steps[step] or {}
                kind, who = doer(spec)
                ins = {n: outputs.get(n) for n in spec.get("input") or []}
                if kind == "agent" and chosen and outputs.get("comment") and "comment" not in ins:
                    ins["comment"] = outputs["comment"]  # sent back to it with your comment
                if kind == "skill":
                    child, outcome, outs, used = skill_step(domain, wf, step, who, ins, spec.get("output") or [], rid, ctl)
                elif kind == "gate":
                    child, outcome, outs, used = gate_step(domain, wf, step, who, ins, rid, ctl)
                elif kind == "agent":
                    child, outcome, outs, used = agent_step(domain, wf, step, who, ins, spec.get("output") or [],
                                                            list((paths.get(step) or {}).keys()), rid, ctl)
                else:
                    raise Stop(f"{step} has no doer HQ knows")
                tokens += used
                outputs.update(outs)
                r = get_run(child)
                result = r.get("result") if r and r.get("result") and kind != "gate" else result
                nxt = (paths.get(step) or {}).get(outcome)
                taken.append({"step": step, "kind": kind, "who": who, "outcome": outcome, "next": nxt, "run": child})
                saved = {"outputs": outputs, "taken": taken, "tokens": tokens, "limit": budget}
                update_current(rid, saved=saved)
                mine = (r or {}).get("cost") or {} if kind == "agent" else {}
                while True:  # past a budget: it waits at over-budget until you Stop it or give it more
                    if budget is not None and tokens > budget:
                        over, limit, whose = tokens, budget, f"{wf['name']}'s budget"
                    elif mine.get("budget") is not None and used > mine["budget"] + extra[who]:
                        over, limit, whose = used, mine["budget"] + extra[who], f"{who}'s own budget for a step"
                    else:
                        break
                    gchild, choice, more = over_budget(rid, domain, wf, step, nxt, over, limit, whose, saved, ctl)
                    taken.append({"step": "over-budget", "kind": "gate", "who": "over-budget", "outcome": choice,
                                  "next": nxt if choice == "extend" else None, "run": gchild})
                    if choice != "extend":
                        raise Ended(f"you chose Stop at over-budget: it used {over:,} tokens, over {whose} of {tokens_text(limit)}")
                    if whose.startswith(wf["name"]):
                        budget += more
                    else:
                        extra[who] += more
                    saved = saved | {"taken": taken, "limit": budget}
                    update_current(rid, saved=saved)
                if nxt is None:
                    raise Stop(f"{step} ended with {outcome}, and no path leads on from it")
                step, chosen = nxt, kind == "gate"
            except (StoppedRun, Ended):
                raise
            except Exception as e:  # needs a human: the run waits on a Stopped page (General › Failures)
                kind, who = doer(steps.get(step))
                why = (f"{step} was refused: {e.args[0]}" if isinstance(e, Refused) else str(e) if isinstance(e, Stop)
                       else f"HQ hit an error at {step} ({type(e).__name__}: {e})")
                if len(taken) == mark:  # it failed before its outcome: a cross on the step
                    taken.append({"step": step, "kind": kind, "who": who, "outcome": "refused" if isinstance(e, Refused) else "stopped",
                                  "next": None, "run": e.args[1] if isinstance(e, Refused) and len(e.args) > 1 else None})
                to, comment = stopped_wait(rid, domain, wf, step, why, {"outputs": outputs, "taken": taken, "tokens": tokens,
                                                                         "limit": budget}, ctl)
                outputs["comment"] = comment or None  # the step you sent it back to gets your comment
                step, chosen = to, True  # a send-back doesn't count against the loop limit
        finish("done")
    except StoppedRun:
        if not taken or taken[-1]["step"] != step or taken[-1]["outcome"] not in ("stopped", "refused"):
            taken.append({"step": step, "kind": doer(steps.get(step))[0], "who": doer(steps.get(step))[1], "outcome": "stopped",
                          "next": None, "run": None})
        finish("stopped", f"stopped by you during {step}; nothing more was written")
    except Ended as e:
        finish("stopped", str(e))
    except Exception as e:  # never leave a run hanging in Running
        finish("stopped", f"HQ hit an error at {step} ({type(e).__name__}: {e})")
    finally:
        end_current(rid)
        RUNS.pop(rid, None)


def stopped_wait(rid: int, domain: dict, wf: dict, step: str, why: str, saved: dict, ctl: Ctl) -> tuple[str, str]:
    """A step failed: the run waits in Ready for you on its Stopped page until you choose. Try again returns
    (the step you sent it back to, your comment); Stop run ends it. Your choice is a step of the run."""
    since = time.time()
    update_current(rid, state="waiting", step=step, saved=saved | {"since": since, "stopped": {"step": step, "why": why}})
    ctl.decided.clear()
    ctl.decided.wait()
    if ctl.stopped:
        raise StoppedRun()
    (choice, comment), to = ctl.decision, getattr(ctl, "to", None) or step
    ctl.decision = None
    said = f": {comment}" if comment else ""
    title = f"You chose Try again, from {to}{said}" if choice == "try" else f"You chose Stop run{said}"
    child = write_run(domain=domain["name"], kind="gate", what="stopped", title=title[:90], started_by=f"workflow:{wf['name']}",
                      parent=rid, input={"stopped at": step, "what went wrong": why},
                      did=[{"decided": choice, "by": "you", "comment": comment, "to": to}],
                      outcome="try again" if choice == "try" else "stop run", state="done", started=since)
    saved["taken"].append({"step": "you", "kind": "gate", "who": "you", "outcome": "try again" if choice == "try" else "stop run",
                           "next": to if choice == "try" else None, "run": child})
    if choice != "try":
        raise Ended(f"you chose Stop run at {step} ({why})" + (f"; your comment: {comment}" if comment else ""))
    update_current(rid, state="running", step=to, saved=saved)
    return to, comment


def tokens_text(n: int) -> str:
    """12000 → 12k, 1000000 → 1M, 12927 → 12,927."""
    return f"{n // 1_000_000}M" if n and n % 1_000_000 == 0 else f"{n // 1000}k" if n and n % 1000 == 0 else f"{n:,}"


def hq_gate(name: str) -> dict | None:
    """One of HQ's rule gates (they live in the HQ domain's gates/)."""
    hq = next((d for d in load_domains() if d["name"] == "hq"), None)
    return load_gate(hq, name) if hq else None


def over_budget(rid: int, domain: dict, wf: dict, step: str, nxt: str | None, used: int, limit: int, whose: str,
                saved: dict, ctl: Ctl):
    """The run waits in Ready for you at the over-budget rule gate, showing what it used and its limit.
    Returns (the decision's child run, your choice, the tokens you added). No gate file: it stops, as before 14c."""
    gate = hq_gate("over-budget")
    if gate is None:
        raise Stop(f"used {used:,} tokens, over {whose} of {tokens_text(limit)} (HQ's over-budget gate is missing, so it can't ask you)")
    since = time.time()
    where = f"after {step}" + (f", before {nxt}" if nxt and nxt != "end" else "")
    show = {"the run": f"{wf['name']} · {first_value(saved.get('outputs') or {}) or 'run'} (run #{rid}), paused {where}",
            "what it used": f"{used:,} tokens", "its limit": f"{tokens_text(limit)}: {whose}"}
    update_current(rid, state="waiting", step="over-budget",
                   saved=saved | {"since": since, "rule": "over-budget", "show": show, "next": nxt})
    ctl.decided.clear()
    ctl.decided.wait()
    if ctl.stopped:
        raise StoppedRun()
    choice, comment = ctl.decision
    ctl.decision = None
    more = parse_tokens(comment) or 0 if choice == "extend" else 0
    update_current(rid, state="running", step=nxt, saved=saved)
    said = f": {comment}" if comment else ""
    child = write_run(domain=domain["name"], kind="gate", what="over-budget",
                      title=f"You chose {choice.capitalize()}{said}"[:90], started_by=f"workflow:{wf['name']}", parent=rid,
                      input=show, did=[{"decided": choice, "by": "you", "comment": comment}], outcome=choice, state="done",
                      started=since)
    return child, choice, more


def skill_step(domain: dict, wf: dict, step: str, ref: str, ins: dict, outs: list, rid: int, ctl: Ctl):
    """Run the skill like Run. Its outputs: each is the `## <Output>` section of its result, or the whole result."""
    dom_name, _, sname = ref.rpartition("/")
    dom = next(d for d in load_domains() if d["name"] == (dom_name or domain["name"]))
    skill = next((k for k in load_skills(dom) if k["name"] == sname), None)
    if skill is None:
        raise Stop(f"{step}'s skill {ref} doesn't exist")
    values, errors = check_inputs(skill, {k: "" if v is None else str(v) for k, v in ins.items()})
    if errors:
        raise Stop(f"{step}'s inputs don't fit {ref}: " + "; ".join(f"{k}: {v}" for k, v in errors.items()))
    me = wf["name"] if dom["name"] == domain["name"] else f"{domain['name']}/{wf['name']}"
    child, errors = run_skill(dom, skill, values, started_by=f"workflow:{me}", parent=rid, ctl=ctl)
    if errors:
        raise Stop(f"{ref} turned down {step}'s inputs: " + "; ".join(f"{k}: {v}" for k, v in errors.items()))
    r = get_run(child) or {}
    secs = sections_of(r.get("result"))
    got = {o: secs.get(o.lower()) or r.get("result") or r.get("title") for o in outs}
    return child, "done", got, (r.get("cost") or {}).get("tokens", 0)


def gate_step(domain: dict, wf: dict, step: str, name: str, ins: dict, rid: int, ctl: Ctl):
    """Wait in Ready for you until you choose. Your choice is the outcome; your comment is the step's output."""
    gate = load_gate(domain, name)
    if gate is None:
        raise Stop(f"{step}'s gate {name} doesn't exist")
    since = time.time()
    update_current(rid, state="waiting", step=step, saved=((get_current(rid) or {}).get("saved") or {}) | {"since": since})
    ctl.decided.clear()
    ctl.decided.wait()
    if ctl.stopped:
        raise StoppedRun()
    choice, comment = ctl.decision
    ctl.decision = None
    update_current(rid, state="running")
    said = f": {comment}" if comment else ""
    child = write_run(domain=domain["name"], kind="gate", what=name, title=f"You chose {choice.upper() if choice == 'ok' else choice.capitalize()}{said}"[:90],
                      started_by=f"workflow:{wf['name']}", parent=rid, input=ins,
                      did=[{"decided": choice, "by": "you", "comment": comment}], outcome=choice, state="done", started=since)
    return child, choice, {"comment": comment}, 0


AGENT_RULES = """You are doing one step of an HQ workflow, once, on your own: no one will answer questions.
Do only this step: work out its outputs, reading what you need with what your HQ access card allows. Don't run skills,
ask agents or write anything: the workflow's next steps do that with your outputs.
When you're done, reply with JSON only, no other text:
{{"outcome": "<one of: {outcomes}>", "summary": "<one plain sentence: what you did>", "outputs": {{{outputs}}}}}"""


def agent_step(domain: dict, wf: dict, step: str, name: str, ins: dict, outs: list, outcomes: list, rid: int, ctl: Ctl):
    """Run the agent once, headless, in its own domain's folder (the hook and its card apply). Recorded as a child run."""
    agent = next((a for a in load_agents(domain) if a["name"] == name), None)
    if agent is None:
        raise Stop(f"{step}'s agent {name} doesn't exist")
    rules = AGENT_RULES.format(outcomes=", ".join(outcomes), outputs=", ".join(f'"{o}": "<text>"' for o in outs))
    prompt = f"Workflow {wf['name']}, step {step}.\n\nYour input:\n{json.dumps(ins, ensure_ascii=False, indent=1)}\n\n{rules}"
    session = str(uuid.uuid4())
    from hq.access import card, step_tools
    cmd = ["claude", "-p", "--agent", name, "--session-id", session, "--output-format", "json", *step_tools(card(domain, agent))]
    if agent.get("model"):
        cmd += ["--model", str(agent["model"])]
    started = time.time()
    record = dict(domain=domain["name"], kind="agent", what=name, started_by=f"workflow:{wf['name']}", parent=rid,
                  input=ins, started=started)
    try:
        out = run_proc(cmd, prompt, 600, ctl, cwd=domain["folder"], env=clean_env())
    except StoppedRun:
        write_run(**record, title=f"{name}: stopped", did=[], outcome="denied: stopped by you", state="stopped")
        raise
    except FileNotFoundError:
        raise Stop("Claude Code isn't installed on this PC (no claude command)")
    try:
        res = json.loads(out.stdout)
    except json.JSONDecodeError:
        why = f"Claude Code didn't reply: {(out.stderr or out.stdout).strip()[:200]}"
        write_run(**record, title=f"{name}: stopped", did=[], outcome=f"denied: {why}", state="stopped")
        raise Stop(f"{step}: {why}")
    u = res.get("usage") or {}
    used = sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"))
    cost = {"tokens": used, "budget": parse_tokens((agent.get("budget") or {}).get("tokens")), "model": agent.get("model")}
    text = (res.get("result") or "").strip()
    try:
        reply = json.loads(text[text.index("{"):text.rindex("}") + 1])
    except ValueError:
        write_run(**record, title=f"{name}: stopped", did=[], outcome="denied: the agent didn't reply in HQ's format",
                  state="stopped", cost=cost)
        raise Stop(f"{step}: {name} didn't reply in HQ's format")
    outcome = str(reply.get("outcome") or "")
    got = {o: (reply.get("outputs") or {}).get(o) for o in outs}
    summary = str(reply.get("summary") or f"{name} did {step}")
    result = f"## Summary\n{summary}\n" + "".join(f"\n## {o.capitalize()}\n{v}\n" for o, v in got.items() if v)
    child = write_run(**record, title=summary if len(summary) <= 90 else summary[:87] + "…", did=[{"session": session}],
                      outcome=outcome or "done", state="done", cost=cost, result=result)  # the session, to pick up from (step 15)
    if outcome not in outcomes:
        raise Stop(f"{name} ended {step} with \"{outcome}\", which isn't one of its paths ({', '.join(outcomes)})")
    return child, outcome, got, used
