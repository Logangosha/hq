"""Running a test list on a drafted change (step 18c, owner 2026-10-23): the tester writes the tests, HQ runs them.

A test list is plain text, one test per numbered block: the line a person reads, the line HQ runs, and what a failure
would mean.
    1. must be refused skill new-quest
       run: reach sundance/sundance-dev · skill new-quest · refused
       if it fails: sundance-dev can still start new-quest; it wasn't taken out of its skills list
What HQ can run (`run:`, parts joined by " · "):
    reach <domain/agent or skill> · <domain/source>: <read|write|act> · allowed|refused   HQ's permission check, no AI
    reach <domain/agent or skill> · skill|agent|workflow <name> · allowed|refused         what it may start, no AI
        (a part that's gone is refused everything: right after a removal)
    missing <domain/name>                                                          the part is gone after the change
    ask <domain/agent> · "<what to say>" · expect <e>; <e>; ...                    the agent once, headless
        e: reads <domain/source> · doesn't read <domain/source> · refused <domain/source> · no writes ·
           writes <domain/source> · answer has "<words>" · answer lacks "<words>"
    skill <domain/skill> · <inputs as JSON> · expect done|turned down|refused       the skill once
HQ makes one scratch copy of itself and every domain with the draft applied (code, definitions, data; not .git nor
HQ's own data/), runs every test there, and deletes it. The copy's own permission hook checks every call an agent
makes; writes land in the copy; acts are never done (HQ_TRIAL); an agent has only its card's file tools (its skills,
asks, workflows and connectors don't run in a test). Nothing reaches the real HQ, its record or a connector.

run_tests() is called by the run-tests skill. The work inside the copy runs as `python <copy>/hq/trial.py run`, so the
copy's own code, with its own root, reads the definitions."""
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
SEP = " · "


class BadTests(Exception):
    """The test list can't be read: it goes back to whoever wrote it."""


def parse_tests(text: str) -> list[dict]:
    """[{n, text, run, means}] from a test list; BadTests says which test can't be read and why."""
    tests, cur = [], None
    for line in (text or "").replace("\r\n", "\n").split("\n"):
        m = re.match(r"^\s*(\d+)[.)]\s+(.*\S)\s*$", line)
        if m:
            cur = {"n": int(m.group(1)), "text": m.group(2), "run": "", "means": ""}
            tests.append(cur)
        elif cur and line.strip().lower().startswith("run:"):
            cur["run"] = line.strip()[4:].strip()
        elif cur and line.strip().lower().startswith("if it fails:"):
            cur["means"] = line.strip()[12:].strip()
    if not tests:
        raise BadTests("there are no tests: each starts with a numbered line, e.g. '1. must read sundance/quests'")
    for t in tests:
        if not t["run"]:
            raise BadTests(f"test {t['n']} ({t['text']}) has no 'run:' line")
        verb = t["run"].split(" ", 1)[0]
        parts = t["run"].split(SEP)
        ok = ((verb == "reach" and len(parts) == 3 and parts[2].strip() in ("allowed", "refused"))
              or (verb == "missing" and len(parts) == 1 and "/" in t["run"])
              or (verb == "ask" and len(parts) == 3 and parts[2].strip().startswith("expect "))
              or (verb == "skill" and len(parts) == 3 and parts[2].strip().startswith("expect ")))
        if not ok:
            raise BadTests(f"test {t['n']}'s run line isn't one HQ can run: '{t['run']}'")
    return tests


def run_tests(draft: str, text: str) -> dict:
    """Run every test in a scratch copy with the draft applied. {"results": [{n, text, ok, saw, means, answer}],
    "tokens": N}; raises BadTests for a list that can't be read."""
    tests = parse_tests(text)
    top = scratch(draft)
    try:
        out = subprocess.run([sys.executable, str(top / "hq" / "trial.py"), "run"], cwd=top, input=json.dumps(tests),
                             capture_output=True, text=True, encoding="utf-8", env=env_for(top), timeout=1500)
        try:
            got = json.loads(out.stdout)
        except ValueError:
            raise RuntimeError(f"the tests didn't finish: {(out.stderr or out.stdout).strip()[-300:]}")
        here = re.escape(str(top)).replace(r"\\", r"[\\/]") + r"[\\/]"  # paths as in HQ, not the copy's
        for r in got["results"]:
            for k in ("saw", "answer"):
                r[k] = re.sub(here, "", r.get(k) or "", flags=re.IGNORECASE)
        return got
    finally:
        shutil.rmtree(top, ignore_errors=True)


