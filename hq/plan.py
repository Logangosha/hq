"""Seasons, sprints and the check-in (step 12d, owner 2026-11-16). Big goals (What guides us) → season goals → sprint
to-dos; each level looks only one level up. Everything is kept in General's `plan` source and changed by its `plan`
skill (so every change is a run in History); this module reads it and builds what the pages show.

12d-1: the season page and its setup. Seasons are made of whole two-week sprints (sprint 1 starts Sun 2026-10-25; owner, 2026-11-22: sprints run Sunday to the second Saturday, so the check-in is the
Sunday morning that starts the next one): a season starts with the sprint its first day falls in, never before
sprint 1, so Fall 2026 is 10-25 – 12-19 and Winter 2027 starts Sun 12-20. Suggestions use no AI: what the last season didn't finish, big goals with nothing."""
import json
import time
from datetime import date, timedelta

from hq.domains import load_domains
from hq.parts import load_skills, load_sources, source_path

HOME = "general"  # where the plan lives
SPRINT1 = date(2026, 10, 25)  # a Sunday (owner, 2026-11-22; was Mon 10-26)
FIRST = {"spring": (3, 20), "summer": (6, 21), "fall": (9, 22), "winter": (12, 21)}  # winter's is in the year before its name
ORDER = ["winter", "spring", "summer", "fall"]
COLS = [("to do", "To do"), ("doing", "Doing"), ("done", "Done")]
TINTS = ["violet", "green", "orange", "aqua", "blue", "pink"]  # a big goal's colour, by its place in What guides us


# ---- dates ------------------------------------------------------------------------------------------------------------

def sprint_of(d: date) -> int:
    return (d - SPRINT1).days // 14 + 1


def sprint_start(n: int) -> date:
    return SPRINT1 + timedelta(days=14 * (n - 1))


def first_day(year: int, name: str) -> date:
    m, d = FIRST[name]
    return date(year - 1 if name == "winter" else year, m, d)


def next_season(sid: str) -> str:
    year, name = int(sid[:4]), sid[5:]
    return f"{year + 1}-winter" if name == "fall" else f"{year}-{ORDER[ORDER.index(name) + 1]}"


def prev_season(sid: str) -> str:
    year, name = int(sid[:4]), sid[5:]
    return f"{year - 1}-fall" if name == "winter" else f"{year}-{ORDER[ORDER.index(name) - 1]}"


def season_span(sid: str) -> dict:
    """'2026-fall' → its name, first and last day, and its sprints (whole ones)."""
    year, name = int(sid[:4]), sid[5:]
    first = max(1, sprint_of(first_day(year, name)))
    nyear, nname = int(next_season(sid)[:4]), next_season(sid)[5:]
    after = max(1, sprint_of(first_day(nyear, nname)))
    return {"id": sid, "name": f"{name.capitalize()} {year}", "start": sprint_start(first), "end": sprint_start(after) - timedelta(days=1),
            "sprints": list(range(first, after))}


def season_of(d: date) -> str:
    """The season a day is in, by the sprints."""
    sid = "2026-fall"
    while d > season_span(sid)["end"]:
        sid = next_season(sid)
    return sid


def md(d: date) -> str:
    return f"{d:%m-%d}"


# ---- what's kept ------------------------------------------------------------------------------------------------------

_SEEN: dict = {}  # owner, 2026-11-23 (the week's day tabs took a second): General and its sources' paths, kept a moment


def _kept(key: str, make, ttl: float = 1.0):
    """make(), kept for ttl seconds: one view reads General's domain and source files once, not twenty times."""
    import time
    hit = _SEEN.get(key)
    if hit and time.monotonic() - hit[0] < ttl:
        return hit[1]
    v = make()
    _SEEN[key] = (time.monotonic(), v)
    return v


def home() -> dict | None:
    return _kept("home", lambda: next((d for d in load_domains() if d["name"] == HOME), None))


def has_plan() -> bool:
    d = home()
    return bool(d and any(s["name"] == "plan" for s in load_sources(d)) and any(k["name"] == "plan" for k in load_skills(d)))


def read_rows(name: str = "plan") -> list[dict]:
    """A General source's rows (plan, calendar), or none."""
    def where():
        d = home()
        src = next((s for s in load_sources(d) if s["name"] == name), None) if d else None
        return source_path(d, src) if src else None
    path = _kept("src:" + name, where)
    return json.loads(path.read_text(encoding="utf-8")) if path and path.is_file() else []


def read_all() -> dict[str, dict]:
    """Each kind (season, goal, sprint, todo) by id: the latest row of each."""
    out = {"season": {}, "goal": {}, "sprint": {}, "todo": {}}
    for r in read_rows():
        out.setdefault(r.get("kind"), {})[r.get("id")] = r
    return out


def read_plan() -> tuple[dict, dict]:
    """(seasons by id, season goals by id): the latest row of each."""
    a = read_all()
    return a["season"], a["goal"]


def big_goals() -> list[dict]:
    """What guides us' goals, each with its key (domain#id) and colour."""
    from hq.guides import read_guides
    bigs = [g | {"key": f"{g['domain']}#{g['id']}", "tint": TINTS[n % len(TINTS)]} for n, g in enumerate(read_guides()["goals"])]
    for b in bigs:  # 12d-5b-2: a big goal changed from its tile is a new line under the same key; season goals that named
        b["was"] = earlier_ids(b)  # an earlier one still serve it (never "no longer a goal")
    return bigs


def earlier_ids(b: dict) -> list[int]:
    """The ids of a big goal's earlier lines: closed ones under the same memory key, in its domain."""
    from hq import memory
    if not b.get("mkey"):
        return []
    d = next((d for d in load_domains() if d["name"] == b["domain"]), None)
    mem = next((s for s in load_sources(d) if memory.is_memory(s)), None) if d else None
    path = memory.memory_path(d, mem) if mem else None
    if path is None or not path.exists():
        return []
    with memory.connect(path) as db:
        return [r["id"] for r in db.execute("select id from items where key = ? and id != ? and true_until is not null",
                                            (b["mkey"], b["id"])).fetchall()]


def run_plan(values: dict) -> tuple[int | None, dict, str | None]:
    """Run the plan skill as you (each change a run in History): (run, form errors, refused)."""
    from hq.runner import Refused, check_inputs, run_skill
    d = home()
    k = next(k for k in load_skills(d) if k["name"] == "plan")
    vals, errors = check_inputs(k, {key: str(v) for key, v in values.items() if v is not None})
    if errors:
        return None, errors, None
    try:
        rid, errors = run_skill(d, k, vals)
    except Refused as e:
        return (e.args[1] if len(e.args) > 1 else None), {}, str(e.args[0])
    return rid, errors, None


# ---- the season page and its setup ------------------------------------------------------------------------------------

