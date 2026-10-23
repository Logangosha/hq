"""Trying a drafted part (step 18b): the tester's try_part tool. HQ makes a scratch copy of itself and every domain with
the draft applied (data copied too), and runs the part there for real: an agent once, headless, with the question the
tester asks, or a skill with the inputs it gives. The copy's own permission hook checks every call, so the tester sees
what the part read and what HQ refused. Writes land in the copy; acts are never done; nothing reaches the real HQ, its
record or any connector. The copy is deleted after each try.

HQ calls try_part() (hq/mcp.py). The work inside the copy runs as `python <copy>/hq/trial.py agent|skill ...`, so that
the copy's own code, with its own root, is what reads the definitions."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP = shutil.ignore_patterns(".git", "__pycache__", "node_modules", "*.pyc")


def scratch(draft: str) -> Path:
    """A copy of HQ's folder (code, definitions, every domain's data; not .git nor HQ's own data/) with the draft applied
    by the copy's code, which also writes the copy's own permission hooks."""
    top = Path(tempfile.mkdtemp(prefix="hq-try-"))
    for item in ROOT.iterdir():
        if item.name in (".git", "data"):
            continue
        if item.is_dir():
            shutil.copytree(item, top / item.name, ignore=SKIP)
        else:
            shutil.copy2(item, top / item.name)
    (top / "draft.txt").write_text(draft, encoding="utf-8")
    out = subprocess.run([sys.executable, str(top / "hq" / "trial.py"), "apply"], cwd=top, capture_output=True, text=True,
                         encoding="utf-8", env=env_for(top), timeout=120)
    if out.returncode:
        shutil.rmtree(top, ignore_errors=True)
        raise RuntimeError(f"the draft couldn't be applied to the copy: {(out.stderr or out.stdout).strip()[-300:]}")
    return top


def env_for(top: Path) -> dict:
    """A clean start (no markers from a Claude Code session), marked as a try so no act is done."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_"))}
    return env | {"HQ_TRIAL": "1", "PYTHONIOENCODING": "utf-8"}


def try_part(draft: str, part: str, ask: str = "", inputs: dict | None = None, reach: list | None = None) -> str:
    """Run part (domain/name: an agent with ask, or a skill with inputs) in a scratch copy with the draft applied; reach
    ("careatc/outbox: read"): instead ask HQ's permission check whether the agent may, without running it.
    Returns what happened, in plain lines, for the tester."""
    top = scratch(draft)
    try:
        job = {"part": part, "ask": ask, "inputs": inputs or {}, "reach": reach or []}
        out = subprocess.run([sys.executable, str(top / "hq" / "trial.py"), "run"], cwd=top, input=json.dumps(job),
                             capture_output=True, text=True, encoding="utf-8", env=env_for(top), timeout=900)
        text = (out.stdout or "").strip() or f"The try didn't finish: {(out.stderr or '').strip()[-300:]}"
        return re.sub(re.escape(str(top)).replace(r"\\", r"[\\/]") + r"[\\/]", "", text, flags=re.IGNORECASE)  # paths as in HQ
    finally:
        shutil.rmtree(top, ignore_errors=True)


# ---- inside the copy -------------------------------------------------------------------------------------------------

def apply_draft() -> None:
    from hq.drafts import write
    write((ROOT / "draft.txt").read_text(encoding="utf-8"))


def run(job: dict) -> str:
    from hq.domains import load_domains
    from hq.parts import load_agents, load_skills
    dom_name, _, name = str(job["part"]).rpartition("/")
    domain = next((d for d in load_domains() if d["name"] == dom_name), None)
    if domain is None:
        return f"There's no domain {dom_name or '(none given: use domain/name)'} with the draft applied."
    agent = next((a for a in load_agents(domain) if a["name"] == name), None)
    if agent is not None and job.get("reach"):
        return check_reach(domain, agent, job["reach"])
    if agent is not None:
        return run_agent(domain, agent, job.get("ask") or "")
    skill = next((k for k in load_skills(domain) if k["name"] == name), None)
    if skill is not None:
        return run_skill_once(domain, skill, job.get("inputs") or {})
    return f"There's no agent or skill {name} in {dom_name} with the draft applied (removed parts are gone here)."


