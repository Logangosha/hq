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
    return [{"domain": d["name"], **f} for d in load_domains() if d["name"] != "hq" for f in flagged(d["name"], today)]


def _lines(path, section: str) -> list[dict]:  # every line a split or merge moves: history too
    with connect(path) as db:
        return [dict(r) for r in db.execute("select id, title from items where archived = 0 and subject = ?", (section,))]


def plan(name: str, items: list) -> tuple[list[dict], str]:
    """The agent's suggestions, checked and counted: split {section, do: split, into: [{name, card, match}]} (each line
    whose title has `match` goes to that new section; the rest stay), merge {section, do: merge, into: "accounts"},
    keep {section, do: keep}; each with why. ([rows], "") or ([], why not)."""
    d, path = _memory(name)
    if path is None:
        return [], f"{name} has no memory"
    have = {s["name"]: s["count"] for s in sections(d, path)}
    rows = []
    for n, it in enumerate(items, 1):
        if not isinstance(it, dict):
            return [], f"suggestion {n} is an object: {{\"section\": \"debts\", \"do\": \"merge\", \"into\": \"accounts\", \"why\": \"…\"}}"
        sec, do, why = str(it.get("section") or ""), str(it.get("do") or ""), str(it.get("why") or "").strip()
        if sec not in have:
            return [], f"suggestion {n}: {name} has no section {sec!r} (its sections: {', '.join(have)})"
        if do not in ("split", "merge", "keep"):
            return [], f"suggestion {n}: do is split, merge or keep"
        if not why:
            return [], f"suggestion {n} needs why, one short sentence"
        row = {"section": sec, "n": have[sec], "do": do, "why": why}  # n: every line it holds, history too
        if do == "merge":
            into = str(it.get("into") or "")
            if into not in have or into == sec:
                return [], f"suggestion {n}: merge into another of {name}'s sections ({', '.join(x for x in have if x != sec)})"
            m = have[into] + have[sec]
            row |= {"into": into, "result": f"{into} · {m} line" + ("" if m == 1 else "s")}
        if do == "split":
            parts, lines, taken = it.get("into"), _lines(path, sec), set()
            if not isinstance(parts, list) or len(parts) < 2:
                return [], f"suggestion {n}: split into at least two: [{{\"name\": \"checking\", \"card\": \"…\", \"match\": \"Checking\"}}, …]"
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


def drawn(name: str) -> list[dict]:
    """The suggestions HQ review last drew as balance cards for this domain: only these can be done by a Submit."""
    from hq.record import runs_for
    runs = [x for x in runs_for("hq") if x["what"] == "review" and x["kind"] == "skill" and x["state"] == "done"]
    for x in sorted(runs, key=lambda x: x["started"], reverse=True):
        inp = x["input"] if isinstance(x["input"], dict) else json.loads(x["input"] or "{}")
        if inp.get("domain") == name and inp.get("balance") not in (None, "", "[]"):
            try:
                return [it for it in json.loads(inp["balance"]) if isinstance(it, dict)]
            except ValueError:
                return []
    return []


def same(a: dict, b: dict) -> bool:
    return all(a.get(k) == b.get(k) for k in ("section", "do", "into"))


def apply(name: str, choices: list, today: date | None = None) -> list[str]:
    """Your Submit: each {section, choice: ok | later | keep, and the suggestion}. ok does it; keep puts the section off
    for KEEP days; later leaves it for next time. What happened, one line each."""
    from hq.moving import move
    from hq.offers import add_section
    today = today or date.today()
    said = []
    for c in choices:
        sec, choice = str(c.get("section") or ""), str(c.get("choice") or "later")
        rows, why = plan(name, [c]) if c.get("do") in ("split", "merge") else ([], "")
        if choice == "keep" or c.get("do") == "keep":
            st = _state()
            st.setdefault(name, {}).setdefault(sec, {"since": today.isoformat()})["keep_until"] = (today + timedelta(days=KEEP)).isoformat()
            _save(st)
            said.append(f"Keep {sec} as is")
            continue
        if choice != "ok":
            said.append(f"Not now {sec}")
            continue
        if why:
            said.append(f"Couldn't do {sec}: {why}")
            continue
        r, (d, path) = rows[0], _memory(name)
        if r["do"] == "merge":
            move(name, [(x["id"], name, r["into"]) for x in _lines(path, sec)])
            remove_section(next(x for x in load_domains() if x["name"] == name), sec)
            said.append(f"Merged {sec} into {r['into']} ({r['n']} lines)")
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
    return said
