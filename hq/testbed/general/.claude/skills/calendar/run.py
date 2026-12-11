"""calendar: HQ's own calendar. Shows the next 30 days (a calendar block holding every event, so the page can move to
any week, 30 days or year), and adds, changes or removes one event: always a new row, the latest per id wins."""
import json
import re
import sys
from calendar import monthrange
from datetime import date, timedelta

got = json.load(sys.stdin)
i, rows = got["inputs"], list(got["sources"].get("calendar") or [])
plan_rows = list(got["sources"].get("plan") or [])  # each day's list items and sprint to-dos (owner, 2026-12-08)
today = date.today()
fence = lambda b: f"```hq-block\n{json.dumps(b, ensure_ascii=False)}\n```\n"


def fail(field: str, why: str):
    print(json.dumps({"errors": {field: why}}, ensure_ascii=False))
    sys.exit()


def clock(text: str | None) -> str:
    """3pm, 3:30 pm, 15:30 → 15:30; empty or *all day* → '' (all day)."""
    t = (text or "").strip().lower().replace(".", "")
    if t in ("", "all day", "allday"):
        return ""
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm|a|p)?", t)
    if not m:
        fail("time", "a time like 3pm, 3:30 pm or 15:30; empty is all day")
    h, mins, half = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "")[:1]
    if half == "p" and h < 12:
        h += 12
    if half == "a" and h == 12:
        h = 0
    if h > 23 or mins > 59:
        fail("time", "a time like 3pm, 3:30 pm or 15:30; empty is all day")
    return f"{h:02d}:{mins:02d}"


def shown(hhmm: str) -> str:
    if not hhmm:
        return "all day"
    h, m = map(int, hhmm.split(":"))
    return f"{(h - 1) % 12 + 1}:{m:02d} {'am' if h < 12 else 'pm'}"


def events() -> dict:
    """id → the event now (its latest row); removed ones left out."""
    now = {}
    for r in rows:
        now[r["id"]] = r
    return {k: r for k, r in now.items() if not r.get("removed")}


def nth(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


LO, HI = date(today.year - 2, 1, 1), date(today.year + 5, 12, 31)
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]  # date.weekday() order


def week_days(text, d0: date) -> list:
    """Repeating events R1 (owner, 2026-11-24): *Thu*, *Mon Thu*, *tuesday, friday* → ["mon", "thu"]; empty: the date's own day."""
    got = []
    for w in re.split(r"[\s,/&]+|\band\b", str(text or "").lower()):
        if w:
            k = next((d for d in WEEKDAYS if w.startswith(d[:2]) and d.startswith(w[:3])), None)
            if not k:
                fail("days", f"{w} isn't a day: Mon, Tue, Wed, Thu, Fri, Sat or Sun")
            got.append(k)
    return sorted(set(got), key=WEEKDAYS.index) or [WEEKDAYS[d0.weekday()]]


