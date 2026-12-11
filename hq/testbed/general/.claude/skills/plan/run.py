"""plan: our seasons and their goals (step 12d-1), each sprint's focus and its to-dos (12d-2),
the morning brief's Today's list (D2). Every change is a new row in
`plan`; the latest row for a kind and id is the thing now, so nothing is ever edited and what it was stays.
Seasons are made of whole two-week sprints (sprint 1 starts Sun 2026-10-25; owner, 2026-11-22: Sunday to
the second Saturday): a season starts with the sprint its first day falls in (never before sprint 1), so Fall 2026 is
10-25 – 12-19 and Winter 2027 starts Sun 12-20. A check-in is due the Sunday after its sprint's last day."""
import json
import sys
from datetime import date, timedelta

got = json.load(sys.stdin)
i, rows = got["inputs"], list(got["sources"].get("plan") or [])
SPRINT1 = date(2026, 10, 25)  # a Sunday (owner, 2026-11-22)
FIRST = {"spring": (3, 20), "summer": (6, 21), "fall": (9, 22), "winter": (12, 21)}  # winter's is in the year before its name
ORDER = ["winter", "spring", "summer", "fall"]
STATUS = ["to do", "doing", "done", "dropped", "carried"]
TODO = ["to do", "doing", "waiting", "done", "dropped", "moved"]
STARTER = [
    {"title": "Park and playground", "where": "outside"},
    {"title": "Zoo with a friend's pass", "where": "outside", "yes": True},
    {"title": "Friend's house", "where": "inside", "yes": True},
    {"title": "Grandma's house", "where": "inside", "yes": True},
    {"title": "Museum with a friend's pass", "where": "inside", "yes": True},
    {"title": "Library story time", "where": "inside", "tag": "Wed"},
    {"title": "Grocery run together", "where": "inside", "tag": "errand"},
    {"title": "Trampoline park", "where": "inside", "paid": True},
    {"title": "Bubbles in the yard", "where": "outside"},
    {"title": "Walk to the mailbox", "where": "outside"},
    {"title": "Play-doh at the table", "where": "inside"},
    {"title": "Blocks and books", "where": "inside"},
    {"title": "Bath-time bubbles early", "where": "inside"},
]  # Suzy's starter activities (owner, 2026-11-23), kept the same as hq/plan.py's SUZY_STARTER


SUZY_AT = {"morning": "09:00", "afternoon": "16:00"}  # her picks' calendar times, as Today's checklist has them (hq/plan.py)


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
    if i.get("went") is not None:  # 12d-5: How did the season go?
        row["went"] = i["went"].strip()
    if i.get("state") == "on":  # starting a season closes the one before it (its review is done)
        y, nm = int(sid[:4]), sid[5:]
        before = f"{y - 1}-fall" if nm == "winter" else f"{y}-{ORDER[ORDER.index(nm) - 1]}"
        old = now("season").get(before)
        if old and old.get("state") != "done":
            closed = dict(old, state="done")
            rows.append(closed)
            actions.append({"add_row": {"source": "plan", "row": closed}})
    said = {"on": f"Started {name}", "done": f"Closed {name}"}.get(i.get("state") or "",
                                                                  f"Saved how {name} went" if i.get("went") is not None else f"Changed {name}")
