"""Statistics (HQ learns piece 1, owner 2026-12-03): what we do in HQ, counted sprint by sprint. No AI, and no judging:
it only counts. Most of it is already in the record; page opens are counted here from the day this was built, in
data/stats.sqlite (this PC only, outside git). A page is kept by its kind (Chat, Domain pages), never which one, and
nothing anyone typed or said is kept."""
import json
import re
import sqlite3
import statistics
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from hq.domains import ROOT, load_domains

DB = ROOT / "data" / "stats.sqlite"
SCHEMA = """
create table if not exists opens (page text not null, at real not null);
create table if not exists events (kind text not null, page text not null, area text not null, what text not null,
  at real not null, ms integer, after integer);
create index if not exists events_at on events (at);
create table if not exists meta (key text primary key, value text not null);
create table if not exists chat_tokens (file text primary key, stamp text not null, days text not null);
create table if not exists chat_choices (file text primary key, stamp text not null, days text not null);
"""
# each page's plain name, by its address; the first that fits
PAGES = [(r"/", "Home"), (r"/today", "Today"), (r"/d/[^/]+/today", "Today"), (r"/today/suzy", "Suzy's activities"), (r"/suzy/week", "Suzy's week"), (r"/week", "Week"),
         (r"/d/[^/]+/sprint(/.*)?", "Sprint"), (r"/d/[^/]+/season(/.*)?", "Season"), (r"/d/[^/]+/era", "Era"),
         (r"/d/[^/]+/checkin(/.*)?", "Check-in"), (r"/d/[^/]+/review(/.*)?", "Season review"), (r"/guides", "What guides us"),
         (r"/council", "Council"), (r"/help", "HQ help"), (r"/work", "Work"), (r"/work/\d+", "Work: an item"), (r"/improve", "Work"), (r"/improve/line(/\d+)?", "Work: an item"), (r"/improve/read", "Work: a read"), (r"/chats", "All chats"),  # their own, not Run pages (owner, 2026-12-04)
         (r"/more/statistics", "Statistics"), (r"/more/drop", "Drop"), (r"/more/groups", "Groups"),
         (r"/more/running", "Running"), (r"/more/schedules", "Schedules"), (r"/more/map", "Map"), (r"/map", "Map"),
         (r"/more/connectors", "Connectors"), (r"/more/toolkits", "Toolkits"), (r"/d/[^/]+/chat/.*", "Chat"),
         (r"/d/[^/]+/run/.*", "Run pages"), (r"/d/[^/]+/agent/.*", "Agent pages"), (r"/d/[^/]+/skill/.*", "Skill pages"),
         (r"/d/[^/]+/workflow/.*", "Workflow pages"), (r"/d/[^/]+/source/.*", "Source pages"), (r"/g/[^/]+", "Group pages"),
         (r"/d/[^/]+", "Domain pages"), (r"(/d/[^/]+)?/about", "About pages"), (r"/connector/.*", "Connector pages"), (r"(/d/[^/]+)?/toolkit/.*", "Toolkit pages")]
PRACTICE = ("testbed", "memtest")  # test domains: their runs aren't ours
CRASH = ("HQ hit an error", "run.py didn")


def connect() -> sqlite3.Connection:
    DB.parent.mkdir(exist_ok=True)
    db = sqlite3.connect(DB, timeout=30)
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript(SCHEMA)
    db.executemany("insert or ignore into meta values (?, ?)", [(k, date.today().isoformat()) for k in ("pages_since", "elements_since", "thumbs_since")])
    return db


def page_name(path: str) -> str:
    path = path.split("?")[0].rstrip("/") or "/"
    return next((name for pat, name in PAGES if re.fullmatch(pat, path)), "Other pages")


def _ms(v, top: int) -> int | None:
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= top else None


