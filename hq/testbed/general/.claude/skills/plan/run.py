"""plan: our seasons and their goals (step 12d-1), each sprint's focus and its to-dos (12d-2). Every change is a new row in
`plan`; the latest row for a kind and id is the thing now, so nothing is ever edited and what it was stays.
Seasons are made of whole two-week sprints (sprint 1 starts Mon 2026-10-26): a season starts with the sprint its
first day falls in (never before sprint 1), so Fall 2026 is 10-26 – 12-20 and Winter 2027 starts Mon 12-21."""
import json
import sys
from datetime import date, timedelta

got = json.load(sys.stdin)
i, rows = got["inputs"], list(got["sources"].get("plan") or [])
SPRINT1 = date(2026, 10, 26)
FIRST = {"spring": (3, 20), "summer": (6, 21), "fall": (9, 22), "winter": (12, 21)}  # winter's is in the year before its name
ORDER = ["winter", "spring", "summer", "fall"]
STATUS = ["to do", "doing", "done", "dropped", "carried"]
TODO = ["to do", "doing", "waiting", "done", "dropped", "moved"]


def fail(field: str, why: str):
    print(json.dumps({"errors": {field: why}}, ensure_ascii=False))
    sys.exit()


def sprint_of(d: date) -> int:
    return (d - SPRINT1).days // 14 + 1


def first_day(year: int, name: str) -> date:
    m, d = FIRST[name]
    return date(year - 1 if name == "winter" else year, m, d)


def next_of(year: int, name: str) -> tuple[int, str]:
    k = ORDER.index(name)
    return (year + 1, "winter") if name == "fall" else (year, ORDER[k + 1])


def span(sid: str) -> tuple[str, date, date]:
    """'2026-fall' → ('Fall 2026', its first day, its last day), in whole sprints."""
    year, name = int(sid[:4]), sid[5:]
    if name not in FIRST:
        fail("season", f"{sid} isn't a season like 2026-fall")
    start_n = max(1, sprint_of(first_day(year, name)))
    end_n = max(1, sprint_of(first_day(*next_of(year, name))))
    start = SPRINT1 + timedelta(days=14 * (start_n - 1))
    return f"{name.capitalize()} {year}", start, SPRINT1 + timedelta(days=14 * (end_n - 1) - 1)


def now(kind: str) -> dict:
    out = {}
    for r in rows:
        if r.get("kind") == kind:
            out[r["id"]] = r
    return out


def limits_of(text: str | None) -> list:
    """One limit a line: *No pay until 01-11 | 2027-01-11*; after | is when it ends (optional). A lone - is none."""
    out = []
    if (text or "").strip() == "-":
        return out
    for line in (text or "").splitlines():
        t, _, until = line.partition("|")
        if t.strip():
            out.append({"text": t.strip(), "until": until.strip()})
    return out


actions, said = [], ""
do = i.get("do") or "show"
if i.get("id") is not None:
    i["id"] = int(i["id"])
if do == "season":
    sid = i.get("season") or ""
    name, start, end = span(sid)
    row = dict(now("season").get(sid) or {"kind": "season", "id": sid, "focus": "", "limits": [], "state": "draft"})
    row.update({"name": name, "start": start.isoformat(), "end": end.isoformat()})
    if i.get("focus") is not None:
        row["focus"] = i["focus"].strip()
    if i.get("limits") is not None:
        row["limits"] = limits_of(i["limits"])
    if i.get("state"):
        row["state"] = i["state"]
    said = {"on": f"Started {name}", "done": f"Closed {name}"}.get(i.get("state") or "", f"Changed {name}")
elif do in ("goal", "carry"):
    goals = now("goal")
    if i.get("id") is not None and i["id"] not in goals:
        fail("id", f"no season goal #{i['id']}")
    old = goals.get(i.get("id"))
    if do == "carry":
        if not old:
            fail("id", "needed: the season goal to carry")
        year, name = next_of(int(old["season"][:4]), old["season"][5:])
        to = f"{year}-{name}"
        new = dict(old, id=max(goals) + 1, season=to, status="to do", **{"from": old["season"]})
        rows.append(dict(old, status="carried"))
        actions.append({"add_row": {"source": "plan", "row": dict(old, status="carried")}})
        row, said = new, f"Carried to {span(to)[0]}: {old['title']}"
    else:
        row = dict(old or {"kind": "goal", "id": max(goals, default=0) + 1, "status": "to do", "done_when": "", "note": "", "from": ""})
        for k in ("season", "title", "status", "done_when", "note"):
            if i.get(k) is not None:
                row[k] = i[k].strip() if isinstance(i[k], str) else i[k]
        if i.get("big") == "none":  # on its own: a smaller goal that serves no big goal (Finish HQ; owner, 2026-11-16)
            row["big"] = None
        elif i.get("big"):
            dom, _, num = i["big"].partition("#")
            row["big"] = {"domain": dom, "id": int(num) if num.isdigit() else None, "title": (i.get("big_title") or "").strip()}
        if not row.get("title"):
            fail("title", "needed: what the season goal is")
        if "big" not in row:
            fail("big", "needed: the big goal it serves, or none (on its own)")
        if not row.get("season"):
            fail("season", "needed: the season it's in")
        span(row["season"])
        if row["status"] not in STATUS:
            fail("status", f"one of {', '.join(STATUS)}")
        said = (f"Added season goal: {row['title']}" if not old else
                f"{'Dropped' if row['status'] == 'dropped' else 'Changed'} season goal: {row['title']}")
