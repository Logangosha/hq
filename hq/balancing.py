"""Balance (step 2i, owner 2026-11-13): HQ review flags a domain's sections that are too big or too small; the agent
says what it would do (split one by a word in its lines' titles, or merge one into another); you OK each, and HQ does
it, moving lines the 2g way (hq/moving.py). Review auto never does it on its own: it only says how many wait."""
import json
import re
from datetime import date, timedelta

from hq.domains import ROOT, front_matter, load_domains
from hq.memory import connect, is_memory, memory_path, sections
from hq.parts import load_sources

BIG = 60    # more lines than this: too big to take in at one read
SMALL = 1   # this many lines or fewer, after AGE days: too small to be its own section
AGE = 60    # a new section gets this long to grow (owner, 2026-11-13: the new ones fill in later)
KEEP = 180  # Keep as is: not asked again for this long
STATE = ROOT / "data" / "balance.json"


def _state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(st: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st, indent=1, ensure_ascii=False), encoding="utf-8")


def _memory(name: str):
    d = next((x for x in load_domains() if x["name"] == name), None)
    src = next((s for s in load_sources(d) if is_memory(s)), None) if d else None
    return (d, memory_path(d, src)) if src else (d, None)


def flagged(name: str, today: date | None = None) -> list[dict]:
    """A domain's sections HQ flags, most lines first: [{section, n, reason: too big | too small}]. A section HQ sees
    for the first time starts its AGE days today; Keep as is puts one off for KEEP days."""
    today = today or date.today()
    d, path = _memory(name)
    if path is None:
        return []
    st = _state()
    mine = st.setdefault(name, {})
    out, changed = [], False
    now = current(path, today)
    for s in ({**x, "count": now.get(x["name"], 0)} for x in sections(d, path)):
        rec = mine.get(s["name"])
        if rec is None:
            rec = mine[s["name"]] = {"since": today.isoformat()}
            changed = True
        if rec.get("keep_until", "") > today.isoformat():
            continue
        if s["count"] > BIG:
            out.append({"section": s["name"], "n": s["count"], "reason": "too big"})
        elif s["count"] <= SMALL and date.fromisoformat(rec["since"]) <= today - timedelta(days=AGE):
            out.append({"section": s["name"], "n": s["count"], "reason": "too small"})
    if changed:
        _save(st)
    return sorted(out, key=lambda x: -x["n"])


def current(path, today: date) -> dict:
    """Lines per section that a read takes in: not archived, and a fact still true (owner, 2026-11-13: 190 of
    balances' 205 were older balances a newer one closed; they're history, not what a read is about)."""
    with connect(path) as db:
        return {k: n for k, n in db.execute(
            "select subject, count(*) from items where archived = 0 and (true_until is null or true_until = '' or true_until > ?) "
            "group by subject", (today.isoformat(),))}


def waiting(today: date | None = None) -> list[dict]:
    """Every domain's flagged sections, for review auto's block: [{domain, section, n, reason}]."""
    return [{"domain": d["name"], **f} for d in load_domains() if d["name"] != "hq" and not d.get("archived") for f in flagged(d["name"], today)]


def _lines(path, section: str) -> list[dict]:  # every line a split or merge moves: history too
    with connect(path) as db:
        return [dict(r) for r in db.execute("select id, title from items where archived = 0 and subject = ?", (section,))]


def _shown(path, section: str, most: int = 100) -> list[str]:  # the card's lines: current ones, newest first
    with connect(path) as db:
        return [(r["title"] or "") + (f": {r['text']}" if r["text"] and r["text"] != r["title"] else "") for r in db.execute(
            "select title, text from items where archived = 0 and subject = ? and (true_until is null or true_until = '' "
            "or true_until > ?) order by coalesce(date, '') desc, id desc limit ?", (section, date.today().isoformat(), most))]