def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def season_view(sid: str, today: date | None = None) -> dict:
    """Everything the season page (and its setup) shows."""
    today = today or date.today()
    sp = season_span(sid)
    seasons, goals = read_plan()
    s = seasons.get(sid) or {"focus": "", "limits": [], "state": "new"}
    bigs = big_goals()
    by_key = {b["key"]: b for b in bigs}
    for b in bigs:  # its earlier lines' keys lead to it too (12d-5b-2)
        for old in b.get("was") or []:
            by_key.setdefault(f"{b['domain']}#{old}", b)
    mine = sorted((g for g in goals.values() if g.get("season") == sid), key=lambda g: g["id"])
    live = [g for g in mine if g["status"] in ("to do", "doing", "done")]
    todos = [t for t in read_all()["todo"].values() if t["status"] not in ("dropped", "moved")]
    for g in live:  # how far along, from its to-dos in every sprint (12d-2)
        mine_t = [t for t in todos if t.get("goal") == g["id"]]
        g["along"] = f"{sum(t['status'] == 'done' for t in mine_t)} of {plural(len(mine_t), 'to-do')} done" if mine_t else ""
    own = {"key": "none", "title": "No big goal", "tint": "grey", "own": True}  # a goal of its own, no big goal (the HQ system; owner, 2026-11-16)
    for g in mine:  # a big goal that's no longer one keeps its words, marked
        if g.get("big") is None:
            g["big_tile"] = own
            g["from_name"] = season_span(g["from"])["name"] if g.get("from") else ""
            continue
        b = g.get("big") or {}
        key = f"{b.get('domain')}#{b.get('id')}"
        if key not in by_key:
            by_key[key] = {"key": key, "title": b.get("title") or "?", "tint": "grey", "gone": True}
        g["big_tile"] = by_key[key]
        g["from_name"] = season_span(g["from"])["name"] if g.get("from") else ""
    tiles = []
    for b in bigs + [v for v in by_key.values() if v.get("gone") and any(g["big_tile"] is v for g in live)] + ([own] if any(g["big_tile"] is own for g in live) else []):
        n = sum(1 for g in live if g["big_tile"]["key"] == b["key"])
        tiles.append(b | {"says": plural(n, "season goal") if n else "nothing this season", "n": n})
    done = sum(1 for g in live if g["status"] == "done")
    days = (sp["end"] - sp["start"]).days + 1
    gone = min(max((today - sp["start"]).days + 1, 0), days)
    week, weeks = max(1, -(-gone // 7)), days // 7
    now_n = sprint_of(today)
    focus_of = {n: (x.get("focus") or "") for n, x in read_all()["sprint"].items()}
    sprints = [{"n": n, "start": md(sprint_start(n)), "end": md(sprint_start(n) + timedelta(days=13)), "focus": focus_of.get(n, ""),
                "when": "now" if n == now_n else "past" if n < now_n else "later"} for n in sp["sprints"]]
    nxt, prv = season_span(next_season(sid)), season_span(prev_season(sid))
    lims = [dict(l) for l in s.get("limits") or []]
    said = [l["text"] + (f" | {l['until']}" if l.get("until") else "") for l in lims]
    for n, l in enumerate(lims):  # what's left when this one is Done ("-" is none)
        l["rest"] = "\n".join(x for k, x in enumerate(said) if k != n) or "-"
    review = sp["end"] + timedelta(days=1)  # the Sunday after its last sprint
    if sp["start"] <= today <= sp["end"]:
        line = f"sprints {sp['sprints'][0]}–{sp['sprints'][-1]} · now sprint {now_n} · season review Sun {md(review)}"
    else:
        line = f"sprints {sp['sprints'][0]}–{sp['sprints'][-1]}"
    era = era_now() or {}  # the level above, linked from the header (12d-5b-3)
    return {"id": sid, "name": sp["name"], "start": md(sp["start"]), "end": md(sp["end"]), "due": md(review), "line": line, "era": era.get("title") or "",
            "state": s.get("state", "new"), "focus": s.get("focus") or "", "limits": lims, "limits_text": "\n".join(said),
            "tiles": tiles, "bigs": bigs, "goals": live, "dropped": sum(1 for g in mine if g["status"] == "dropped"),
            "carried": sum(1 for g in mine if g["status"] == "carried"),
            "cols": [{"status": k, "label": label, "goals": [g for g in live if g["status"] == k]} for k, label in COLS],
            "progress": {"done": done, "of": len(live), "pct": round(100 * done / len(live)) if live else 0,
                         "today": round(100 * gone / days), "week": week, "weeks": weeks},
            "sprints": sprints, "next": nxt["name"], "next_id": nxt["id"], "prev": prv["name"], "prev_had": prv["id"] in seasons,
            "now": sp["start"] <= today <= sp["end"]}


def suggestions(v: dict) -> dict:
    """What setup offers by itself, from our data, with no AI: the last season's unfinished goals (Carry over). The rest
    comes from the Suggest buttons (owner, 2026-11-16: suggestions from our data, not one per big goal)."""
    _, goals = read_plan()
    prev, prev_id = v["prev"], prev_season(v["id"])
    out = [{"carry": g["id"], "title": g["title"], "why": f"not finished in {prev}" + (f": {g['note']}" if g.get("note") else ""),
            "big": (g.get("big") or {}).get("title", "")}
           for g in sorted(goals.values(), key=lambda g: g["id"]) if g.get("season") == prev_id and g["status"] in ("to do", "doing")]
    return {"goals": out}


def money_lines() -> list[str]:
    """The last budget and net worth runs' one-line outcomes (any domain), for Suggest."""
    from hq.record import runs_for
    out = []
    for d in load_domains():
        for what in ("budget", "net-worth"):
            r = next((r for r in runs_for(d["name"]) if r["kind"] == "skill" and r["what"] == what and r["state"] == "done"), None)
            if r:
                out.append(f"{what} ({d['name']}, {date.fromtimestamp(r['started']):%Y-%m-%d}): {r['outcome']}")
    return out


def context(sid: str) -> str:
    """What Suggest gets from HQ (12d-1, owner 2026-11-16): the season, its big goals by key, What guides us, the money
    lines, and the plan so far (this season and the last). The calendar and the plan it reads itself."""
    from hq.guides import FRAMES, read_guides
    v = season_view(sid)
    _, goals = read_plan()
    prev = prev_season(sid)
    lines = [f"Season: {v['name']} ({sid}), {season_span(sid)['start']} to {season_span(sid)['end']}, sprints {v['line']}.",
             f"Today: {date.today()}.", "", "Big goals (use one of these keys for big):"]
    lines += [f"- {b['key']}: {b['title']} ({b['area']})" for b in v["bigs"]]
    lines.append("- none: its own goal, serving no big goal (like Finish HQ)")
    g = read_guides()
    for f, label in FRAMES:
        if g[f] and f not in ("goals", "council"):  # the council is heard only when asked (owner, 2026-12-02)
            lines += ["", f"{label}:"] + [f"- {x['title']} ({x['area']})" for x in g[f]]
    lines += ["", "Money:"] + ([f"- {m}" for m in money_lines()] or ["- nothing yet"])
    lines += ["", f"This season so far: focus: {v['focus'] or 'none yet'}"]
    lines += [f"- limit: {l['text']}" + (f" (until {l['until']})" if l.get("until") else "") for l in v["limits"]]
    lines += [f"- season goal: {x['title']} ({x['status']}) serves {x['big_tile']['title']}" for x in v["goals"]]
    last = [x for x in goals.values() if x.get("season") == prev]
    if last:
        lines += ["", f"Last season ({season_span(prev)['name']}):"] + [f"- {x['title']} ({x['status']})" for x in last]
    return "\n".join(lines)


def sprint_context(n: int) -> str:
    """What Suggest gets for the coming sprint n (12d-4): its dates, the season goals by # and how far along, how the
    last sprint went (its to-dos and its journal), What guides us, the money lines. The calendar it reads itself."""
    from hq.guides import FRAMES, read_guides
    nx, last = sprint_view(n), sprint_view(n - 1) if n > 1 else None
    a = read_all()
    lines = [f"Coming sprint: {n}, {sprint_start(n)} to {sprint_start(n) + timedelta(days=13)} ({nx['season_name']}).",
             f"Today: {date.today()}.", "", "Season goals (use one of these # for goal, or none):"]
    lines += [f"- {g['id']}: {g['title']} ({g['status']}{', ' + g['along'] if g.get('along') else ''})" for g in nx["goals"]]
    lines += ["", f"Already planned for sprint {n}:"] + ([f"- {t['title']}" for t in nx["todos"]] or ["- nothing yet"])
    if last:
        went = (a["sprint"].get(n - 1) or {}).get("went") or ""
        lines += ["", f"Last sprint ({n - 1}), focus: {last['focus'] or 'none'}"]
        lines += [f"- {t['title']} ({t['status']})" for t in last["todos"]]
        if went:
            lines += [f"How it went: {went}"]
    g = read_guides()
    for f, label in FRAMES:
        if g[f] and f != "council":  # heard only when asked (owner, 2026-12-02)
            lines += ["", f"{label}:"] + [f"- {x['title']} ({x['area']})" for x in g[f]]
    lines += ["", "Money:"] + ([f"- {m}" for m in money_lines()] or ["- nothing yet"])
    return "\n".join(lines + [""] + weather_lines())


def run_suggest(what: str, sid: str, sprint: int | None = None) -> dict:
    """Press Suggest: General's suggest skill (AI), as you, so it's in History. {items, said, run}."""
    import re
    from hq.record import get_run
    from hq.runner import Refused, check_inputs, run_skill
    d = home()
    k = next((k for k in load_skills(d) if k["name"] == "suggest"), None)
    if k is None:
        return {"items": [], "said": "Suggest isn't set up in General", "run": None}
    ctx = (sprint_context(sprint) if what in ("sprint-focus", "todos") and sprint else
           review_context(sid) if what == "lessons" else context(sid))
    vals, errors = check_inputs(k, {"what": what, "season": sid, "context": ctx} | ({"sprint": str(sprint)} if sprint else {}))
    if errors:
        return {"items": [], "said": "; ".join(f"{a}: {b}" for a, b in errors.items()), "run": None}
    try:
        rid, errors = run_skill(d, k, vals)
    except Refused as e:
        return {"items": [], "said": str(e.args[0]), "run": e.args[1] if len(e.args) > 1 else None}
    r = get_run(rid) or {}
    items = []
    for b in re.findall(r"```hq-block\n(.*?)\n```", r.get("result") or "", re.S):
        try:
            got = json.loads(b)
        except ValueError:
            continue
        if got.get("type") == "suggestions":
            items = [x for x in got.get("items") or [] if isinstance(x, dict) and x.get("text")]
    keys = {b["key"] for b in big_goals()} | {"none"}
    for x in items:  # a big goal it made up is left out, so the panel keeps yours
        if x.get("big") not in keys:
            x.pop("big", None)
    if sprint:  # a to-do's season goal must be one of the season's, its day in the sprint (else none and no day)
        goals = {str(g["id"]) for g in sprint_view(sprint)["goals"]}
        days = {(sprint_start(sprint) + timedelta(days=d)).isoformat() for d in range(14)}
        for x in items:
            x["goal"] = str(x.get("goal") or "none") if str(x.get("goal") or "none") in goals else "none"
            x["day"] = x.get("day") if x.get("day") in days else ""
    return {"items": items[:3], "said": r.get("outcome") or "", "run": rid}


# ---- the lesson of the day (Personalities, owner 2026-12-02: *one idea in a paragraph that I can start my day with*) ----
# General's lesson skill (AI) picks one member of the council and writes one lesson from them; HQ keeps it for the day in
# data/lesson.json, so Today asks once a day. No council, no lesson.

def _lesson_path():
    from pathlib import Path
    return Path(__file__).resolve().parent.parent / "data" / "lesson.json"


def lessons_kept() -> dict:
    p = _lesson_path()
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    except ValueError:
        return {}


LESSON_FROM = ("your sprint board", "your season goals", "your calendar", "today's list", "what guides us", "the lesson")  # where its question came from, or an area (a domain)
LESSON_PARTS = ("marriage and kids", "family and friends", "health", "money", "work", "home", "growth", "the plan")  # a different one than lately
LESSON_MAX = 160_000  # characters of memory (about 40k tokens; ours was 24k on 2026-12-03): past it the oldest lines are left out, and it's told


def lesson_memory(today: date | None = None) -> list[str]:
    """Everything current in every domain's memory (owner, 2026-12-03: *I want it to look at everything about us*; money
    and health too): not archived, closed or the council's lines. By area, each with its date, so old ones can be told."""
    from hq import memory
    from hq.guides import area
    day = (today or date.today()).isoformat()
    got = []
    for d in load_domains():
        if d.get("archived"):
            continue
        mem = next((s for s in load_sources(d) if memory.is_memory(s)), None)
        path = memory.memory_path(d, mem) if mem else None
        if path is None or not path.exists():
            continue
        with memory.connect(path) as db:
            rows = db.execute("select kind, subject, title, text, date, true_from from items where archived = 0 and (true_until is null or "
                              "true_until = '' or true_until > ?) and coalesce(json_extract(extra, '$.frame'), '') != 'council'", (day,)).fetchall()
        for r in rows:
            when = str(r["true_from"] or r["date"] or "")[:10]
            text = " ".join(str(r["text"] or "").split())[:600]
            got.append((when, area(d["name"]), f"- {r['subject']} ({r['kind']}{', ' + when if when else ''}): {r['title']}" + (f". {text}" if text else "")))
    size, keep = 0, []
    for x in sorted(got, key=lambda x: x[0], reverse=True):
        size += len(x[2])
        if size > LESSON_MAX:
            break
        keep.append(x)
    out = []
    for name in sorted({a for _, a, _ in keep}):
        out += ["", f"Area: {name}"] + [line for _, a, line in keep if a == name]
    return out + ([f"({len(got) - len(keep)} older lines left out)"] if len(keep) < len(got) else [])


def lesson_areas() -> set[str]:
    """What *From* may name besides LESSON_FROM: the areas."""
    from hq.guides import area
    return {area(d["name"]) for d in load_domains() if not d.get("archived")}


def _todo_stories() -> list[str]:
    """Each open to-do of this sprint that was carried from an earlier one or whose day was moved later (counted from the
    plan's rows, never guessed): what the lesson's question can point at."""
    rows = [r for r in read_rows() if r.get("kind") == "todo"]
    todos = read_all()["todo"]
    later, day = {}, {}
    for r in rows:
        new, old = r.get("day") or "", day.get(r.get("id")) or ""
        if new and old and new > old:
            later[r["id"]] = later.get(r["id"], 0) + 1
        if new:
            day[r["id"]] = new
    n, out = sprint_of(date.today()), []
    for t in todos.values():
        if t.get("sprint") != n or t["status"] not in ("to do", "doing", "waiting"):
            continue
        says = ([f"carried from sprint {t['from']}"] if t.get("from") else []) + (
            [f"its day moved later {later[t['id']]} time{'' if later[t['id']] == 1 else 's'}"] if later.get(t["id"]) else []) + (
            ["waiting"] if t["status"] == "waiting" else [])
        if says:
            out.append(f"- {t['title']}: {', '.join(says)}")
    return out


def lesson_data(today: date | None = None) -> list[str]:
    """Us, for the lesson's question (owner, 2026-12-03: *a call to action / question for me based on my data aiming to
    improve myself*): the day, the levels, what keeps moving, What guides us in full, and every area's memory."""
    from hq.guides import FRAMES, read_guides
    today = today or date.today()
    out = []
    if has_plan():
        out += ["Our day:", brief_text(today), "", stack_text(today), "", "What keeps moving:"] + (_todo_stories() or ["- nothing"])
    g = read_guides()
    top = ["What guides us:"]
    for f, label in FRAMES:
        if g[f] and f != "council":
            top += [f"{label}:"] + [f"- {x['title']} ({x['area']})" + (f": {x['text']}" if x["text"] else "") + (f" (done looks like: {x['done']})" if x["done"] else "") for x in g[f]]
    return top + [""] + out + ["", "Our memory, every area:"] + (lesson_memory(today) or ["- nothing yet"])


def lesson_message(message: str, lesson: dict, today: date | None = None) -> str:
    """A new chat from the lesson's bar (owner, 2026-12-03): your words, then, hidden from you but drawn as a small card,
    the lesson and its question, and the day as it is now."""
    today = today or date.today()
    card = json.dumps({k: lesson.get(k) or "" for k in ("from", "title", "text", "ask")}, ensure_ascii=False).replace("<", "\\u003c")
    day = f"{brief_text(today)}\n\n{stack_text(today)}\n\n" if has_plan() else ""
    return (f"{BRIEF_MARK}Lesson] {message}{BRIEF_NOW}<lesson>{card}</lesson>\n{now_line()}{day}"
            "I'm writing from today's Lesson of the day, the one above: my message answers its question, or asks about the "
            "lesson. Talk it through with me: go by what's true in the day above, help me find the next small step, and be "
            "brief. You may offer a to-do or a line to remember; save nothing before I say yes.")


def lesson_context(today: date | None = None) -> str:
    """What the lesson skill gets: the council (name and what we take from each), the last 14 days' picks and questions,
    and us, for its question."""
    from hq.guides import read_guides
    today = today or date.today()
    kept = lessons_kept()
    recent = [f"- {d}: {v.get('from')}" + (f" (asked{' about ' + v['part'] if v.get('part') else ''}: {v['ask']})" if v.get("ask") else "") for d, v in sorted(kept.items())[-14:] if isinstance(v, dict)]
    lines = [f"Today: {today} ({today.strftime('%A')})", "", "The council:"]
    lines += [f"- {x['title']}: {x['text']}" for x in read_guides()["council"]]
    lines += ["", "Picked lately (pick someone else):"] + (recent or ["- nobody yet"])
    lines += ["", "About us, for the question:"] + lesson_data(today)
    return "\n".join(lines)


_LESSON_BUSY: set = set()


def lesson_of_day(today: date | None = None, start: bool = True) -> dict:
    """Today's lesson: {from, text} once made; else {busy} while the skill writes it (started here, in the background,
    once), or {said} when there's no council or it failed."""
    import threading
    from hq.guides import read_guides
    day = (today or date.today()).isoformat()
    got = lessons_kept().get(day)
    if isinstance(got, dict) and got.get("text"):
        return got
    if not read_guides()["council"]:
        return {"said": "Add people, books or stories to the council in What guides us, and a lesson comes here each day."}
    if day in _LESSON_BUSY:
        return {"busy": True}
    if isinstance(got, dict) and got.get("said") and not start:
        return got
    if not start:
        return {"busy": False}
    _LESSON_BUSY.add(day)
    threading.Thread(target=_make_lesson, args=(day,), daemon=True).start()
    return {"busy": True}


LESSON_AT = 5  # owner, 2026-12-13 (work item #50): HQ writes the day's lesson about 05:00; opening Today still does, if it hasn't


def lesson_due(now, kept: dict, busy: set) -> bool:
    """Whether the timer should start today's lesson: from LESSON_AT, once a day (a day already kept, even as a failure,
    or being written is left alone; a failure is tried again by opening Today, never every minute)."""
    day = now.date().isoformat()
    return now.hour >= LESSON_AT and day not in kept and day not in busy


def watch_lesson() -> None:
    """While HQ runs: a look each minute; at about 05:00 it starts the day's lesson (General's lesson skill), so it's
    there when you open Today. Not in the v1 tests' copy (they ask for it themselves), and not without a council."""
    import threading
    import time
    from datetime import datetime
    from hq.domains import ROOT

    def loop():
        while True:
            try:
                from hq.guides import read_guides
                if not (ROOT / ".v1tests-copy").exists() and lesson_due(datetime.now(), lessons_kept(), _LESSON_BUSY) and read_guides()["council"]:
                    lesson_of_day()
            except Exception as e:  # one bad pass never stops it
                print(f"HQ: lesson of the day: {type(e).__name__}: {e}", flush=True)
            time.sleep(60)
    threading.Thread(target=loop, daemon=True).start()


def _make_lesson(day: str) -> None:
    import re
    from hq.record import get_run
    from hq.runner import Refused, check_inputs, run_skill
    out: dict = {"said": "The lesson couldn't be written today"}
    try:
        d = home()
        k = next((k for k in load_skills(d) if k["name"] == "lesson"), None)
        if k is None:
            out = {"said": "The lesson skill isn't set up in General"}
        else:
            vals, errors = check_inputs(k, {"context": lesson_context(date.fromisoformat(day))})
            if not errors:
                for go in (1, 2):  # once more when the reply isn't a lesson HQ can read (owner, 2026-12-03: *Yes, add a retry*)
                    try:
                        rid, _ = run_skill(d, k, vals)
                    except Refused as e:
                        if go == 1 and "in HQ's format" in str(e.args[0]):
                            continue
                        raise
                    for b in re.findall(r"```hq-block\n(.*?)\n```", (get_run(rid) or {}).get("result") or "", re.S):
                        try:
                            got = json.loads(b)
                        except ValueError:
                            continue
                        if got.get("type") == "lesson" and str(got.get("text") or "").strip():
                            out = {"from": str(got.get("from") or "").strip(), "title": str(got.get("title") or "").strip(),
                                   "text": str(got["text"]).strip(), "run": rid}  # a title (owner, 2026-12-02)
                            if str(got.get("ask") or "").strip():  # the question for us (owner, 2026-12-03), and where it came from
                                src = str(got.get("ask_from") or "").strip().lower()
                                part = str(got.get("part") or "").strip().lower()
                                out |= {"ask": str(got["ask"]).strip(), "ask_from": src if src in LESSON_FROM or src in lesson_areas() else "",
                                        "part": part if part in LESSON_PARTS else ""}
                    if out.get("text"):
                        break
    except Refused as e:
        out = {"said": str(e.args[0])}
    except Exception:
        import logging; logging.getLogger("hq").exception("lesson of the day")
    finally:
        kept = lessons_kept()
        kept[day] = out
        p = _lesson_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(dict(sorted(kept.items())[-60:]), ensure_ascii=False, indent=1), encoding="utf-8")
        _LESSON_BUSY.discard(day)


# ---- the sprint page (12d-2) ------------------------------------------------------------------------------------------

TODO_COLS = [("to do", "To do"), ("doing", "Doing"), ("waiting", "Waiting"), ("done", "Done")]


def calendar_days(start: date, end: date) -> dict[str, list[str]]:
    """General's calendar between two days: each day's events (once, every year, every month), as the calendar shows them."""
    return {k: [e["title"] for e in v] for k, v in calendar_items(start, end, suzy=True).items()}


WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]  # date.weekday() order, as the calendar skill keeps a weekly event's days