elif do == "sprint":  # 12d-2: a sprint's focus
    n = int(i.get("sprint") or 0)
    if n < 1:
        fail("sprint", "needed: the sprint's number (1 starts 2026-10-26)")
    row = dict(now("sprint").get(n) or {"kind": "sprint", "id": n, "focus": ""})
    start = SPRINT1 + timedelta(days=14 * (n - 1))
    row.update({"start": start.isoformat(), "end": (start + timedelta(days=13)).isoformat()})
    if i.get("focus") is not None:
        row["focus"] = i["focus"].strip()
    said = f"Changed sprint {n}'s focus"
elif do in ("todo", "move"):  # 12d-2: a sprint's to-dos; each serves a season goal, or is a one-off
    todos, goals = now("todo"), now("goal")
    if i.get("id") is not None and i["id"] not in todos:
        fail("id", f"no to-do #{i['id']}")
    old = todos.get(i.get("id"))
    if do == "move":
        if not old:
            fail("id", "needed: the to-do to move")
        to = int(old["sprint"]) + 1
        new = dict(old, id=max(todos) + 1, sprint=to, status="to do", day="", **{"from": old["sprint"]})
        rows.append(dict(old, status="moved"))
        actions.append({"add_row": {"source": "plan", "row": dict(old, status="moved")}})
        row, said = new, f"Moved to sprint {to}: {old['title']}"
    else:
        row = dict(old or {"kind": "todo", "id": max(todos, default=0) + 1, "status": "to do", "goal": None, "day": "", "note": "", "from": ""})
        for k in ("title", "status", "note"):
            if i.get(k) is not None:
                row[k] = i[k].strip()
        if i.get("sprint") is not None:
            row["sprint"] = int(i["sprint"])
        if i.get("goal") is not None:
            g = i["goal"].strip()
            if g in ("", "none", "one-off"):
                row["goal"] = None
            elif not g.isdigit() or int(g) not in goals:
                fail("goal", f"no season goal #{g}")
            else:
                row["goal"] = int(g)
        if i.get("day") is not None:
            d = i["day"].strip()
            if d in ("-", "none", "no day"):
                d = ""
            elif d:
                try:
                    date.fromisoformat(d)
                except ValueError:
                    fail("day", "a day like 2026-11-19, or - for no day")
            row["day"] = d
        if not row.get("title"):
            fail("title", "needed: what the to-do is")
        if not row.get("sprint"):
            fail("sprint", "needed: the sprint it's in")
        if row["status"] not in TODO:
            fail("status", f"one of {', '.join(TODO)}")
        said = (f"Added to-do: {row['title']}" if not old else
                f"{'Dropped' if row['status'] == 'dropped' else 'Changed'} to-do: {row['title']}")
if do != "show":
    rows.append(row)
    actions.append({"add_row": {"source": "plan", "row": row}})

seasons, goals = now("season"), now("goal")
lines = []
for sid in sorted(seasons):
    s = seasons[sid]
    lines.append(f"- {s['name']} ({s['start']} – {s['end']}, {s['state']}): {s.get('focus') or 'no focus yet'}")
    for g in sorted((g for g in goals.values() if g["season"] == sid), key=lambda g: g["id"]):
        lines.append(f"  - #{g['id']} {g['title']} ({g['status']}) → {(g.get('big') or {}).get('title', 'on its own')}")
todos = now("todo")
for n in sorted({t["sprint"] for t in todos.values()}):
    lines.append(f"- Sprint {n}: " + ", ".join(f"#{t['id']} {t['title']} ({t['status']})" for t in sorted(todos.values(), key=lambda t: t["id"])
                                             if t["sprint"] == n and t["status"] not in ("dropped", "moved")))
summary = said or f"{len(seasons)} season{'s' if len(seasons) != 1 else ''}"
result = f"## Summary\n{summary}.\n\n## Seasons\n" + ("\n".join(lines) if lines else "- none yet") + "\n"
print(json.dumps({"actions": actions, "summary": summary, "result": result}, ensure_ascii=False))
