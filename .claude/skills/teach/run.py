"""teach: draw the Teach HQ card, the strip of where teaching HQ about a project stands, or the Get to know it block
(Teach HQ 1a, 2a, 2b; owner 2026-11-25). Writes nothing."""
import ast
import json
import sys

STEPS = [("know", "Get to know it"), ("save", "Save")]  # the home is proposed at Save, after the research (owner, 2026-11-25); no What it needs (owner, 2026-11-27)

job = json.load(sys.stdin)
i = job["inputs"]


def fail(field: str, why: str):
    print(json.dumps({"errors": {field: why}}, ensure_ascii=False))
    sys.exit()


def as_json(field: str, kind: type, example: str):
    """JSON text, or the object itself (owner, 2026-11-25: advisor sent objects twice); a Python-style dict too."""
    v = i.get(field) or kind()
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except json.JSONDecodeError:
            try:
                v = ast.literal_eval(v)
            except (ValueError, SyntaxError):
                v = None
    if not isinstance(v, kind):
        fail(field, "JSON: " + example)
    return v


project = " ".join(str(i.get("project") or "").split())
if not project:
    fail("project", "what HQ is being taught about, in a few words: sauna business")
step = str(i.get("step") or "offer").strip()
keys = [k for k, _ in STEPS]
if step != "offer" and step not in keys:
    fail("step", "offer, or one of: " + ", ".join(keys))
done = as_json("done", dict, '{"know": "16 files, 4 answers"}')
done.pop("where", None)  # step 1 before 2b's change: the home is now part of Save
if set(done) - set(keys):
    fail("done", 'JSON: {"know": "16 files, 4 answers"}, keyed by the finished steps: ' + ", ".join(keys))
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
    if step == "know":  # Get to know it (2a): what it found, and a few questions rooted in it
        found = as_json("found", list, '[{"label": "What it is", "text": "a Python simulation of …"}]')
        found = [{"label": " ".join(str(f.get("label") or "").split()), "text": " ".join(str(f.get("text") or "").split())}
                 for f in found if isinstance(f, dict)]
        if any(not f["label"] or not f["text"] for f in found) or len(found) > 8:
            fail("found", "up to 8 rows, each a label and a text: what it is, how it runs, where it stands")
        qs = [" ".join(str(q).split()) for q in as_json("questions", list, '["What did Dr. Bannish want to learn from it?"]')]
        if not 1 <= len([q for q in qs if q]) <= 5 or not all(qs):
            fail("questions", "1 to 5 questions, each rooted in what you found or what HQ knows")
        block |= {"found": found, "read": " ".join(str(i.get("read") or "").split()), "questions": qs}
nxt = ""
if step == "know":  # Save's guide comes with Get to know it, not on the card (owner, 2026-11-25)
    import re
    from pathlib import Path
    body = (Path(__file__).parent / "SKILL.md").read_text(encoding="utf-8").split("\n---\n", 1)[-1]
    m = re.search(r"^## Save\n(.*?)(?=^## |\Z)", body, re.S | re.M)
    nxt = "\n## Next, once their answers are in\n" + " ".join(m.group(1).split()) + "\n" if m else ""
elif step == "offer":
    nxt = "\nWait for their Start: HQ then opens the folder to you and hands you step 1's guide.\n"
print(json.dumps({"result": f"## Summary\n{summary}.\n\n```hq-block\n{json.dumps(block, ensure_ascii=False)}\n```\n{nxt}",
                  "summary": summary}, ensure_ascii=False))
