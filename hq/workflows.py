"""Workflows (decisions › Workflow, Runner). A workflow file lives in its domain's workflows/ folder. The runner moves a
run from step to step along its paths in the background, saves where it is after every step, and obeys Pause, Resume
and Stop (Runner › Human controls). Each step's skill or agent run is recorded as a child of the workflow run.

A skill step runs like Run (its inputs are the step's input). An agent step runs the agent once, headless, in its own
domain's folder, with only the tools its access card can use, and the permission hook still checks every call; it
replies with an outcome and the step's outputs.
Gates come with step 14; a stop that waits on you (Stopped pages, Send back to) with step 15."""
import json
import threading
import time
import uuid
from collections import Counter

from hq.domains import front_matter, load_domains
from hq.live import first_value
from hq.parts import load_agents, load_skills
from hq.record import add_current, end_current, get_run, reserve_id, update_current, write_run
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


def doer(spec: dict) -> tuple[str, str]:
    """A step's kind (agent · skill · gate) and who does it."""
    kind = next((k for k in ("agent", "skill", "gate") if k in (spec or {})), "?")
    return kind, str((spec or {}).get(kind, ""))


class Stop(Exception):
    """The run can't go on: it ends stopped, with this reason."""


def start_workflow(domain: dict, wf: dict, values: dict, started_by: str = "human") -> int:
    rid = reserve_id()
    lead = first_value(values)
    first = next(iter(wf.get("steps") or {}), None)
    add_current(id=rid, domain=domain["name"], kind="workflow", what=wf["name"],
                title=f"{wf['name']} · {lead}" if lead else wf["name"], started_by=started_by, input=values,
                state="running", started=time.time(), step=first)
    ctl = Ctl()
    ctl.resume = threading.Event()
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
    """Ends it now: the current step is cut off and writes nothing."""
    if rid in RUNS:
        RUNS[rid].stop()
        RUNS[rid].resume.set()


def drive(rid: int, domain: dict, wf: dict, values: dict, started_by: str, ctl: Ctl) -> None:
    steps, paths = wf.get("steps") or {}, wf.get("paths") or {}
    budget = parse_tokens((wf.get("budget") or {}).get("tokens"))
    loops = int((wf.get("budget") or {}).get("loops", 0) or 0)
    outputs, taken, visits, tokens = dict(values), [], Counter(), 0
    started = time.time()
    step, result = next(iter(steps), "end"), None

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
            visits[step] += 1
            if visits[step] > 1 + loops:
                raise Stop(f"{step} came round more than its {loops} allowed loop{'s' if loops != 1 else ''}")
            update_current(rid, state="pausing" if ctl.pause else "running", step=step)
            spec = steps[step] or {}
            kind, who = doer(spec)
            ins = {n: outputs.get(n) for n in spec.get("input") or []}
            if kind == "skill":
                child, outcome, outs, used = skill_step(domain, wf, step, who, ins, rid, ctl)
            elif kind == "agent":
                child, outcome, outs, used = agent_step(domain, wf, step, who, ins, spec.get("output") or [],
                                                        list((paths.get(step) or {}).keys()), rid, ctl)
            else:
                raise Stop(f"{step} is a {kind}; gates come with step 14")
            tokens += used
            outputs.update(outs)
            r = get_run(child)
            result = r.get("result") if r and r.get("result") else result
            nxt = (paths.get(step) or {}).get(outcome)
            taken.append({"step": step, "kind": kind, "who": who, "outcome": outcome, "next": nxt, "run": child})
            update_current(rid, saved={"outputs": outputs, "taken": taken, "tokens": tokens})
            if budget is not None and tokens > budget:
                raise Stop(f"used {tokens:,} tokens, over its {wf['budget']['tokens']} budget")
            if nxt is None:
                raise Stop(f"{step} ended with {outcome}, and no path leads on from it")
            step = nxt
        finish("done")
    except StoppedRun:
        taken.append({"step": step, "kind": doer(steps.get(step))[0], "who": doer(steps.get(step))[1], "outcome": "stopped",
                      "next": None, "run": None})
        finish("stopped", f"stopped by you during {step}; nothing more was written")
    except Stop as e:
        finish("stopped", str(e))
    except Refused as e:
        taken.append({"step": step, "kind": doer(steps.get(step))[0], "who": doer(steps.get(step))[1], "outcome": "refused",
                      "next": None, "run": e.args[1] if len(e.args) > 1 else None})
        finish("stopped", f"{step} was refused: {e.args[0]}")
    except Exception as e:  # never leave a run hanging in Running
        finish("stopped", f"HQ hit an error at {step} ({type(e).__name__}: {e})")
    finally:
        end_current(rid)
        RUNS.pop(rid, None)


def skill_step(domain: dict, wf: dict, step: str, ref: str, ins: dict, rid: int, ctl: Ctl):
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
    r = get_run(child)
    return child, "done", {}, (r.get("cost") or {}).get("tokens", 0) if r else 0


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
    if cost["budget"] is not None and used > cost["budget"]:
        raise Stop(f"{name} used {used:,} tokens, over its {agent['budget']['tokens']} budget")
    if outcome not in outcomes:
        raise Stop(f"{name} ended {step} with \"{outcome}\", which isn't one of its paths ({', '.join(outcomes)})")
    return child, outcome, got, used