def tracked(path: str, events: list) -> None:
    """What a page's listener saw. Kept by name only (hq/elements.py); anything else in it is dropped."""
    from hq.elements import area_of, element
    page, now = page_name(path), time.time()
    rows, opens = [], 0
    words = lambda v: [x for x in v if isinstance(x, str)] if isinstance(v, list) else []
    for e in events:
        if not isinstance(e, dict):
            continue
        kind, ms, after = e.get("k"), _ms(e.get("ms"), 12 * 3600_000), _ms(e.get("after"), 12 * 3600_000)
        if kind == "open":
            opens += 1
        elif kind == "use":
            area, name = element(words(e.get("area")), words(e.get("saw")))
            with_page = page if area not in ("Side menu", "Top bar") else ""  # the same on every page
            rows.append(("use", with_page, area, name, now, ms, after))
        elif kind == "load" and ms is not None:
            rows.append(("load", page, "", "", now, ms, after))
        elif kind == "stay" and ms is not None:
            rows.append(("stay", page, "", "", now, ms, None))
        elif kind == "seen" and area_of(words(e.get("area"))):
            rows.append(("seen", page, area_of(words(e.get("area"))), "", now, None, None))
        elif kind == "error":
            what = str(e.get("what") or "")
            ok = re.fullmatch(r"[\w-]{1,30}\.js:\d{1,6}|on the page:\d{1,6}|a request failed|HQ answered with an error", what)
            rows.append(("error", page, "", what if ok else "an error", now, None, None))
    with connect() as db:
        db.executemany("insert into opens values (?, ?)", [(page, now)] * opens)
        db.executemany("insert into events values (?, ?, ?, ?, ?, ?, ?)", rows)


# ---- the counts ---------------------------------------------------------------------------------------------------------

def _span(n: int) -> tuple[float, float]:
    from hq.plan import sprint_start
    at = lambda d: datetime.combine(d, datetime.min.time()).timestamp()
    return at(sprint_start(n)), at(sprint_start(n + 1))


def _runs(since: float, until: float) -> list[dict]:
    from hq.record import connect as record
    with record() as db:
        rows = db.execute("SELECT domain, kind, what, outcome, state, started_by, started, ended, cost, "
                          "coalesce(did, '') LIKE '%\"decided\"%' AS waited FROM runs WHERE started >= ? AND started < ?", (since, until)).fetchall()
    return [dict(r) for r in rows if not r["domain"].startswith(PRACTICE) and not r["kind"].startswith("improve")]  # Work's lines aren't work done


def _tokens(r: dict) -> int:
    if r["kind"] == "workflow":  # its tokens are its steps' own, which have runs of their own: never counted twice
        return 0
    try:
        return int((json.loads(r["cost"] or "null") or {}).get("tokens") or 0)
    except (ValueError, TypeError, AttributeError):
        return 0


def _day_tokens(f) -> dict[str, int]:
    """One chat file's tokens by day: each reply's, counted once, the way an ask's are."""
    from hq.asks import USAGE
    seen = {}
    with open(f, encoding="utf-8", errors="replace") as lines:
        for line in lines:
            if '"usage"' not in line:
                continue
            try:
                d = json.loads(line)
                m = d["message"]
                day = datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).astimezone().date().isoformat()
                seen[m["id"]] = (day, sum(m["usage"].get(k) or 0 for k in USAGE))
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
    out = Counter()
    for day, n in seen.values():
        out[day] += n
    return dict(out)


def _day_choices(f) -> dict[str, dict]:
    """One chat file's choices by day: replies, tried again, stopped, your messages edited, question cards shown and answered."""
    from hq.chat import past_events
    days = defaultdict(Counter)
    day, reply, cards = "", "", []
    for e in past_events(f.read_text(encoding="utf-8", errors="replace").splitlines(), {"name": "", "folder": f.parent}, ""):
        if e.get("when"):
            day = datetime.fromtimestamp(e["when"]).date().isoformat()
        if e["t"] == "text":
            reply += e["text"]
        elif e["t"] == "done":
            days[day]["replies"] += 1
            cards += _cards(reply)
            days[day]["cards"] += len(_cards(reply))
            reply = ""
        elif e["t"] == "stopped":
            days[day]["stopped"] += 1
        elif e["t"] == "rewind" and e.get("before"):
            days[day]["edited"] += 1
        elif e["t"] == "you":
            text = e["text"].strip()
            days[day]["again"] += bool(re.match(r"\[Try again( · \w+)?\] ", text))
            days[day]["edited"] += text.startswith("[Edited · ")
            days[day]["answered"] += any(any(text == a or text.startswith(a + ": ") or f" · {a}: " in text for a in c) for c in cards)
            cards = []
    return {d: dict(c) for d, c in days.items() if d}