elif do == "era":  # 12d-5b: the era above the seasons (owner, 2026-11-17); one at a time, vague on purpose
    eras = now("era")
    on = next((e for e in eras.values() if e.get("state") == "on"), None)
    if i.get("id") is not None and i["id"] not in eras:
        fail("id", f"no era #{i['id']}")
    old = eras.get(i["id"]) if i.get("id") is not None else on
    row = dict(old or {"kind": "era", "id": max(eras, default=0) + 1, "title": "", "until": "", "focus": "", "limits": [], "state": "on",
                       "start": date.today().isoformat()})
    for k in ("title", "until", "focus"):
        if i.get(k) is not None:
            row[k] = i[k].strip()
    if i.get("limits") is not None:
        row["limits"] = limits_of(i["limits"])
    if i.get("state"):
        row["state"] = i["state"]
    if not row.get("title"):
        fail("title", "needed: the era's name, like The build years")
    said = (f"Ended the era: {row['title']}" if i.get("state") == "done" else f"Changed the era: {row['title']}" if old
            else f"Started the era: {row['title']}")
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
        fail("sprint", "needed: the sprint's number (1 starts 2026-10-25)")
    row = dict(now("sprint").get(n) or {"kind": "sprint", "id": n, "focus": ""})
    start = SPRINT1 + timedelta(days=14 * (n - 1))
    row.update({"start": start.isoformat(), "end": (start + timedelta(days=13)).isoformat()})
    if i.get("focus") is not None:
        row["focus"] = i["focus"].strip()
    if i.get("went") is not None:  # 12d-4: How did it go?, kept with the sprint
        row["went"] = i["went"].strip()
    if i.get("state"):
        row["state"] = i["state"]
    said = (f"Checked in sprint {n}" if i.get("state") == "done" else f"Saved how sprint {n} went" if i.get("went") is not None
            else f"Changed sprint {n}'s focus")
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
elif do == "item":  # the morning brief's Today's list (D2, owner 2026-11-23): small things for one day, ticked off
    items = now("item")
    if i.get("id") is not None and i["id"] not in items:
        fail("id", f"no item #{i['id']} on a day's list")
    old = items.get(i.get("id"))
    ref = (i.get("ref") or "").strip()  # a tick on Today for a calendar event or Suzy's pick (owner, 2026-11-23): one row per day and ref
    if ref and not old:
        on = (i.get("day") or "").strip() or date.today().isoformat()
        old = next((t for t in items.values() if t.get("ref") == ref and t["day"] == on), None)
    row = dict(old or {"kind": "item", "id": max(items, default=0) + 1, "day": date.today().isoformat(), "title": "", "status": "to do"})
    if ref:
        row["ref"] = ref
    if i.get("title") is not None:
        row["title"] = i["title"].strip()
    if (i.get("day") or "").strip():
        try:
            row["day"] = date.fromisoformat(i["day"].strip()).isoformat()
        except ValueError:
            fail("day", "a day like 2026-11-23")
    if i.get("status") is not None:
        row["status"] = i["status"].strip()
    if not row["title"]:
        fail("title", "needed: what it is")
    if row["status"] not in ("to do", "done", "dropped"):
        fail("status", "item: to do, done or dropped")
    said = (f"Added to the list for {row['day'][5:]}: {row['title']}" if not old else
            {"done": "Ticked", "dropped": "Took off the list", "to do": "Unticked" if old["status"] == "done" else "Changed"}[row["status"]] + f": {row['title']}")
elif do == "activity":  # Suzy's activities (owner, 2026-11-23): what her picks choose from; add, change or take one off
    acts = now("activity")
    if not acts:  # the first change: the starter list (the same as hq/plan.py's SUZY_STARTER) becomes the list
        for k, a in enumerate(STARTER, 1):
            r0 = {"kind": "activity", "id": k, "title": a["title"], "where": a["where"], "tag": a.get("tag", ""),
                  "yes": bool(a.get("yes")), "paid": bool(a.get("paid")), "status": "on"}
            rows.append(r0)
            actions.append({"add_row": {"source": "plan", "row": r0}})
        acts = now("activity")
    if i.get("id") is not None and i["id"] not in acts:
        fail("id", f"no activity #{i['id']}")
    old = acts.get(i.get("id"))
    row = dict(old or {"kind": "activity", "id": max(acts, default=0) + 1, "title": "", "where": "inside", "tag": "", "yes": False, "paid": False, "status": "on"})
    if i.get("title") is not None and i["title"].strip():
        row["title"] = i["title"].strip()
    if i.get("where"):
        row["where"] = i["where"].strip().lower()
    if i.get("tag") is not None:
        row["tag"] = i["tag"].strip()
    if i.get("needs_yes"):
        row["yes"] = i["needs_yes"].strip().lower() == "yes"
    if i.get("paid"):
        row["paid"] = i["paid"].strip().lower() == "yes"
    if i.get("status") == "dropped":
        row["status"] = "dropped"
    if not row["title"]:
        fail("title", "needed: what the activity is")
    if row["where"] not in ("outside", "inside"):
        fail("where", "outside or inside")
    said = (f"Took off Suzy's list: {row['title']}" if row["status"] == "dropped" else
            f"Added to Suzy's list: {row['title']}" if not old else f"Changed on Suzy's list: {row['title']}")
elif do == "week":  # the week plan (owner, 2026-11-23): what the week is about, and Done planning
    d = (i.get("day") or "").strip() or date.today().isoformat()
    try:
        d0 = date.fromisoformat(d)
    except ValueError:
        fail("day", "a day like 2026-11-29")
    sun = (d0 - timedelta(days=(d0.weekday() + 1) % 7)).isoformat()  # weeks run Sunday to Saturday, like the sprints
    row = dict(now("week").get(sun) or {"kind": "week", "id": sun, "focus": "", "state": "draft"})
    if i.get("focus") is not None:
        row["focus"] = i["focus"].strip()
    if i.get("state"):
        row["state"] = i["state"]
    said = f"Planned the week of {sun[5:]}" if i.get("state") == "done" else f"Saved what the week of {sun[5:]} is about"
