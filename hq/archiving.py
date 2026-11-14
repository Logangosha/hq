"""Archive or merge a domain (step 2j, owner 2026-11-14). Archive: domain.md gets `archived: <date>`; the domain is gone
from Home, its group, Talk, saving and review, and its lines stay where they are: search everywhere still finds them,
tagged archived. Bring back takes the date off and it's back in its place. It's asked in HQ review (owner,
2026-11-14: not on the domain's page): a domain quiet for 90 days (nothing saved or read) gets the card once its
sections are balanced, with Keep as is (not asked for 6 months) and Not now; "archive paycom" to advisor draws it too. Merge: each of its sections goes into a
section of another domain (any domain, one or many), or comes over as a new section there (its card along, the name
you give it: its own, or login-paycom when taken); its lines move the 2g way, then the empty domain is archived. Its folder and database stay."""
import json
import re
from datetime import date, timedelta

from hq.domains import ROOT, front_matter, load_domains

STATE = ROOT / "data" / "archive.json"  # _last: what archiving each domain did; _done: by review run; _kept: until when
QUIET = 90  # days with nothing saved or read: review asks about the domain
KEEP = 180  # Keep as is: not asked again for 6 months

KEEP_OUT = ("hq", "general")  # HQ builds itself; general is the front door Advisor lives in


def said_when(iso: str) -> str:
    """2026-11-14 as November 14, 2026."""
    try:
        d = date.fromisoformat(str(iso)[:10])
    except ValueError:
        return str(iso)
    return f"{d:%B} {d.day}, {d.year}"


def _state() -> dict:
    try:
        st = json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in st.items() if k.startswith("_")} if isinstance(st, dict) else {}


def _save(st: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st, indent=1, ensure_ascii=False), encoding="utf-8")


def last_done(name: str) -> list[dict]:
    """What archiving it did, for its page under Bring back."""
    return (_state().get("_last") or {}).get(name) or []


def _keep(name: str, shows: list[dict] | None) -> None:
    st = _state()
    last = st.setdefault("_last", {})
    last.pop(name, None)
    if shows:
        last[name] = shows
    _save(st)


def done_for(rid) -> list[dict] | None:
    """What a Submit on this review run's card did, for the block to show as done, or None."""
    return (_state().get("_done") or {}).get(str(rid))


def last_active(d: dict) -> date:
    """The last day anything was saved to it or read from it: its runs (remember, recall, any), its lines' last use,
    or its domain.md changing (made, a new section, brought back)."""
    from hq.memory import connect, is_memory, memory_path
    from hq.parts import load_sources
    from hq.record import connect as record
    days = [date.fromtimestamp((d["folder"] / "domain.md").stat().st_mtime)]
    with record() as db:
        t = db.execute("SELECT max(started) FROM runs WHERE domain = ?", (d["name"],)).fetchone()[0]
    if t:
        days.append(date.fromtimestamp(t))
    src = next((s for s in load_sources(d) if is_memory(s)), None)
    path = memory_path(d, src) if src else None
    if path and path.exists():
        with connect(path) as db:
            used = db.execute("select max(last_used) from items where archived = 0").fetchone()[0]
        if used:
            try:
                days.append(date.fromisoformat(str(used)[:10]))
            except ValueError:
                pass
    return max(days)


def quiet(name: str, today: date | None = None) -> int:
    """How many days it's been quiet, if 90 or more and not kept; else 0. Never HQ, general or an archived one."""
    today = today or date.today()
    d = next((x for x in load_domains() if x["name"] == name), None)
    if d is None or d.get("archived") or name in KEEP_OUT:
        return 0
    until = (_state().get("_kept") or {}).get(name)
    if until and str(until) > today.isoformat():
        return 0
    days = (today - last_active(d)).days
    return days if days >= QUIET else 0


def _review_runs() -> list[dict]:
    from hq.record import runs_for
    return sorted((x for x in runs_for("hq") if x["what"] == "review" and x["kind"] == "skill" and x["state"] == "done"),
                  key=lambda x: x["started"])


def _inp(x: dict) -> dict:
    return x["input"] if isinstance(x["input"], dict) else json.loads(x["input"] or "{}")


def unasked(names: list[str]) -> dict:
    """Of these domains, the quiet ones this review hasn't drawn the card for yet (no archive run since the review last
    started): {domain: days}. HQ won't close a domain until it has (the same hold as balance, step 2i)."""
    runs = _review_runs()
    start = max((x["started"] for x in runs if not any(_inp(x).get(k) for k in ("domain", "auto"))), default=0)
    asked = {_inp(x).get("domain") for x in runs if x["started"] >= start and _inp(x).get("archive") is not None}
    return {n: q for n in names if n not in asked for q in [quiet(n)] if q}


