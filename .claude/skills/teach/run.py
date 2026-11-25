"""teach: draw the Teach HQ card, or the strip of where teaching HQ about a project stands (Teach HQ 1a, owner
2026-11-25). Writes nothing."""
import json
import sys

STEPS = [("where", "Where it goes"), ("there", "What's there"), ("see", "How you see it"), ("save", "Save"), ("needs", "What it needs")]

job = json.load(sys.stdin)
i = job["inputs"]


def fail(field: str, why: str):
    print(json.dumps({"errors": {field: why}}, ensure_ascii=False))
    sys.exit()


project = " ".join(str(i.get("project") or "").split())
if not project:
    fail("project", "what HQ is being taught about, in a few words: sauna business")
step = str(i.get("step") or "offer").strip()
keys = [k for k, _ in STEPS]
if step != "offer" and step not in keys:
    fail("step", "offer, or one of: " + ", ".join(keys))
try:
    done = json.loads(i.get("done") or "{}")
except json.JSONDecodeError:
    done = None
if not isinstance(done, dict) or set(done) - set(keys):
    fail("done", 'JSON: {"where": "new domain"}, keyed by the finished steps: ' + ", ".join(keys))
reads = " ".join(str(i.get("reads") or "").split())

if step == "offer":
    block = {"type": "teach", "project": project, "step": "offer", "reads": reads,
             "start": f"Start teaching HQ about {project}"}
    summary = f"Asked: teach HQ about {project}?"
else:
    now = keys.index(step)
    rows = []
    for n, (k, name) in enumerate(STEPS):
        said = " ".join(str(done.get(k) or "").split())
        state = "skipped" if said == "skipped" else "done" if n < now else "now" if n == now else "next" if n == now + 1 else ""
        rows.append({"key": k, "name": name, "state": state, "text": "" if said == "skipped" else said})
    block = {"type": "teach", "project": project, "step": step, "n": now + 1, "of": len(STEPS), "steps": rows}
    summary = f"Teaching HQ about {project}: {STEPS[now][1]} ({now + 1} of {len(STEPS)})"
print(json.dumps({"result": f"## Summary\n{summary}.\n\n```hq-block\n{json.dumps(block, ensure_ascii=False)}\n```\n",
                  "summary": summary}, ensure_ascii=False))