elif do == "suzy":  # the morning brief's Suzy block (D3, owner 2026-11-23): a day's morning and afternoon, each with a backup
    SLOTS = {"morning": "morning", "morning_backup": "morning backup", "afternoon": "afternoon", "afternoon_backup": "afternoon backup"}
    d = (i.get("day") or "").strip() or date.today().isoformat()
    try:
        d = date.fromisoformat(d).isoformat()
    except ValueError:
        fail("day", "a day like 2026-11-23")
    slot = (i.get("slot") or "").strip()
    if slot not in SLOTS:
        fail("slot", "morning, morning_backup, afternoon or afternoon_backup")
    row = dict(now("suzy").get(d) or {"kind": "suzy", "id": d, **{k: "" for k in SLOTS}})
    row[slot] = (i.get("title") or "").strip()
    said = f"Suzy's {SLOTS[slot]} on {d[5:]}: {row[slot] or 'nothing'}"
    if slot in ("morning", "afternoon"):  # her pick is an event in the calendar too (owner, 2026-11-29): added, changed, removed with it
        cal = list(got["sources"].get("calendar") or [])
        ev = {}
        for r in cal:
            ev[r["id"]] = r
        key = f"{d}:{slot}"
        mine = next((r for r in ev.values() if r.get("suzy") == key and not r.get("removed")), None)
        pick = row[slot] if row[slot] not in ("", "-") else ""
        e = None
        if pick and not mine:
            e = {"id": max((r["id"] for r in cal), default=0) + 1, "date": d, "time": SUZY_AT[slot], "title": f"Suzy: {pick}",
                 "note": "", "removed": False, "suzy": key}
        elif pick and mine["title"] != f"Suzy: {pick}":
            e = dict(mine, title=f"Suzy: {pick}")
        elif not pick and mine:
            e = dict(mine, removed=True)
        if e:
            actions.append({"add_row": {"source": "calendar", "row": e}})
if do != "show":
    rows.append(row)
    actions.append({"add_row": {"source": "plan", "row": row}})

seasons, goals = now("season"), now("goal")
era = next((e for e in now("era").values() if e.get("state") == "on"), None)
bigs = (got.get("guides") or {}).get("goals") or []  # What guides us' goals, every domain (12d-5b-4): the era's big goals
lines = []
if era:
    lines.append(f"- Era: {era['title']}" + (f" (until {era['until']})" if era.get("until") else "") + f": {era.get('focus') or 'no focus yet'}")
    lines += [f"  - Limit: {l['text']}" + (f" (until {l['until']})" if l.get("until") else "") for l in era.get("limits") or []]
lines += [f"  - Big goal {b['key']}: {b['title']}" + (f" · done looks like: {b['done']}" if b.get("done") else "") for b in bigs]
for sid in sorted(seasons):
    s = seasons[sid]
    lines.append(f"- {s['name']} ({s['start']} – {s['end']}, {s['state']}): {s.get('focus') or 'no focus yet'}")
    for g in sorted((g for g in goals.values() if g["season"] == sid), key=lambda g: g["id"]):
        lines.append(f"  - #{g['id']} {g['title']} ({g['status']}) → {(g.get('big') or {}).get('title', 'on its own')}")
todos = now("todo")
for n in sorted({t["sprint"] for t in todos.values()}):
    lines.append(f"- Sprint {n}: " + ", ".join(f"#{t['id']} {t['title']} ({t['status']})" for t in sorted(todos.values(), key=lambda t: t["id"])
                                             if t["sprint"] == n and t["status"] not in ("dropped", "moved")))
day = date.today().isoformat()
mine = [t for t in now("item").values() if t["day"] == day and t["status"] != "dropped"]
lines.append(f"- Today's list ({day}): " + (", ".join(f"#{t['id']} {t['title']} ({t['status']})" for t in sorted(mine, key=lambda t: t["id"])) or "nothing yet"))
summary = said or f"{len(seasons)} season{'s' if len(seasons) != 1 else ''}"