def plan(name: str, items: list) -> tuple[list[dict], str]:
    """The agent's suggestions, checked and counted: split {section, do: split, into: [{name, card, match}]} (each line
    whose title has `match` goes to that new section; the rest stay), merge {section, do: merge, into: "accounts"},
    keep {section, do: keep}; each with why. ([rows], "") or ([], why not)."""
    d, path = _memory(name)
    if path is None:
        return [], f"{name} has no memory"
    secs = sections(d, path)
    have = {s["name"]: s["count"] for s in secs}
    cards = {s["name"]: s["card"] for s in secs}
    rows = []
    shape = ('each suggestion is {"section": "debts", "do": "merge", "into": "accounts", "why": "…"}, {"section": "spending", '
             '"do": "split", "into": [{"name": "groceries", "card": "…", "match": "Groceries"}, {"name": "gas", "card": "…", '
             '"match": "Gas"}], "why": "…"} or {"section": "misc", "do": "keep", "why": "…"}')
    for n, it in enumerate(items, 1):
        if not isinstance(it, dict):
            return [], f"suggestion {n} is an object: {{\"section\": \"debts\", \"do\": \"merge\", \"into\": \"accounts\", \"why\": \"…\"}}"
        sec, do, why = str(it.get("section") or ""), str(it.get("do") or ""), str(it.get("why") or "").strip()
        if sec not in have:
            return [], f"suggestion {n}: {name} has no section {sec!r} (its sections: {', '.join(have)})"
        if do not in ("split", "merge", "keep"):
            return [], f"suggestion {n}: \"do\" is split, merge or keep ({', '.join(repr(k) for k in it if k not in ('section', 'do', 'into', 'why')) or 'no do'} isn't read); {shape}"
        if not why:
            return [], f"suggestion {n} needs why, one short sentence"
        row = {"section": sec, "n": have[sec], "do": do, "why": why,  # n: every line it holds, history too
               "card": cards.get(sec, ""), "lines": _shown(path, sec),  # what the card shows (owner, 2026-11-14: more detail)
               "others": [{"name": x, "n": have[x]} for x in have if x != sec]}  # Merge it into: any of these
        if do == "merge":
            into = str(it.get("into") or "")
            if into not in have or into == sec:
                return [], f"suggestion {n}: merge into another of {name}'s sections ({', '.join(x for x in have if x != sec)})"
            m = have[into] + have[sec]
            row |= {"into": into, "result": f"{into} · {m} line" + ("" if m == 1 else "s")}
        if do == "split":
            parts, lines, taken = it.get("into"), _lines(path, sec), set()
            if not isinstance(parts, list) or len(parts) < 2:
                return [], f"suggestion {n}: a split's parts go in \"into\", a list of two or more; {shape}"
            out = []
            for p in parts:
                pn, card, match = str((p or {}).get("name") or ""), str((p or {}).get("card") or "").strip(), str((p or {}).get("match") or "").strip()
                if not re.fullmatch(r"[a-z][a-z0-9-]{1,30}", pn) or not card or not match:
                    return [], f"suggestion {n}: each part has a name (a short lowercase word), a card and match (a word in its lines' titles)"
                if pn in have and pn != sec:
                    return [], f"suggestion {n}: {name} already has a section {pn}"
                ids = [x["id"] for x in lines if x["id"] not in taken and match.lower() in (x["title"] or "").lower()]
                taken |= set(ids)
                out.append({"name": pn, "card": card, "match": match, "n": len(ids)})
            rest = len(lines) - len(taken)
            if not any(p["n"] for p in out):
                return [], f"suggestion {n}: no line's title has any of those words"
            row |= {"into": out, "rest": rest,
                    "result": " · ".join(f"{p['name']} {p['n']}" for p in out) + (f" · {rest} stay in {sec}" if rest else "")}
        rows.append(row)
    return rows, ""


