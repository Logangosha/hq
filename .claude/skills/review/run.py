"""review: draw up to 5 lines to review as one review block (HQ review, owner 2026-10-31), or one saved Talk line to
talk through at the end. Writes nothing."""
import json
import site
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # HQ's folder, for hq.reviewing
sys.path.append(site.getusersitepackages())  # HQ's own packages (yaml): a skill runs isolated (-I), without them

from hq.reviewing import where_it_stands  # noqa: E402

job = json.load(sys.stdin)
i = job["inputs"]


def fail(field: str, why: str):
    print(json.dumps({"errors": {field: why}}, ensure_ascii=False))
    sys.exit()


def out(block: dict, summary: str):
    print(json.dumps({"result": f"## Summary\n{summary}.\n\n```hq-block\n{json.dumps(block, ensure_ascii=False)}\n```\n",
                      "summary": summary}, ensure_ascii=False))
    sys.exit()


def as_list(field: str, example: str) -> list:
    try:
        v = json.loads(i.get(field) or "[]")
    except json.JSONDecodeError:
        fail(field, "JSON: " + example)
    if not isinstance(v, list):
        fail(field, "JSON: " + example)
    return v


TIMES = ["1 week", "2 weeks", "1 month", "3 months", "6 months", "1 year", "2 years", "never"]


def line(l, field: str, n: int, need_do: bool = True) -> dict:
    ids = l.get("ids") if isinstance(l, dict) else None
    if not ids or not all(isinstance(x, int) for x in ids) or not str(l.get("title") or "").strip() or (need_do and not str(l.get("do") or "").strip()):
        fail(field, f"line {n} needs ids (numbers), a title and what it would do")
    again = str(l.get("again") or "").strip()
    if (need_do or again) and again not in TIMES:
        fail(field, f"line {n} needs again, when it's asked about next: {', '.join(TIMES)}")
    return {"ids": ids, "title": str(l["title"]).strip(), "do": str(l.get("do") or "").strip(), "why": str(l.get("why") or "").strip(),
            "fix": str(l.get("fix") or "").strip(), "domain": str(l.get("domain") or "").strip(), "note": str(l.get("note") or "").strip(),
            "again": again or "3 months", "archives": bool(l.get("archives"))}


lines = as_list("lines", '[{"ids": [41], "title": "…", "do": "…"}]')
later = [line(l, "later", n, False) for n, l in enumerate(as_list("later", '[{"ids": [41], "domain": "general", "title": "…", "note": "…"}]'), 1)]
done = max(int(i.get("done") or 0), 0)
talk = int(i.get("talk") or 0)
domain = str(i.get("domain") or "").strip()
if not domain:
    if lines or talk:
        fail("domain", "the domain being reviewed: general")
    stands = where_it_stands()  # no block: tells the agent where the review stands, before a plain *review*
    print(json.dumps({"result": f"## Summary\n{stands}\n", "summary": "Where HQ review stands"}, ensure_ascii=False))
    sys.exit()

if talk:  # every domain is looked at: the saved Talk lines, one at a time (owner, 2026-10-31)
    if not 1 <= talk <= len(later):
        fail("talk", f"which saved line to talk through: 1 to {len(later)}")
    if not str(i.get("take") or "").strip():
        fail("take", "what you'd do with it, or your answer to what was said")
    t = later[talk - 1]
    out({"type": "review", "domain": domain, "done": done, "later": len(later), "talk": talk,
         "line": {**t, "take": str(i["take"]).strip()}}, f"Talk through {talk} of {len(later)}: {t['title']}")

if len(lines) > 5 or (not lines and int(i.get("left") or 0)):
    fail("lines", "1 to 5 lines (5 at a time); none only with left 0, when the domain is done")
rows = [line(l, "lines", n) for n, l in enumerate(lines, 1)]
left = max(int(i.get("left") or 0), len(rows))
block = {"type": "review", "domain": domain, "left": left, "lines": rows, "done": done, "later": len(later)}
closed = [m.strip() for m in str(i.get("closed") or "").split(",") if m.strip()]
if not rows and closed and domain not in closed:  # a domain isn't done until it's been read
    fail("lines", f"read {domain} with recall first, then show its lines with closed; if it has nothing to look at, name it in closed too")
if not rows:  # the domain is done: the block shows only the progress
    out(block, f"Review of {domain}: done")
out(block, f"Review of {domain}: {len(rows)} of {left} to look at")