def drawn_run(name: str) -> int | None:
    """The HQ review run that last drew this domain's Archive or merge card: only it can be answered."""
    return next((x["id"] for x in reversed(_review_runs()) if _inp(x).get("domain") == name and _inp(x).get("archive") is not None), None)


CHOICES = ("archive", "merge", "keep", "later")


def decide(name: str, choice: str, moves: list | None = None, today: date | None = None) -> tuple[str, list[dict]]:
    """Your Submit on the card in the chat: (what to say as your reply, what the done card shows)."""
    today = today or date.today()
    rid = drawn_run(name)
    if rid is None:
        raise ValueError(f"HQ review didn't draw an Archive or merge card for {name}")
    if done_for(rid) is not None:
        raise ValueError(f"{name}'s card was answered already")
    if choice not in CHOICES:
        raise ValueError(f"choice is one of {', '.join(CHOICES)}")
    if choice == "archive":
        shows = archive(name, today)
        said = f"Archived {name}"
    elif choice == "merge":
        shows = merge(name, moves or [], today)
        said = f"Merged {name}: " + ", ".join(s["text"] for s in shows[:-1]) + f"; {name} archived"
    elif choice == "keep":
        until = today + timedelta(days=KEEP)
        st = _state()
        st.setdefault("_kept", {})[name] = until.isoformat()
        _save(st)
        shows = [{"icon": "check", "text": f"Kept {name} as is", "sub": f"Not asked again until {until:%B} {until.year}"}]
        said = f"Keep {name} as is"
    else:
        shows = [{"icon": "schedule", "text": f"Left {name} for now", "sub": "Nothing changed; asked again next review"}]
        said = f"Not now {name}"
    st = _state()
    st.setdefault("_done", {})[str(rid)] = shows
    _save(st)
    return said, shows


def _domain(name: str) -> dict:
    d = next((x for x in load_domains() if x["name"] == name), None)
    if d is None:
        raise ValueError(f"there's no domain {name}")
    return d


def _set(d: dict, when: str | None) -> None:
    """Write archived: <when> into domain.md's front matter, or take it out (None)."""
    path = d["folder"] / "domain.md"
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        raise ValueError(f"{d['name']}'s domain.md has no front matter")
    end = text.index("\n---", 3)
    head, rest = text[:end + 1], text[end + 1:]
    head = re.sub(r"^archived:.*\n", "", head, flags=re.M)
    if when:
        head += f"archived: {when}  # step 2j: gone from Home, groups, saving and review; its lines stay\n"
    path.write_text(head + rest, encoding="utf-8", newline="\n")


def busy(name: str) -> str:
    """Why this domain can't be archived now, or ""."""
    from hq.record import current_runs
    if name in KEEP_OUT:
        return f"{name} can't be archived: HQ needs it"
    going = [r for r in current_runs() if r["domain"] == name]
    if going:
        return f"{name} has {len(going)} run{'' if len(going) == 1 else 's'} going: let {'it' if len(going) == 1 else 'them'} finish first"
    return ""


def lines_of(d: dict) -> dict[str, int]:
    """Its live lines, by section (in its sections' order)."""
    from hq.memory import is_memory, memory_path, sections
    from hq.parts import load_sources
    src = next((s for s in load_sources(d) if is_memory(s)), None)
    return {s["name"]: s["count"] for s in sections(d, memory_path(d, src))} if src else {}


def archive(name: str, today: date | None = None) -> list[dict]:
    """Archive it: what the done card shows."""
    d = _domain(name)
    why = busy(name)
    if why:
        raise ValueError(why)
    if d.get("archived"):
        raise ValueError(f"{name} is archived already")
    _set(d, (today or date.today()).isoformat())
    n = sum(lines_of(d).values())
    shows = [{"icon": "archive", "text": f"Archived {name}",
              "sub": f"Its {n} line{'' if n == 1 else 's'} stay; search everywhere finds them" if n else "It had no lines"}]
    _keep(name, shows)
    return shows


def bring_back(name: str) -> None:
    d = _domain(name)
    if not d.get("archived"):
        raise ValueError(f"{name} isn't archived")
    _set(d, None)
    _keep(name, None)


def targets(name: str) -> list[dict]:
    """Where its sections could go: every other live domain with a memory, its sections and counts, its group's first
    (owner, 2026-11-14: any domain, one or many). [{name, title, sections: [{name, n}]}]"""
    from hq.domains import load_groups
    domains = load_domains()
    groups = load_groups(domains)
    mine = next((g for g in groups if any(x["name"] == name for x in g["domains"] + g.get("archived", []))), None)
    order = [x for x in (mine["domains"] if mine else [])] + [x for g in groups for x in g["domains"]]
    out, seen = [], set()
    for d in order:
        if d["name"] in seen or d["name"] in (name, "hq") or d.get("archived"):
            continue
        seen.add(d["name"])
        secs = lines_of(d)
        if secs or d["name"] == "general":
            out.append({"name": d["name"], "title": d["title"], "sections": [{"name": s, "n": n} for s, n in secs.items()]})
    return out