def day_line(d: date) -> str:
    """One day's list items and the sprint to-dos set for it, each with its # (show today and week)."""
    its = sorted((t for t in now("item").values() if t["day"] == d.isoformat() and t["status"] != "dropped"), key=lambda t: t["id"])
    tds = sorted((t for t in todos.values() if t.get("day") == d.isoformat() and t["status"] not in ("dropped", "moved")), key=lambda t: t["id"])
    out = f"{d:%a %m-%d}: " + (", ".join(f"#{t['id']} {t['title']} ({t['status']})" for t in its) or "nothing on its list")
    return out + ("; to-dos: " + ", ".join(f"#{t['id']} {t['title']} ({t['status']})" for t in tds) if tds else "")


card = ""
view = i.get("view") or ("check-in" if i.get("sprint") else "review")
cards = []
if do == "show" and view == "due":  # 12d-6: what the Sunday schedule brings: the sprint's check-in, and on a season's last Sunday its review
    n = int(i.get("sprint") or sprint_of(date.today() - timedelta(days=1)))  # on Sunday, the sprint that ended yesterday
    end = SPRINT1 + timedelta(days=14 * (n - 1) + 13)
    due = end + timedelta(days=1)
    sp = now("sprint").get(n) or {}
    mine = [t for t in todos.values() if t["sprint"] == n and t["status"] not in ("dropped", "moved")]
    if sp.get("state") != "done":
        cards.append({"type": "plan-card", "label": f"Sprint {n} check-in", "icon": "published_with_changes", "href": f"/d/general/checkin/{n}",
                      "note": f"{sum(t['status'] == 'done' for t in mine)} of {len(mine)} to-dos done · Sun {due:%m-%d}", "sprint": n})
    for sid in sorted(seasons) + [f"{end.year}-{nm}" for nm in FIRST] + [f"{end.year + 1}-winter"]:
        try:
            name, start, last = span(sid)
        except SystemExit:
            continue
        if last == end and (seasons.get(sid) or {}).get("state") != "done" and not any(c.get("season") == sid for c in cards):
            gs = [g for g in goals.values() if g["season"] == sid and g["status"] in ("to do", "doing", "done")]
            cards.append({"type": "plan-card", "label": f"{name} review", "icon": "eco", "href": f"/d/general/review/{sid}",
                          "note": f"{sum(g['status'] == 'done' for g in gs)} of {len(gs)} season goals done · Sun {due:%m-%d}", "season": sid})
    summary = " and ".join(c["label"] for c in cards) + " due" if cards else f"Nothing due: sprint {n} is checked in"
if view == "due":
    pass  # its cards are above
elif do == "show" and view == "era":  # the era itself, in the chat (12d-5b-4, owner 2026-11-24)
    if not era:
        fail("view", "no era yet: name it first (do era with title)")
    says = (f"until {era['until']} · " if era.get("until") else "") + f"{len(bigs)} big goal{'s' if len(bigs) != 1 else ''}" + (
        f" · focus: {era['focus']}" if era.get("focus") else "")
    card = {"type": "plan-card", "label": f"Era · {era['title']}", "note": says, "icon": "landscape", "href": "/d/general/era", "page": True}
    summary = f"Era · {era['title']}: {says}"
elif do == "show" and view == "week":  # the week plan, shown in its chat (owner, 2026-11-23)
    d0 = date.fromisoformat(i["day"]) if i.get("day") else date.today()
    sun = d0 - timedelta(days=(d0.weekday() + 1) % 7)
    w = now("week").get(sun.isoformat()) or {}
    says = ("planned" if w.get("state") == "done" else "not planned yet") + (f" · {w['focus']}" if w.get("focus") else "")
    card = {"type": "plan-card", "label": f"Week of {sun:%a %m-%d}", "note": says, "icon": "date_range", "href": "/week", "page": True}
    summary = f"The week of {sun:%a %m-%d}: {says}"
    sz = now("suzy")  # Suzy's picks each day (owner, 2026-11-29: advisor said *I can't see Suzy's picks for each day*)
    pick = lambda d, k: (sz.get(d) or {}).get(k) or ""
    days = [sun + timedelta(days=k) for k in range(7)]
    summary += "\nSuzy's week (also on the calendar, 9:00 and 16:00): " + "; ".join(
        f"{d:%a %m-%d} " + (", ".join(f"{k} {'free' if pick(d.isoformat(), k) == '-' else pick(d.isoformat(), k)}"
                                     for k in ("morning", "afternoon") if pick(d.isoformat(), k)) or "nothing picked") for d in days)
    summary += "\nEach day (its list; sprint to-dos set for it):\n" + "\n".join(f"- {day_line(d)}" for d in days)  # owner, 2026-12-07: advisor couldn't see a day's items
