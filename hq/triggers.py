"""Schedules and watches (step 12c, decisions › Components › Trigger). A schedule is a line in a part's started_by:

    started_by: [human, { schedule: { every: day, at: "06:00", show: quiet } }]

12c-1: HQ reads every such line, checks it (C20) and shows it with its next run: on each domain page (only its own) and
on Home (the big picture). Nothing fires yet. Read fresh on every call, never stored."""
import re
from datetime import date, datetime, time, timedelta

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
SCHEDULE_FIELDS = ("every", "at", "from", "input", "show")
SHOWS = ("ready", "quiet")


def parse_every(every) -> tuple[str, int] | None:
    """`every` as (unit, n): day · a weekday (n = 0 for Monday) · hour · <n> minutes · <n> weeks. None if HQ doesn't know it."""
    w = str(every or "").strip().lower()
    if w == "day":
        return "day", 1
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
        return None, f"every: {line.get('every')} isn't a time HQ knows (day, a weekday, hour, <n> minutes, <n> weeks)"
    unit, n = every
    spec = {"unit": unit, "n": n, "show": line.get("show"), "input": line.get("input") or {}}
    if unit in ("day", "weekday", "weeks"):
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
    first, step = datetime.combine(spec["from"], spec["at"]), timedelta(weeks=n)  # weeks, from its first day
    if first > now:
        return first
    return first + step * ((now - first) // step + 1)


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


def triggers_in(domain: dict, now: datetime | None = None) -> list[dict]:
    """Every schedule and watch line in this domain's skills, agents and workflows, each read and checked, soonest first."""
    from hq.parts import load_agents, load_skills
    from hq.workflows import load_workflows
    now = now or datetime.now()
    out = []
    for kind, parts in (("skill", load_skills(domain)), ("agent", load_agents(domain)), ("workflow", load_workflows(domain))):
        for part in parts:
            for s in part.get("started_by") or []:
                if not isinstance(s, dict) or not ({"schedule", "watch"} & set(s)):
                    continue
                t = {"domain": domain["name"], "kind": kind, "target": part["name"], "type": "schedule" if "schedule" in s else "watch",
                     "said": s.get("schedule", s.get("watch")), "href": f"/d/{domain['name']}/{kind}/{part['name']}"}
                if t["type"] == "watch":
                    t["error"] = "watches aren't built yet (step 12c-6)"
                else:
                    t["spec"], t["error"] = read_schedule(t["said"])
                if not t["error"]:
                    t["next"] = next_run(t["spec"], now)
                out.append(t)
    return sorted(out, key=lambda t: (t["error"] is not None, t.get("next") or now, t["target"]))


def part_name(t: dict) -> str:
    """Whom a C20 failure names: the line, never the part, so only the schedule is off and the part still runs."""
    return f"{t['target']} › {t['type']}"


def row(t: dict, now: datetime, domain: bool = False) -> dict:
    """One schedule or watch as a row: on or off, what it starts, when, its next run (Display › Schedules and watches)."""
    if t["error"]:
        short = re.split(r" \(|; ", t["error"])[0]  # the short part; the whole reason waits in Ready for you
        note = f"off: {short}"
    else:
        note = f"{every_text(t['spec'])} · next: {when_text(t['next'], now)}"
    if domain:
        note = f"{t['domain']} · {note}"
    return {"icon": "timer_off" if t["error"] else "schedule", "tone": "fail" if t["error"] else None,
            "title": t["target"], "note": note, "href": t["href"]}


SECTION = "Schedules and watches"


def domain_section(domain: dict, now: datetime | None = None) -> dict:
    """A domain page's own: only its schedules and watches."""
    now = now or datetime.now()
    ts = triggers_in(domain, now)
    if not ts:
        return {"title": SECTION, "icon": "schedule", "count": 0, "blocks": [{"type": "text", "text": "Nothing here starts on its own yet"}]}
    return {"title": SECTION, "icon": "schedule", "count": len(ts), "rows": [row(t, now) for t in ts]}


def home_section(domains: list[dict], now: datetime | None = None) -> dict:
    """Home's big picture: four counts, what's coming up (soonest first, with its domain), and each domain's rows."""
    now = now or datetime.now()
    by = [(d, triggers_in(d, now)) for d in domains]
    every = [t for _, ts in by for t in ts]
    if not every:
        return {"title": SECTION, "icon": "schedule", "count": 0, "blocks": [{"type": "text", "text": "Nothing starts on its own yet"}]}
    titles = {d["name"]: d.get("title") or d["name"] for d, _ in by}
    on = [t for t in every if not t["error"]]
    overview = {"type": "triggers", "counts": [
        ["Schedules", sum(t["type"] == "schedule" for t in every)], ["Watches", sum(t["type"] == "watch" for t in every)],
        ["Off", len(every) - len(on)], ["Need a look", len(every) - len(on)]],
        "coming": [{"when": when_text(t["next"], now), "what": t["target"], "domain": titles[t["domain"]], "href": t["href"]}
                   for t in on[:5]]}
    return {"title": SECTION, "icon": "schedule", "count": len(every), "lead": [overview],
            "groups": [{"name": titles[d["name"]], "count": len(ts), "rows": [row(t, now) for t in ts]} for d, ts in by if ts]}


def check(c) -> None:
    """C20: a schedule or watch says when, in words HQ knows. A broken one is off; the part itself still runs."""
    for d in c.domains:
        if not (d["folder"] / "domain.md").exists():
            continue
        for t in triggers_in(d):
            if t["error"]:
                path = c.files.get((t["kind"], d["name"], t["target"]))
                if path is not None:
                    c.fail(d, "C20", part_name(t), path, f"{t['target']}’s {t['type']}: {t['error']}", word=t["type"],
                           blocked=f"only this {t['type']}: it's off until it's fixed; {t['target']} itself still runs")