def weekly(r: dict, lo: date, hi: date) -> list:
    """Every week or every N weeks (R1) on its days, from its date on: weeks run Sunday to Saturday (like the sprints),
    counted from the week its date is in. Kept the same as hq/plan.py's weekly."""
    d0, n = date.fromisoformat(r["date"]), max(1, int(r.get("each") or 1))
    picks = [WEEKDAYS.index(d) for d in (r.get("days") or [WEEKDAYS[d0.weekday()]])]
    sun0 = d0 - timedelta(days=(d0.weekday() + 1) % 7)
    k = max(0, ((lo - sun0).days // 7) // n)
    out, sun = [], sun0 + timedelta(weeks=k * n)
    while sun <= hi:
        for w in picks:
            d = sun + timedelta(days=(w + 1) % 7)
            if d0 <= d and lo <= d <= hi:
                out.append(d)
        sun += timedelta(weeks=n)
    return sorted(out)


def every_text(r: dict) -> str:
    """How it repeats, in words: *every Thu*, *every 2 weeks, Tue*, *every month*, *every year*."""
    e = r.get("every") or ""
    if e == "week":
        names = [d.capitalize() for d in (r.get("days") or [WEEKDAYS[date.fromisoformat(r["date"]).weekday()]])]
        days = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
        n = int(r.get("each") or 1)
        said = f"every {days}" if n == 1 else f"every {n} weeks, {days}"
    elif e == "month":  # R2
        d0 = date.fromisoformat(r["date"])
        said = (f"every month, the {({'1': 'first', '2': '2nd', '3': '3rd', '4': '4th'}).get(r['nth'], r['nth'])} {r['weekday'].capitalize()}"
                if r.get("nth") else f"every month on the {nth(d0.day)}")
    elif e == "year":  # R3
        n = int(r.get("each") or 1)
        said = "every year" if n == 1 else "every other year" if n == 2 else f"every {n} years"
    else:
        return ""
    return said + (f", until {date.fromisoformat(r['ends']):%a %m-%d-%Y}" if r.get("ends") else "")  # R4


NTH = {"first": "1", "1st": "1", "second": "2", "2nd": "2", "third": "3", "3rd": "3", "fourth": "4", "4th": "4", "last": "last"}


def nth_weekday(y: int, m: int, n: str, wd: int):
    """R2: the first … fourth or last weekday wd (0 Monday) of a month; None when it has no fifth one."""
    if n == "last":
        last = date(y, m, monthrange(y, m)[1])
        return last - timedelta(days=(last.weekday() - wd) % 7)
    first = date(y, m, 1)
    d = first + timedelta(days=(wd - first.weekday()) % 7, weeks=int(n) - 1)
    return d if d.month == m else None


def repeat_days(r: dict, lo: date, hi: date, plain: bool = False) -> list:
    """(day, time, title) each time a repeating event falls between lo and hi (Repeating events, owner 2026-11-24):
    every week or N weeks on its days (R1); every month on its date or on a weekday of the month, *the first Monday*
    (R2); every year or every N years (R3); then its end, the days skipped and the ones changed (R4). plain: its days
    before any skip or change. Kept the same as hq/plan.py's repeat_days."""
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
    ends, skip, moved = r.get("ends") or "", set([] if plain else r.get("skip") or []), {} if plain else r.get("moved") or {}
    out = [(d, t0, title) for d in days if d >= d0 and lo <= d <= hi and not (ends and d.isoformat() > ends)
           and d.isoformat() not in skip and d.isoformat() not in moved]
    for was, mv in moved.items():  # R4: one day changed (another day, time or title), the rest as they were
        d = date.fromisoformat(mv.get("date") or was)
        if was not in skip and lo <= d <= hi:
            out.append((d, mv.get("time", t0), mv.get("title") or title))
    return sorted(out, key=lambda x: (x[0], x[1]))


def when(r: dict) -> list:
    """(day, title, time) each time an event falls from 2 years back to 5 ahead (9d; repeating events R1–R4)."""
    d0, every = date.fromisoformat(r["date"]), r.get("every") or ""
    if not every:  # over several days (2026-11-23): each day to its until
        last = date.fromisoformat(r["until"]) if r.get("until") else d0
        return [(d0 + timedelta(days=k), r["title"], r.get("time") or "") for k in range(max(0, min((last - d0).days, 366)) + 1)]
    return [(d, t + (f" · {nth(d.year - d0.year)}" if every == "year" and r.get("count") and d.year > d0.year else ""), tm)
            for d, tm, t in repeat_days(r, LO, HI)]


actions, saved, focus = [], "", None
do = i.get("do") or "show"
if do == "add":
    if not i.get("title"):
        fail("title", "needed to add: what it is")
    if not i.get("date"):
        fail("date", "needed to add: the day it's on")
    row = {"id": max((r["id"] for r in rows), default=0) + 1, "date": i["date"], "time": clock(i.get("time")),
           "title": i["title"].strip(), "note": i.get("note") or "", "removed": False}
    if i.get("until"):
        row["until"] = i["until"]
    i["every"] = i.get("every") or "once"
elif do in ("change", "remove"):
    now = events()
    if i.get("id") not in now:
        fail("id", f"no event #{i.get('id')}" if i.get("id") else "needed: the event's #")
    row = dict(now[i["id"]])
    if do == "remove":
        row["removed"] = True
    else:
        row.update({k: i[k] for k in ("date", "title", "note", "until") if i.get(k)})
        if i.get("time") is not None:
            row["time"] = clock(i["time"])
if do in ("add", "change") and i.get("every"):
    # 9d: a repeating event; a yearly one dated in an earlier year counts its years (a birth year: *· 45th*)
    row["every"] = "" if i["every"] == "once" else i["every"]
    row["count"] = row["every"] == "year" and date.fromisoformat(row["date"]).year < today.year
    for k, keep in (("days", "week"), ("nth", "month"), ("weekday", "month")):
        if row["every"] != keep:
            row.pop(k, None)
    if row["every"] not in ("week", "year"):
        row.pop("each", None)
    if not row["every"]:
        for k in ("ends", "skip", "moved"):
            row.pop(k, None)
one_day = ""
if do == "change" and i.get("one"):  # R4: change only this day of a repeating one; the rest stay as they were
    one_day = i["one"]
    row = dict(now[i["id"]])  # the series itself doesn't change: date, time and title here are that day's
    if not row.get("every"):
        fail("one", "only a repeating event has days to change one of")
    if one_day not in {d.isoformat() for d, _, _ in repeat_days(row, LO, HI, plain=True)}:
        fail("one", f"{one_day} isn't one of its days")
    mv = dict((row.get("moved") or {}).get(one_day) or {})
    if i.get("date"):
        mv["date"] = i["date"]
    if i.get("time") is not None:
        mv["time"] = clock(i["time"])
    if i.get("title"):
        mv["title"] = i["title"].strip()
    if not mv:
        fail("one", "say what changes that day: date, time or title")
    row["moved"] = {**(row.get("moved") or {}), one_day: mv}
if do in ("add", "change") and row.get("every") == "week":  # R1: its days and every how many weeks
    if i.get("days") is not None or not row.get("days"):
        row["days"] = week_days(i.get("days"), date.fromisoformat(row["date"]))
if do in ("add", "change") and row.get("every") in ("week", "year") and i.get("each") is not None:  # R1 weeks, R3 years
    unit, top = ("weeks", 52) if row["every"] == "week" else ("years", 50)
    try:
        row["each"] = int(i["each"])
    except (TypeError, ValueError):
        fail("each", f"a number of {unit}: 1 is every one, 2 every other")
    if not 1 <= row["each"] <= top:
        fail("each", f"a number of {unit}: 1 is every one, 2 every other")
if do in ("add", "change") and row.get("every") in ("week", "year"):
    row["each"] = int(row.get("each") or 1)
if do in ("add", "change") and row.get("every") == "month" and i.get("on") is not None:  # R2: a weekday of the month
    words = i["on"].lower().replace("the ", "").split()
    if not words or words == ["-"]:
        row.pop("nth", None), row.pop("weekday", None)  # back to its date's day
    else:
        n = NTH.get(words[0])
        day = next((d for d in WEEKDAYS if len(words) == 2 and words[1].startswith(d[:2]) and d.startswith(words[1][:3])), None)
        if not n or not day:
            fail("on", "a weekday of the month: first Monday, 2nd Tue, 3rd Wed, 4th Thu or last Friday")
        row["nth"], row["weekday"] = n, day
if do in ("add", "change") and row.get("every"):  # R4: ends, and a day skipped or brought back
    if i.get("ends") is not None:
        row["ends"] = "" if i["ends"].strip() in ("", "-") else i["ends"].strip()
        try:
            row["ends"] and date.fromisoformat(row["ends"])
        except ValueError:
            fail("ends", "its last day, like 2027-06-01, or - for never")
        if row["ends"] and row["ends"] < row["date"]:
            fail("ends", "its last day, on or after its date")
    for k, on in (("skip", True), ("unskip", False)):
        if i.get(k):
            if i[k] not in {d.isoformat() for d, _, _ in repeat_days(row, LO, HI, plain=True)}:
                fail(k, f"{i[k]} isn't one of its days")
            got = set(row.get("skip") or [])
            row["skip"] = sorted(got | {i[k]} if on else got - {i[k]})
    if row.get("until"):
        fail("until", "a repeating event ends with ends (its last day), not until")
if do in ("add", "change") and row.get("until") and row["until"] < row["date"]:
    fail("until", "the last day, on or after its date")
if do != "show":
    rows.append(row)
    actions.append({"add_row": {"source": "calendar", "row": row}})
    focus = next((d for d, _, _ in when(row) if d >= today), date.fromisoformat(row["date"]))
    verb = {"add": "Added", "change": "Changed", "remove": "Removed"}[do]
    saved = f"{verb}: #{row['id']} {focus:%a %m-%d} {shown(row['time'])} {row['title']}"
    if do == "change" and one_day:  # R4: what that one day is now
        mv = row["moved"][one_day]
        saved = (f"Changed one day of #{row['id']} {row['title']}: {date.fromisoformat(one_day):%a %m-%d} is now "
                 f"{date.fromisoformat(mv.get('date') or one_day):%a %m-%d} {shown(mv.get('time', row['time']))} {mv.get('title') or row['title']}; the rest as they were")
    elif do == "change" and (i.get("skip") or i.get("unskip")):
        saved = (f"Skipped {date.fromisoformat(i['skip']):%a %m-%d} of #{row['id']} {row['title']}" if i.get("skip")
                 else f"Brought back {date.fromisoformat(i['unskip']):%a %m-%d} of #{row['id']} {row['title']}")
    if do != "remove" and row.get("every"):  # R1: how it repeats and the next three, so you see it's right
        nxt = [d for d, _, _ in when(row) if d >= today][:3]
        fmt = "%a %m-%d-%Y" if row["every"] == "year" else "%a %m-%d"  # R3: a yearly one says its years
        saved += f" · {every_text(row)} · next " + (", ".join(f"{d:{fmt}}" for d in nxt) or "none (it has ended)")

evs = sorted(({**r, "date": d.isoformat(), "title": t, "time": tm} for r in events().values() for d, t, tm in when(r)),
             key=lambda r: (r["date"], r["time"] or "", r["id"]))
# 23b slice 9b: the block holds every event and opens on 30 days; ‹ › · Today · Week · 30 days · Year move around in the page.
# It opens on today, or on the day you asked for, or on an event you just added or changed that's past the next 30 days.
start = date.fromisoformat(i["from"]) if i.get("from") else today
if focus and not today <= focus < today + timedelta(days=30):
    start = focus
end = start + timedelta(days=29)
# Each day's list items and the sprint to-dos set for it, read from the plan (owner, 2026-12-08: *so all the agent has to
# do is look at calendar*). They stay the plan's: shown here in grey, never copied; dropped, moved and a tick of an
# event or Suzy's pick (ref) aren't shown.
latest = {}
for r in plan_rows:
    if r.get("kind") in ("item", "todo"):
        latest[(r["kind"], r["id"])] = r
plans = sorted(({"date": r["day"], "kind": k, "id": r["id"], "title": r["title"], "status": r.get("status") or "to do"}
                for (k, _), r in latest.items() if r.get("day") and r.get("day") != "-" and not r.get("ref")
                and r.get("status") not in ("dropped", "moved")), key=lambda r: (r["date"], r["kind"] != "item", r["id"]))
block = {"type": "calendar", "start": start.isoformat(), "today": today.isoformat(),
         "events": sorted([{"date": r["date"], "time": shown(r["time"]), "title": r["title"], "note": r["note"]} for r in evs]
                          + [{"date": r["date"], "time": "", "title": r["title"], "note": "", "kind": r["kind"]} for r in plans
                             if r["status"] != "done"], key=lambda e: (e["date"], "kind" in e))}

within = lambda r: start.isoformat() <= r["date"] <= end.isoformat()
lines = [(r["date"], 0, f"#{r['id']} {date.fromisoformat(r['date']):%a %m-%d} {shown(r['time'])} {r['title']}" + (f" ({r['note']})" if r["note"] else "")
          + (f" ({every_text(r)})" if r.get("every") else "")) for r in evs if within(r)]
n_ev = len(lines)
lines += [(r["date"], 1, f"{date.fromisoformat(r['date']):%a %m-%d} {'list' if r['kind'] == 'item' else 'sprint to-do'} #{r['id']} {r['title']} ({r['status']})")
          for r in plans if within(r)]
n_plan = len(lines) - n_ev
lines = [l for _, _, l in sorted(lines, key=lambda x: (x[0], x[1]))]
span = f"{start:%a %m-%d} – {end:%a %m-%d}" + (" (the next 30 days)" if start == today else "")
summary = saved or (f"{span}: {n_ev} event{'s' if n_ev != 1 else ''}"
                    + (f", {n_plan} list item{'s' if n_plan != 1 else ''} and to-do{'s' if n_plan != 1 else ''}" if n_plan else ""))
result = f"## Summary\n{summary}.\n\n## Calendar {{icon: calendar_month}}\n" + fence(block)
result += "\n## In words\n" + (f"- {span}\n" + "\n".join(f"- {l}" for l in lines) if lines else f"- {span}: nothing on\n") + "\n"
print(json.dumps({"actions": actions, "summary": summary, "result": result}, ensure_ascii=False))