def weekly(r: dict, lo: date, hi: date) -> list[date]:
    """A weekly event's days between lo and hi (Repeating events R1): every week or every `each` weeks on its `days`, from
    its date on; weeks run Sunday to Saturday (like the sprints), counted from the week its date is in. Kept the same as
    General calendar skill's weekly."""
    d0, n = date.fromisoformat(r["date"]), max(1, int(r.get("each") or 1))
    picks = [WEEKDAYS.index(d) for d in (r.get("days") or [WEEKDAYS[d0.weekday()]]) if d in WEEKDAYS]
    sun0 = d0 - timedelta(days=(d0.weekday() + 1) % 7)
    k = max(0, ((lo - sun0).days // 7) // n)
    out, sun = [], sun0 + timedelta(weeks=k * n)
    while sun <= hi:
        out += [d for w in picks if d0 <= (d := sun + timedelta(days=(w + 1) % 7)) and lo <= d <= hi]
        sun += timedelta(weeks=n)
    return sorted(out)


def nth_weekday(y: int, m: int, n: str, wd: int) -> date | None:
    """R2: the first … fourth or last weekday wd (0 Monday) of a month; None when it has no fifth one."""
    from calendar import monthrange
    if n == "last":
        last = date(y, m, monthrange(y, m)[1])
        return last - timedelta(days=(last.weekday() - wd) % 7)
    first = date(y, m, 1)
    d = first + timedelta(days=(wd - first.weekday()) % 7, weeks=int(n) - 1)
    return d if d.month == m else None


def repeat_days(r: dict, lo: date, hi: date) -> list[tuple[date, str, str]]:
    """(day, time, title) each time a repeating event falls between lo and hi (Repeating events, owner 2026-11-24):
    every week or N weeks on its days (R1); every month on its date or on a weekday of the month (R2); every year or
    every N years (R3); then its end, the days skipped and the ones changed alone (R4). Kept the same as General
    calendar skill's repeat_days."""
    from calendar import monthrange
    d0, every, t0, title = date.fromisoformat(r["date"]), r.get("every") or "", r.get("time") or "", r.get("title") or ""
    if every == "week":
        days = weekly(r, lo, hi)
    elif every == "month":
        days, (y, m) = [], max((d0.year, d0.month), (lo.year, lo.month))
        while date(y, m, 1) <= hi:
            d = (nth_weekday(y, m, r["nth"], WEEKDAYS.index(r["weekday"])) if r.get("nth")
                 else date(y, m, min(d0.day, monthrange(y, m)[1])))
            days += [d] if d else []
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    else:  # year
        n = max(1, int(r.get("each") or 1))
        days = [date(y, d0.month, min(d0.day, monthrange(y, d0.month)[1])) for y in range(max(d0.year, lo.year), hi.year + 1) if (y - d0.year) % n == 0]
    ends, skip, moved = r.get("ends") or "", set(r.get("skip") or []), r.get("moved") or {}
    out = [(d, t0, title) for d in days if d >= d0 and lo <= d <= hi and not (ends and d.isoformat() > ends)
           and d.isoformat() not in skip and d.isoformat() not in moved]
    for was, mv in moved.items():  # R4: one day changed (another day, time or title), the rest as they were
        d = date.fromisoformat(mv.get("date") or was)
        if was not in skip and lo <= d <= hi:
            out.append((d, mv.get("time", t0), mv.get("title") or title))
    return sorted(out, key=lambda x: (x[0], x[1]))


def calendar_items(start: date, end: date, suzy: bool = False) -> dict[str, list[dict]]:
    """The same, each event with its time and how often it comes (the morning brief, D1). Suzy's picks are events too
    (owner, 2026-11-29); only the Calendar views draw them (suzy), everywhere else her pick shows as itself."""
    from calendar import monthrange
    now = {}
    for r in read_rows("calendar"):
        now[r.get("id")] = r
    out = {}
    for r in now.values():
        if r.get("removed") or not r.get("date") or (r.get("suzy") and not suzy):
            continue
        d0, every = date.fromisoformat(r["date"]), r.get("every") or ""
        if every:  # Repeating events R1–R4 (owner, 2026-11-24): each day it falls, with that day's time and title
            for d, tm, title in repeat_days(r, start, end):
                out.setdefault(d.isoformat(), []).append((tm, title, every, r.get("id"), "", ""))
            continue
        else:
            try:  # an event over several days (owner, 2026-11-23): each day from its date to its until
                last = date.fromisoformat(r.get("until") or "")
            except ValueError:
                last = d0
            days = [d0 + timedelta(days=k) for k in range(max(0, min((last - d0).days, 366)) + 1)]
        for d in days:
            if start <= d <= end and d >= d0:
                out.setdefault(d.isoformat(), []).append(((r.get("time") or ""), r.get("title") or "", every, r.get("id"),
                                                          r["date"] if days[-1] > d0 and not every else "",  # only an event over several days is a bar, never a repeating one
                                                          days[-1].isoformat() if days[-1] > d0 and not every else ""))
    return {k: [{"time": t, "title": x, "every": e, "id": i, "from": f, "until": u} for t, x, e, i, f, u in sorted(v, key=lambda z: z[:3])]
            for k, v in out.items()}


def cal_week_view(sun: date, today: date | None = None) -> dict:
    """The Calendar block (owner, 2026-11-23: at the bottom of the week plan and the brief): the week's seven days, each
    with its events (time first), the sprint to-dos set for it in grey and its own to-dos (the day's list, not ticked) in
    grey with a box; an event over several days is one bar."""
    today = today or date.today()
    sat = sun + timedelta(days=6)
    cal = calendar_items(sun, sat, suzy=True)
    a = read_all()
    todos = [t for t in a["todo"].values() if t.get("day") and sun.isoformat() <= t["day"] <= sat.isoformat()
             and t["status"] not in ("dropped", "moved", "done")]
    mine = [t for t in a.get("item", {}).values() if t.get("day") and sun.isoformat() <= t["day"] <= sat.isoformat()
            and t.get("status") not in ("dropped", "done") and not t.get("ref")]  # a day's own to-dos (owner, 2026-12-06)
    bars, seen, days = [], set(), []
    for k in range(7):
        d = sun + timedelta(days=k)
        iso = d.isoformat()
        items = []
        for e in cal.get(iso, []):
            if e["until"]:
                if e["id"] not in seen:
                    seen.add(e["id"])
                    a, b = max(date.fromisoformat(e["from"]), sun), min(date.fromisoformat(e["until"]), sat)
                    bars.append({"title": e["title"], "col": (a - sun).days + 2, "span": (b - a).days + 1,
                                 "when": f"{date.fromisoformat(e['from']):%a} – {date.fromisoformat(e['until']):%a}"})
                continue
            items.append({"time": e["time"], "title": e["title"], "kind": "cal"})
        items += [{"time": "", "title": t["title"], "kind": "todo"} for t in todos if t["day"] == iso]
        items += [{"time": "", "title": t["title"], "kind": "item"} for t in sorted(mine, key=lambda t: t["id"]) if t["day"] == iso]
        days.append({"date": iso, "dow": f"{d:%a}", "md": md(d), "today": d == today, "past": d < today, "evs": items})
    return {"span": f"{sun:%a} {md(sun)} – {sat:%a} {md(sat)}", "days": days, "bars": bars}


def sprint_view(n: int, today: date | None = None) -> dict:
    """Everything the sprint page shows: focus, its season's goals as tiles, progress, the board, two weeks."""
    today = today or date.today()
    start = sprint_start(n)
    end = start + timedelta(days=13)
    sid = season_of(start)
    a = read_all()
    sprint = a["sprint"].get(n) or {}
    sv = season_view(sid, today)
    goal_of = {g["id"]: g for g in sv["goals"]}
    gone = {gid: g for gid, g in a["goal"].items() if gid not in goal_of}  # a season goal dropped or carried keeps its words
    mine = sorted((t for t in a["todo"].values() if t.get("sprint") == n), key=lambda t: t["id"])
    live = [t for t in mine if t["status"] not in ("dropped", "moved")]
    for t in mine:
        g = goal_of.get(t.get("goal")) or gone.get(t.get("goal"))
        t["tag"] = {"title": g["title"], "tint": (g.get("big_tile") or {}).get("tint", "grey")} if g else None
        t["day_md"] = f"{date.fromisoformat(t['day']):%a %m-%d}" if t.get("day") else ""
    tiles = []
    for g in sv["goals"]:
        ts = [t for t in live if t.get("goal") == g["id"]]
        d = sum(t["status"] == "done" for t in ts)
        says = (f"{d} to-do{'s' if d != 1 else ''} done, {len(ts) - d} left" if ts else "nothing this sprint")
        b = g["big_tile"]  # the big goal it serves, as a tag: the link up to the era (12d-5b-3)
        tiles.append({"title": g["title"], "tint": b["tint"], "says": says, "id": g["id"], "status": g["status"],
                      "big": None if b.get("own") else {"title": b["title"], "tint": b["tint"]}})
    done = sum(t["status"] == "done" for t in live)
    day = min(max((today - start).days + 1, 0), 14)
    cal = calendar_days(start, end)
    days = []
    for k in range(14):
        d = start + timedelta(days=k)
        days.append({"date": d.isoformat(), "label": f"{d:%a} {d.day}", "today": d == today, "past": d < today, "events": cal.get(d.isoformat(), []),
                     "todos": [t for t in live if t.get("day") == d.isoformat()]})
    now = start <= today <= end
    rest = (f"day {day} of 14 · check-in Sun {md(end + timedelta(days=1))}" if now else
                                              "done" if today > end else f"starts Sun {md(start)}")
    line = f"{sv['name']} · {rest}"
    return {"n": n, "name": f"Sprint {n}", "start": md(start), "end": md(end), "due": md(end + timedelta(days=1)), "line": line, "rest": rest, "season": sid, "season_name": sv["name"],
            "focus": sprint.get("focus") or "", "tiles": tiles, "goals": sv["goals"], "todos": live,
            "cols": [{"status": k, "label": label, "todos": [t for t in live if t["status"] == k]} for k, label in TODO_COLS],
            "dropped": sum(t["status"] == "dropped" for t in mine), "moved": sum(t["status"] == "moved" for t in mine),
            "progress": {"done": done, "of": len(live), "pct": round(100 * done / len(live)) if live else 0, "today": round(100 * day / 14), "day": day},
            "weeks": [days[:7], days[7:]], "fold": now and day > 7, "noday": [t for t in live if not t.get("day")],
            "now": now, "prev": n - 1 if n > 1 else None, "next": n + 1}


# ---- the check-in (12d-4) ---------------------------------------------------------------------------------------------

MONEY = ("budget", "net-worth", "transactions")  # the look back's money, from the skills we have (gauchat-finances)


def money_home() -> dict | None:
    """The domain with the budget skill (gauchat-finances)."""
    return next((d for d in load_domains() if any(k["name"] == "budget" for k in load_skills(d))), None)


def money_view(n: int) -> list[dict]:
    """The money for sprint n: the last done run of each money skill for that sprint, with its blocks (budget's buckets,
    net worth, the transactions)."""
    from hq.about import parse_about
    from hq.record import runs_for
    d = money_home()
    if d is None:
        return []
    out = []
    for what in MONEY:
        for r in runs_for(d["name"]):
            if r["kind"] != "skill" or r["what"] != what or r["state"] != "done":
                continue
            inp = r["input"] if isinstance(r["input"], dict) else json.loads(r["input"] or "{}")
            said = inp.get("sprint")
            if (int(said) if said not in (None, "") else sprint_of(date.fromtimestamp(r["started"]))) != n and what != "net-worth":
                continue
            if what == "net-worth" and date.fromtimestamp(r["started"]) > sprint_start(n) + timedelta(days=15):
                continue  # net worth as it was by the check-in, not after
            blocks = [b for sec in parse_about(r.get("result") or "") for b in sec["blocks"]
                      if b.get("type") in ("buckets", "networth", "transactions")]
            if blocks:
                out.append({"what": what, "run": r["id"], "domain": d["name"], "when": f"{date.fromtimestamp(r['started']):%a %m-%d}",
                            "blocks": blocks, "said": r.get("outcome") or ""})
            break
    return out


def refresh_money(n: int) -> list[str]:
    """Run budget and transactions for sprint n, and net worth, as you (script skills, no tokens): what each said."""
    from hq.record import get_run
    from hq.runner import Refused, check_inputs, run_skill
    d = money_home()
    said = []
    for k in [k for k in load_skills(d) if k["name"] in MONEY] if d else []:
        vals, errors = check_inputs(k, {"sprint": str(n)} if "sprint" in (k.get("inputs") or {}) else {})
        if errors:
            said.append(f"{k['name']}: {errors}")
            continue
        try:
            rid, errors = run_skill(d, k, vals)
            said.append(f"{k['name']}: " + ((get_run(rid) or {}).get("outcome") or str(errors)))
        except Refused as e:
            said.append(f"{k['name']}: {e.args[0]}")
    return said


def money_says(money: list[dict]) -> str:
    """The Money fold's one line: each run's own first words (budget's sprint and day, net worth's total)."""
    if not money:
        return "not run yet"
    return " · ".join(m["said"].split(";")[0].split(". ")[0][:48].rstrip(",: ") for m in money)


def checkin_view(n: int, today: date | None = None) -> dict:
    """Sprint n's check-in: look back (money, its to-dos, how it went), then the next sprint in draft."""
    today = today or date.today()
    sp, nx = sprint_view(n, today), sprint_view(n + 1, today)
    row = read_all()["sprint"].get(n) or {}
    mine = [t for t in read_all()["todo"].values() if t.get("sprint") == n]
    done = [t for t in sp["todos"] if t["status"] == "done"]
    open_ = [t for t in sp["todos"] if t["status"] != "done"]
    return {"n": n, "sp": sp, "nx": nx, "went": row.get("went") or "", "closed": row.get("state") == "done",
            "done": done, "open": open_, "dropped": [t for t in mine if t["status"] == "dropped"],
            "money": (m := money_view(n)), "money_from": (money_home() or {}).get("name"), "money_says": money_says(m)}


# ---- the season review (12d-5) ----------------------------------------------------------------------------------------

def latest_block(what: str, kind: str) -> tuple[dict | None, dict | None]:
    """The last done run of a money skill (any sprint) and its block of a kind (its panes hold every sprint)."""
    from hq.about import parse_about
    from hq.record import runs_for
    d = money_home()
    for r in runs_for(d["name"]) if d else []:
        if r["kind"] == "skill" and r["what"] == what and r["state"] == "done":
            b = next((b for sec in parse_about(r.get("result") or "") for b in sec["blocks"] if b.get("type") == kind), None)
            if b:
                return r, b
    return None, None


def pane_n(title: str) -> int | None:
    import re
    m = re.match(r"Sprint (\d+)", title or "")
    return int(m.group(1)) if m else None


def money_dollars(x: float) -> str:
    return f"{'−' if x < 0 else ''}${abs(round(x)):,}"


def season_money(sid: str) -> dict:
    """Money over a season (12d-5): net worth from its first sprint's start to its last one's now, the budget left (or
    over) in each sprint, and what each bucket spent across them; from the last budget and net worth runs."""
    n = season_span(sid)["sprints"]
    out = {"networth": None, "sprints": [], "buckets": [], "runs": []}
    r, b = latest_block("net-worth", "networth")
    panes = [p for p in (b or {}).get("sprints") or [] if pane_n(p.get("title")) in n]
    if panes:
        out["networth"] = {"start": panes[0].get("start"), "now": panes[-1].get("now"),
                           "from": pane_n(panes[0]["title"]), "to": pane_n(panes[-1]["title"])}
        out["runs"].append({"what": "net-worth", "run": r["id"], "domain": r["domain"]})
    r, b = latest_block("budget", "buckets")
    panes = [p for p in (b or {}).get("sprints") or [] if pane_n(p.get("title")) in n]
    spent = {}
    for p in panes:
        left = sum(x.get("left") or 0 for x in p.get("rows") or [])
        out["sprints"].append({"n": pane_n(p["title"]), "left": left, "says": f"{money_dollars(left)} left" if left >= 0 else f"{money_dollars(-left)} over"})
        for x in p.get("rows") or []:
            e = spent.setdefault(x["name"], {"name": x["name"], "icon": x.get("icon") or "savings", "spent": 0, "amount": 0})
            e["spent"] += (x.get("amount") or 0) - (x.get("left") or 0)
            e["amount"] += x.get("amount") or 0
    out["buckets"] = [e | {"spent_text": money_dollars(e["spent"]), "amount_text": money_dollars(e["amount"]),
                           "pct": min(100, round(100 * e["spent"] / e["amount"])) if e["amount"] else 0, "over": e["spent"] > e["amount"]}
                      for e in spent.values()]
    if panes:
        out["runs"].append({"what": "budget", "run": r["id"], "domain": r["domain"]})
    inside = sum(1 for x in out["sprints"] if x["left"] >= 0)
    nw = out["networth"]
    out["says"] = " · ".join(filter(None, [f"net worth {nw['start']} → {nw['now']}" if nw else "",
                                           f"inside the budget in {inside} of {len(out['sprints'])} sprints" if out["sprints"] else ""])) or "not run yet"
    return out


def review_view(sid: str, today: date | None = None) -> dict:
    """A season's review: look back (its sprints, its goals against done when, the big goals, money, how it went,
    lessons), then the next season."""
    from hq.guides import read_guides
    today = today or date.today()
    sv = season_view(sid, today)
    a = read_all()
    sprints = []
    for n in season_span(sid)["sprints"]:
        x = sprint_view(n, today)
        row = a["sprint"].get(n) or {}
        sprints.append({"n": n, "start": x["start"], "focus": x["focus"], "done": x["progress"]["done"], "of": x["progress"]["of"],
                        "went": (row.get("went") or "").split("\n")[0][:80], "checked": row.get("state") == "done",
                        "later": sprint_start(n) > today})
    for t in sv["tiles"]:
        mine = [g for g in sv["goals"] if g["big_tile"]["key"] == t["key"]]
        t["review"] = f"{sum(g['status'] == 'done' for g in mine)} of {plural(len(mine), 'season goal')} done" if mine else "nothing this season"
    nxt = season_view(next_season(sid), today)
    me = a["season"].get(sid) or {}
    return {"sv": sv, "sprints": sprints, "money": season_money(sid), "went": me.get("went") or "", "closed": me.get("state") == "done",
            "lessons": read_guides()["lessons"], "next": nxt, "done": [g for g in sv["goals"] if g["status"] == "done"],
            "open": [g for g in sv["goals"] if g["status"] != "done"]}


def review_context(sid: str) -> str:
    """What Suggest gets for lessons (12d-5): the season's sprints and how they went, its goals, money, and the lessons we have."""
    v = review_view(sid)
    lines = [f"Season ending: {v['sv']['name']} ({sid}).", "", "Its sprints:"]
    lines += [f"- Sprint {x['n']}: focus {x['focus'] or 'none'}; {x['done']} of {x['of']} to-dos done" + (f"; went: {x['went']}" if x["went"] else "")
              for x in v["sprints"]]
    lines += ["", "Season goals:"] + [f"- {g['title']} ({g['status']}{', done when ' + g['done_when'] if g.get('done_when') else ''})" for g in v["sv"]["goals"]]
    lines += ["", f"Money: {v['money']['says']}"] + [f"- {b['name']}: spent {b['spent_text']} of {b['amount_text']}" for b in v["money"]["buckets"]]
    if v["went"]:
        lines += ["", f"How the season went: {v['went']}"]
    lines += ["", "Lessons we already have:"] + ([f"- {x['title']}" for x in v["lessons"]] or ["- none"])
    return "\n".join(lines)


def save_lesson(text: str, sid: str) -> tuple[int | None, str]:
    """A lesson from a season review: a Lessons line in What guides us (General's memory, via remember, as you)."""
    from hq.record import get_run
    from hq.runner import Refused, check_inputs, run_skill
    d = home()
    k = next((k for k in load_skills(d) if k["name"] == "remember"), None)
    if k is None:
        return None, "General has no remember skill"
    vals, errors = check_inputs(k, {"kind": "fact", "subject": "history", "title": text.strip()[:120], "frame": "lessons",
                                    "text": f"A lesson from the {season_span(sid)['name']} review"})
    if errors:
        return None, "; ".join(f"{a}: {b}" for a, b in errors.items())
    try:
        rid, errors = run_skill(d, k, vals)
    except Refused as e:
        return None, str(e.args[0])
    return rid, (get_run(rid) or {}).get("outcome") or str(errors)


def schedule_off() -> bool:
    """Is the check-in's schedule (plan's Sunday line) turned off? Then nothing reminds you (12d-6)."""
    from hq.triggers import load_state, off_since, triggers_in
    d = home()
    t = next((t for t in triggers_in(d) if t["target"] == "plan" and t["type"] == "schedule" and not t["error"]), None) if d else None
    return bool(t and off_since(t, load_state()))


def card_done(c: dict) -> bool:
    """A check-in or review card from the schedule whose Start you pressed (its sprint checked in, its season closed)."""
    a = read_all()
    if c.get("sprint"):
        return (a["sprint"].get(int(c["sprint"])) or {}).get("state") == "done"
    if c.get("season"):
        return (a["season"].get(c["season"]) or {}).get("state") == "done"
    return True


def ready_rows(run: dict) -> list[dict]:
    """A plan run the schedule started (show: ready): one Ready for you row per card still open, each opening a chat
    with advisor doing it (12d-6); none left (you pressed Start), it stops waiting."""
    from hq.about import parse_about
    from hq.record import looked
    cards = [b for sec in parse_about(run.get("result") or "") for b in sec["blocks"] if b.get("type") == "plan-card"]
    rows = [{"domain": HOME, "row": {"icon": c.get("icon") or "eco", "href": c["href"] + "/talk",
                                     "title": f"{c['label']} · started by its schedule"}} for c in cards if not card_done(c)]
    if not rows:
        looked(run["id"], "seen")
    return rows


def due_reviews(today: date | None = None) -> list[dict]:
    """Ready for you (owner, 2026-11-16): a check-in or season review left from before (its Sunday has passed) until you
    press Start; the day itself comes from the schedule (Sundays 06:00, 12d-6), and with it off nothing reminds you.
    Never the season or the sprint themselves (those are in What guides us). A sprint HQ never planned isn't asked about."""
    if not has_plan() or schedule_off():
        return []
    today = today or date.today()
    a = read_all()
    out = []
    n = sprint_of(today)
    for k in (n - 1, n):
        row = a["sprint"].get(k) or {}
        end = sprint_start(k) + timedelta(days=13)
        planned = row or any(t.get("sprint") == k for t in a["todo"].values())
        if k >= 1 and planned and row.get("state") != "done" and end + timedelta(days=1) < today:  # its Sunday has passed
            out.append({"domain": HOME, "row": {"icon": "published_with_changes", "href": f"/d/{HOME}/checkin/{k}/talk",
                                                 "title": f"Sprint {k} check-in · was due Sun {md(end + timedelta(days=1))}"}})
    for sid in (prev_season(season_of(today)), season_of(today)):
        s = a["season"].get(sid) or {}
        end = season_span(sid)["end"]
        if s.get("state") == "on" and end + timedelta(days=1) < today:
            out.append({"domain": HOME, "row": {"icon": "eco", "href": f"/d/{HOME}/review/{sid}/talk",
                                                 "title": f"{season_span(sid)['name']} review · was due Sun {md(end + timedelta(days=1))}"}})
    return out


# ---- the era (12d-5b) -------------------------------------------------------------------------------------------------

SEASON_ICONS = {"winter": "ac_unit", "spring": "local_florist", "summer": "sunny", "fall": "eco"}
ERA_ICON, SPRINT_ICON = "landscape", "directions_run"  # Home's rows (owner, 2026-11-17: the icons from the mockup)


def era_now() -> dict | None:
    """The era we're in (owner, 2026-11-17: one at a time, above the seasons): the latest row of the one that's on."""
    return next((e for e in sorted(read_all().get("era", {}).values(), key=lambda e: e["id"], reverse=True) if e.get("state") == "on"), None)


def era_view(today: date | None = None) -> dict:
    """Everything the era page shows, in the season page's shape but high level: its name and about when it ends, the
    season we're in, focus, limits, and its big goals (What guides us' goals) saying what this season does for each.
    No board, no progress bar, no review (owner, 2026-11-17)."""
    today = today or date.today()
    e = era_now()
    sid = season_of(today)
    sv = season_view(sid, today)
    started = sv["state"] not in ("new", "draft")
    tiles = [t | {"says": f"{sv['name']}: {(t['says'] if t['n'] else 'nothing') if started else 'not set up yet'}"} for t in sv["tiles"]
             if not t.get("gone") and not t.get("own")]
    lims = [dict(l) for l in (e or {}).get("limits") or []]
    said = [l["text"] + (f" | {l['until']}" if l.get("until") else "") for l in lims]
    for n, l in enumerate(lims):  # what's left when this one is Done ("-" is none)
        l["rest"] = "\n".join(x for k, x in enumerate(said) if k != n) or "-"
    since = date.fromisoformat(e["start"]) if e and e.get("start") else today
    return {"era": e, "id": (e or {}).get("id"), "title": (e or {}).get("title") or "", "until": (e or {}).get("until") or "",
            "focus": (e or {}).get("focus") or "", "limits": lims, "limits_text": "\n".join(said),
            "since": season_span(season_of(since))["name"], "season": sv["name"], "season_id": sid, "season_icon": SEASON_ICONS[sid[5:]],
            "tiles": tiles, "homes": goal_homes()}


def goal_homes() -> list[dict]:
    """Where a new big goal can live (12d-5b-2): every domain with memory and remember, its sections, goals first."""
    from hq.memory import is_memory, memory_path, sections
    out = []
    for d in load_domains():
        mem = next((s for s in load_sources(d) if is_memory(s)), None)
        if not mem or not any(k["name"] == "remember" for k in load_skills(d)):
            continue
        names = [s["name"] for s in sections(d, memory_path(d, mem))]
        out.append({"name": d["name"], "sections": sorted(names, key=lambda n: n != "goals")})
    return sorted(out, key=lambda h: (h["name"] != HOME, h["name"]))


def save_big(form: dict) -> str:
    """A big goal changed, added or archived from its tile (12d-5b-2): its domain's remember, as you, so it's in History.
    Change: a new line under the same key (the old one closes, its season goals follow it). Archive: never deleted."""
    from hq.record import get_run
    from hq.runner import Refused, check_inputs, run_skill
    d = next((d for d in load_domains() if d["name"] == form.get("domain")), None)
    k = next((k for k in load_skills(d) if k["name"] == "remember"), None) if d else None
    if k is None:
        return f"{form.get('domain') or 'that domain'} has no remember"
    title, done, words = (str(form.get(x) or "").strip() for x in ("title", "done", "words"))
    old = next((b for b in big_goals() if b["domain"] == d["name"] and str(b["id"]) == str(form.get("id") or "")), None)
    if form.get("id") and old is None:
        return "That big goal isn't there any more"
    if form.get("do") == "archive":
        values = {"id": str(old["id"]), "change": "undo"}
    else:
        if not title:
            return "Name the big goal first"
        values = {"kind": "fact", "subject": old["subject"] if old else str(form.get("subject") or ""), "title": title,
                  "text": words or done or title, "gist": done, "frame": "goals",
                  "key": (old["mkey"] if old and old.get("mkey") else f"goal-{title}".lower())}
    vals, errors = check_inputs(k, values)
    if errors:
        return "; ".join(f"{a}: {b}" for a, b in errors.items())
    try:
        rid, errors = run_skill(d, k, vals)
    except Refused as e:
        return str(e.args[0])
    said = (get_run(rid) or {}).get("outcome") or "; ".join(f"{a}: {b}" for a, b in (errors or {}).items())
    if old and form.get("do") != "archive" and (old.get("kind") != "fact" or not old.get("mkey")):  # no key to close it by
        run_skill(d, k, check_inputs(k, {"id": str(old["id"]), "change": "undo"})[0])
    return said


def era_row(today: date | None = None) -> dict | None:
    """Home's Era row, first in What guides us: the era we're in, or naming it."""
    if not has_plan():
        return None
    e = era_now()
    if not e:
        return {"icon": ERA_ICON, "kind": "Era", "title": "Name the era we're in", "note": "what these years are about", "href": f"/d/{HOME}/era"}
    n = len(big_goals())
    return {"icon": ERA_ICON, "kind": "Era", "title": e["title"], "href": f"/d/{HOME}/era",
            "note": " · ".join(filter(None, [f"until {e['until']}" if e.get("until") else "", plural(n, "big goal")]))}


def home_row(today: date | None = None) -> dict | None:
    """Home's This season row: the season now, or setting it up."""
    if not has_plan():
        return None
    today = today or date.today()
    sid = season_of(today)
    v = season_view(sid, today)
    icon = SEASON_ICONS[sid[5:]]
    if v["state"] in ("new", "draft"):
        return {"icon": icon, "kind": "Season", "title": f"Set up {v['name']}", "note": f"{v['start']} – {v['end']}", "href": f"/d/{HOME}/season"}
    p = v["progress"]
    return {"icon": icon, "kind": "Season", "title": v["name"], "href": f"/d/{HOME}/season",
            "note": f"now sprint {sprint_of(today)} · {p['done']} of {plural(p['of'], 'season goal')} done"}


def sprint_row(today: date | None = None) -> dict | None:
    """Home's sprint row, under the season's (12d-2)."""
    if not has_plan():
        return None
    today = today or date.today()
    if season_view(season_of(today), today)["state"] in ("new", "draft"):
        return None
    v = sprint_view(sprint_of(today), today)
    p = v["progress"]
    return {"icon": SPRINT_ICON, "kind": "Sprint", "title": f"{v['name']} · {v['start']} – {v['end']}", "href": f"/d/{HOME}/sprint",
            "note": f"day {p['day']} of 14 · {p['done']} of {plural(p['of'], 'to-do')} done" if p["of"] else f"day {p['day']} of 14 · no to-dos yet"}


BRIEF_ICON = "wb_sunny"  # the morning brief (owner, 2026-11-22)


# Suzy's block (D3, owner 2026-11-23, drawn in chat): her morning outing and afternoon activity, each with a backup, picked
# from one dropdown grouped Outside, Inside, then Already this week, with small tags. Her activities are kept in plan
# (`do` activity, owner 2026-11-23: editable on the Edit list page or by asking advisor); until the first change, these
# starter ones: the places Logan named (2026-11-21) and the ones from the mock he OK'd, one list for morning
# and afternoon alike.
SUZY_RHYTHM = "nap about 1–4 · bed 7:30"
SUZY_STARTER = [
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
]  # kept the same as General plan skill's STARTER
SUZY_SLOTS = [("morning", "Morning"), ("afternoon", "Afternoon")]
SUZY_AT = {"morning": "09:00", "afternoon": "16:00"}  # where her picks sit in Today's checklist (her rhythm: out about 9, afternoon about 4)


def suzy_list(today: date | None = None) -> list[dict]:
    """Suzy's activities: plan's (once the list has been changed), else the starter list; each with its tags and the
    last day it was picked (morning or afternoon) up to today."""
    today = today or date.today()
    a = read_all()
    rows = sorted(a.get("activity", {}).values(), key=lambda r: r["id"])
    acts = ([r for r in rows if r.get("status") != "dropped"] if rows else
            [dict(o, id=k, tag=o.get("tag", ""), yes=bool(o.get("yes")), paid=bool(o.get("paid"))) for k, o in enumerate(SUZY_STARTER, 1)])
    last = {}
    for d, r in a.get("suzy", {}).items():
        if d <= today.isoformat():
            for part, _ in SUZY_SLOTS:
                if r.get(part) and d > last.get(r[part], ""):
                    last[r[part]] = d
    out = []
    for o in acts:
        tags = " · ".join(filter(None, [o.get("tag", ""), "$" if o.get("paid") else "", "needs a yes" if o.get("yes") else ""]))
        out.append({"id": o["id"], "title": o["title"], "where": o.get("where", "inside"), "tag": o.get("tag", ""), "yes": bool(o.get("yes")),
                    "paid": bool(o.get("paid")), "tags": tags, "last": md(date.fromisoformat(last[o["title"]])) if o["title"] in last else ""})
    return out


def suzy_day_todos(day: date) -> list[dict]:
    """The day's to-dos for her dropdown (owner, 2026-11-23): our list for that day and the sprint to-dos set for it."""
    a = read_all()
    iso = day.isoformat()
    out = [t["title"] for t in sorted(a.get("item", {}).values(), key=lambda t: t["id"])
           if t.get("day") == iso and t.get("status") not in ("dropped", "done") and not t.get("ref")]
    out += [t["title"] for t in sorted(a["todo"].values(), key=lambda t: t["id"]) if t.get("day") == iso and t["status"] not in ("dropped", "moved", "done")]
    return [{"title": t, "tag": "", "yes": False} for t in dict.fromkeys(out)]


def suzy_view(today: date, sun: date) -> dict:
    """Her day: each part's pick and backup, the options grouped for its dropdown, and what this week holds."""
    a = read_all().get("suzy", {})
    mine = a.get(today.isoformat()) or {}
    week = {}  # what else this week holds: title -> the day's short name
    line = []
    for k in range(7):
        d = sun + timedelta(days=k)
        r = a.get(d.isoformat()) or {}
        for part, _ in SUZY_SLOTS:
            if r.get(part) and r[part] != "-" and d != today:
                week.setdefault(r[part], f"{d:%a}")
        if r.get("morning") and r["morning"] != "-":
            line.append(f"{d:%a} {r['morning']}")
    parts = []
    for part, label in SUZY_SLOTS:
        opts = suzy_list(today)  # one list for both (owner, 2026-11-23: a morning thing can be an afternoon thing)
        tag = lambda o: o["tags"]
        groups = [{"name": "Outside", "opts": []}, {"name": "Inside", "opts": []}, {"name": "Already this week", "opts": []}]
        cal_opts = [{"title": suzy_cal_label(e), "tag": "", "yes": False} for e in calendar_items(today, today).get(today.isoformat(), [])]
        todo_opts = suzy_day_todos(today)
        for o in opts:
            x = {"title": o["title"], "tag": tag(o), "yes": bool(o.get("yes"))}
            if o["title"] in week:
                groups[2]["opts"].append(dict(x, tag=" · ".join(filter(None, [week[o["title"]], x["tag"]])), done=True))
            else:
                groups[0 if o["where"] == "outside" else 1]["opts"].append(x)
        by = {o["title"]: o for o in opts}
        pick = lambda t: {"title": t, "tag": tag(by[t]) if t in by else "", "yes": bool(by.get(t, {}).get("yes"))} if t and t != "-" else None
        # Today's Suzy rows (owner, 2026-12-13, work item #50): her list alone, Outside then Inside (one picked this week
        # stays in its group, with its day), and Clear on top; no backup
        mine_groups = [{"name": "Outside", "opts": []}, {"name": "Inside", "opts": []}]
        for o in opts:
            x = {"title": o["title"], "tag": " · ".join(filter(None, [week.get(o["title"], ""), tag(o)])), "yes": bool(o.get("yes")), "done": o["title"] in week}
            mine_groups[0 if o["where"] == "outside" else 1]["opts"].append(x)
        parts.append({"part": part, "label": label, "plan": pick(mine.get(part, "")), "backup": pick(mine.get(part + "_backup", "")),
                      "free": mine.get(part) == "-", "free_backup": mine.get(part + "_backup") == "-",
                      "groups": [g for g in [{"name": "From the calendar", "opts": cal_opts}, {"name": "From the day's to-dos", "opts": todo_opts}] + groups if g["opts"]],
                      "list_groups": [g for g in mine_groups if g["opts"]]})
    return {"parts": parts, "week": " · ".join(line), "rhythm": SUZY_RHYTHM}


def due_today(today: date) -> list[dict]:
    """A check-in or season review whose Sunday is today (the brief's reminders; from tomorrow due_reviews has it)."""
    a, out = read_all(), []
    n = sprint_of(today)
    k = n - 1
    if k >= 1 and today == sprint_start(n):
        row = a["sprint"].get(k) or {}
        if (row or any(t.get("sprint") == k for t in a["todo"].values())) and row.get("state") != "done":
            out.append({"title": f"Sprint {k} check-in is due today", "href": f"/d/{HOME}/checkin/{k}/talk", "from": "plan", "warn": True})
    sid = prev_season(season_of(today))
    if (a["season"].get(sid) or {}).get("state") == "on" and season_span(sid)["end"] + timedelta(days=1) == today:
        out.append({"title": f"{season_span(sid)['name']} review is due today", "href": f"/d/{HOME}/review/{sid}/talk", "from": "plan", "warn": True})
    return out


def brief_view(today: date | None = None, needs: bool = True) -> dict:
    """The morning brief, D1 (owner, 2026-11-22, mock v3): Sprint first so we don't lose focus (focus, progress, the
    to-dos left with the goal each serves, the season's goals and the era), then Today, one block (owner, 2026-11-23): what
    needs you first (a check-in or review due or late, a sprint to-do whose day has passed, a yearly day like a
    birthday), then the calendar's items and the sprint to-dos set for today; and This week (the rest of the week, Sunday to Saturday, by day:
    the calendar and the planned to-dos; on a Saturday, the next week). No AI."""
    today = today or date.today()
    n = sprint_of(today)
    sp = sprint_view(n, today)
    left = [t for t in sp["todos"] if t["status"] != "done"]
    goals = [g["title"] for g in sp["goals"] if g["status"] != "done"]
    era = era_now()
    lines = [f"{sp['season_name']} goals: " + " · ".join(goals)] if goals else []
    if era:
        lines.append(f"Era: {era['title']}")
    sun = today - timedelta(days=(today.weekday() + 1) % 7)  # the week runs Sunday to Saturday, like the sprints
    if today == sun + timedelta(days=6):
        sun += timedelta(days=7)
    sat = sun + timedelta(days=6)
    cal = calendar_items(today, sat)
    mine = cal.get(today.isoformat(), [])
    now = [{"time": e["time"], "title": e["title"], "from": "calendar"} for e in mine if e["every"] != "year"]
    now += [{"time": "", "title": t["title"], "from": "sprint to-do", "tag": t.get("tag")} for t in left if t.get("day") == today.isoformat()]
    remind = (due_today(today) + [{"title": x["row"]["title"], "href": x["row"]["href"], "from": "plan", "warn": True} for x in due_reviews(today)]
              if needs else [])  # the week plan doesn't show what needs us, and working it out reads every schedule
    remind += [{"title": f"{t['title']} was planned {t['day_md']}, not done yet", "from": "sprint to-do · late", "warn": True}
               for t in left if t.get("day") and t["day"] < today.isoformat()]
    remind += [{"title": f"{e['title']} is today", "from": "calendar, every year"} for e in mine if e["every"] == "year"]
    week = []
    for k in range(1, (sat - today).days + 1):
        d = today + timedelta(days=k)
        items = [{"title": e["title"], "from": "calendar" if e["every"] != "year" else "calendar, every year", "time": e["time"]} for e in cal.get(d.isoformat(), [])]
        items += [{"title": t["title"], "from": "sprint to-do", "time": ""} for t in left if t.get("day") == d.isoformat()]
        if items:
            week.append({"day": f"{d:%a} {md(d)}", "things": items})
    all_items = read_all().get("item", {}).values()
    items = sorted((t for t in all_items if t.get("day") == today.isoformat() and t.get("status") != "dropped" and not t.get("ref")), key=lambda t: t["id"])
    ticks = {t["ref"]: t["status"] == "done" for t in all_items if t.get("ref") and t.get("day") == today.isoformat()}
    off = {t["ref"] for t in all_items if t.get("ref") and t.get("day") == today.isoformat() and t["status"] == "dropped"}  # ✕ on a calendar event: off this day's list
    yday = (today - timedelta(days=1)).isoformat()  # D4: what yesterday's list left, to bring to today or let go
    left_over = sorted((t for t in all_items if t.get("day") == yday and t.get("status") == "to do" and not t.get("ref")), key=lambda t: t["id"])
    suzy = suzy_view(today, today - timedelta(days=(today.weekday() + 1) % 7))
    # Today (owner, 2026-11-23): one checklist of everything the day holds, the timed ones first in time order: the
    # calendar's events, Suzy's picks (at their times), the sprint to-dos set for today, then our list
    check = [{"kind": "ref", "ref": f"cal:{e['id']}", "time": e["time"], "title": e["title"], "from": "calendar", "done": ticks.get(f"cal:{e['id']}", False)}
             for e in mine if e["every"] != "year" and f"cal:{e['id']}" not in off]
    todo_rows = [{"kind": "todo", "id": t["id"], "time": "", "title": t["title"], "from": "sprint to-do", "tag": t.get("tag"), "done": t["status"] == "done"}
                 for t in sp["todos"] if t.get("day") == today.isoformat()]
    item_rows = [{"kind": "item", "id": t["id"], "time": "", "title": t["title"], "from": "", "done": t["status"] == "done"} for t in items]
    for p in suzy["parts"]:
        if p["plan"]:  # Today's Suzy row ticks as her pick's ref (owner, 2026-12-13, work item #50)
            p["ref"] = f"suzy:{p['part']}:{p['plan']['title']}"
            p["done"] = ticks.get(p["ref"], False)
            same =next((c for c in todo_rows + item_rows if c["title"].strip().lower() == p["plan"]["title"].strip().lower() and not c.get("suzy")), None)
            if same:  # a to-do she does with us (owner, 2026-11-23): one row, at her time
                same.update(time=SUZY_AT[p["part"]], suzy=p["label"].lower())
                continue
            ref = f"suzy:{p['part']}:{p['plan']['title']}"
            check.append({"kind": "ref", "ref": ref, "slot": p["part"], "time": SUZY_AT[p["part"]], "title": f"Suzy: {p['plan']['title']}", "from": "Suzy", "done": ticks.get(ref, False)})
    check += todo_rows
    timed = sorted((c for c in check + item_rows if c["time"]), key=lambda c: c["time"])
    check = timed + [c for c in check if not c["time"]] + [c for c in item_rows if not c["time"]]
    return {"date": f"{today:%a} {md(today)}", "day": today.isoformat(), "sp": sp, "left": left, "line": " · ".join(lines), "today": now, "remind": remind,
            "list": items, "list_done": sum(t["status"] == "done" for t in items), "left_over": left_over, "suzy": suzy,
            "check": check, "check_done": sum(c["done"] for c in check),
            "week": week, "week_span": f"{sun:%a} {md(sun)} – {sat:%a} {md(sat)}", "gone": sp["progress"]["today"],
            "cal": cal_week_view(sun, today)}


BRIEF_AT = 5  # D4 (owner, 2026-11-23): the brief is in Ready for you from 5:00 until it's opened that day


def _brief_seen_path():
    from pathlib import Path
    return Path(__file__).resolve().parent.parent / "data" / "brief-seen.json"


def brief_seen(day: str | None = None) -> None:
    """The brief was opened today: it leaves Ready for you until tomorrow at 5:00."""
    p = _brief_seen_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"seen": day or date.today().isoformat()}), encoding="utf-8")