def _cards(reply: str) -> list[list[str]]:
    """A reply's question cards (a choice, a form): each one's options or fields."""
    out = []
    for raw in re.findall(r"<block>([\s\S]*?)</block>", reply):
        try:
            b = json.loads(raw[:raw.rindex("}") + 1])
            xs = {"choice": b.get("options"), "form": b.get("fields")}.get(b.get("type"))
            names = [str(x if isinstance(x, str) else x.get("label") or x.get("text") or "").strip() for x in xs or []]
        except (ValueError, AttributeError, TypeError):
            continue
        if any(names):
            out.append([x for x in names if x])
    return out


def chat_choices() -> dict[str, Counter]:
    """Our chats' choices by day, the way chat_tokens reads them."""
    out = defaultdict(Counter)
    for days in _by_file("chat_choices", _day_choices):
        for day, c in days.items():
            out[day].update(c)
    return out


def chat_tokens() -> Counter:
    """Our chats' tokens by day, from Claude Code's own files."""
    total = Counter()
    for days in _by_file("chat_tokens", _day_tokens):
        total.update(days)
    return total


def _by_file(table: str, read) -> list[dict]:
    """What `read` gets from each of our chats' files, by day. A file is read again only when it changed."""
    from hq.record import connect as record
    from hq.sessions import session_file
    folders = {d["name"]: d["folder"] for d in load_domains()}
    with record() as db:
        rows = db.execute("SELECT domain, input FROM runs WHERE kind = 'session'").fetchall()
    files = set()
    for r in rows:
        sid = (json.loads(r["input"] or "null") or {}).get("session")
        if sid and r["domain"] in folders and not r["domain"].startswith(PRACTICE):
            files.add(session_file(folders[r["domain"]], sid))
    total = []
    with connect() as db:
        kept = {r[0]: (r[1], r[2]) for r in db.execute(f"select file, stamp, days from {table}")}
        for f in files:
            try:
                st = f.stat()
                stamp = f"{st.st_mtime_ns}:{st.st_size}"
                had = kept.get(f.name)
                days = json.loads(had[1]) if had and had[0] == stamp else read(f)
                if not had or had[0] != stamp:
                    db.execute(f"insert or replace into {table} values (?, ?, ?)", (f.name, stamp, json.dumps(days)))
                total.append(days)
            except FileNotFoundError:  # Claude Code removed an old chat: what it used was already counted
                if f.name in kept:
                    total.append(json.loads(kept[f.name][1]))
            except OSError:
                continue
    return total


