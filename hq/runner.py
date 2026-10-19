"""The runner, for script skills so far. The script never touches data: it returns actions, and HQ checks and does them.

A script skill is `run.py` in the skill's folder. It reads JSON on stdin:
    {"inputs": {...}, "sources": {"<name>": <contents>}}   (only the sources it may read)
and prints JSON on stdout, one of:
    {"errors": {"<input>": "<message>"}}                    (nothing is written; the form shows them)
    {"actions": [{"add_row": {"source": "<name>", "row": {...}}}], "summary": "<one line>"}
"""
import json
import subprocess
import sys
import time
from datetime import date

from hq.checks import run_checks
from hq.parts import source_path
from hq.record import write_run


class Refused(Exception):
    """The run can't start or can't finish: the reason is recorded (args: reason, run id) and shown."""


def check_inputs(skill: dict, raw: dict) -> tuple[dict, dict]:
    """Form values → typed inputs, plus an error per input that breaks its kind (required, number, date, choice)."""
    values, errors = {}, {}
    for name, spec in (skill.get("inputs") or {}).items():
        spec = spec or {}
        text = (raw.get(name) or "").strip()
        if not text:
            if not spec.get("optional"):
                errors[name] = "needed"
            values[name] = None
            continue
        kind = spec.get("kind", "text")
        if kind == "number":
            try:
                n = float(text)
                values[name] = int(n) if n.is_integer() else n
            except ValueError:
                errors[name] = "must be a number"
        elif kind == "date":
            try:
                values[name] = date.fromisoformat(text).isoformat()
            except ValueError:
                errors[name] = "must be a date"
        elif kind == "pick-one":
            if text not in map(str, spec.get("options") or []):
                errors[name] = "pick one of the choices"
            values[name] = text
        else:
            values[name] = text
    return values, errors


def levels_on(part: dict, domain: str, source: str) -> list[str]:
    data = part.get("data") or {}
    return data.get(f"{domain}/{source}") or data.get(source) or []


def run_script_skill(domain: dict, skill: dict, values: dict, started_by: str = "human") -> tuple[int | None, dict]:
    """Run a script skill. Returns (run id, form errors). Errors in the inputs: no run, nothing written."""
    from hq.parts import load_sources
    name = skill["name"]
    started = time.time()
    record = dict(domain=domain["name"], kind="skill", what=name, started_by=started_by, input=values, started=started)

    def deny(reason):
        rid = write_run(**record, title=f"{name}: denied", did=[], outcome=f"denied: {reason}", state="stopped")
        raise Refused(reason, rid)

    broken = [f for f in run_checks() if f["domain"] == domain["name"] and f["part"] == name]
    if broken:
        deny(f"{name} has a failed check: {broken[0]['what']}")
    if skill.get("steps") != "script":
        deny(f"{name} is a model skill; those run from step 9")
    script = domain["folder"] / ".claude" / "skills" / name / "run.py"
    if not script.exists():
        deny(f"{name} has no run.py")

    sources = {s["name"]: s for s in load_sources(domain)}
    readable = {}
    for sname, src in sources.items():
        path = source_path(domain, src)
        if "read" in levels_on(skill, domain["name"], sname) and path and path.suffix == ".json" and path.exists():
            readable[sname] = json.loads(path.read_text(encoding="utf-8"))

    try:
        out = subprocess.run([sys.executable, "-I", str(script)], input=json.dumps({"inputs": values, "sources": readable}),
                             capture_output=True, text=True, timeout=30, cwd=script.parent)
        reply = json.loads(out.stdout)
    except subprocess.TimeoutExpired:
        deny("run.py took more than 30 s")
    except json.JSONDecodeError:
        deny(f"run.py didn't reply with JSON{': ' + out.stderr.strip().splitlines()[-1] if out.stderr.strip() else ''}")
    if reply.get("errors"):
        return None, reply["errors"]

    # Check every action before doing any: all or nothing.
    planned = []
    for action in reply.get("actions") or []:
        add = action.get("add_row")
        if not add:
            deny(f"run.py asked for {list(action)}, which HQ doesn't do yet")
        sname, row = add.get("source"), add.get("row") or {}
        src = sources.get(sname)
        if src is None:
            deny(f"run.py wrote to {sname}, which isn't a source in {domain['name']}")
        if "write" not in levels_on(skill, domain["name"], sname):
            deny(f"{name} may not write to {sname}: its data line doesn't give it write")
        fields = (src.get("shape") or {}).get("row") if isinstance(src.get("shape"), dict) else None
        extra = [k for k in row if fields is not None and k not in fields]
        if extra:
            deny(f"{', '.join(extra)} isn't in {sname}'s shape ({', '.join(fields)})")
        path = source_path(domain, src)
        if path is None or path.suffix != ".json":
            deny(f"{sname} isn't a local JSON source; HQ can only add rows to those so far")
        planned.append((sname, path, {k: row.get(k) for k in fields} if fields else row))

    for sname, path, row in planned:
        rows = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        rows.append(row)
        path.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    did = [{"add_row": sname, "row": row, "allowed_by": f"{name}'s data line: {domain['name']}/{sname}: write"}
           for sname, path, row in planned]
    summary = reply.get("summary") or f"{name} done"
    rid = write_run(**record, title=summary, did=did, outcome=summary, state="done")
    return rid, {}