def brief_row(today: date | None = None) -> dict | None:
    """Home's Today row, under the sprint in What guides us: the morning brief."""
    if not has_plan():
        return None
    b = brief_view(today)
    return {"icon": BRIEF_ICON, "kind": "Today", "title": f"{b['date']} · your day", "href": "/today",
            "note": plural(len(b["remind"]) + len(b["check"]), "thing") + " today"}


# ---- the brief's chat (D2, owner 2026-11-23) ---------------------------------------------------------------------------

BRIEF_MARK = "[Brief · "  # the message Open as chat starts with: "[Brief · Mon 11-23] Opened the brief as a chat"; the chat draws only those words
BRIEF_NOW = "\n\n[The brief now, for you; I don't see this part]\n"
BRIEF_OPEN = "Opened the brief as a chat"
OUT_OF_STEP_RULE = (  # owner, 2026-11-30: he updates in bursts; advisor spreads the change to the other levels
    "I update things in bursts, not all the time, so the levels (today, sprint, season, era) fall out of step. Under "
    "'Across the levels' the lines after 'Out of step' are where they disagree. If there are any, say so in one short line in "
    "your take and offer to update the other level (want me to mark the season goal done?); if there are none, say nothing "
    "about it. A to-do with no goal (mashed potatoes, the birds) is fine; never ask me to connect one. Change nothing before I say yes; when I do, make the change with plan (the goal's or the to-do's status) and say what you changed in one line.")