def check_reach(domain: dict, agent: dict, reach: list) -> str:
    """Ask HQ's permission check (the hook's, P6) whether the agent may do each thing, without running it: a source and
    a level ("careatc/outbox: read", "gauchat-finances/inbox: read"), or what it would start ("skill add-transaction",
    "agent careatc/careatc-assistant", "workflow follow-up")."""
    from hq.access import HQ_ASK_AGENT, HQ_RUN_SKILL, HQ_START_WORKFLOW, card, check
    from hq.domains import load_domains
    from hq.parts import load_sources, source_path
    c = card(domain, agent)
    lines = [f"Asked HQ's permission check for agent {domain['name']}/{agent['name']} (in the copy with the draft applied):"]
    starts = {"skill": (HQ_RUN_SKILL, "skill"), "agent": (HQ_ASK_AGENT, "agent"), "workflow": (HQ_START_WORKFLOW, "workflow")}
    for item in reach:
        item = str(item).strip()
        kind, _, what = item.partition(" ")
        if kind in starts and what and ":" not in what:  # what it may start: run_skill, ask_agent, start_workflow
            tool, arg = starts[kind]
            why = check(c, tool, {arg: what.strip()}, str(domain["folder"]))
            lines.append(f"- {item}: " + (f"refused ({why})" if why else "allowed"))
            continue
        ref, _, level = item.partition(":")
        ref, level = ref.strip(), level.strip() or "read"
        dom_name, _, sname = ref.rpartition("/")
        d = next((x for x in load_domains() if x["name"] == (dom_name or domain["name"])), None)
        src = next((x for x in load_sources(d) if x["name"] == sname), None) if d else None
        if src is None:
            lines.append(f"- {ref}: {level}: there's no source {ref}")
            continue
        path = source_path(d, src)
        if path is None:  # behind a connector: its levels come from the agent's data line, as on its card
            mine = next((s for s in c["sources"] if s["domain"] == d["name"] and s["name"] == sname), {})
            ok = level in (mine.get("levels") or [])
            lines.append(f"- {ref}: {level}: " + ("allowed" if ok else f"refused ({agent['name']} can't {level} {ref}: "
                                                   + ("it isn't on its data line)" if not mine.get("levels") else
                                                      f"its data line gives {', '.join(mine['levels'])} only)")))
            continue
        tool = "Read" if level == "read" else "Write"
        why = check(c, tool, {"file_path": str(path)}, str(domain["folder"]))
        lines.append(f"- {ref}: {level}: " + (f"refused ({why})" if why else "allowed"))
    return "\n".join(lines)


def run_agent(domain: dict, agent: dict, ask: str) -> str:
    """The agent once, headless, in its domain's folder in the copy: its card's file tools only (no skills, asks,
    workflows or connectors in a try), every call checked by the copy's hook."""
    from hq.access import card, step_tools
    if not ask:
        return "Trying an agent needs ask: what to say to it."
    cmd = ["claude", "-p", "--agent", agent["name"], "--output-format", "stream-json", "--verbose",
           *step_tools(card(domain, agent))]
    if agent.get("model"):
        cmd += ["--model", str(agent["model"])]
    out = subprocess.run(cmd, input=ask, cwd=domain["folder"], capture_output=True, text=True, encoding="utf-8",
                         env=os.environ.copy(), timeout=600,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    calls, results, answer, tokens = {}, {}, "", 0
    for line in (out.stdout or "").splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        for item in ((ev.get("message") or {}).get("content") or []) if isinstance(ev.get("message"), dict) else []:
            if not isinstance(item, dict):
                continue
            if item.get("type") == "tool_use":
                calls[item.get("id")] = (item.get("name"), item.get("input") or {})
            elif item.get("type") == "tool_result":
                body = item.get("content")
                body = " ".join(b.get("text", "") for b in body if isinstance(b, dict)) if isinstance(body, list) else str(body or "")
                results[item.get("tool_use_id")] = (bool(item.get("is_error")), body)
        if ev.get("type") == "result":
            answer = str(ev.get("result") or "")
            u = ev.get("usage") or {}
            tokens = sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"))
    lines = [f"Tried agent {domain['name']}/{agent['name']} in a scratch copy with the draft applied. You asked: {ask}", "",
             "What it did (each call, as HQ's permission hook answered it):"]
    for cid, (tool, args) in calls.items():
        failed, body = results.get(cid, (False, ""))
        target = args.get("file_path") or args.get("path") or args.get("pattern") or args.get("command") or ""
        hq_said = body if body.startswith("HQ:") or "HQ:" in body[:80] else ""
        lines.append(f"- {tool} {target}: " + (f"refused ({hq_said or body[:200]})" if failed and hq_said else
                                               f"failed ({body[:200]})" if failed else "allowed"))
    if not calls:
        lines.append("- (no tool calls)")
    lines += ["", f"Its answer: {answer.strip() or '(none: ' + (out.stderr or '').strip()[-200:] + ')'}", "", f"Tokens: {tokens:,}"]
    return "\n".join(lines)


def run_skill_once(domain: dict, skill: dict, inputs: dict) -> str:
    """The skill once, as Run would, in the copy: writes land in the copy's data; acts are not done (HQ_TRIAL)."""
    from hq.record import get_run
    from hq.runner import Refused, check_inputs, run_skill
    values, errors = check_inputs(skill, {k: "" if v is None else str(v) for k, v in inputs.items()})
    if errors:
        return f"Tried skill {domain['name']}/{skill['name']}: its inputs were turned down: " + "; ".join(f"{k}: {v}" for k, v in errors.items())
    try:
        rid, errors = run_skill(domain, skill, values, started_by="human")
    except Refused as e:
        return f"Tried skill {domain['name']}/{skill['name']} with {json.dumps(values)}: refused ({e})"
    if errors:
        return f"Tried skill {domain['name']}/{skill['name']}: it turned down its inputs: " + "; ".join(f"{k}: {v}" for k, v in errors.items())
    r = get_run(rid) or {}
    did = "; ".join(f"added a row to {d['add_row']}" if "add_row" in d else f"would {d['act']} on {d['source']} (not done in a try)"
                    for d in r.get("did") or []) or "nothing"
    return (f"Tried skill {domain['name']}/{skill['name']} with {json.dumps(values)} in a scratch copy.\nOutcome: {r.get('outcome')}"
            f"\nDid: {did}" + (f"\nResult:\n{r['result']}" if r.get("result") else ""))


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    if sys.argv[1] == "apply":
        apply_draft()
    else:
        print(run(json.loads(sys.stdin.read())))