def remove_section(d: dict, name: str) -> None:
    """Undo add_section: its card out of domain.md, its name out of remember's and recall's subjects (an emptied one)."""
    from hq.checks import run_checks
    opts = re.compile(r"^(\s*subject:\s*\{\s*options:\s*\[)([^\]]*)(\]\s*\}\s*)$", re.M)
    for f in (d["folder"] / "toolkits" / "memory" / f"{p}.md" for p in ("remember", "recall")):
        t = f.read_text(encoding="utf-8")
        m = opts.search(t)
        if m:
            names = [x.strip() for x in m.group(2).split(",") if x.strip() and x.strip() != name]
            f.write_text(t[:m.start(2)] + ", ".join(names) + t[m.end(2):], encoding="utf-8", newline="\n")
    dpath = d["folder"] / "domain.md"
    dm = dpath.read_text(encoding="utf-8")
    dpath.write_text(re.sub(rf"^[ \t]+{re.escape(name)}:.*\n", "", dm, count=1, flags=re.M) if name in (front_matter(dpath).get("sections") or {}) else dm,
                     encoding="utf-8", newline="\n")
    run_checks()


def _drawn_run(name: str) -> tuple[int | None, list[dict]]:
    """The HQ review run that last drew balance cards for this domain, and its suggestions."""
    from hq.record import runs_for
    runs = [x for x in runs_for("hq") if x["what"] == "review" and x["kind"] == "skill" and x["state"] == "done"]
    for x in sorted(runs, key=lambda x: x["started"], reverse=True):
        inp = x["input"] if isinstance(x["input"], dict) else json.loads(x["input"] or "{}")
        if inp.get("domain") == name and inp.get("balance") not in (None, "", "[]"):
            try:
                return x["id"], [it for it in json.loads(inp["balance"]) if isinstance(it, dict)]
            except ValueError:
                return x["id"], []
    return None, []


def drawn(name: str) -> list[dict]:
    """The suggestions HQ review last drew as balance cards for this domain: only these can be done by a Submit."""
    return _drawn_run(name)[1]


def done_for(rid) -> list[dict] | None:
    """What a Submit on this run's balance cards did, for the block to show as done (owner, 2026-11-14), or None."""
    return (_state().get("_done") or {}).get(str(rid))


def _when(d: date) -> str:
    return d.strftime("%B %Y")


def unbalanced(names: list[str]) -> dict:
    """Of these domains, the ones with flagged sections that this review hasn't balanced yet (no balance run since the
    review last started): {domain: flags}. HQ won't close a domain until it has been (owner, 2026-11-13: the agent
    closed gauchat-finances with 62 lines in spending and never showed the cards)."""
    from hq.record import runs_for
    runs = sorted((x for x in runs_for("hq") if x["what"] == "review" and x["kind"] == "skill" and x["state"] == "done"),
                  key=lambda x: x["started"])
    inp = lambda x: x["input"] if isinstance(x["input"], dict) else json.loads(x["input"] or "{}")
    start = max((x["started"] for x in runs if not any(inp(x).get(k) for k in ("domain", "auto"))), default=0)
    done = {inp(x).get("domain") for x in runs if x["started"] >= start and inp(x).get("balance") is not None}
    out = {}
    for n in names:
        if n not in done:
            f = flagged(n)
            if f:
                out[n] = f
    return out


CHOICES = ("split", "merge", "another", "keep", "later")


def check(name: str, choices: list) -> str:
    """Why a Submit can't be done, or "": each choice is for a section HQ review drew a card for; split only as drawn,
    merge into another section of that domain (any: you pick it on the card), another way with how you'd split it."""
    shown = {s.get("section"): s for s in drawn(name)}
    d, path = _memory(name)
    have = {s["name"] for s in sections(d, path)} if path else set()
    if not isinstance(choices, list):
        return "choices is a list"
    for c in choices:
        if not isinstance(c, dict) or c.get("section") not in shown or c.get("choice") not in CHOICES:
            return f"Those aren't the cards HQ review showed for {name}"
        if c["choice"] == "split" and shown[c["section"]].get("do") != "split":
            return f"HQ review didn't suggest a split for {c['section']}"
        if c["choice"] == "merge" and (c.get("into") not in have or c.get("into") == c["section"]):
            return f"{name} has no other section {c.get('into')!r} to merge {c['section']} into"
        if c["choice"] == "another" and not str(c.get("how") or "").strip():
            return f"Say how you'd split {c['section']}"
    return ""