TAKE_RULES = (  # the take (owner, 2026-11-29): context aware, objective, makes sense on the page
    "Go by the time now (it's above): a morning hello and the day ahead, an afternoon or evening one and what's left; "
    "an event already past is done, not coming. Say how it is; don't tell me what to do: no advice or recommendations. "
    "The take shows alone on the Today page, so never mention the brief, a card, this chat or what I can ask you; no card. "
    "" + OUT_OF_STEP_RULE + " These rules are for the take only: after it, when I write to you in the chat, talk as you always do.")
BRIEF_TELL = (
    "I opened today's page; your first reply shows in its Advisor section (Advisor's take, owner 2026-11-29). First give me your "
    "take on today from the brief above, in two or three short sentences: a hello, then how the day looks (what's on, "
    "what's still open, how the sprint stands). " + TAKE_RULES + " Then wait for me. What I may ask: a midday update (ask me in one line what's "
    "done, what's left and what changed; then update the brief straight away, what I say happened is my OK: today's list "
    "with plan `do` item, `title` to add one, its `id` and `status` done, to do or dropped; a sprint to-do with plan `do` "
    "todo, its `id`, `status`, `day`; Suzy's day with plan `do` suzy, `slot` morning, morning_backup, afternoon or "
    "afternoon_backup and `title`; Suzy's list of activities with plan `do` activity; say what you changed in one line); a today review (a few short lines: what's done and "
    "left, what this week needs from today, which sprint to-do is at risk; change nothing); or planning the day or week "
    "with me. Before each of those, run plan show with view today again, so you go by the brief as it is now."
)
def now_line(at=None) -> str:
    """The time, for advisor's take (owner, 2026-11-29: *it notices what time of day it is*)."""
    from datetime import datetime
    at = at or datetime.now()
    part = "morning" if at.hour < 12 else "afternoon" if at.hour < 17 else "evening"
    return f"It's {at:%A} {part}, {at.hour % 12 or 12}:{at:%M} {'am' if at.hour < 12 else 'pm'}.\n"



