"""Schedules and watches (step 12c, decisions › Components › Trigger). A schedule is a line in a part's started_by:

    started_by: [human, { schedule: { every: day, at: "06:00", show: quiet } }]

12c-1: HQ reads every such line, checks it (C20) and shows it with its next run: on each domain page (only its own) and
on Home (the big picture). Read fresh on every call, never stored.

12c-2: HQ's clock (watch_schedules) looks every 20 seconds and starts each due time once, Started by `schedule`. What it
keeps is in data/schedules.json, never in the part's file: per line, the last due time it handled, its last run and how
that went, and its last missed time. A due time HQ comes to more than 3 minutes late (it was off) is missed: noted,
never run. A line HQ hasn't seen before waits for its next due time. A run that fails always waits in Ready for you;
otherwise `show` says where it goes (quiet: History only; ready: Ready for you; left out: as when started by hand).

12c-3: each schedule row has Off/On and Run now. Off is kept in the same data, never in the file: while it's off its
times just pass (not run, not missed); On carries on from the next time. Run now starts it at once, as the schedule
would (Started by schedule, its input and show), and leaves the next time where it was.

12c-5: a reminder is a schedule on a domain's no-token `remind` skill, its text the input; it waits in Ready for you
with Done. An agent on a schedule starts a new session with it, `input: { ask: "…", name: "…" }`: the ask is its first
message, the name its row's (optional); by default it waits in Ready for you, opening that chat.

12c-6: a watch looks at a source on its clock and shows each new match once:

    started_by: [human, { watch: { source: nvda-quote, every: 15 minutes, check: script, on_match: keep, show: ready,
                                   name: "NVIDIA price", input: { symbol: NVDA, move: 5, below: 150 } } }]

`check: script` runs the part's own run.py with the source (no tokens, nothing recorded); it answers `matches`, each
with a `key` and a `title`. A key HQ hasn't shown since it last matched is new: it becomes a run (Started by watch) in
History, and unless quiet in Ready for you with Done. A key that stops matching is forgotten, so it shows again the next
time it matches. `on_match: stop` turns the watch off after its first match. The row shows the last look and how many
it has shown; Check now looks at once. C12: the part must read the source it watches."""
import json
import re
import threading
import time as clock
from datetime import date, datetime, time, timedelta

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
SCHEDULE_FIELDS = ("every", "on", "at", "from", "input", "show")
SHOWS = ("ready", "quiet")
AGENT_INPUT = ("ask", "name")
WATCH_FIELDS = ("source", "every", "at", "check", "on_match", "max", "input", "show", "name", "new", "filter")
CHECKS = ("script", "ai", "both")


def parse_every(every) -> tuple[str, int] | None:
    """`every` as (unit, n): day · a weekday (n = 0 for Monday) · hour · <n> minutes · <n> weeks · month (n: its `on`
    day, set by read_schedule). None if HQ doesn't know it."""
    w = str(every or "").strip().lower()
    if w == "day":
        return "day", 1
    if w == "month":
        return "month", 0
    if w == "hour":
        return "hour", 1
    if w in WEEKDAYS:
        return "weekday", WEEKDAYS.index(w)
    m = re.fullmatch(r"(\d+)\s+minutes?", w)
    if m and 0 < int(m.group(1)) <= 720:
        return "minutes", int(m.group(1))
    m = re.fullmatch(r"(?:(\d+)\s+)?weeks?", w)
    if m and int(m.group(1) or 1) > 0:
        return "weeks", int(m.group(1) or 1)
    return None


def parse_at(at) -> time | None:
    """`at` as a time. Unquoted 06:00 comes from YAML as 360 (minutes, base 60), so a number is read back as hh:mm."""
    if isinstance(at, int) and not isinstance(at, bool):
        h, m = divmod(at, 60)
    else:
        mt = re.fullmatch(r"(\d{1,2}):(\d{2})", str(at or "").strip())
        if not mt:
            return None
        h, m = int(mt.group(1)), int(mt.group(2))
    return time(h, m) if 0 <= h < 24 and 0 <= m < 60 else None


def parse_from(v) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v).strip())
    except ValueError:
        return None