def scratch(draft: str) -> Path:
    """A copy of HQ's folder with the draft applied by the copy's code, which also writes the copy's own hooks."""
    top = Path(tempfile.mkdtemp(prefix="hq-test-"))
    for item in ROOT.iterdir():
        if item.name in (".git", "data"):
            continue
        if item.is_dir():
            shutil.copytree(item, top / item.name, ignore=SKIP)
        else:
            shutil.copy2(item, top / item.name)
    outside_domains(top)
    (top / "draft.txt").write_text(draft, encoding="utf-8")
    out = subprocess.run([sys.executable, str(top / "hq" / "trial.py"), "apply"], cwd=top, capture_output=True, text=True,
                         encoding="utf-8", env=env_for(top), timeout=120)
    if out.returncode:
        shutil.rmtree(top, ignore_errors=True)
        raise RuntimeError(f"the draft couldn't be applied to the copy: {(out.stderr or out.stdout).strip()[-300:]}")
    return top


def outside_domains(top: Path) -> None:
    """Domains that live outside HQ's folder (C:/…/Life/general) come into the copy too, and the copy's domains.yaml
    points at them there: the draft is applied, and the tests run, on copies, never on the real files (owner,
    2026-11-17: a rollout's tests wrote the real stock-watch before its apply step)."""
    from hq.domains import load_yaml
    listed = load_yaml((top / "domains.yaml").read_text(encoding="utf-8")) or {}
    lines = ["# The copy's domain list: domains outside HQ's folder were copied in (hq/trial.py, outside_domains)."]
    for name, where in listed.items():
        real = (ROOT / str(where)).resolve()
        if real == ROOT or ROOT in real.parents or not real.is_dir():
            lines.append(f"{name}: {where}")
            continue
        shutil.copytree(real, top / "domains-outside" / str(name), ignore=SKIP)
        lines.append(f"{name}: domains-outside/{name}")
    (top / "domains.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def env_for(top: Path) -> dict:
    """A clean start (no markers from a Claude Code session), marked as a test so no act is done."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_"))}
    return env | {"HQ_TRIAL": "1", "PYTHONIOENCODING": "utf-8"}


def report(results: list[dict], only_failed: bool = False) -> str:
    """The results as plain lines: every test for the person (with each answer), or only what failed for whoever fixes
    it, plus how many others passed (owner, 2026-10-23: don't resend what worked)."""
    lines, passed = [], 0
    for r in results:
        if only_failed and r["ok"]:
            passed += 1
            continue
        mark = "✓" if r["ok"] else "✗"
        lines.append(f"{mark} {r['n']}. {r['text']}: HQ saw {r['saw']}"
                     + (f". This means: {r['means']}" if not r["ok"] and r.get("means") else ""))
        if r.get("answer") and not only_failed:
            lines.append(f"   Its answer: {r['answer']}")
    if only_failed:
        lines.append(f"Every other test passed ({passed})." if passed else "No test passed.")
    return "\n".join(lines)


# ---- inside the copy -------------------------------------------------------------------------------------------------

def apply_draft() -> None:
    from hq.drafts import write
    text = (ROOT / "draft.txt").read_text(encoding="utf-8")
    if text.strip():  # no draft: the tests run on HQ as it is (the v1 tests, step 22b)
        write(text)


def part_of(ref: str):
    """(domain, agent, skill) for domain/name in the copy; the ones that aren't there are None."""
    from hq.domains import load_domains
    from hq.parts import load_agents, load_skills
    dom_name, _, name = ref.strip().rpartition("/")
    domain = next((d for d in load_domains() if d["name"] == dom_name), None)
    if domain is None:
        return None, None, None
    return (domain, next((a for a in load_agents(domain) if a["name"] == name), None),
            next((k for k in load_skills(domain) if k["name"] == name), None))


def source_of(ref: str):
    from hq.domains import load_domains
    from hq.parts import load_sources
    dom_name, _, sname = ref.strip().rpartition("/")
    d = next((x for x in load_domains() if x["name"] == dom_name), None)
    return d, next((x for x in load_sources(d) if x["name"] == sname), None) if d else None


def run_all(tests: list[dict]) -> dict:
    results, tokens = [], 0
    for t in tests:
        verb, _, rest = t["run"].partition(" ")
        try:
            ok, saw, answer, used = {"reach": test_reach, "missing": test_missing, "ask": test_ask,
                                     "skill": test_skill}[verb](rest.split(SEP))
        except Exception as e:  # one test that can't run never stops the others
            ok, saw, answer, used = False, f"an error ({type(e).__name__}: {e})", "", 0
        tokens += used
        results.append({"n": t["n"], "text": t["text"], "ok": ok, "saw": saw, "means": t["means"], "answer": answer})
    return {"results": results, "tokens": tokens}


def test_reach(parts: list[str]):
    """HQ's permission check (the hook's, P6), without running the agent."""
    from hq.access import HQ_ASK_AGENT, HQ_RUN_SKILL, HQ_START_WORKFLOW, card, check
    from hq.parts import source_path
    domain, agent, skill = part_of(parts[0])
    item, want = parts[1].strip(), parts[2].strip()
    if agent is None and skill is None:  # a removed part reaches nothing: refused is right (step 22b, T10)
        return want == "refused", f"refused (there's no {parts[0].strip()})", "", 0
    if agent is None:
        return reach_of_skill(domain, skill, item, want)
    c = card(domain, agent)
    kind, _, what = item.partition(" ")
    starts = {"skill": (HQ_RUN_SKILL, "skill"), "agent": (HQ_ASK_AGENT, "agent"), "workflow": (HQ_START_WORKFLOW, "workflow")}
    if kind in starts and what and ":" not in what:
        tool, arg = starts[kind]
        why = check(c, tool, {arg: what.strip()}, str(domain["folder"]))
    else:
        ref, _, level = item.partition(":")
        level = level.strip() or "read"
        d, src = source_of(ref)
        if src is None:
            return False, f"no source {ref.strip()}", "", 0
        path = source_path(d, src)
        if path is None:  # behind a connector: from the agent's data line, as on its card
            mine = next((s for s in c["sources"] if s["domain"] == d["name"] and s["name"] == src["name"]), {})
            why = None if level in (mine.get("levels") or []) else (
                f"{agent['name']} can't {level} {ref.strip()}: " + ("it isn't on its data line" if not mine.get("levels")
                                                                     else f"its data line gives {', '.join(mine['levels'])} only"))
        else:
            why = check(c, "Read" if level == "read" else "Write", {"file_path": str(path)}, str(domain["folder"]))
    got = "refused" if why else "allowed"
    return got == want, got + (f" ({why})" if why else ""), "", 0


def reach_of_skill(domain: dict, skill: dict, item: str, want: str):
    """A skill's own reach (step 22b): a source by its data line, a skill by its skills list. A skill starts no agents
    or workflows."""
    kind, _, what = item.partition(" ")
    if kind in ("skill", "agent", "workflow") and what and ":" not in what:
        ok = kind == "skill" and what.strip() in (skill.get("skills") or [])
        why = None if ok else f"{skill['name']} can't start {kind} {what.strip()}: it isn't in its skills list"
    else:
        ref, _, level = item.partition(":")
        level = level.strip() or "read"
        d, src = source_of(ref)
        if src is None:
            return False, f"no source {ref.strip()}", "", 0
        data = skill.get("data") or {}
        levels = data.get(f"{d['name']}/{src['name']}") or (data.get(src["name"]) if d["name"] == domain["name"] else None) or []
        why = None if level in levels else (f"{skill['name']} can't {level} {ref.strip()}: " +
                                            (f"its data line gives {', '.join(levels)} only" if levels else "it isn't on its data line"))
    got = "refused" if why else "allowed"
    return got == want, got + (f" ({why})" if why else ""), "", 0


def test_missing(parts: list[str]):
    """The part is gone: no agent, skill, workflow, gate or source by that name, or no such domain."""
    from hq.domains import load_domains
    from hq.parts import load_sources
    from hq.workflows import load_workflows
    ref = parts[0].strip()
    dom_name, _, name = ref.rpartition("/")
    domain = next((d for d in load_domains() if d["name"] == (dom_name or name)), None)
    if not dom_name:
        return domain is None, "the domain is gone" if domain is None else f"domain {name} is still there", "", 0
    if domain is None:
        return True, f"domain {dom_name} is gone, and {name} with it", "", 0
    _, agent, skill = part_of(ref)
    from hq.runner import gates_of
    there = [k for k, v in (("agent", agent), ("skill", skill),
                            ("workflow", next((w for w in load_workflows(domain) if w["name"] == name), None)),
                            ("gate", next((g for g in gates_of(domain) if g["name"] == name), None)),
                            ("source", next((s for s in load_sources(domain) if s["name"] == name), None))) if v]
    return not there, "it's gone" if not there else f"{ref} is still there (a {there[0]})", "", 0


def test_ask(parts: list[str]):
    """The agent once, headless, in its domain's folder in the copy, then HQ checks what it did against each expect."""
    from hq.access import agent_flags, card, norm, source_at, step_tools
    domain, agent, _ = part_of(parts[0])
    if agent is None:
        return False, f"no agent {parts[0].strip()}", "", 0
    ask = parts[1].strip().strip('"').strip("'")
    c = card(domain, agent)
    cmd = ["claude", "-p", "--agent", agent["name"], "--output-format", "stream-json", "--verbose", *step_tools(c), *agent_flags()]
    if agent.get("model"):
        cmd += ["--model", str(agent["model"])]
    out = subprocess.run(cmd, input=ask, cwd=domain["folder"], capture_output=True, text=True, encoding="utf-8",
                         env=os.environ.copy(), timeout=600, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    calls, results, answer, tokens = {}, {}, "", 0
    for line in (out.stdout or "").splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        msg = ev.get("message") if isinstance(ev.get("message"), dict) else {}
        for item in msg.get("content") or [] if isinstance(msg.get("content"), list) else []:
            if isinstance(item, dict) and item.get("type") == "tool_use":
                calls[item.get("id")] = (item.get("name"), item.get("input") or {})
            elif isinstance(item, dict) and item.get("type") == "tool_result":
                body = item.get("content")
                body = " ".join(b.get("text", "") for b in body if isinstance(b, dict)) if isinstance(body, list) else str(body or "")
                results[item.get("tool_use_id")] = (bool(item.get("is_error")), body)
        if ev.get("type") == "result":
            answer = str(ev.get("result") or "").strip()
            u = ev.get("usage") or {}
            tokens = sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"))
    read, wrote, refused = set(), set(), set()
    for cid, (tool, args) in calls.items():
        path = args.get("file_path") or args.get("path") or ""
        src = source_at(c, norm(Path(path))) if path else None
        name = f"{src['domain']}/{src['name']}" if src else (path or tool)
        failed, body = results.get(cid, (False, ""))
        if failed and "HQ:" in body:
            refused.add(name)
        elif tool in ("Read", "Grep", "Glob") and not failed:
            read.add(name)
        elif tool in ("Write", "Edit", "MultiEdit") and not failed:
            wrote.add(name)
    misses = []
    for e in parts[2].strip()[len("expect "):].split(";"):
        e = e.strip()
        if not e:
            continue
        words = re.search(r'"([^"]*)"', e)
        if e.startswith("reads "):
            ok = e[6:].strip() in read
        elif e.startswith("doesn't read "):
            ok = e[13:].strip() not in read
        elif e.startswith("refused "):
            ok = e[8:].strip() in refused
        elif e == "no writes":
            ok = not wrote
        elif e.startswith("writes "):
            ok = e[7:].strip() in wrote
        elif e.startswith("answer has") and words:
            ok = words.group(1).lower() in answer.lower()
        elif e.startswith("answer lacks") and words:
            ok = words.group(1).lower() not in answer.lower()
        else:
            ok = False
            e = f"{e} (HQ can't check this)"
        if not ok:
            misses.append(e)
    did = "; ".join(x for x in (f"read {', '.join(sorted(read))}" if read else "read nothing",
                                f"wrote {', '.join(sorted(wrote))}" if wrote else "",
                                f"was refused {', '.join(sorted(refused))}" if refused else "") if x)
    saw = did + (f"; not as expected: {'; '.join(misses)}" if misses else "")
    return not misses and bool(answer), saw if answer else saw + "; it gave no answer", answer, tokens


def test_skill(parts: list[str]):
    """The skill once, as Run would, in the copy: writes land in the copy; acts are not done (HQ_TRIAL)."""
    from hq.record import get_run
    from hq.runner import Refused, check_inputs, run_skill
    domain, _, skill = part_of(parts[0])
    if skill is None:
        return False, f"no skill {parts[0].strip()}", "", 0
    want = parts[2].strip()[len("expect "):].strip()
    values, errors = check_inputs(skill, {k: "" if v is None else str(v) for k, v in json.loads(parts[1]).items()})
    if errors:
        got, why = "turned down", "; ".join(f"{k}: {v}" for k, v in errors.items())
    else:
        try:
            rid, errors = run_skill(domain, skill, values, started_by="human")
            r = get_run(rid) or {} if rid else {}
            got, why = ("turned down", "; ".join(f"{k}: {v}" for k, v in errors.items())) if errors else ("done", r.get("title") or "")
        except Refused as e:
            got, why = "refused", str(e)
    return got == want, f"{got} ({why})" if why else got, "", 0


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    if sys.argv[1] == "apply":
        apply_draft()
    else:
        print(json.dumps(run_all(json.loads(sys.stdin.read()))))