def brief_text(today: date | None = None) -> str:
    """The brief as plain lines, with each sprint to-do's and list item's #, for advisor to act on."""
    b = brief_view(today)
    sp = b["sp"]
    out = [f"Morning brief, {b['date']}.", f"{sp['name']} · {sp['rest']}" + (f" · focus: {sp['focus']}" if sp["focus"] else ""),
           f"Sprint to-dos: {sp['progress']['done']} of {sp['progress']['of']} done, {b['gone']}% of the sprint gone. Left:"]
    out += [f"- #{t['id']} {t['title']} ({t['status']}{', ' + t['day_md'] if t.get('day_md') else ''})" + (f" serves {t['tag']['title']}" if t.get("tag") else "")
            for t in b["left"]] or ["- none"]
    if b["line"]:
        out.append(b["line"])
    out.append("Needs us today:")
    out += [f"- {r['title']}" for r in b["remind"]] or ["- nothing"]
    out.append("Suzy today:")
    out += [f"- {p['label']}: {(p['plan'] or {}).get('title') or 'nothing planned'}" + (f" (backup: {p['backup']['title']})" if p["backup"] else "")
            for p in b["suzy"]["parts"]]
    out.append(f"Today's checklist ({b['check_done']} of {len(b['check'])} done; list items have their #):")
    out += [f"- {(c['time'] + ' ') if c['time'] else ''}{'#' + str(c['id']) + ' ' if c['kind'] == 'item' else ''}{c['title']}"
            f" ({'done' if c['done'] else 'to do'}{', ' + c['from'] if c['from'] else ''})" for c in b["check"]] or ["- empty"]
    out.append(f"This week ({b['week_span']}):")
    out += [f"- {d['day']}: " + "; ".join(e["title"] for e in d["things"]) for d in b["week"]] or ["- nothing else"]
    return "\n".join(out + weather_lines(today))


def weather_lines(today: date | None = None) -> list[str]:
    """The forecast under the day, the week and the sprint, as advisor and Suggest read them (owner, 2026-12-02)."""
    from hq.weather import text
    return [x for x in [text(today)] if x]


def brief_message(today: date | None = None) -> str:
    """What Open as chat starts the day's chat with: the mark, the brief now, and what we may do with it."""
    today = today or date.today()
    steps = steps_for(today)  # the day page (owner, 2026-11-24): on a Sunday the chat has the week too, and the sprint's start
    more = ""
    if "week" in steps:
        more = "\n\nToday we also plan " + ("the new sprint (its focus and to-dos), then " if "sprint" in steps else "") + "the week:\n" + week_text(today, weather=False)
    return f"{BRIEF_MARK}{today:%a} {md(today)}] {BRIEF_OPEN}{BRIEF_NOW}{now_line()}{brief_text(today)}{more}\n\n{stack_text(today)}\n\n{BRIEF_TELL}"


def _brief_chats_path():
    from pathlib import Path
    return Path(__file__).resolve().parent.parent / "data" / "brief-chats.json"  # day -> its chat's run, like chat-names.json


def brief_chat(day: str) -> int | None:
    """The day's brief chat (a session run), if one was started."""
    p = _brief_chats_path()
    try:
        return (json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}).get(day)
    except ValueError:
        return None


def brief_chats(day: str) -> list[int]:
    """The chats you talked in from the Today page's Advisor section that day, oldest first (owner, 2026-11-29: Today's
    chats shows *only chats that were started by this today reply to advisor chat window*; a take you didn't answer
    isn't one, since a new take comes each time you open Today)."""
    p = _brief_chats_path()
    try:
        m = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    except ValueError:
        return []
    return m.get(f"{day} talks") or []


def add_brief_chat(day: str, rid: int) -> None:
    """A chat you talked in from the Advisor section's bar (owner, 2026-11-29): in Today's chats."""
    p = _brief_chats_path()
    try:
        m = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    except ValueError:
        m = {}
    m[f"{day} talks"] = [x for x in m.get(f"{day} talks") or [] if x != rid] + [rid]
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(m, indent=1), encoding="utf-8")


def reply_message(message: str, take: str, today: date | None = None) -> str:
    """A new chat from the Advisor section's bar (owner, 2026-11-29: *Yes, new chat*): your words, then, hidden from
    you, the brief now and the take you were answering; it's a normal chat, the take's rules don't apply."""
    today = today or date.today()
    return (f"{BRIEF_MARK}{today:%a} {md(today)}] {message}{BRIEF_NOW}{now_line()}{brief_text(today)}\n\n{stack_text(today)}\n\n"
            f"I'm writing from the Advisor section on the Today page, answering your take there: “{take}”\n"
            "Answer my message above as you always do; the take's rules (no advice, no card) were for the take only.")


# ---- advisor's take on Sprint, Season and Era (owner, 2026-11-30: *the same as today, only the prompt differs*) -----------

TAKE_SHAPE = (  # every page's take is shown alone in the page's Advisor section
    "The take shows alone in the Advisor section of the page, so never mention a card, this chat or what I can ask you; "
    "no card, two or three short sentences, plain words. " + OUT_OF_STEP_RULE + " These rules are for the take only: after it, when I write to "
    "you in the chat, talk as you always do.")
TAKE_FOCUS = {
    "sprint": ("I opened this sprint's page. Give me your take on it: say hey, then what we should try to get done in "
               "these two weeks, weighing the season's and the era's goals, what's on the calendar and the other context "
               "below, and keeping the sprint before this one in mind (what finished, what carried over)."),
    "season": ("I opened this season's page. Give me your take on it, higher level than a sprint: how our progress is going "
               "against the season's goals, whether anything has changed since we set them, and whether we need a pivot. "
               "Say plainly if no pivot is needed."),
    "era": ("I opened this era's page. Give me your take on it, from far above: the big picture, our big goals and what we "
            "want, and whether the season we're in is pulling toward them. Keep it high level; no to-dos."),
}


def _went(n: int) -> str:
    return (read_all()["sprint"].get(n) or {}).get("went") or ""


def sprint_take_text(n: int, today: date | None = None) -> str:
    """The sprint page as plain lines for advisor's take: its focus and goals, to-dos, the two weeks, the season and era
    above it, and the sprint before."""
    today = today or date.today()
    sp = sprint_view(n, today)
    sv = season_view(sp["season"], today)
    era = era_now() or {}
    out = [f"{sp['name']}, {sp['start']} – {sp['end']} ({sp['rest']}). Focus: {sp['focus'] or 'not set'}.",
           f"Season: {sv['name']} ({sv['line']}), focus: {sv['focus'] or 'not set'}." + (f" Era: {era['title']}" + (f", focus: {era['focus']}" if era.get("focus") else "") + "." if era.get("title") else ""),
           "Season goals (what this sprint does for each):"]
    out += [f"- {t['title']}: {t['says']}" + (f" (serves {t['big']['title']})" if t.get("big") else "") for t in sp["tiles"]] or ["- none"]
    out.append(f"Sprint to-dos ({sp['progress']['done']} of {sp['progress']['of']} done, day {sp['progress']['day']} of 14):")
    out += [f"- {t['title']} ({t['status']}{', ' + t['day_md'] if t.get('day_md') else ''})" + (f" serves {t['tag']['title']}" if t.get("tag") else "")
            for t in sp["todos"]] or ["- none yet"]
    out.append("The two weeks, calendar and to-dos:")
    for wk in sp["weeks"]:
        for d in wk:
            bits = list(d["events"]) + [t["title"] for t in d["todos"]]
            if bits:
                out.append(f"- {d['label']}: " + "; ".join(bits))
    if n > 1:
        pv = sprint_view(n - 1, today)
        out.append(f"The sprint before ({pv['name']}, focus: {pv['focus'] or 'not set'}): {pv['progress']['done']} of {pv['progress']['of']} to-dos done"
                   + (f"; how it went: {_went(n - 1)}" if _went(n - 1) else "") + ". Not finished:")
        out += [f"- {t['title']} ({t['status']})" for t in pv["todos"] if t["status"] != "done"] or ["- nothing"]
    return "\n".join(out + weather_lines(today))


def season_take_text(sid: str, today: date | None = None) -> str:
    """The season page as plain lines: focus, limits, its goals with how far along, its sprints, the era above."""
    today = today or date.today()
    sv = season_view(sid, today)
    era = era_now() or {}
    out = [f"{sv['name']}, {sv['start']} – {sv['end']} ({sv['line']}). Focus: {sv['focus'] or 'not set'}."]
    if sv["limits"]:
        out.append("Limits: " + "; ".join(l["text"] for l in sv["limits"]) + ".")
    if era.get("title"):
        out.append(f"Era: {era['title']}" + (f", focus: {era['focus']}" if era.get("focus") else "") + ".")
    p = sv["progress"]
    out.append(f"Season goals: {p['done']} of {p['of']} done, {p['today']}% of the season gone.")
    out += [f"- {g['title']} ({g['status']}{', ' + g['along'] if g.get('along') else ''})" + (f" serves {g['big_tile']['title']}" if not g["big_tile"].get("own") else "")
            for g in sv["goals"]] or ["- none yet"]
    out.append("Big goals above it: " + ("; ".join(f"{t['title']} ({t['says']})" for t in sv["tiles"] if not t.get("own")) or "none"))
    out.append("Sprints:")
    for s in sv["sprints"]:
        v = sprint_view(s["n"], today)
        out.append(f"- Sprint {s['n']} ({s['when']}, {s['start']} – {s['end']}): focus {s['focus'] or 'not set'}; {v['progress']['done']} of {v['progress']['of']} to-dos done"
                   + (f"; how it went: {_went(s['n'])}" if _went(s["n"]) else ""))
    return "\n".join(out)


def era_take_text(today: date | None = None) -> str:
    """The era page as plain lines: its name, focus, limits and big goals, and the season we're in."""
    ev = era_view(today)
    if not ev["era"]:
        return "No era has been named yet."
    out = [f"Era: {ev['title']}" + (f", until about {ev['until']}" if ev["until"] else "") + f" (since {ev['since']}). Focus: {ev['focus'] or 'not set'}."]
    if ev["limits"]:
        out.append("Limits: " + "; ".join(l["text"] for l in ev["limits"]) + ".")
    out.append(f"The season we're in: {ev['season']}. Big goals:")
    out += [f"- {t['title']}: {t['says']}" for t in ev["tiles"]] or ["- none yet"]
    return "\n".join(out)


def take_ctx(scope: str, ref: str = "", today: date | None = None) -> dict:
    """What differs between Today, Sprint, Season and Era's Advisor sections (owner, 2026-11-30): the period's key in
    brief-chats.json, its chats' titles, and the message advisor is started with (its take is the first reply)."""
    today = today or date.today()
    if scope == "sprint":
        n = int(ref) if ref else sprint_of(today)
        key, name, text = f"sprint:{n}", f"Sprint {n}", lambda: sprint_take_text(n, today)
    elif scope == "season":
        sid = ref or season_of(today)
        key, name, text = f"season:{sid}", season_span(sid)["name"], lambda: season_take_text(sid, today)
    elif scope == "era":
        e = era_now() or {}
        key, name, text = f"era:{e.get('id') or 'none'}", e.get("title") or "Era", lambda: era_take_text(today)
    else:
        raise ValueError(scope)
    tell = lambda: f"{TAKE_FOCUS[scope]}\n\n{TAKE_SHAPE}\nThen wait for me."
    msg = lambda extra="": f"{BRIEF_MARK}{name}] {extra or 'Your take on this ' + scope}{BRIEF_NOW}{now_line()}{text()}\n\n{stack_text(today)}\n\n"
    return {"scope": scope, "key": key, "name": name,
            "first_title": f"{name} · {scope} take", "fresh_title": lambda: f"Fresh take · {name} {time.strftime('%H:%M')}",
            "from_title": lambda: f"From {name} · {time.strftime('%a %m-%d %H:%M')}",
            "message": lambda: msg() + tell(),
            "reply": lambda message, take: (f"{BRIEF_MARK}{name}] {message}{BRIEF_NOW}{now_line()}{text()}\n\n{stack_text(today)}\n\n"
                                            f"I'm writing from the Advisor section on the {scope} page, answering your take there: “{take}”\n"
                                            "Answer my message above as you always do; the take's rules were for the take only.")}