def guess(name: str) -> list[dict]:
    """The merge card's rows: each of its sections, its count and card, and HQ's first pick: a section of the same name
    in a domain of its group, else anywhere, else a new section in its group's first domain."""
    d = _domain(name)
    cards = front_matter(d["folder"] / "domain.md").get("sections") or {}
    ts = targets(name)
    rows = []
    for sec, n in ((s, n) for s, n in lines_of(d).items() if n):  # an empty section has nothing to move
        hit = next((t for t in ts if any(s["name"] == sec for s in t["sections"])), None)
        to = hit or (ts[0] if ts else None)
        taken = to and any(s["name"] == sec for s in to["sections"])
        rows.append({"section": sec, "n": n, "card": str(cards.get(sec) or ""), "domain": to["name"] if to else "",
                     "into": sec if hit else "", "new": "" if hit else (f"{sec}-{name}" if taken else sec)})
    return rows


def check_merge(name: str, moves: list[dict]) -> str:
    """Why this merge can't be done, or "": every section of it placed once, into a live domain's section that's there,
    or a new one with a free, short name."""
    try:
        d = _domain(name)
    except ValueError as e:
        return str(e)
    why = busy(name)
    if why:
        return why
    from hq.offers import SECTION
    have = {s: n for s, n in lines_of(d).items() if n}
    ts = {t["name"]: {s["name"] for s in t["sections"]} for t in targets(name)}
    seen, new = set(), {}
    for m in moves:
        sec, to = str(m.get("section") or ""), str(m.get("domain") or "")
        if sec not in have:
            return f"{name} has no section {sec}"
        if sec in seen:
            return f"{sec} is placed twice"
        seen.add(sec)
        if to not in ts:
            return f"{sec} can't go to {to or 'nowhere'}: pick a domain that isn't archived"
        into, nw = str(m.get("into") or "").strip(), str(m.get("new") or "").strip().lower()
        if into and nw:
            return f"{sec}: pick a section or a new one, not both"
        if into and into not in ts[to]:
            return f"{to} has no section {into}"
        if not into:
            if not nw:
                return f"Enter a name for {sec}'s new section"
            if not SECTION.match(nw):
                return f"{nw}: a section name is one short lowercase word (pay-stubs)"
            if nw in ts[to] or nw in new.get(to, set()):
                return f"{to} already has {nw}"
            new.setdefault(to, set()).add(nw)
    missing = [s for s in have if s not in seen]
    if missing:
        return f"Say where {', '.join(missing)} goes"
    return ""


def merge(name: str, moves: list[dict], today: date | None = None) -> list[dict]:
    """Do it: new sections first, then every line moved (copied, the old one archived), then the domain archived. What
    the done card shows."""
    from hq.memory import connect
    from hq.moving import memory_of, move
    from hq.offers import add_section
    why = check_merge(name, moves)
    if why:
        raise ValueError(why)
    d = _domain(name)
    cards = front_matter(d["folder"] / "domain.md").get("sections") or {}
    to_name = {}
    for m in moves:
        sec, to = m["section"], m["domain"]
        nw = str(m.get("new") or "").strip().lower()
        if nw:
            err = add_section(_domain(to), nw, str(cards.get(sec) or f"from {name}'s {sec}"))
            if err:
                raise ValueError(err)
        to_name[sec] = (to, nw or m["into"])
    _, path = memory_of(name)
    with connect(path) as db:
        rows = db.execute("select id, subject from items where archived = 0").fetchall()
    plan = [(r["id"], *to_name[r["subject"]]) for r in rows if r["subject"] in to_name]
    move(name, plan)
    shows = []
    for m in moves:
        to, into = to_name[m["section"]]
        n = sum(1 for p in plan if p[1:] == (to, into) and next(r for r in rows if r["id"] == p[0])["subject"] == m["section"])
        shows.append({"icon": "merge", "text": f"{m['section']} → {to} › {into}" + (" (new)" if m.get("new") else ""),
                      "sub": f"{n} line{'' if n == 1 else 's'} moved"})
    _set(_domain(name), (today or date.today()).isoformat())
    shows.append({"icon": "archive", "text": f"Archived {name}", "sub": "Empty now; its folder and database stay"})
    _keep(name, shows)
    return shows