def read_schedule(line) -> tuple[dict | None, str | None]:
    """(spec, None), or (None, why it isn't one HQ can run) for C20."""
    if not isinstance(line, dict):
        return None, 'a schedule needs every and at, like { every: day, at: "06:00" }'
    unknown = [k for k in line if k not in SCHEDULE_FIELDS]
    if unknown:
        return None, f"{unknown[0]} isn't a schedule field HQ knows ({', '.join(SCHEDULE_FIELDS)})"
    every = parse_every(line.get("every"))
    if every is None:
        return None, f"every: {line.get('every')} isn't a time HQ knows (day, a weekday, hour, <n> minutes, <n> weeks, month)"
    unit, n = every
    spec = {"unit": unit, "n": n, "show": line.get("show"), "input": line.get("input") or {}}
    if unit == "month":  # owner, 2026-11-17: the 20th of every month (a 31st is the last day of a shorter month)
        on = line.get("on")
        if isinstance(on, bool) or not isinstance(on, int) or not 1 <= on <= 31:
            return None, (f"on: {on} isn't a day of the month; write it like on: 20" if "on" in line
                          else "every month needs on, the day of the month, like on: 20")
        spec["n"] = on
    elif "on" in line:
        return None, "on only goes with every month"
    if unit in ("day", "weekday", "weeks", "month"):
        spec["at"] = parse_at(line.get("at"))
        if spec["at"] is None:
            return None, (f"at: {line.get('at')} isn't a time HQ can read; write it like \"06:00\"" if "at" in line
                          else f"every {line.get('every')} needs an at, like at: \"06:00\"")
    elif "at" in line:
        return None, f"every {line.get('every')} has no at: it runs on the clock (leave at out)"
    if unit == "weeks":
        spec["from"] = parse_from(line.get("from"))
        if spec["from"] is None:
            return None, (f"from: {line.get('from')} isn't a date; write it like 2026-11-08" if "from" in line
                          else f"every {line.get('every')} needs from, the first day it's due, like from: 2026-11-08")
    elif "from" in line:
        return None, "from only goes with every <n> weeks"
    if spec["show"] is not None and spec["show"] not in SHOWS:
        return None, f"show: {spec['show']} isn't a place HQ knows ({', '.join(SHOWS)})"
    if not isinstance(spec["input"], dict):
        return None, "input must be a list of names and values, like input: { now: \"yes\" }"
    return spec, None


def on_day(year: int, month: int, day: int) -> date:
    """The day in that month; past its end (a 31st in April), its last day."""
    import calendar
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def month_runs(spec: dict, now: datetime) -> tuple[datetime, datetime]:
    """Every-month line: (the due time at or before now, the one after it)."""
    y, m = now.year, now.month
    t = datetime.combine(on_day(y, m, spec["n"]), spec["at"])
    if t <= now:
        y2, m2 = (y + 1, 1) if m == 12 else (y, m + 1)
        return t, datetime.combine(on_day(y2, m2, spec["n"]), spec["at"])
    y0, m0 = (y - 1, 12) if m == 1 else (y, m - 1)
    return datetime.combine(on_day(y0, m0, spec["n"]), spec["at"]), t


def ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def next_run(spec: dict, now: datetime) -> datetime:
    """The first due time after now (local time on the HQ PC)."""
    unit, n = spec["unit"], spec["n"]
    if unit == "day":
        t = datetime.combine(now.date(), spec["at"])
        return t if t > now else t + timedelta(days=1)
    if unit == "weekday":
        t = datetime.combine(now.date() + timedelta(days=(n - now.weekday()) % 7), spec["at"])
        return t if t > now else t + timedelta(days=7)
    if unit == "hour":
        return now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    if unit == "minutes":  # on the clock from midnight: every 5 minutes is :00, :05, :10 …
        since = now.hour * 60 + now.minute
        nxt = (since // n + 1) * n
        midnight = datetime.combine(now.date(), time(0))
        return midnight + timedelta(minutes=nxt) if nxt < 24 * 60 else midnight + timedelta(days=1)
    if unit == "month":
        return month_runs(spec, now)[1]
    first, step = datetime.combine(spec["from"], spec["at"]), timedelta(weeks=n)  # weeks, from its first day
    if first > now:
        return first
    return first + step * ((now - first) // step + 1)


def prev_run(spec: dict, now: datetime) -> datetime | None:
    """The last due time at or before now; None before an every-<n>-weeks line's first day."""
    unit, n = spec["unit"], spec["n"]
    if unit == "day":
        t = datetime.combine(now.date(), spec["at"])
        return t if t <= now else t - timedelta(days=1)
    if unit == "weekday":
        t = datetime.combine(now.date() - timedelta(days=(now.weekday() - n) % 7), spec["at"])
        return t if t <= now else t - timedelta(days=7)
    if unit == "hour":
        return now.replace(minute=0, second=0, microsecond=0)
    if unit == "minutes":
        since = now.hour * 60 + now.minute
        return datetime.combine(now.date(), time(0)) + timedelta(minutes=since // n * n)
    if unit == "month":
        return month_runs(spec, now)[0]
    first, step = datetime.combine(spec["from"], spec["at"]), timedelta(weeks=n)
    if first > now:
        return None
    return first + step * ((now - first) // step)


def every_text(spec: dict) -> str:
    """In plain words, as the row shows it."""
    unit, n = spec["unit"], spec["n"]
    at = spec.get("at").strftime("%H:%M") if spec.get("at") else ""
    if unit == "day":
        return f"every day {at}"
    if unit == "weekday":
        return f"every {WEEKDAYS[n].title()} {at}"
    if unit == "hour":
        return "every hour"
    if unit == "minutes":
        return f"every {n} min"
    if unit == "month":
        return f"every month on the {ordinal(n)} {at}"
    day = WEEKDAYS[spec["from"].weekday()].title()
    return {1: f"every {day} {at}", 2: f"every 2nd {day} {at}"}.get(n, f"every {n} weeks, {day} {at}")


def when_text(t: datetime, now: datetime) -> str:
    """today 06:00 · tomorrow 06:00 · Sun 18:00 (this week) · Sun 11-22 18:00."""
    days = (t.date() - now.date()).days
    hm = t.strftime("%H:%M")
    if days == 0:
        return f"today {hm}"
    if days == 1:
        return f"tomorrow {hm}"
    if days < 7:
        return f"{t.strftime('%a')} {hm}"
    return f"{t.strftime('%a %m-%d')} {hm}"


def past_text(t: datetime, now: datetime) -> str:
    """today 06:00 · yesterday 06:00 · Fri 11-13 06:00."""
    days = (now.date() - t.date()).days
    hm = t.strftime("%H:%M")
    return f"today {hm}" if days == 0 else f"yesterday {hm}" if days == 1 else f"{t.strftime('%a %m-%d')} {hm}"


def given(spec: dict) -> dict:
    """The line's input as the form would send it (text), so the part's own input rules read it."""
    return {k: "" if v is None else str(v) for k, v in (spec.get("input") or {}).items()}


def input_error(part: dict, spec: dict) -> str | None:
    """C20 (12c-2): a schedule gives every input its part needs (one with no default, not optional), each of its kind."""
    from hq.runner import check_inputs
    known = part.get("inputs") or {}
    extra = [k for k in spec.get("input") or {} if k not in known]
    if extra:
        return f"input {extra[0]} isn't one of {part['name']}'s inputs ({', '.join(known) or 'it has none'})"
    _, errors = check_inputs(part, given(spec))
    if errors:
        name, why = next(iter(errors.items()))
        return f"input {name}: {why}" + ("; the schedule must give it, like input: { " + name + ": ... }" if why == "needed" else "")
    return None


def read_watch(line) -> tuple[dict | None, str | None]:
    """A watch line (12c-6): its clock read as a schedule's, plus what it looks at and how. (spec, None) or (None, why)."""
    if not isinstance(line, dict):
        return None, "a watch needs a source and every, like { source: nvda-quote, every: 15 minutes }"
    unknown = [k for k in line if k not in WATCH_FIELDS]
    if unknown:
        return None, f"{unknown[0]} isn't a watch field HQ knows ({', '.join(WATCH_FIELDS)})"
    if not line.get("source"):
        return None, "a watch needs the source it looks at, like source: nvda-quote"
    check = line.get("check") or "script"
    if check not in CHECKS:
        return None, f"check: {check} isn't a way HQ knows ({', '.join(CHECKS)})"
    if check != "script":
        return None, f"check: {check} isn't built yet (script only, until a watch needs an AI to look)"
    on_match = line.get("on_match") or "keep"
    if on_match not in ("keep", "stop"):
        return None, f"on_match: {on_match} isn't keep or stop"
    spec, err = read_schedule({k: line[k] for k in ("every", "at", "input", "show") if k in line})
    if err:
        return None, err
    return spec | {"source": str(line["source"]), "check": check, "on_match": on_match, "name": str(line.get("name") or "").strip()}, None


def watch_error(domain: dict, part: dict, kind: str, spec: dict) -> tuple[str | None, str]:
    """C12 and C20 for a watch (12c-6): a script check needs a script skill that reads the source, given what it needs.
    (why not, or None; the rule it breaks)."""
    from hq.parts import load_sources
    from hq.runner import levels_on
    if kind != "skill":
        return f"a watch on {'an agent' if kind == 'agent' else 'a workflow'} isn't built yet (a skill only)", "C20"
    if str(part.get("steps")) != "script":
        return f"check: script needs {part['name']} to be a script skill (run.py)", "C20"
    if not any(s["name"] == spec["source"] for s in load_sources(domain)):
        return f"source {spec['source']} isn't one of {domain['name']}'s sources", "C20"
    if "read" not in levels_on(part, domain["name"], spec["source"]):
        return f"{part['name']} can't read {spec['source']}, so the watch can't hand it what it sees", "C12"
    return input_error(part, spec), "C20"


def agent_error(agent: dict, spec: dict) -> str | None:
    """C20 (12c-5): an agent's schedule asks it something (`ask`), may name it (`name`), and the agent chats with you."""
    from hq.parts import chats_with_you
    extra = [k for k in spec.get("input") or {} if k not in AGENT_INPUT]
    if extra:
        return f"input {extra[0]} isn't one an agent's schedule takes (ask, name)"
    if not str((spec.get("input") or {}).get("ask") or "").strip():
        return "an agent's schedule needs what to ask it, like input: { ask: \"Look over this week\" }"
    if not chats_with_you(agent):
        return f"{agent['name']} doesn't take sessions with you (human isn't in its started_by)"
    return None


def triggers_in(domain: dict, now: datetime | None = None) -> list[dict]:
    """Every schedule and watch line in this domain's skills, agents and workflows, each read and checked, soonest first."""
    from hq.parts import load_agents, load_skills
    from hq.workflows import load_workflows
    now = now or datetime.now()
    out = []
    for kind, parts in (("skill", load_skills(domain)), ("agent", load_agents(domain)), ("workflow", load_workflows(domain))):
        for part in parts:
            n = 0
            for s in part.get("started_by") or []:
                if not isinstance(s, dict) or not ({"schedule", "watch"} & set(s)):
                    continue
                n += 1  # its place among the part's lines: what Off, On and Run now name (12c-3)
                t = {"domain": domain["name"], "kind": kind, "target": part["name"], "type": "schedule" if "schedule" in s else "watch",
                     "said": s.get("schedule", s.get("watch")), "href": f"/d/{domain['name']}/{kind}/{part['name']}", "n": n,
                     "act": f"/d/{domain['name']}/{kind}/{part['name']}/trigger/{n}"}
                if t["type"] == "watch":  # 12c-6
                    t["spec"], t["error"] = read_watch(t["said"])
                    if not t["error"]:
                        t["error"], t["rule"] = watch_error(domain, part, kind, t["spec"])
                        t["spec"]["show"] = t["spec"]["show"] or "ready"
                elif kind == "agent":  # 12c-5: a new session with it, its ask the first message
                    t["spec"], t["error"] = read_schedule(t["said"])
                    if not t["error"]:
                        t["error"] = agent_error(part, t["spec"])
                        t["spec"]["show"] = t["spec"]["show"] or "ready"
                else:
                    t["spec"], t["error"] = read_schedule(t["said"])
                    if not t["error"]:
                        t["error"] = input_error(part, t["spec"])
                if not t["error"]:
                    t["next"] = next_run(t["spec"], now)
                out.append(t)
    return sorted(out, key=lambda t: (t["error"] is not None, t.get("next") or now, t["target"]))


def part_name(t: dict) -> str:
    """Whom a C20 failure names: the line, never the part, so only the schedule is off and the part still runs."""
    return f"{t['target']} › {t['type']}"


def last_of(t: dict, now: datetime, state: dict | None = None) -> dict | None:
    """How its last due time went, for the row (12c-2): ✓, failed, running now, or missed (HQ was off)."""
    e = (load_state() if state is None else state).get(key_of(t)) or {}
    if t["type"] == "watch":  # 12c-6: its last look, and how many matches it has shown
        c = e.get("checked")
        if not c:
            return None
        when = past_text(datetime.fromisoformat(c["at"]), now)
        if c.get("error"):
            return {"text": f"look failed {when}: {c['error']}", "tone": "fail"}
        return {"text": f"last look {when}: {c.get('said') or 'fine'} · shown {e.get('shown', 0)}", "tone": None}
    last, missed = e.get("last"), e.get("missed")
    if missed and (not last or missed["at"] >= last["at"]):
        return {"text": f"missed {past_text(datetime.fromisoformat(missed['at']), now)}", "tone": "warn"}
    if not last:
        return None
    when = past_text(datetime.fromisoformat(last["at"]), now)
    how = " (run now)" if last.get("now") else ""
    if last.get("ok") is None:
        return {"text": f"running since {when}{how}", "tone": None}
    return ({"text": f"last: {when} ✓{how}", "tone": "ok"} if last["ok"]
            else {"text": f"last: {when} failed{how}", "tone": "fail"})


def label(t: dict) -> tuple[str, str | None, str]:
    """What a row is called (owner, 2026-11-17: every reminder is a line on the one remind skill, so each is named by its
    words): (title, what kind it is, icon). A reminder's words; an agent's line its name; anything else its part."""
    said = (t.get("spec") or {}).get("input") or (t.get("said") or {}).get("input") or {}
    if not isinstance(said, dict):
        said = {}
    if t["kind"] == "skill" and t["target"] == "remind" and str(said.get("text") or "").strip():
        return str(said["text"]).strip(), "reminder", "notifications"
    if t["kind"] == "agent" and str(said.get("name") or "").strip():
        return f"{t['target']} · {str(said['name']).strip()}", None, "forum"
    if t["type"] == "watch":
        return (t.get("spec") or {}).get("name") or (t.get("said") or {}).get("name") or t["target"], "watch", "visibility"
    return t["target"], None, "schedule"


def row(t: dict, now: datetime, domain: bool = False, state: dict | None = None) -> dict:
    """One schedule or watch as a row: on or off, what it starts, when, its next run, and from 12c-2 how its last run
    went (Display › Schedules and watches)."""
    state = load_state() if state is None else state
    tail, buttons, off = None, None, off_since(t, state)
    if t["error"]:
        short = re.split(r" \(|; ", t["error"])[0]  # the short part; the whole reason waits in Ready for you
        note = f"off: {short}"
    else:
        note = (f"off since {past_text(off, now)} · {every_text(t['spec'])}" if off
                else f"{every_text(t['spec'])} · next: {when_text(t['next'], now)}")
        tail = last_of(t, now, state)
        buttons = [{"label": "Check now" if t["type"] == "watch" else "Run now", "icon": "play_arrow", "action": f"{t['act']}/run"},
                   {"label": "On" if off else "Off", "action": f"{t['act']}/{'on' if off else 'off'}"}]
    title, what, icon = label(t)
    if what:
        note = f"{what} · {note}"
    if domain:
        note = f"{t['domain']} · {note}"
    failed = bool(tail and tail["tone"] == "fail")
    return {"icon": "timer_off" if t["error"] or off else icon, "tone": "fail" if t["error"] or failed else None,
            "title": title, "note": note, "tail": tail, "href": t["href"], "buttons": buttons, "dim": bool(off)}


SECTION = "Schedules and watches"


def domain_section(domain: dict, now: datetime | None = None) -> dict:
    """A domain page's own: only its schedules and watches."""
    now = now or datetime.now()
    ts = triggers_in(domain, now)
    if not ts:
        return {"title": SECTION, "icon": "schedule", "count": 0, "blocks": [{"type": "text", "text": "Nothing here starts on its own yet"}]}
    state = load_state()
    return {"title": SECTION, "icon": "schedule", "count": len(ts), "rows": [row(t, now, state=state) for t in ts]}


def home_section(domains: list[dict], now: datetime | None = None) -> dict:
    """Home's big picture: four counts, what's coming up (soonest first, with its domain), and each domain's rows."""
    now = now or datetime.now()
    by = [(d, triggers_in(d, now)) for d in domains]
    every = [t for _, ts in by for t in ts]
    if not every:
        return {"title": SECTION, "icon": "schedule", "count": 0, "blocks": [{"type": "text", "text": "Nothing starts on its own yet"}]}
    titles = {d["name"]: d.get("title") or d["name"] for d, _ in by}
    state = load_state()
    on = sorted((t for t in every if not t["error"] and not off_since(t, state)), key=lambda t: t["next"])  # soonest, any domain
    broken = [t for t in every if t["error"]]
    failed = [t for t in every if not t["error"] and (last_of(t, now, state) or {}).get("tone") == "fail"]
    overview = {"type": "triggers", "counts": [
        ["Schedules", sum(t["type"] == "schedule" for t in every)], ["Watches", sum(t["type"] == "watch" for t in every)],
        ["Off", len(every) - len(on)], ["Need a look", len(broken) + len(failed)]],
        "coming": [{"when": when_text(t["next"], now), "what": label(t)[0], "domain": titles[t["domain"]], "href": t["href"]}
                   for t in on[:5]]}
    return {"title": SECTION, "icon": "schedule", "count": len(every), "lead": [overview],
            "groups": [{"name": titles[d["name"]], "count": len(ts), "rows": [row(t, now, state=state) for t in ts]} for d, ts in by if ts]}


def check(c) -> None:
    """C20: a schedule or watch says when, in words HQ knows. A broken one is off; the part itself still runs."""
    for d in c.domains:
        if not (d["folder"] / "domain.md").exists():
            continue
        for t in triggers_in(d):
            if t["error"]:
                path = c.files.get((t["kind"], d["name"], t["target"]))
                if path is not None:
                    c.fail(d, t.get("rule") or "C20", part_name(t), path, f"{t['target']}’s {t['type']}: {t['error']}", word=t["type"],
                           blocked=f"only this {t['type']}: it's off until it's fixed; {t['target']} itself still runs")


# ---- 12c-2: the clock ----

GRACE = timedelta(minutes=3)  # later than this after its due time (HQ was off), a time is missed, never run
TICK = 20                     # seconds between looks
LOCK = threading.Lock()


def state_file():
    from hq.domains import ROOT
    return ROOT / "data" / "schedules.json"


def load_state() -> dict:
    try:
        return json.loads(state_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(state: dict) -> None:
    f = state_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(f)


def key_of(t: dict) -> str:
    """One line's key: its part and the line as written. A changed line is a new one (it waits for its next time)."""
    return f"{t['domain']}/{t['kind']}/{t['target']} " + json.dumps(t["said"], sort_keys=True, default=str)


def due(t: dict, e: dict | None, now: datetime) -> tuple[str, datetime | None]:
    """What to do with one line now: ('new', due) first seen · ('fire', due) · ('missed', due) · ('wait', None)."""
    at = prev_run(t["spec"], now)
    if e is None:
        return "new", at
    seen = datetime.fromisoformat(e["seen"]) if e.get("seen") else None
    if at is None or (seen is not None and at <= seen):
        return "wait", None
    return ("fire" if now - at <= GRACE else "missed"), at


def tick(now: datetime | None = None, triggers: list[dict] | None = None, state: dict | None = None, fire=None,
         settle_runs: bool = True, look=None) -> list[tuple[str, str, str]]:
    """One look at the clock: each due line starts once, a late one is noted missed, a new one waits; a due watch looks
    (12c-6). Returns what it did, as (what, key, due time). The test gives its own clock, lines, state, fire and look;
    HQ's clock gives none."""
    now = now or datetime.now().replace(microsecond=0)
    if triggers is None:
        from hq.domains import load_domains
        triggers = [t for d in load_domains() if not d.get("archived") for t in triggers_in(d, now)]
    fire = fire or start
    with LOCK:
        mine = state is None
        state = load_state() if mine else state
        did = []
        for t in triggers:
            if t["error"]:
                continue
            k = key_of(t)
            e = state.get(k)
            what, at = due(t, e, now)
            if what == "wait" or (e or {}).get("off"):
                continue  # off (12c-3): its times just pass, never run, never missed
            e = state.setdefault(k, {})
            if t["type"] == "watch":  # 12c-6: a look, now (a late one too: it sees what's there now)
                e["seen"] = at.isoformat() if at else e.get("seen")
                if what != "new":
                    look_once(t, e, now, look)
                    did.append(("look", k, at.isoformat() if at else ""))
                continue
            e["show"] = t["spec"].get("show")
            e["seen"] = at.isoformat() if at else e.get("seen")
            last = e.get("last") or {}
            if what == "fire" and last.get("ok", True) is None and still_going(last.get("run")):
                what = "missed"  # its last run is still going: this time is skipped, never stacked
            if what == "fire":
                e["last"] = {"at": at.isoformat(), "run": fire(t), "ok": None}
            elif what == "missed":
                e["missed"] = {"at": at.isoformat()}
            did.append((what, k, at.isoformat() if at else ""))
        if settle_runs:
            for e in state.values():
                settle(e)
        if mine:
            save_state(state)
    return did


def off_since(t: dict, state: dict) -> datetime | None:
    """When you turned this line off (12c-3), or None: it's on."""
    off = (state.get(key_of(t)) or {}).get("off")
    return datetime.fromisoformat(off["at"]) if off else None


def turn(t: dict, on: bool, now: datetime | None = None, state: dict | None = None) -> None:
    """Off or On (12c-3), in HQ's own data. On carries on from the next time: nothing that passed while off runs.
    The test gives its own clock and state."""
    now = now or datetime.now().replace(microsecond=0)
    with LOCK:
        mine = state is None
        state = load_state() if mine else state
        e = state.setdefault(key_of(t), {"show": t["spec"].get("show")})
        if on:
            e.pop("off", None)
            at = prev_run(t["spec"], now)
            e["seen"] = at.isoformat() if at else e.get("seen")
        else:
            e["off"] = {"at": now.isoformat()}
        if mine:
            save_state(state)


def run_now(t: dict, now: datetime | None = None, fire=None) -> tuple[int | None, str | None]:
    """Run now (12c-3): start it at once, as the schedule would; its next time stays where it was. (run, None), or
    (None, why not)."""
    now = now or datetime.now().replace(microsecond=0)
    with LOCK:
        state = load_state()
        k = key_of(t)
        if k not in state:  # one HQ hasn't seen yet: its times so far count as seen, so the clock doesn't start it too
            at = prev_run(t["spec"], now)
            state[k] = {"show": t["spec"].get("show"), "seen": at.isoformat() if at else None}
        e = state[k]
        if t["type"] == "watch":  # Check now (12c-6): a look at once; the first new match's run, if any
            got = look_once(t, e, now)
            save_state(state)
            return (got[0] if got else None), None
        last = e.get("last") or {}
        if last.get("ok", True) is None and still_going(last.get("run")):
            return None, "it's already running"
        rid = (fire or start)(t)
        e["last"] = {"at": now.isoformat(), "run": rid, "ok": None, "now": True}
        save_state(state)
    return rid, None


def settle_now() -> None:
    """Settle what has ended, now (Run now waits a moment, so a quick run shows ✓ at once)."""
    with LOCK:
        state = load_state()
        for e in state.values():
            settle(e)
        save_state(state)


def find(domain: dict, kind: str, target: str, n: int) -> dict | None:
    """The n-th schedule or watch line of one part (what a row's buttons name)."""
    return next((t for t in triggers_in(domain) if t["kind"] == kind and t["target"] == target and t["n"] == n), None)


def still_going(rid) -> bool:
    from hq.record import get_current
    return rid is not None and get_current(rid) is not None


def start(t: dict) -> int:
    """Start one due line's part, Started by schedule. Inputs it can't take end it at once, stopped, in Ready for you."""
    from hq.domains import load_domains
    from hq.live import ERRORS, WAITING, start_skill
    from hq.parts import load_skills
    from hq.record import reserve_id, write_run
    from hq.runner import check_inputs
    from hq.workflows import load_workflows, start_workflow
    domain = next(d for d in load_domains() if d["name"] == t["domain"])
    if t["kind"] == "agent":  # 12c-5: a new session, its ask already sent; it carries on without you
        from hq.chat import start_chat
        said = t["spec"].get("input") or {}
        return start_chat(domain, t["target"], str(said["ask"]).strip(), started_by="schedule",
                          title=str(said.get("name") or "").strip() or None)
    part = next(p for p in (load_skills(domain) if t["kind"] == "skill" else load_workflows(domain)) if p["name"] == t["target"])
    values, errors = check_inputs(part, given(t["spec"]))
    if errors:
        rid = reserve_id()
        why = "; ".join(f"{k}: {v}" for k, v in errors.items())
        write_run(id=rid, domain=domain["name"], kind=t["kind"], what=part["name"], title=f"{part['name']}: inputs need fixing",
                  started_by="schedule", input=values, did=[], outcome=f"denied: the inputs need fixing ({why})",
                  state="stopped", started=clock.time(), look="waiting")
        return rid
    if t["kind"] == "workflow":
        return start_workflow(domain, part, values, started_by="schedule")
    rid = start_skill(domain, part, values, started_by="schedule")
    WAITING.discard(rid)  # no one waits on it: input errors are recorded with the run
    ERRORS.pop(rid, None)
    return rid


def check_script(t: dict) -> dict:
    """check: script (12c-6): the part's run.py with the watched source, read now; nothing is recorded. {said, matches,
    result} or {error}."""
    from hq.domains import load_domains
    from hq.parts import load_skills, load_sources
    from hq.runner import ask_script, check_inputs, readable_sources
    domain = next(d for d in load_domains() if d["name"] == t["domain"])
    part = next(p for p in load_skills(domain) if p["name"] == t["target"])
    src = next(s for s in load_sources(domain) if s["name"] == t["spec"]["source"])
    values, errors = check_inputs(part, given(t["spec"]))
    if errors:
        return {"error": "the inputs need fixing"}
    seen = readable_sources(domain, part, {src["name"]: src}, values).get(src["name"])
    if isinstance(seen, dict) and seen.get("error"):
        return {"error": seen["error"]}

    def deny(why):
        raise RuntimeError(why)
    try:
        out = ask_script(domain["folder"] / ".claude" / "skills" / part["name"] / "run.py", values, {src["name"]: seen}, deny)
    except RuntimeError as e:
        return {"error": str(e)}
    if out.get("errors"):
        name, why = next(iter(out["errors"].items()))
        return {"error": f"{name}: {why}"}
    matches = [m for m in out.get("matches") or [] if isinstance(m, dict) and m.get("key") and m.get("title")]
    return {"said": str(out.get("summary") or "").strip(), "matches": matches, "result": out.get("result") or "", "input": values}


def look_once(t: dict, e: dict, now: datetime, look=None) -> list[int]:
    """One look of a watch (12c-6): what it saw on its row; each new match a run (Started by watch), waiting in Ready
    for you unless quiet; keys that stop matching are forgotten; on_match: stop turns it off after one. Its new runs."""
    got = (look or check_script)(t)
    e["checked"] = {"at": now.isoformat(), "said": got.get("said"), "error": got.get("error")}
    shown = set(e.get("keys") or [])
    new = [] if got.get("error") else [m for m in got["matches"] if m["key"] not in shown]
    seen = f"look failed: {got['error']}" if got.get("error") else got.get("said") or "looked"
    if new or seen != e.get("logged"):  # the trail (owner, 2026-11-17): each look in History, a repeat of the last skipped
        record_look(t, got, seen, len(new))
        e["logged"] = seen
    if got.get("error"):
        return []
    e["keys"] = [m["key"] for m in got["matches"]]
    rids = [record_match(t, m, got) for m in new]
    e["shown"] = e.get("shown", 0) + len(rids)
    if rids:
        e["last"] = {"at": now.isoformat(), "run": rids[-1], "ok": True}
        if t["spec"].get("on_match") == "stop":
            e["off"] = {"at": now.isoformat(), "why": "its first match"}
    return rids


def record_look(t: dict, got: dict, seen: str, new: int) -> int:
    """One look in History (owner, 2026-11-17: a trail), Started by watch, never in Ready for you: what it saw and how
    many new matches, or why it failed."""
    from hq.record import write_run
    if t["domain"] == "-":
        return 0
    name = label(t)[0]
    failed = bool(got.get("error"))
    how = "" if failed else " · " + (f"{new} new match" + ("es" if new > 1 else "") if new else "no match")
    return write_run(domain=t["domain"], kind="skill", what=t["target"], title=f"{name} · {seen}{how}", started_by="watch",
                     input=(got.get("input") or {}) | {"look": "failed" if failed else new}, did=[],
                     outcome=f"denied: {seen}" if failed else "done", result=f"## Summary\n{name}: {seen}{how}.\n",
                     state="stopped" if failed else "done", started=clock.time(), look="quiet")


def record_match(t: dict, m: dict, got: dict) -> int:
    """A watch's match, as a run in History (Started by watch); unless quiet it waits in Ready for you, beside any other
    match (a look never replaces another)."""
    from hq.record import keep_look, write_run
    if t["domain"] == "-":  # the test's own lines (a fake clock): nothing is recorded
        return 0
    said = f"## Summary\n{m['title']}.\n\n" + (f"{got['said']}.\n" if got.get("said") else "")
    rid = write_run(domain=t["domain"], kind="skill", what=t["target"], title=m["title"], started_by="watch",
                    input=(got.get("input") or {}) | {"match": m["key"]}, did=[], outcome="done", result=said,
                    state="done", started=clock.time())
    if t["spec"].get("show") != "quiet":
        keep_look(rid)
    return rid


def settle(e: dict) -> None:
    """Once a fired run has ended: how it went, and where it shows. A failure waits in Ready for you; quiet: History
    only; ready: Ready for you; no show: as when it's started by hand."""
    from hq.record import ask_look, get_run, looked
    last = e.get("last") or {}
    if last.get("ok") is not None or last.get("run") is None or still_going(last["run"]):
        return
    r = get_run(last["run"])
    if r is None:
        return
    last["ok"] = r["state"] != "stopped" and not (r["outcome"] or "").startswith("denied")
    show = e.get("show")
    if not last["ok"]:
        ask_look(r["id"])
    elif show == "quiet":
        looked(r["id"], "quiet")
    elif show == "ready" and r.get("look") != "waiting":
        ask_look(r["id"])


def watch_schedules() -> None:
    """HQ's clock: a look every 20 seconds, while HQ runs."""
    def loop():
        while True:
            try:
                tick()
            except Exception as ex:  # one bad pass never stops the clock
                print(f"HQ: schedules: {type(ex).__name__}: {ex}", flush=True)
            clock.sleep(TICK)
    threading.Thread(target=loop, daemon=True).start()