def out_of_step(today: date | None = None) -> list[str]:
    """Where the levels disagree (owner, 2026-11-30: *I am not fast at keeping things up to date*), found without AI:
    a season goal still open though all its to-dos are done (or started with none begun), a done goal with open
    to-dos, a big goal with no season goal this season (a to-do with no goal is fine: mashed potatoes need none)."""
    today = today or date.today()
    a = read_all()
    sv = season_view(season_of(today), today)
    todos = [t for t in a["todo"].values() if t["status"] not in ("dropped", "moved")]
    out = []
    for g in sv["goals"]:
        ts = [t for t in todos if t.get("goal") == g["id"]]
        done = [t for t in ts if t["status"] == "done"]
        if g["status"] in ("to do", "doing") and ts and len(done) == len(ts):
            out.append(f"All {len(ts)} sprint to-do{'s' if len(ts) != 1 else ''} for the season goal \"{g['title']}\" are done, but the goal is still \"{g['status']}\".")
        elif g["status"] == "to do" and done:
            out.append(f"{len(done)} of {len(ts)} to-dos for the season goal \"{g['title']}\" are done, but the goal is still \"to do\".")
        elif g["status"] == "done" and len(done) < len(ts):
            out.append(f"The season goal \"{g['title']}\" is marked done, but {len(ts) - len(done)} of its sprint to-dos are still open.")
    out += [f"The big goal \"{t['title']}\" has no season goal this season." for t in sv["tiles"] if not t.get("own") and not t.get("gone") and not t.get("n")]
    return out


def stack_text(today: date | None = None) -> str:
    """The four levels side by side, the same under every take (owner, 2026-11-30: today, sprint, season and era look at
    one another), then where they disagree."""
    today = today or date.today()
    a = read_all()
    sid, n = season_of(today), sprint_of(today)
    sv, era = season_view(sid, today), era_now() or {}
    goal = {g["id"]: g["title"] for g in sv["goals"]}
    sp = sprint_view(n, today)
    out = ["Across the levels:",
           f"Era: {era['title']}" + (f" (focus: {era['focus']})" if era.get("focus") else "") if era.get("title") else "Era: none named yet",
           f"Season {sv['name']}" + (f" (focus: {sv['focus']})" if sv["focus"] else "") + ", season goals:"]
    out += [f"- {g['title']} ({g['status']}{', ' + g['along'] if g.get('along') else ''})" + ("" if g["big_tile"].get("own") else f" serves {g['big_tile']['title']}") for g in sv["goals"]] or ["- none"]
    out.append(f"Sprint {n}" + (f" (focus: {sp['focus']})" if sp["focus"] else "") + ", to-dos:")
    out += [f"- {t['title']} ({t['status']})" + (f" serves {goal[t['goal']]}" if t.get("goal") in goal else "") for t in sp["todos"]] or ["- none"]
    try:
        chk = brief_view(today, needs=False)["check"]
    except Exception:
        chk = []
    out.append("Today: " + ("; ".join(f"{c['title']} ({'done' if c['done'] else 'to do'})" for c in chk) or "nothing on the list"))
    gaps = out_of_step(today)
    out.append("Out of step:" if gaps else "Out of step: nothing.")
    out += [f"- {g}" for g in gaps]
    return "\n".join(out)


def set_brief_chat(day: str, rid: int) -> None:
    p = _brief_chats_path()
    try:
        m = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    except ValueError:
        m = {}
    m[day] = rid
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(m, indent=1), encoding="utf-8")


# ---- the week plan (owner, 2026-11-23, drawn in chat: like the daily) --------------------------------------------------

WEEK_ICON = "date_range"


def week_of(d: date) -> date:
    """The Sunday that starts d's week (weeks run Sunday to Saturday, like the sprints)."""
    return d - timedelta(days=(d.weekday() + 1) % 7)


def week_view(day: date | None = None) -> dict:
    """The week plan: Open as chat and Done planning on top, the Sprint block, what the week is about, seven day tabs
    (dots: Suzy's picks, calendar, to-dos), the chosen day's checklist (with a sprint to-do to add) and Suzy's block."""
    today = date.today()
    day = day or today
    sun = week_of(day)
    sat = sun + timedelta(days=6)
    a = read_all()
    cal = calendar_items(sun, sat)
    w = a.get("week", {}).get(sun.isoformat()) or {}
    tabs = []
    for k in range(7):
        d = sun + timedelta(days=k)
        iso = d.isoformat()
        sz = a.get("suzy", {}).get(iso) or {}
        todos = [t for t in a["todo"].values() if t.get("day") == iso and t["status"] not in ("dropped", "moved")]
        items = [t for t in a.get("item", {}).values() if t.get("day") == iso and t.get("status") != "dropped" and not t.get("ref")]
        tabs.append({"date": iso, "dow": f"{d:%a}", "md": md(d), "on": d == day, "today": d == today,
                     "suzy": sum(bool(sz.get(p)) and sz[p] != "-" for p, _ in SUZY_SLOTS), "cal": len([e for e in cal.get(iso, []) if e["every"] != "year"]),
                     "todo": len(todos) + len(items)})
    b = brief_view(day, needs=False)
    opts = [t for t in b["sp"]["todos"] if t["status"] not in ("done",) and t.get("day") != day.isoformat()]
    return {"sun": sun.isoformat(), "span": f"{sun:%a} {md(sun)} – {sat:%a} {md(sat)}", "tabs": tabs, "b": b, "about": w.get("focus", ""),
            "planned": w.get("state") == "done", "sprint_opts": opts, "day": day.isoformat(), "sw": suzy_week_view(day), "cal": cal_week_view(sun, today),
            "week_n": 1 + (sun - sprint_start(b["sp"]["n"])).days // 7}


def week_text(day: date | None = None, weather: bool = True) -> str:
    """The week as plain lines, for advisor: each day's calendar, Suzy's picks, to-dos and list."""
    v = week_view(day)
    sp = v["b"]["sp"]
    out = [f"Week plan, {v['span']} ({sp['name']}, week {v['week_n']} of 2)." + (f" About: {v['about']}." if v["about"] else ""),
           f"Sprint to-dos: " + "; ".join(f"#{t['id']} {t['title']} ({t['status']}{', ' + t['day_md'] if t.get('day_md') else ', no day'})" for t in sp["todos"]) if sp["todos"] else "Sprint to-dos: none"]
    for tab in v["tabs"]:
        c = brief_view(date.fromisoformat(tab["date"]), needs=False)["check"]
        out.append(f"{tab['dow']} {tab['md']}: " + ("; ".join(f"{(x['time'] + ' ') if x['time'] else ''}{x['title']}" for x in c) or "nothing yet"))
    return "\n".join(out + (weather_lines() if weather else []))


WEEK_OPEN = "Opened the week plan as a chat"
WEEK_TELL = (
    "I opened this week's plan as a chat. First run plan `do` show with `view` week, so it shows here as a card, and say in one "
    "short line that you have it; then wait for me. I lead the planning; you help when I ask: suggest Suzy's picks (fresh ones, "
    "not the same outing two days running), a day for a sprint to-do, or what the week is about; change things only on my yes. "
    "Suzy's day with plan `do` suzy (`day`, `slot`, `title`); a to-do for a day with plan `do` item (`title`, `day`); a sprint "
    "to-do's day with plan `do` todo (`id`, `day`); what the week is about with plan `do` week (`day`, `focus`); when I say we're "
    "done, plan `do` week with `state` done."
)


def week_message(day: date | None = None) -> str:
    v = week_view(day)
    sun = date.fromisoformat(v["sun"])
    return f"{BRIEF_MARK}Week of {sun:%a} {md(sun)}] {WEEK_OPEN}{BRIEF_NOW}{week_text(day)}\n\n{WEEK_TELL}"


# ---- the day's planning (owner, 2026-11-23): sprint, then week, then day, each its own row in Ready for you ----------
# A sprint's first Sunday has three rows (Plan sprint N, Plan the week, Your brief), a Sunday mid-sprint two (the week,
# the brief), every other day one (the brief): over a sprint 3, 1, 1, 1, 1, 1, 1, 2, 1, 1, 1, 1, 1, 1, then 3 again. Each
# row goes once its own step is done: the sprint's Done planning, the week's Done planning, the brief opened.

SPRINT_ICON = "flag"


def _steps_path():
    from pathlib import Path
    return Path(__file__).resolve().parent.parent / "data" / "plan-steps.json"


def steps_done_marks(day: str) -> set:
    try:
        return set(json.loads(_steps_path().read_text(encoding="utf-8")).get(day) or [])
    except (OSError, ValueError):
        return set()


def mark_step(step: str, day: str | None = None) -> None:
    """A planning step is done (the sprint's Done planning keeps it under the sprint's first day)."""
    day = day or date.today().isoformat()
    p = _steps_path()
    try:
        m = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        m = {}
    m[day] = sorted(set(m.get(day) or []) | {step})
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(m, indent=1), encoding="utf-8")


def sprint_planned(n: int) -> bool:
    return "sprint" in steps_done_marks(sprint_start(n).isoformat())


def steps_for(day: date) -> list[str]:
    if day.weekday() != 6:
        return ["today"]
    return ["sprint", "week", "today"] if day == sprint_start(sprint_of(day)) else ["week", "today"]


def plan_ready(now=None) -> list[dict]:
    """The day's planning in Ready for you (owner, 2026-11-24: one row a day, one page): from 5:00 until the day page's
    Done. Its title says where we are: *Plan sprint 4* on a sprint's first Sunday, *Plan the week* on the Sunday mid-sprint,
    *Your day* every other morning."""
    from datetime import datetime
    now = now or datetime.now()
    d = now.date()
    if not has_plan() or now.hour < BRIEF_AT or "today" in steps_done_marks(d.isoformat()):
        return []
    steps = steps_for(d)
    n = sprint_of(d)
    if steps[0] == "sprint":
        end = sprint_start(n) + timedelta(days=13)
        icon, title = SPRINT_ICON, f"Plan sprint {n} · {d:%a} {md(d)} – {end:%a} {md(end)}"
    elif steps[0] == "week":
        sat = d + timedelta(days=6)
        icon, title = WEEK_ICON, f"Plan the week · {d:%a} {md(d)} – {sat:%a} {md(sat)} · Sprint {n} week 2"
    else:
        b = brief_view(d)
        m = b["suzy"]["parts"][0]["plan"]
        icon = BRIEF_ICON
        title = " · ".join(filter(None, [f"Your day · {b['date']}", f"Sprint {n} day {b['sp']['progress']['day']}", f"Suzy: {m['title']}" if m else "",
                                         f"{len(b['left_over'])} left from yesterday" if b["left_over"] else ""]))
    return [{"domain": HOME, "row": {"icon": icon, "href": "/today", "title": title}}]


# ---- the day page (owner, 2026-11-24, drawn in chat: one page instead of the sprint page, the week and the brief) ------
# The steps build up: the day's every morning (check in on yesterday), the week's above them every Sunday (look back,
# days for what's left, Suzy's week), the sprint's above both on its first Sunday (check in the last sprint, focus and
# to-dos). Then the same every day: the board, the sprint's 14 day tabs (today's says Today), the chosen day's checklist
# and Suzy's day, Suzy's week (this week), the calendar for both weeks. Open as chat and Done on top.

def day_done(today: date | None = None) -> bool:
    return "today" in steps_done_marks((today or date.today()).isoformat())


def day_done_at(today: date | None = None) -> str:
    """When Done planning was pressed (owner, 2026-11-24: *Planned 7:42*), kept beside the day's marks; '' if not."""
    try:
        return (json.loads(_steps_path().read_text(encoding="utf-8")).get((today or date.today()).isoformat() + ":at") or "")
    except (OSError, ValueError):
        return ""


def finish_day(today: date | None = None) -> list[str]:
    """Done on the day page: each of the day's steps is done (the week's Done planning is a plan run, made by the page)."""
    today = today or date.today()
    steps = steps_for(today)
    if "sprint" in steps:
        mark_step("sprint", sprint_start(sprint_of(today)).isoformat())
    mark_step("today", today.isoformat())
    from datetime import datetime
    p, now = _steps_path(), datetime.now()
    m = json.loads(p.read_text(encoding="utf-8"))
    m.setdefault(today.isoformat() + ":at", f"{now.hour}:{now:%M}")  # the first press: Planned 7:42
    p.write_text(json.dumps(m, indent=1), encoding="utf-8")
    return steps


def day_weather(today: date | None = None) -> dict[str, dict]:
    from hq.weather import by_day
    return by_day(today)


def day_tabs(day: date, today: date, start: date, a: dict, cal: dict, wx: dict | None = None) -> list[dict]:
    """The sprint's 14 day tabs: each day's dots (Suzy's picks, the calendar, to-dos) and its weather icon when the
    forecast has it; the open one is `on`."""
    wx = wx or {}
    tabs = []
    for k in range(14):
        d = start + timedelta(days=k)
        iso = d.isoformat()
        sz = a.get("suzy", {}).get(iso) or {}
        todos = [t for t in a["todo"].values() if t.get("day") == iso and t["status"] not in ("dropped", "moved")]
        items = [t for t in a.get("item", {}).values() if t.get("day") == iso and t.get("status") != "dropped" and not t.get("ref")]
        tabs.append({"date": iso, "dow": f"{d:%a}", "md": md(d), "on": d == day, "today": d == today, "past": d < today,
                     "suzy": sum(bool(sz.get(p)) and sz[p] != "-" for p, _ in SUZY_SLOTS),
                     "cal": len([e for e in cal.get(iso, []) if e["every"] != "year"]), "todo": len(todos) + len(items),
                     "wx": (wx.get(iso) or {}).get("icon", ""), "wx_t": (wx.get(iso) or {}).get("temps", "")})
    return tabs


def days_view(day: date | None = None, today: date | None = None) -> dict:
    """Only what the Days section needs (owner, 2026-12-06: a day tab should show at once): the tabs, the day's list and
    Suzy's day, the sprint to-dos it can take. About a quarter of day_view, which builds the whole page."""
    today = today or date.today()
    day = day or today
    start = sprint_start(sprint_of(today))
    if not (start <= day <= start + timedelta(days=13)):
        start = sprint_start(sprint_of(day))
    b = brief_view(day, needs=day == today)
    wx = day_weather(today)
    left_over, late = yday_left(b, b["sp"], day, today)
    return {"day": day.isoformat(), "today": today.isoformat(), "is_today": day == today,
            "tabs": day_tabs(day, today, start, read_all(), calendar_items(start, start + timedelta(days=13)), wx), "b": b, "wx": wx.get(day.isoformat()),
            "sprint_opts": [t for t in b["sp"]["todos"] if t["status"] != "done" and t.get("day") != day.isoformat()],
            "left_over": left_over, "yday_todos": late}


def yday_left(b: dict, sp: dict, day: date, today: date) -> tuple[list, list]:
    """What yesterday left, for today's tab in Days only (owner, 2026-12-13, work item #50: Your day's check-in, now in
    Days): our list's to-dos left on yesterday, and the sprint to-dos set for yesterday and not done."""
    if day != today:
        return [], []
    yday = (today - timedelta(days=1)).isoformat()
    return b.get("left_over") or [], [t for t in sp["todos"] if t.get("day") == yday and t["status"] != "done"]


