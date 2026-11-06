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
REASONS = ["out of date", "double", "hardly used", "wrong place"]  # the tag on a row (HQ review 3a)
PICKS = ["keep", "remove", "change", "talk"]  # the suggestion, picked already; Submit takes it unless you pick another (owner, 2026-11-06)


def line(l, field: str, n: int, need_do: bool = True) -> dict:
    ids = l.get("ids") if isinstance(l, dict) else None
    pick = str(l.get("pick") or "").strip() if isinstance(l, dict) else ""
    if pick and pick not in PICKS:
        fail(field, f"line {n}'s pick (the suggestion) is one of: {', '.join(PICKS)}")
    if need_do and not pick:
        fail(field, f"line {n} needs pick, the suggestion: {', '.join(PICKS)}")
    if need_do and pick == "change" and not str(l.get("fix") or "").strip():
        fail(field, f"line {n} suggests change: fix is the line as it would be")
    if not ids or not all(isinstance(x, int) for x in ids) or not str(l.get("title") or "").strip() or (need_do and not str(l.get("why") or "").strip()):
        fail(field, f"line {n} needs ids (numbers), a title and why, a short sentence")
    again = str(l.get("again") or "").strip()
    if ((need_do and pick != "remove") or again) and again not in TIMES:
        fail(field, f"line {n} needs again, when it's asked about next: {', '.join(TIMES)}")
    reason = str(l.get("reason") or "").strip()
    if reason and reason not in REASONS:
        fail(field, f"line {n}'s reason is one of: {', '.join(REASONS)}")
    return {"ids": ids, "title": str(l["title"]).strip(), "do": str(l.get("do") or "").strip(), "why": str(l.get("why") or "").strip(),
            "reason": reason, "pick": pick, "quick": l.get("quick") is not False,
            "fix": str(l.get("fix") or "").strip(), "domain": str(l.get("domain") or "").strip(), "note": str(l.get("note") or "").strip(),
            "again": again or "3 months", "archives": bool(l.get("archives")) or pick == "remove"}


if i.get("auto") is not None:  # review auto (owner, 2026-11-06): what it did on its own, 9 out of 10 sure or more, each with Undo
    did = []
    for n, l in enumerate(as_list("auto", '[{"domain": "general", "ids": [140], "title": "Dentist 10-20", "did": "Removed: the date has passed", "sure": 10}]'), 1):
        if not isinstance(l, dict) or not l.get("ids") or not all(isinstance(x, int) for x in l["ids"]) or not str(l.get("title") or "").strip() or not str(l.get("did") or "").strip():
            fail("auto", f"line {n} needs its domain, ids (numbers), a title and what it did")
        sure = int(l.get("sure") or 0)
        if sure < 9:
            fail("auto", f"line {n} is {sure} out of 10: below 9 it isn't done on its own, it waits for a review")
        reason = str(l.get("reason") or "").strip()
        if reason and reason not in REASONS:
            fail("auto", f"line {n}'s reason is one of: {', '.join(REASONS)}")
        if not str(l.get("domain") or "").strip():
            fail("auto", f"line {n} needs its domain")
        did.append({"domain": str(l["domain"]).strip(), "ids": l["ids"], "title": str(l["title"]).strip(), "did": str(l["did"]).strip(),
                    "reason": reason, "sure": min(sure, 10), "new": str(l.get("new") or "").strip()})
    waiting = max(int(i.get("waiting") or 0), 0)
    doms = list(dict.fromkeys(d["domain"] for d in did)) or [str(i.get("domain") or "").strip() or "every domain"]
    out({"type": "review-auto", "lines": did, "waiting": waiting, "domains": doms},
        f"Auto review: {len(did)} done, {waiting} for you")

lines = as_list("lines", '[{"ids": [41], "title": "…", "do": "…"}]')
later = [line(l, "later", n, False) for n, l in enumerate(as_list("later", '[{"ids": [41], "domain": "general", "title": "…", "note": "…"}]'), 1)]
done = min(max(int(i.get("done") or 0), 0), 5)  # rows your last Submit changed: never more than a block has (owner, 2026-11-06: *✓ 8 done* after 5)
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
rows = sorted((line(l, "lines", n) for n, l in enumerate(lines, 1)), key=lambda r: not r["quick"])  # easiest first (owner, 2026-11-06)
left = max(int(i.get("left") or 0), len(rows))
block = {"type": "review", "domain": domain, "left": left, "lines": rows, "done": done, "later": len(later)}
closed = [m.strip() for m in str(i.get("closed") or "").split(",") if m.strip()]
if not rows and closed and domain not in closed:  # a domain isn't done until it's been read
    fail("lines", f"read {domain} with recall first, then show its lines with closed; if it has nothing to look at, name it in closed too")
if not rows:  # the domain is done: the block shows only the progress
    out(block, f"Review of {domain}: done")
out(block, f"Review of {domain}: {len(rows)} of {left} to look at")
