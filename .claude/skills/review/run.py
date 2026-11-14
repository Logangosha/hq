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


if i.get("balance") is not None:  # step 2i: a domain's sections, too big or too small, once its lines are done
    from hq.balancing import flagged, plan
    from hq.domains import load_domains
    from hq.memory import is_memory, memory_path, sections
    from hq.parts import load_sources
    domain = str(i.get("domain") or "").strip()
    if not domain:
        fail("domain", "the domain whose sections these are: gauchat-finances")
    items = as_list("balance", '[{"section": "debts", "do": "merge", "into": "accounts", "why": "…"}]')
    flags = {f["section"]: f for f in flagged(domain)}
    if not items:
        if not flags:
            out_text = f"{domain}'s sections are in balance: go on to the next domain."
        else:
            out_text = (f"Sections HQ flags in {domain}: " + "; ".join(f"{f['section']} · {f['n']} current line{'' if f['n'] == 1 else 's'} · {f['reason']}" for f in flags.values())
                        + ". Show your suggestion for each with balance (split by a word in its titles, merge into another section, or keep), then go on.")
        print(json.dumps({"result": f"## Summary\n{out_text}\n", "summary": f"Balance of {domain}: {len(flags)} flagged"}, ensure_ascii=False))
        sys.exit()
    rows, why = plan(domain, items)
    if why:
        fail("balance", why)
    for r in rows:
        r["reason"] = flags.get(r["section"], {}).get("reason", "")
    if str(i.get("every") or "").lower() in ("true", "yes", "1"):  # review everything: every section, keeps too
        d = next(x for x in load_domains() if x["name"] == domain)
        src = next(s for s in load_sources(d) if is_memory(s))
        given = {r["section"] for r in rows}
        rows += [{"section": s["name"], "n": s["count"], "do": "keep", "why": "looks right", "reason": "", "plain": True}
                 for s in sections(d, memory_path(d, src)) if s["name"] not in given]
    out({"type": "review-balance", "domain": domain, "items": rows, "every": str(i.get("every") or "").lower() in ("true", "yes", "1")},
        f"Balance of {domain}: {sum(1 for r in rows if r['do'] != 'keep')} to change")

if i.get("archive") is not None:  # step 2j: a quiet domain's Archive or merge card, or on asking ("archive paycom")
    from hq import archiving
    from hq.domains import load_domains
    domain = str(i.get("domain") or "").strip()
    d = next((x for x in load_domains() if x["name"] == domain), None)
    if d is None:
        fail("domain", "the domain to archive or merge: paycom")
    if domain in archiving.KEEP_OUT or d.get("archived"):
        fail("domain", f"{domain} is archived already" if d.get("archived") else f"{domain} can't be archived: HQ needs it")
    pick = str(i.get("pick") or "archive").strip()
    if pick not in archiving.CHOICES:
        fail("pick", f"your suggestion, one of: {', '.join(archiving.CHOICES)}")
    days = archiving.quiet(domain)
    out({"type": "review-archive", "domain": domain, "holds": d["purpose"], "quiet": days, "pick": pick, "why": str(i.get("why") or "").strip(),
         "rows": archiving.guess(domain), "targets": archiving.targets(domain), "lines": sum(archiving.lines_of(d).values())},
        f"Archive or merge {domain}" + (f": quiet {days} days" if days else ""))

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
    from hq.balancing import waiting as sections_waiting
    out({"type": "review-auto", "lines": did, "waiting": waiting, "domains": doms, "sections": sections_waiting()},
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
from hq.balancing import unbalanced  # noqa: E402
waits = unbalanced(list(dict.fromkeys(closed + ([domain] if not rows else []))))
if waits:  # a domain isn't done until its flagged sections are balanced (step 2i)
    d, f = next(iter(waits.items()))
    fail("balance", f"{d} isn't done yet: HQ flags " + "; ".join(f"{x['section']} · {x['n']} current line{'' if x['n'] == 1 else 's'} · {x['reason']}" for x in f)
         + f". First run hq/review with domain {d} and balance: your suggestion for each (split by a word in its titles, merge into another section, or keep); then go on.")
from hq.archiving import unasked  # noqa: E402
quiets = unasked(list(dict.fromkeys(closed + ([domain] if not rows else []))))
if quiets:  # a quiet domain isn't done until its Archive or merge card was drawn (step 2j)
    d, days = next(iter(quiets.items()))
    fail("archive", f"{d} isn't done yet: it's been quiet {days} days (nothing saved or read). First run hq/review with "
         f"domain {d} and archive yes (and pick: archive, merge, keep or later, with why): the Archive or merge card; then go on.")
if not rows:  # the domain is done: the block shows only the progress
    out(block, f"Review of {domain}: done")
out(block, f"Review of {domain}: {len(rows)} of {left} to look at")