def day_view(day: date | None = None, today: date | None = None) -> dict:
    today = today or date.today()
    day = day or today
    steps = steps_for(today)
    n = sprint_of(today)
    start = sprint_start(n)
    if not (start <= day <= start + timedelta(days=13)):  # a day tab outside the sprint: that day's sprint, its 14 days
        start = sprint_start(sprint_of(day))
    a = read_all()
    sp = sprint_view(n, today)
    cal = calendar_items(start, start + timedelta(days=13))
    wx = day_weather(today)
    tabs = day_tabs(day, today, start, a, cal, wx)
    b = brief_view(day, needs=day == today)
    opts = [t for t in b["sp"]["todos"] if t["status"] != "done" and t.get("day") != day.isoformat()]
    # Days is the only day section (owner, 2026-12-13, work item #50: no separate Your day); on today's tab it also
    # checks in on yesterday (what our list left, and the sprint to-dos set for yesterday, not done)
    left_over, late = yday_left(b, sp, day, today)
    out = {"day": day.isoformat(), "today": today.isoformat(), "is_today": day == today, "steps": steps, "done": day_done(today), "done_at": day_done_at(today),
           "title": f"{today:%a} {md(today)} · {sp['name']}, day {sp['progress']['day']} of 14", "sp": sp, "n": n,
           "tabs": tabs, "b": b, "sprint_opts": opts,
           "left_over": left_over, "yday_todos": late,
           "yday": f"{today - timedelta(days=1):%a} {md(today - timedelta(days=1))}",
           "sw": suzy_week_view(today), "gone": sp["progress"]["today"], "wx": wx.get(day.isoformat()),
           # the page's header (owner, 2026-12-13, work item #50): *Today · Sun 12-13* and Sprint N, a link to the sprint page;
           # Suzy's week only on a Sunday, when the week is planned
           "date": f"{today:%a} {md(today)}", "sprint_href": f"/d/{HOME}/sprint", "sunday": today.weekday() == 6}
    if steps[0] == "sprint":
        out["title"] = f"Sprint {n} starts · {today:%a} {md(today)} · day 1 of 14"
    elif steps[0] == "week":
        out["title"] = f"Week 2 of {sp['name'].lower()} · {today:%a} {md(today)} · day {sp['progress']['day']} of 14"
    if "week" in steps:  # the week's step: how last week went, days for the to-dos left, Suzy's week to fill
        last = [(today - timedelta(days=k)).isoformat() for k in range(1, 8)]
        was = [t for t in a["todo"].values() if t.get("day") in last and t["status"] not in ("dropped",)]
        picks = [(iso, p) for iso in last for p, _ in SUZY_SLOTS if ((a.get("suzy", {}).get(iso) or {}).get(p) or "-") != "-"]
        ticked = {t["ref"].split(":")[1] + "@" + t["day"] for t in a.get("item", {}).values() if (t.get("ref") or "").startswith("suzy:") and t["status"] == "done"}
        out["week"] = {"done": sum(t["status"] == "done" for t in was), "of": len(was), "suzy_done": sum(f"{p}@{iso}" in ticked for iso, p in picks),
                       "suzy_of": len(picks), "noday": [t for t in sp["todos"] if t["status"] != "done" and not t.get("day")],
                       "days": [x for x in tabs if not x["past"]], "empty": out["sw"]["empty"]}
    if "sprint" in steps:  # the sprint's step: check in the one that ended yesterday, then this one's focus and to-dos
        out["sprint"] = {"prev": n - 1 if n > 1 else None, "focus": sp["focus"], "todos": sp["progress"]["of"]}
    return out


# ---- Suzy's week (owner, 2026-11-23): a block, in the week plan or on its own page; Plan with AI suggests picks for
# the empty ones (General's suggest skill), her rules are checked by a script (no AI), nothing is saved until Keep all.

SUZY_RULES = "not two days running · at most twice a week · longest ago first · free before needs-a-yes"
# The calendar in her week (owner, 2026-11-23: not on her list): an event at a time within a slot takes it (*Doctor
# 10:00*); an all-day one that's a trip (trip, vacation, away…) takes the whole day; any other all-day one (*Grandma
# here*, a birthday) is a note on the day that Plan with AI reads. A pick of ours goes over any of them.
SUZY_WINDOW = {"morning": ("08:00", "12:00"), "afternoon": ("15:00", "18:00")}
SUZY_AWAY = ("trip", "vacation", "away", "travel", "camping", "out of town", "holiday")


def suzy_cal_label(e: dict) -> str:
    return f"{e['title']} {e['time']}".strip() if e.get("time") else e["title"]


def suzy_cal_week(sun: date) -> dict:
    """Each day of the week: the slots the calendar takes, a trip if it's away, the all-day notes."""
    import re
    cal = calendar_items(sun, sun + timedelta(days=6))
    out = {}
    for k in range(7):
        iso = (sun + timedelta(days=k)).isoformat()
        taken, away, notes = {}, "", []
        for e in cal.get(iso, []):
            t = (e.get("time") or "").strip()
            if t:
                t = t.zfill(5)
                for slot, (a, b) in SUZY_WINDOW.items():
                    if a <= t < b:
                        taken.setdefault(slot, suzy_cal_label(e))
            elif re.search(r"\b(" + "|".join(SUZY_AWAY) + r")\b", e["title"], re.I):
                away = away or e["title"]
            else:
                notes.append(e["title"])
        if away:
            taken = {p: away for p, _ in SUZY_SLOTS}
        out[iso] = {"taken": taken, "away": away, "notes": notes}
    return out


def suzy_week_view(day: date | None = None) -> dict:
    """Her seven days, Sunday to Saturday: each day's morning and afternoon pick (with the dropdown's groups)."""
    today = date.today()
    sun = week_of(day or today)
    cw = suzy_cal_week(sun)
    days = []
    for k in range(7):
        d = sun + timedelta(days=k)
        v = suzy_view(d, sun)
        c = cw[d.isoformat()]
        for p in v["parts"]:
            p["cal"] = "" if p["free"] else c["taken"].get(p["part"], "")
        days.append({"date": d.isoformat(), "dow": f"{d:%a}", "md": md(d), "past": d < today, "today": d == today, "parts": v["parts"],
                     "notes": c["notes"], "away": c["away"]})
    return {"sun": sun.isoformat(), "span": f"{sun:%a} {md(sun)} – {(sun + timedelta(days=6)):%a} {md(sun + timedelta(days=6))}", "days": days,
            "empty": sum(1 for x in days if not x["past"] for p in x["parts"] if not p["plan"] and not p["cal"]), "rhythm": SUZY_RHYTHM, "rules": SUZY_RULES,
            "slots": SUZY_SLOTS}


def _suzy_week_picks(sun: date) -> dict:
    a = read_all().get("suzy", {})
    return {(sun + timedelta(days=k)).isoformat(): {p: (a.get((sun + timedelta(days=k)).isoformat()) or {}).get(p, "") for p, _ in SUZY_SLOTS}
            for k in range(7)}


def suzy_check(picks: list[dict], day: date | None = None, change: bool = False) -> tuple[list[dict], list[dict]]:
    """Her rules, no AI: each pick ({day, slot, title}) in order, on top of the week's picks: an activity on her list, a
    day from today to Saturday, a slot that's empty, not the same thing that day or the day before or after, nothing more
    than twice in the week. (kept, broken), each broken one with why. A pick may take the place of one we picked (not one
    kept free, not the calendar's) when `change` (Plan with AI with a note, owner 2026-12-06) or when its `was` names what's
    there now (Keep all of such a change); it then carries `was`. All such places are cleared first, so a swap fits."""
    today = date.today()
    sun = week_of(day or today)
    got = _suzy_week_picks(sun)
    cw = suzy_cal_week(sun)
    names = {o["title"] for o in suzy_list(today)}
    picks = [dict(x) for x in picks]
    for x in picks:
        d, slot = str(x.get("day") or ""), str(x.get("slot") or "")
        now = got.get(d, {}).get(slot) if slot in dict(SUZY_SLOTS) else None
        if now and now != "-" and d >= today.isoformat() and not cw[d]["taken"].get(slot) and (change or x.get("was") == now):
            x["was"] = now
            got[d][slot] = ""
        else:
            x.pop("was", None)
    kept, broken = [], []
    for x in picks:
        d, slot, t = str(x.get("day") or ""), str(x.get("slot") or ""), str(x.get("title") or "")
        why = ""
        try:
            dd = date.fromisoformat(d)
        except ValueError:
            dd = None
        if t not in names:
            why = "not on her list"
        elif dd is None or d not in got or dd < today:
            why = "not a day from today to Saturday"
        elif slot not in dict(SUZY_SLOTS) or got[d][slot]:
            why = "that slot isn't empty"
        elif cw[d]["taken"].get(slot):
            why = "the calendar has it"
        else:
            near = [(dd + timedelta(days=k)).isoformat() for k in (-1, 0, 1)]
            if any(t in got.get(n, {}).values() for n in near):
                why = "two days running"
            elif sum(list(v.values()).count(t) for v in got.values()) >= 2:
                why = "more than twice in the week"
        if why:
            broken.append(dict(x, why=why))
        else:
            got[d][slot] = t
            kept.append(x)
    return kept, broken


def suzy_context(day: date | None = None, ask: str = "", broken: list[dict] | None = None) -> str:
    """What the suggest skill gets for Suzy's week: her list (tags, last done), the week's picks and empty slots, the
    calendar, what we said, her rules."""
    today = date.today()
    sun = week_of(day or today)
    sat = sun + timedelta(days=6)
    got = _suzy_week_picks(sun)
    cal = calendar_items(sun, sat)
    cw = suzy_cal_week(sun)
    lines = [f"Today: {today} ({today:%A}). Suzy's week: {sun} to {sat}. Her rhythm: {SUZY_RHYTHM}; morning about 9, afternoon about 4.",
             "", "Her list (use these titles exactly):"]
    lines += [f"- {o['title']} ({o['where']}{', ' + o['tags'] if o['tags'] else ''}; last done {o['last'] or 'never'})" for o in suzy_list(today)]
    lines += ["", "This week so far:"]
    empty = []
    for k in range(7):
        d = sun + timedelta(days=k)
        iso = d.isoformat()
        ev = ", ".join(f"{e.get('time') or ''} {e['title']}".strip() for e in cal.get(iso, []))
        c = cw[iso]
        picks = ", ".join(f"{p} {('nothing, we keep it free' if got[iso][p] == '-' else got[iso][p]) or 'the calendar: ' + c['taken'][p]}"
                          for p, _ in SUZY_SLOTS if got[iso][p] or c["taken"].get(p)) or "nothing picked"
        lines.append(f"- {d:%a} {iso}: {picks}" + (f"; calendar: {ev}" if ev else "") + (f"; all day: {', '.join(c['notes'])}" if c["notes"] else ""))
        if d >= today:
            empty += [f"{iso} {p}" for p, _ in SUZY_SLOTS if not got[iso][p] and not c["taken"].get(p)]
    lines += ["", "Empty, to suggest for (only these):"] + [f"- {e}" for e in empty]
    lines += ["", "Her rules: never the same thing on the same day or two days running; nothing more than twice in the week; "
              "the ones done longest ago (or never) first; free ones that don't need anyone's yes before paid ones or ones "
              "that need a yes; fit the day (the calendar, the forecast, the weather we mention): nothing outside in rain, storms or bitter cold. An all-day note (family here, a birthday) can shape the pick, like doing something with them; it still has to be a title from her list."]
    lines += [""] + weather_lines()
    if ask.strip():  # a note may change what we picked (owner, 2026-12-06): give the same day and slot to put another there
        mine = [f"- {(sun + timedelta(days=k)).isoformat()} {p}: {got[(sun + timedelta(days=k)).isoformat()][p]}" for k in range(7)
                for p, _ in SUZY_SLOTS if sun + timedelta(days=k) >= today and got[(sun + timedelta(days=k)).isoformat()][p] not in ("", "-")
                and not cw[(sun + timedelta(days=k)).isoformat()]["taken"].get(p)]
        lines += ["", "Already picked, yours to change only where what we told you asks for it (same day and slot, another title):"] + mine
    if ask.strip():
        lines += ["", f"What we told you (this comes first): {ask.strip()}"]
    if broken:
        lines += ["", "Your last picks broke her rules, pick again for these:"] + [f"- {x['day']} {x['slot']}: {x['title']} ({x['why']})" for x in broken]
    return "\n".join(lines)


def run_suzy_suggest(day: date | None = None, ask: str = "") -> dict:
    """Plan with AI: General's suggest skill (`what` suzy-week), as you, so it's in History. What breaks her rules goes
    back once for another pick, then is left out. {items: [{day, slot, title, why}], said, run}. Nothing is saved."""
    import re
    from hq.record import get_run
    from hq.runner import Refused, check_inputs, run_skill
    d = home()
    k = next((k for k in load_skills(d) if k["name"] == "suggest"), None)
    if k is None:
        return {"items": [], "said": "Suggest isn't set up in General", "run": None}
    kept, broken, said, rid = [], [], "", None
    for _ in range(2):
        vals, errors = check_inputs(k, {"what": "suzy-week", "season": season_of(date.today()), "context": suzy_context(day, ask, broken)})
        if errors:
            return {"items": [], "said": "; ".join(f"{a}: {b}" for a, b in errors.items()), "run": None}
        try:
            rid, errors = run_skill(d, k, vals)
        except Refused as e:
            return {"items": kept, "said": str(e.args[0]), "run": e.args[1] if len(e.args) > 1 else None}
        r = get_run(rid) or {}
        said = r.get("outcome") or ""
        items = []
        for b in re.findall(r"```hq-block\n(.*?)\n```", r.get("result") or "", re.S):
            try:
                got = json.loads(b)
            except ValueError:
                continue
            if got.get("type") == "suggestions":
                items = [{"day": x.get("day"), "slot": x.get("slot"), "title": x.get("text"), "why": x.get("why", "")}
                         for x in got.get("items") or [] if isinstance(x, dict) and x.get("text")]
        ok, broken = suzy_check(kept + items, day, change=bool(ask.strip()))
        kept = ok
        if not broken:
            break
    return {"items": kept, "said": said, "run": rid, "left_out": len(broken)}


def suzy_keep(picks: list[dict], day: date | None = None) -> tuple[list[dict], list[dict]]:
    """Keep all: the suggestions that still keep her rules are saved, each General's plan skill as you (`do` suzy)."""
    kept, broken = suzy_check(picks, day)
    for x in kept:
        run_plan({"do": "suzy", "day": x["day"], "slot": x["slot"], "title": x["title"]})
    return kept, broken