def _offers() -> list[tuple[float, str, bool]]:
    out = []
    for f in (ROOT / "data" / "offers").glob("*.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            out += [(float(d["when"]), str(i.get("state") or "ask"), bool(i.get("edited"))) for i in d.get("items") or []]
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return out


def short(n: float) -> str:
    return f"{n / 1e6:.1f}M" if n >= 1e6 else f"{n / 1e3:.0f}k" if n >= 1e3 else str(round(n))


def secs(s: float) -> str:
    return f"{s:.1f} s" if s < 10 else f"{s:.0f} s" if s < 120 else f"{s / 60:.0f} min"


def rate(n: int, of: int) -> str:
    return f"{100 * n / of:.1f}" if of else "–"


def _row(name: str, sub: str, vals: list, show=str, detail: str = "", change: bool = True) -> dict:
    """One row: its value each sprint (None: nothing to count), and how the last one moved."""
    moved = ""
    if change and vals[-1] is not None and len(vals) > 1 and vals[-2] is not None:
        d = vals[-1] - vals[-2]
        moved = "same" if not d else ("+" if d > 0 else "−") + show(abs(d))
    return {"name": name, "sub": sub, "cells": ["–" if v is None else show(v) for v in vals], "moved": moved, "detail": detail,
            "sort": tuple(-(v or 0) for v in reversed(vals))}


KIND_WORDS = {"session": "chats", "ask": "asks", "gate": "asked you", "agent": "workflow step", "terminal": "terminal"}


def _parts_we_have() -> set[tuple[str, str, str]]:
    """Every skill and agent HQ has, so one never used shows as 0 instead of not at all."""
    from hq.parts import load_agents, load_skills
    out = set()
    for d in load_domains():
        if d["name"].startswith(PRACTICE) or d.get("archived"):
            continue
        try:
            out |= {(d["name"], s["name"], "skill") for s in load_skills(d)}
            out |= {(d["name"], a["name"], "session") for a in load_agents(d) if "human" in (a.get("started_by") or [])}
        except (KeyError, TypeError, OSError):
            continue
    return out


def statistics_for(n: int | None = None) -> dict:
    from hq.plan import md, sprint_of, sprint_start
    today = date.today()
    now = sprint_of(today)
    n = min(max(n or now, 1), now)
    ns = list(range(max(1, n - 2), n + 1))
    runs = {k: _runs(*_span(k)) for k in ns}
    chat_days = chat_tokens()
    offers = _offers()
    with connect() as db:
        since = db.execute("select value from meta where key = 'pages_since'").fetchone()[0]
        opens = {k: Counter(dict(db.execute("select page, count(*) from opens where at >= ? and at < ? group by 1", _span(k)).fetchall())) for k in ns}
    in_sprint = lambda day, k: sprint_start(k).isoformat() <= day < sprint_start(k + 1).isoformat()
    chat_t = {k: sum(v for day, v in chat_days.items() if in_sprint(day, k)) for k in ns}
    of = lambda k, f: [r for r in runs[k] if f(r)]
    count = lambda f: [len(of(k, f)) for k in ns]
    crashed = lambda r: r["state"] == "stopped" and any(c in (r["outcome"] or "") for c in CRASH)
    refused = lambda r: r["kind"] == "denial"
    key = lambda r: (r["domain"], r["what"], r["kind"])
    work_t = {k: sum(map(_tokens, runs[k])) for k in ns}

    used = {k: Counter(key(r) for r in runs[k] if not refused(r)) for k in ns}
    names = set().union(*used.values()) | _parts_we_have()
    label = lambda p: p[1] + (f" ({KIND_WORDS[p[2]]})" if p[2] in KIND_WORDS else "")
    mine = {k: Counter(key(r) for r in runs[k] if r["started_by"] == "human") for k in ns}
    use = [_row(label(p), p[0], [used[k][p] for k in ns],
                detail=f"{p[0]} · {used[ns[-1]][p]} this sprint, {mine[ns[-1]][p]} started by you") for p in names]

    errors = [_row("Crashes", "", count(crashed), detail="HQ or a skill broke" + _top(r for k in ns for r in of(k, crashed)))]
    errors += [_row("Crashes per 100 runs", "", [100 * a / len(runs[k]) if runs[k] else None for a, k in zip(count(crashed), ns)], lambda v: f"{v:.1f}", "So a busy sprint doesn't look worse")]
    for who in sorted({r["what"] for k in ns for r in runs[k] if refused(r)}):
        one = lambda r, who=who: refused(r) and r["what"] == who
        errors.append(_row(f"Refused: {who}", "", count(one), detail="Tried something not on its card" + _top(r for k in ns for r in of(k, one))))
    unanswered = lambda r: r["kind"] == "ask" and r["state"] == "stopped"
    errors.append(_row("Asks not answered", "", count(unanswered), detail="An agent asked another and got no answer" + _top(r for k in ns for r in of(k, unanswered))))

    times = {k: defaultdict(list) for k in ns}
    for k in ns:
        for r in runs[k]:
            if r["kind"] in ("skill", "ask") and r["state"] == "done" and not r["waited"]:  # one that waited for you isn't slow
                times[k][key(r)].append(r["ended"] - r["started"])
    speed = []
    for p in set().union(*times.values()):
        mid = [statistics.median(times[k][p]) if len(times[k][p]) >= 3 else None for k in ns]
        if any(v is not None for v in mid):
            all_t = sorted(t for k in ns for t in times[k][p])
            speed.append(_row(label(p), p[0], mid, secs, f"{p[0]} · the middle run of each sprint with 3 or more; 1 in 10 took over {secs(all_t[int(.9 * (len(all_t) - 1))])}"))

    tok = {k: Counter() for k in ns}
    for k in ns:
        for r in runs[k]:
            tok[k][key(r)] += _tokens(r)
    tokens = [_row("Our chats", "", [chat_t[k] for k in ns], short, "From Claude Code's own chat files; every reply reads the chat again, so it counts again. Old chats Claude Code removed before HQ counted them are missing")]
    tokens += [_row(label(p), p[0], [tok[k][p] for k in ns], short, f"{p[0]} · {used[ns[-1]][p]} this sprint") for p in set().union(*tok.values()) if any(tok[k][p] for k in ns)]

    yes = lambda r: r["what"] == "first-ask" and r["outcome"] == "ok"
    cards = lambda r: r["what"] == "first-ask"
    choices = _choice_rows(ns, offers, in_sprint, n)
    choices += [_row("Agent-ask cards", "", count(cards), detail="An agent wanting to ask another, waiting on your Yes or No"),
               _row("Agent-ask cards: yes", "", count(yes))]
    kept_from = min((w for w, _, _ in offers), default=None)  # a sprint before HQ kept its offers has no number, not a 0
    for st, word in (("saved", "saved"), ("no", "no"), ("later", "later"), ("ask", "unanswered")):
        choices.append(_row(f"Save offers: {word}", "", [sum(1 for w, s, _ in offers if s == st and _span(k)[0] <= w < _span(k)[1])
                                                              if kept_from is not None and kept_from < _span(k)[1] else None for k in ns],
                            detail="Something an agent offered to save, or still shows no answer" if st == "ask" else ""))

    first = date.fromisoformat(since)
    counted = lambda k: first < sprint_start(k + 1)  # a sprint before counting began has no number, not a 0
    pages = [_row(p, "", [opens[k][p] if counted(k) else None for k in ns]) for p in dict.fromkeys([x for _, x in PAGES] + ["Other pages"])]

    events = {k: [] for k in ns}
    with connect() as db:
        el_since = date.fromisoformat(db.execute("select value from meta where key = 'elements_since'").fetchone()[0])
        for k in ns:
            events[k] = db.execute("select kind, page, area, what, at, ms, after from events where at >= ? and at < ?", _span(k)).fetchall()
    began = lambda k: el_since < sprint_start(k + 1)
    on = lambda kind, key: {k: _group([e for e in events[k] if e[0] == kind], key) for k in ns}
    num = lambda g, p: [len(g[k][p]) if began(k) else None for k in ns]
    mid = lambda g, p, at=5: [_mid([e[at] for e in g[k][p]]) if began(k) else None for k in ns]
    today_at = datetime.combine(today, datetime.min.time()).timestamp()
    today_n = lambda g, p: sum(1 for e in g[n][p] if e[4] >= today_at) if n == now else 0
    ms = lambda v: f"{round(v)} ms" if v < 1000 else secs(v / 1000)
    where = lambda p: " › ".join(x for x in p[:2] if x)

    uses = on("use", lambda e: (e[1], e[2], e[3]))
    el_keys = set().union(*uses.values())
    elements, clicks = [], []
    for p in el_keys:
        opened_in, tap_after = _mid([e[5] for k in ns for e in uses[k][p]]), _mid([e[6] for k in ns for e in uses[k][p]])
        detail = f"{where(p) or 'Every page'} · {today_n(uses, p)} today" if n == now else where(p)
        detail += (f"\nOpens in {ms(opened_in)}: your tap until it shows (the middle one)" if opened_in is not None else "")
        detail += (f"\nTap after {ms(tap_after)}: from the page opening until your first tap on it" if tap_after is not None else "")
        elements.append(_row(p[2], where(p), num(uses, p), detail=detail))
        if opened_in is not None:
            slow = sorted(e[5] for k in ns for e in uses[k][p] if e[5] is not None)
            clicks.append(_row(p[2], where(p), mid(uses, p), ms, f"{len(slow)} timed · slowest {ms(slow[-1])} · 1 in 10 took over {ms(slow[int(.9 * (len(slow) - 1))])}"))
    from hq.elements import all_names
    had = {p[2] for p in el_keys}
    for name in all_names():
        if name not in had and not any(name in h for h in had):
            elements.append(_row(name, "not used yet", [0 if began(k) else None for k in ns], detail="Nobody has used it since counting began"))

    loads, stays, seen, errs = on("load", lambda e: e[1]), on("stay", lambda e: e[1]), on("seen", lambda e: (e[1], e[2])), on("error", lambda e: (e[1], e[3]))
    load_rows = []
    for p in set().union(*loads.values()):
        every = sorted(e[5] for k in ns for e in loads[k][p])
        hq_part = _mid([e[6] for k in ns for e in loads[k][p]])
        load_rows.append(_row(p, "", mid(loads, p), ms, f"{len(every)} loads · slowest {ms(every[-1])} · 1 in 10 took over {ms(every[int(.9 * (len(every) - 1))])}"
                              + (f"\nHQ took {ms(hq_part)} to send it; the rest is the browser drawing it (the middle one of each)" if hq_part is not None else "")))
    stay_rows = [_row(p, "", [sum(e[5] for e in stays[k][p]) if began(k) else None for k in ns], ms,
                      f"{len(stays[n][p])} visits this sprint, the middle one {ms(_mid([e[5] for e in stays[n][p]]) or 0)}; only while it was on your screen")
                 for p in set().union(*stays.values())]
    seen_rows = [_row(p[1], p[0], num(seen, p), detail=f"{p[0]} · open and on screen 3 seconds or more, {today_n(seen, p)} times today") for p in set().union(*seen.values())]
    errors += [_row(f"Page error: {p[0]}", p[1], num(errs, p), detail="Something broke in the page itself, " + p[1]) for p in sorted(set().union(*errs.values()))]
    el_note = f"Counted since {md(el_since)}."
    loads_of = {"name": "Page loads", "rows": load_rows, "note": f"{el_note} From opening a page until it's ready, the middle one."}
    more = [{"name": "Elements", "rows": elements, "find": True, "note": f"{el_note} Every button, link, field and drag; a field counts once a visit."},
            {"name": "Clicks", "rows": clicks, "find": True, "note": f"{el_note} How long a click takes until HQ answers and shows it, the middle one. One that opens another page: until that page is ready."},
            loads_of, {"name": "Time on page", "rows": stay_rows, "note": el_note},
            {"name": "On screen", "rows": seen_rows, "note": f"{el_note} Sections that were open in front of you, tapped or not."}]

    from hq.helping import KINDS as HELP_KINDS, for_statistics
    sent = for_statistics()
    inside = lambda t, k: t is not None and _span(k)[0] <= t < _span(k)[1]
    help_from = min((at for _, at, _ in sent), default=None)
    has_help = lambda k: help_from is not None and help_from < _span(k)[1]
    help_rows = [_row(name, "", [sum(1 for kd, at, _ in sent if kd == key and inside(at, k)) if has_help(k) else None for k in ns], detail="Sent from HQ help")
                 for key, (name, _) in HELP_KINDS.items()]
    help_rows.append(_row("Closed", "", [sum(1 for _, _, c in sent if inside(c, k)) if has_help(k) else None for k in ns], detail="Closed on Work"))
    help_rows.append(_row("Open for", "", [_mid([c - at for _, at, c in sent if inside(c, k)]) for k in ns],
                          lambda v: f"{v / 86400:.1f} d" if v >= 86400 else f"{v / 3600:.1f} h" if v >= 3600 else secs(v), "From sent to closed, the middle one of those closed that sprint"))
    more.append({"name": "Help", "rows": help_rows, "keep": True})

    tabs = [{"name": "Use", "rows": use}, {"name": "Errors", "rows": errors, "keep": True}, {"name": "Speed", "rows": speed},
            {"name": "Tokens", "rows": tokens}, {"name": "Your choices", "rows": choices, "keep": True},
            {"name": "Pages", "rows": pages, "note": f"Counted since {md(first)}. Reloads, and HQ's own refreshes, don't count."}] + more
    for t in tabs:
        if not t.get("keep"):
            t["rows"].sort(key=lambda r: (r["sort"], r["name"]))
    prev = ns[-2] if len(ns) > 1 else None
    card = lambda name, f: {"name": name, "value": f(n), "last": f"{f(prev)} last sprint" if prev else ""}
    cards_top = [card("Chats started", lambda k: str(len(of(k, lambda r: r["kind"] == "session")))),
                 card("Crashes per 100 runs", lambda k: rate(len(of(k, crashed)), len(runs[k]))),
                 card("Refused per 100 runs", lambda k: rate(len(of(k, refused)), len(runs[k]))),
                 card("Tokens, chats left out", lambda k: short(work_t[k]))]
    day = (today - sprint_start(n)).days + 1
    return {"n": n, "ns": ns, "tabs": tabs, "cards": cards_top, "back": n - 1 if n > 1 else None, "ahead": n + 1 if n < now else None,
            "line": f"Sprint {n} · {md(sprint_start(n))} – {md(sprint_start(n) + timedelta(days=13))}" + (f" · day {day} of 14" if n == now else "")}


def _choice_rows(ns: list[int], offers: list, in_sprint, n: int) -> list[dict]:
    """Thumbs, and what you did without being asked (piece 4): rates, so a busy sprint doesn't look worse."""
    from hq.plan import sprint_start
    from hq.thumbs import PICKS, for_statistics
    by_day = chat_choices()
    got = {k: sum((c for day, c in by_day.items() if in_sprint(day, k)), Counter()) for k in ns}
    with connect() as db:
        began = date.fromisoformat(db.execute("select value from meta where key = 'thumbs_since'").fetchone()[0])
    counted = lambda k: began < sprint_start(k + 1)  # a sprint before this was built has no number, not a 0
    all_thumbs = [t for t in for_statistics() if not t["domain"].startswith(PRACTICE)]
    thumbs = {k: [t for t in all_thumbs if _span(k)[0] <= t["at"] < _span(k)[1]] for k in ns}
    per = lambda a, b: 100 * a / b if b else None
    tenth = lambda v: f"{v:.1f}"
    pct = lambda v: f"{round(v)}%"
    rows = []
    for key, name in (("up", "Thumbs up"), ("down", "Thumbs down")):
        mine = {k: [t for t in thumbs[k] if t["thumb"] == key] for k in ns}
        by = Counter(t["agent"] for t in mine[n]).most_common()
        rows.append(_row(f"{name} per 100 replies", "", [per(len(mine[k]), got[k]["replies"]) if counted(k) else None for k in ns], tenth,
                         f"{len(mine[n])} on {got[n]['replies']} replies" + (": " + ", ".join(f"{a} {c}" for a, c in by) if by else "")))
    rows += [_row(f"Thumbs down: {p}", "", [sum(1 for t in thumbs[k] if p in t["picks"]) if counted(k) else None for k in ns]) for p in PICKS]
    for key, name, why in (("again", "Try again per 100 replies", "Try again, Shorter or Simpler"), ("stopped", "Stopped per 100 replies", "You pressed Stop"),
                           ("edited", "Your message edited per 100 replies", "You went back and changed what you sent")):
        rows.append(_row(name, "", [per(got[k][key], got[k]["replies"]) for k in ns], tenth, f"{why}: {got[n][key]} on {got[n]['replies']} replies"))
    rows.append(_row("Question cards answered", "", [per(got[k]["answered"], got[k]["cards"]) for k in ns], pct,
                     f"{got[n]['answered']} of {got[n]['cards']} cards asking you something in a reply, answered with the card"))
    from hq import pairs  # pick one of two (piece 5)
    with pairs.connect() as db:
        two_from = date.fromisoformat(db.execute("select value from meta where key = 'since'").fetchone()[0])
    there = [x for x in pairs.for_statistics() if not x["domain"].startswith(PRACTICE)]
    two = {k: [x for x in there if _span(k)[0] <= x["at"] < _span(k)[1]] for k in ns}
    has_two = lambda k: two_from < sprint_start(k + 1)
    for name, fit, detail in [("Two versions", lambda x: True, "Replies that had a second version"), ("Two versions: opened", lambda x: x["opened"], "You pressed its icon"),
                              ("Two versions: picked", lambda x: x["pick"], "You picked one")] + [
                              (f"Picked: {label.lower()}", lambda x, w=w: x["way"] == w, "What this sprint compares") for w, (label, _) in pairs.WAYS.items()] + [
                              ("Picked: the one shown first", lambda x: x["pick"] == "first", "Near half of the picks: being first doesn't decide it")]:
        rows.append(_row(name, "", [sum(1 for x in two[k] if fit(x)) if has_two(k) else None for k in ns], detail=detail))
    mine = {k: [(s, ed) for w, s, ed in offers if _span(k)[0] <= w < _span(k)[1]] for k in ns}
    saved = {k: [ed for s, ed in mine[k] if s == "saved"] for k in ns}
    rows.append(_row("Save offers: saved, of all", "", [per(len(saved[k]), len(mine[k])) for k in ns], pct, f"{len(saved[n])} of {len(mine[n])}"))
    rows.append(_row("Save offers: changed by you first", "", [per(sum(saved[k]), len(saved[k])) if counted(k) else None for k in ns], pct,
                     f"{sum(saved[n])} of {len(saved[n])} saved"))
    return rows


def _group(events: list, key) -> defaultdict:
    out = defaultdict(list)
    for e in events:
        out[key(e)].append(e)
    return out


def _mid(vals: list) -> float | None:
    vals = [v for v in vals if v is not None]
    return statistics.median(vals) if vals else None


def _top(rows) -> str:
    """The commonest reason, with its names and numbers taken out, so the same one counts together."""
    c = Counter(re.sub(r"[A-Za-z]:[\\/]\S+|\d+", "…", (r["outcome"] or "").removeprefix("denied: "))[:110] for r in rows)
    return f". Most often ({c.most_common(1)[0][1]}): {c.most_common(1)[0][0]}" if c else ""