def apply(name: str, choices: list, today: date | None = None) -> list[str]:
    """Your Submit, checked first (check): each {section, choice}. split does HQ review's split as drawn; merge moves
    every line into `into`; another sends how you'd split it, for the agent to draw again (nothing changes); keep puts
    the section off for KEEP days; later leaves it for next review. What happened, one line each."""
    from hq.moving import move
    from hq.offers import add_section
    today = today or date.today()
    rid, sugs = _drawn_run(name)
    shown = {s.get("section"): s for s in sugs}
    said, shows = [], []  # shows: what the block shows once done, a row each {icon, text, sub}
    for c in choices:
        sec, choice = str(c.get("section") or ""), str(c.get("choice") or "later")
        if choice == "another":
            how = str(c.get('how') or '').strip()
            said.append(f"Split {sec} another way: {how}")
            shows.append({"icon": "chat", "text": f"Split {sec} another way: {how}", "sub": "Nothing changed yet; Advisor draws it again"})
            continue
        sug = shown[sec] if choice == "split" else {"section": sec, "do": "merge", "into": c.get("into"), "why": "you picked it"} if choice == "merge" else {}
        rows, why = plan(name, [sug]) if sug else ([], "")
        if choice == "keep":
            st = _state()
            st.setdefault(name, {}).setdefault(sec, {"since": today.isoformat()})["keep_until"] = (today + timedelta(days=KEEP)).isoformat()
            _save(st)
            said.append(f"Keep {sec} as is")
            shows.append({"icon": "check", "text": f"Kept {sec} as is", "sub": f"Not asked again until {_when(today + timedelta(days=KEEP))}"})
            continue
        if choice not in ("split", "merge"):
            said.append(f"Not now {sec}")
            shows.append({"icon": "schedule", "text": f"Left {sec} for now", "sub": "Nothing changed; asked again next review"})
            continue
        if why:
            said.append(f"Couldn't do {sec}: {why}")
            shows.append({"icon": "error", "text": f"Couldn't do {sec}", "sub": why})
            continue
        r, (d, path) = rows[0], _memory(name)
        if r["do"] == "merge":
            move(name, [(x["id"], name, r["into"]) for x in _lines(path, sec)])
            remove_section(next(x for x in load_domains() if x["name"] == name), sec)
            said.append(f"Merged {sec} into {r['into']} ({r['n']} line{'' if r['n'] == 1 else 's'})")
            shows.append({"icon": "merge", "text": f"Merged {sec} into {r['into']}",
                          "sub": f"{'Its line' if r['n'] == 1 else 'Its ' + str(r['n']) + ' lines'} moved; {sec} is gone"})
            continue
        lines, taken, done = _lines(path, sec), set(), []
        for p in r["into"]:
            if add_section(next(x for x in load_domains() if x["name"] == name), p["name"], p["card"]) is None:
                ids = [x["id"] for x in lines if x["id"] not in taken and p["match"].lower() in (x["title"] or "").lower()]
                taken |= set(ids)
                move(name, [(i, name, p["name"]) for i in ids])
                done.append(f"{p['name']} {len(ids)}")
        if not _lines(path, sec):
            remove_section(next(x for x in load_domains() if x["name"] == name), sec)
        said.append(f"Split {sec}: " + ", ".join(done) + (f"; {len(lines) - len(taken)} stay in {sec}" if len(lines) > len(taken) else ""))
        parts = [f"{x.rsplit(' ', 1)[0]} ({x.rsplit(' ', 1)[1]})" for x in done]
        shows.append({"icon": "call_split", "text": f"Split {sec} into " + (", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else "".join(parts)),
                      "sub": f"{len(lines) - len(taken)} stay in {sec}" if len(lines) > len(taken) else f"{sec} is gone"})
    if rid is not None:
        st = _state()
        st.setdefault("_done", {})[str(rid)] = shows
        _save(st)
    return said
