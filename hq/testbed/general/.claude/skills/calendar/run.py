"""calendar: HQ's own calendar. Shows the next 30 days (a calendar block holding every event, so the page can move to
any week, 30 days or year), and adds, changes or removes one event: always a new row, the latest per id wins."""
import json
import re
import sys
from calendar import monthrange
from datetime import date, timedelta

got = json.load(sys.stdin)
i, rows = got["inputs"], list(got["sources"].get("calendar") or [])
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
        return f"every {days}" if n == 1 else f"every {n} weeks, {days}"
    return f"every {e}" if e else ""


def when(r: dict) -> list:
    """(day, title) each time an event falls from 2 years back to 5 ahead: once, every year or every month (9d)."""
    d0, every = date.fromisoformat(r["date"]), r.get("every") or ""
    if not every:  # over several days (2026-11-23): each day to its until
        last = date.fromisoformat(r["until"]) if r.get("until") else d0
        return [(d0 + timedelta(days=k), r["title"]) for k in range(max(0, min((last - d0).days, 366)) + 1)]
    out = []
    if every == "week":
        return [(d, r["title"]) for d in weekly(r, LO, HI)]
    if every == "year":
        for y in range(max(d0.year, LO.year), HI.year + 1):
            d = date(y, d0.month, min(d0.day, monthrange(y, d0.month)[1]))
            out.append((d, r["title"] + (f" · {nth(y - d0.year)}" if r.get("count") and y > d0.year else "")))
    else:
        y, m = (d0.year, d0.month) if d0 > LO else (LO.year, LO.month)
        while date(y, m, 1) <= HI:
            out.append((date(y, m, min(d0.day, monthrange(y, m)[1])), r["title"]))
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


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
    if row["every"] != "week":
        row.pop("days", None), row.pop("each", None)
if do in ("add", "change") and row.get("every") == "week":  # R1: its days and every how many weeks
    if i.get("days") is not None or not row.get("days"):
        row["days"] = week_days(i.get("days"), date.fromisoformat(row["date"]))
    if i.get("each") is not None:
        try:
            row["each"] = int(i["each"])
        except (TypeError, ValueError):
            fail("each", "a number of weeks: 1 is every week, 2 every other week")
        if not 1 <= row["each"] <= 52:
            fail("each", "a number of weeks: 1 is every week, 2 every other week")
    row["each"] = int(row.get("each") or 1)
    if row.get("until"):
        fail("until", "a repeating event has no last day yet (that comes with Ends)")
if do in ("add", "change") and row.get("until") and row["until"] < row["date"]:
    fail("until", "the last day, on or after its date")
if do != "show":
    rows.append(row)
    actions.append({"add_row": {"source": "calendar", "row": row}})
    focus = next((d for d, _ in when(row) if d >= today), date.fromisoformat(row["date"]))
    verb = {"add": "Added", "change": "Changed", "remove": "Removed"}[do]
    saved = f"{verb}: #{row['id']} {focus:%a %m-%d} {shown(row['time'])} {row['title']}"
    if do != "remove" and row.get("every"):  # R1: how it repeats and the next three, so you see it's right
        nxt = [d for d, _ in when(row) if d >= today][:3]
        saved += f" · {every_text(row)} · next " + ", ".join(f"{d:%a %m-%d}" for d in nxt)

evs = sorted(({**r, "date": d.isoformat(), "title": t} for r in events().values() for d, t in when(r)),
             key=lambda r: (r["date"], r["time"] or "", r["id"]))
# 23b slice 9b: the block holds every event and opens on 30 days; ‹ › · Today · Week · 30 days · Year move around in the page.
# It opens on today, or on the day you asked for, or on an event you just added or changed that's past the next 30 days.
start = date.fromisoformat(i["from"]) if i.get("from") else today
if focus and not today <= focus < today + timedelta(days=30):
    start = focus
end = start + timedelta(days=29)
block = {"type": "calendar", "start": start.isoformat(), "today": today.isoformat(),
         "events": [{"date": r["date"], "time": shown(r["time"]), "title": r["title"], "note": r["note"]} for r in evs]}

lines = [f"#{r['id']} {date.fromisoformat(r['date']):%a %m-%d} {shown(r['time'])} {r['title']}" + (f" ({r['note']})" if r["note"] else "")
         + (f" ({every_text(r)})" if r.get("every") else "")
         for r in evs if start.isoformat() <= r["date"] <= end.isoformat()]
span = f"{start:%a %m-%d} – {end:%a %m-%d}" + (" (the next 30 days)" if start == today else "")
summary = saved or f"{span}: {len(lines)} event{'s' if len(lines) != 1 else ''}"
result = f"## Summary\n{summary}.\n\n## Calendar {{icon: calendar_month}}\n" + fence(block)
result += "\n## In words\n" + (f"- {span}\n" + "\n".join(f"- {l}" for l in lines) if lines else f"- {span}: nothing on\n") + "\n"
print(json.dumps({"actions": actions, "summary": summary, "result": result}, ensure_ascii=False))
