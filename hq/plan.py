"""Seasons, sprints and the check-in (step 12d, owner 2026-11-16). Big goals (What guides us) → season goals → sprint
to-dos; each level looks only one level up. Everything is kept in General's `plan` source and changed by its `plan`
skill (so every change is a run in History); this module reads it and builds what the pages show.

12d-1: the season page and its setup. Seasons are made of whole two-week sprints (sprint 1 starts Mon 2026-10-26): a
season starts with the sprint its first day falls in, never before sprint 1, so Fall 2026 is 10-26 – 12-20 and
Winter 2027 starts Mon 12-21. Suggestions use no AI: what the last season didn't finish, big goals with nothing."""
import json
from datetime import date, timedelta

from hq.domains import load_domains
from hq.parts import load_skills, load_sources, source_path

HOME = "general"  # where the plan lives
SPRINT1 = date(2026, 10, 26)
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

def home() -> dict | None:
    return next((d for d in load_domains() if d["name"] == HOME), None)


def has_plan() -> bool:
    d = home()
    return bool(d and any(s["name"] == "plan" for s in load_sources(d)) and any(k["name"] == "plan" for k in load_skills(d)))


def read_plan() -> tuple[dict, dict]:
    """(seasons by id, season goals by id): the latest row of each."""
    d = home()
    src = next((s for s in load_sources(d) if s["name"] == "plan"), None) if d else None
    path = source_path(d, src) if src else None
    rows = json.loads(path.read_text(encoding="utf-8")) if path and path.is_file() else []
    seasons, goals = {}, {}
    for r in rows:
        {"season": seasons, "goal": goals}.get(r.get("kind"), {})[r.get("id")] = r
    return seasons, goals


def big_goals() -> list[dict]:
    """What guides us' goals, each with its key (domain#id) and colour."""
    from hq.guides import read_guides
    return [g | {"key": f"{g['domain']}#{g['id']}", "tint": TINTS[n % len(TINTS)]} for n, g in enumerate(read_guides()["goals"])]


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
    mine = sorted((g for g in goals.values() if g.get("season") == sid), key=lambda g: g["id"])
    live = [g for g in mine if g["status"] in ("to do", "doing", "done")]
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
    sprints = [{"n": n, "start": md(sprint_start(n)), "end": md(sprint_start(n) + timedelta(days=13)),
                "when": "now" if n == now_n else "past" if n < now_n else "later"} for n in sp["sprints"]]
    nxt, prv = season_span(next_season(sid)), season_span(prev_season(sid))
    lims = [dict(l) for l in s.get("limits") or []]
    said = [l["text"] + (f" | {l['until']}" if l.get("until") else "") for l in lims]
    for n, l in enumerate(lims):  # what's left when this one is Done ("-" is none)
        l["rest"] = "\n".join(x for k, x in enumerate(said) if k != n) or "-"
    review = sp["end"]
    if sp["start"] <= today <= sp["end"]:
        line = f"sprints {sp['sprints'][0]}–{sp['sprints'][-1]} · now sprint {now_n} · season review Sun {md(review)}"
    else:
        line = f"sprints {sp['sprints'][0]}–{sp['sprints'][-1]}"
    return {"id": sid, "name": sp["name"], "start": md(sp["start"]), "end": md(sp["end"]), "line": line,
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
        if g[f] and f != "goals":
            lines += ["", f"{label}:"] + [f"- {x['title']} ({x['area']})" for x in g[f]]
    lines += ["", "Money:"] + ([f"- {m}" for m in money_lines()] or ["- nothing yet"])
    lines += ["", f"This season so far: focus: {v['focus'] or 'none yet'}"]
    lines += [f"- limit: {l['text']}" + (f" (until {l['until']})" if l.get("until") else "") for l in v["limits"]]
    lines += [f"- season goal: {x['title']} ({x['status']}) serves {x['big_tile']['title']}" for x in v["goals"]]
    last = [x for x in goals.values() if x.get("season") == prev]
    if last:
        lines += ["", f"Last season ({season_span(prev)['name']}):"] + [f"- {x['title']} ({x['status']})" for x in last]
    return "\n".join(lines)


def run_suggest(what: str, sid: str) -> dict:
    """Press Suggest: General's suggest skill (AI), as you, so it's in History. {items, said, run}."""
    import re
    from hq.record import get_run
    from hq.runner import Refused, check_inputs, run_skill
    d = home()
    k = next((k for k in load_skills(d) if k["name"] == "suggest"), None)
    if k is None:
        return {"items": [], "said": "Suggest isn't set up in General", "run": None}
    vals, errors = check_inputs(k, {"what": what, "season": sid, "context": context(sid)})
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
    return {"items": items[:3], "said": r.get("outcome") or "", "run": rid}


def home_row(today: date | None = None) -> dict | None:
    """Home's This season row: the season now, or setting it up."""
    if not has_plan():
        return None
    today = today or date.today()
    sid = season_of(today)
    v = season_view(sid, today)
    if v["state"] in ("new", "draft"):
        return {"icon": "eco", "title": f"Set up {v['name']}", "note": f"{v['start']} – {v['end']}", "href": f"/d/{HOME}/season"}
    p = v["progress"]
    return {"icon": "eco", "title": v["name"], "href": f"/d/{HOME}/season",
            "note": f"now sprint {sprint_of(today)} · {p['done']} of {plural(p['of'], 'season goal')} done"}