elif do == "show" and view == "today":  # the morning brief, shown in the day's chat (D2, owner 2026-11-23)
    day = date.fromisoformat(i["day"]) if i.get("day") else date.today()  # any day's list (owner, 2026-12-07: day was ignored)
    mine = sorted((t for t in now("item").values() if t["day"] == day.isoformat() and t["status"] != "dropped"), key=lambda t: t["id"])
    n = sprint_of(day)
    left = [t for t in todos.values() if t["sprint"] == n and t["status"] not in ("done", "dropped", "moved")]
    whose = "today's" if day == date.today() else f"{day:%a %m-%d}'s"
    says = (f"Sprint {n}: {len(left)} to-do{'s' if len(left) != 1 else ''} left · {whose} list: "
            f"{sum(t['status'] == 'done' for t in mine)} of {len(mine)} done")
    card = {"type": "plan-card", "label": f"{'Today' if day == date.today() else 'Day'} · {day:%a %m-%d}", "note": says, "icon": "wb_sunny",
            "href": "/today" + ("" if day == date.today() else f"?day={day}"), "page": True}
    summary = f"{'Today' if day == date.today() else 'The day'}'s brief, {day:%a %m-%d}: {says}\n{day_line(day)}"
elif do == "show" and i.get("sprint") and view == "sprint":  # the sprint itself, in the chat (owner, 2026-11-16)
    n = int(i["sprint"])
    mine = [t for t in todos.values() if t["sprint"] == n and t["status"] not in ("dropped", "moved")]
    sp = now("sprint").get(n) or {}
    says = f"{sum(t['status'] == 'done' for t in mine)} of {len(mine)} to-dos done" + (f" · focus: {sp['focus']}" if sp.get("focus") else "")
    card = {"type": "plan-card", "label": f"Sprint {n}", "note": says, "icon": "view_week", "href": f"/d/general/sprint/{n}", "page": True}
    summary = f"Sprint {n}: {says}"
elif do == "show" and i.get("season") and view == "season":  # the season itself, in the chat
    sid = i["season"]
    name, start, end = span(sid)
    gs = [g for g in goals.values() if g["season"] == sid and g["status"] in ("to do", "doing", "done")]
    s0 = seasons.get(sid) or {}
    says = f"{sum(g['status'] == 'done' for g in gs)} of {len(gs)} season goals done" + (f" · focus: {s0['focus']}" if s0.get("focus") else "")
    card = {"type": "plan-card", "label": name, "note": says, "icon": "eco", "href": f"/d/general/season/{sid}", "page": True}
    summary = f"{name}: {says}"
elif do == "show" and i.get("sprint"):  # 12d-3: the check-in, as a card in advisor's chat
    n = int(i["sprint"])
    mine = [t for t in todos.values() if t["sprint"] == n and t["status"] not in ("dropped", "moved")]
    left = [t for t in mine if t["status"] != "done"]
    sp = now("sprint").get(n) or {}
    end = SPRINT1 + timedelta(days=14 * (n - 1) + 13)
    says = (f"{len(mine) - len(left)} of {len(mine)} to-dos done" + (f" · not done: {', '.join(t['title'] for t in left)}" if left else "")
            + (" · checked in" if sp.get("state") == "done" else f" · due Sun {end + timedelta(days=1):%m-%d}"))
    card = {"type": "plan-card", "label": f"Sprint {n} check-in", "note": says, "icon": "published_with_changes", "href": f"/d/general/checkin/{n}"}
    summary = f"Sprint {n} check-in: {says}" + (f"; how it went: {sp['went']}" if sp.get("went") else "")
elif do == "show" and i.get("season"):  # 12d-3: the season review, as a card
    sid = i["season"]
    name, start, end = span(sid)
    gs = [g for g in goals.values() if g["season"] == sid and g["status"] in ("to do", "doing", "done")]
    says = f"{sum(g['status'] == 'done' for g in gs)} of {len(gs)} season goals done · " + (
        "reviewed" if (seasons.get(sid) or {}).get("state") == "done" else f"due Sun {end + timedelta(days=1):%m-%d}")
    card = {"type": "plan-card", "label": f"{name} review", "note": says, "icon": "eco", "href": f"/d/general/review/{sid}"}
    summary = f"{name} review: {says}"
cards = cards or ([card] if card else [])
result = f"## Summary\n{summary}.\n\n" + "".join(f"## {c['label']}\n```hq-block\n{json.dumps(c, ensure_ascii=False)}\n```\n\n" for c in cards) + \
    "## Seasons\n" + ("\n".join(lines) if lines else "- none yet") + "\n"
print(json.dumps({"actions": actions, "summary": summary, "result": result}, ensure_ascii=False))
