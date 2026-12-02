"""A domain's memory (decisions › Using HQ › How memory works in HQ): a source with `where: { memory: data/memory.sqlite }`.
A skill never gets it whole: HQ runs the search from the run's inputs and hands the skill only the matching rows, as
    {"rows": [{id, kind, subject, title, text, date, source, key, true_from, true_until, extra, uses, last_used, pinned}]}
Writes come back as memory actions, which HQ checks against the skill's data line and does:
    {"memory": {"source": "memory", "do": "add", "row": {...}, "file_text": "...", "file_from": "<path>", "card": "..."}}
    {"memory": {"source": "memory", "do": "close", "id": 3, "true_until": "2026-10-24"}}
    {"memory": {"source": "memory", "do": "status", "id": 3, "status": "parked"}}
    {"memory": {"source": "memory", "do": "pin", "id": 3, "pinned": true}}
    {"memory": {"source": "memory", "do": "frame", "id": 3, "frame": "principles"}}  (What guides us; "" takes it off)
    {"memory": {"source": "memory", "do": "checked", "id": 3, "ask_again": "2027-11-01"}}  (HQ review; or "never")
    {"memory": {"source": "memory", "do": "archive", "id": 3}}           (undo: archived, never deleted)
    {"memory": {"source": "memory", "do": "restore", "id": 3}}           (HQ review's Undo: back as it was)
    {"memory": {"source": "memory", "do": "bump", "ids": [3, 5]}}        (used in an answer: strength; needs only read)
Notes keep their full text in files/<id>.md, documents the file as is in files/ with its card beside."""
import json
import math
import re
import shutil
import sqlite3
from datetime import date
from pathlib import Path

KINDS = ["record", "fact", "event", "idea", "note", "document", "outside"]
FIELDS = ["kind", "subject", "title", "text", "date", "source", "key", "true_from", "true_until", "extra", "pinned"]
NEEDS = {"add": "write", "close": "write", "status": "write", "pin": "write", "frame": "write", "archive": "write",
         "restore": "write", "checked": "write", "bump": "read"}
# council (Personalities, owner 2026-12-02): people, books, lenses and agents we listen to, each line saying what we take
# from them; heard only when asked (Ask the council), never on its own
FRAMES = ["goals", "aspirations", "values", "principles", "commitments", "season", "avoid", "dreams", "lessons", "council"]
SEARCH_BY = ["words", "subject", "kind", "frame", "key", "as_of", "since", "until", "limit", "open", "id", "archived",
             "history", "review"]

SCHEMA = """
create table if not exists items (
  id integer primary key, kind text not null, subject text, title text not null, text text, date text not null,
  source text, key text, true_from text, true_until text, extra text not null default '{}',
  uses integer not null default 0, last_used text, pinned integer not null default 0, archived integer not null default 0,
  file text, card text);
create virtual table if not exists items_fts using fts5(title, text, gist, topics);
"""


def is_memory(src: dict) -> bool:
    return isinstance(src.get("where"), dict) and "memory" in src["where"]


def memory_path(domain: dict, src: dict) -> Path:
    return domain["folder"] / src["where"]["memory"]


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=30)  # wait its turn while another run writes
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    return db


def count(path: Path) -> str:
    """How much is in it, never what."""
    if not path.exists():
        return "nothing yet"
    with connect(path) as db:
        n, gone = db.execute("select count(*), coalesce(sum(archived), 0) from items").fetchone()
    return f"{n - gone} items" + (f" (and {gone} archived)" if gone else "")


def section_counts(path: Path) -> dict[str, int]:
    """Lines per section (subject), archived ones left out (step 2b). Read only: never makes the file."""
    if not path.exists():
        return {}
    db = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=30)
    try:
        return {k: n for k, n in db.execute("select subject, count(*) from items where archived = 0 and subject is not null "
                                            "and subject != '' group by subject")}
    finally:
        db.close()


def sections(domain: dict, path: Path) -> list[dict]:
    """A domain's sections (step 2b): each name, its one-line card and its live count. In order: the cards in
    domain.md's sections, then the rest of remember's subjects, then any subject only the lines use. Read fresh."""
    from hq.domains import front_matter
    cards = front_matter(domain["folder"] / "domain.md").get("sections") or {}
    fixed = ((front_matter(domain["folder"] / ".claude" / "skills" / "remember" / "SKILL.md").get("inputs") or {})
             .get("subject") or {}).get("options") or []
    counts = section_counts(path)
    names = list(dict.fromkeys([*map(str, cards), *map(str, fixed), *sorted(counts)]))
    return [{"name": n, "card": str(cards.get(n) or ""), "count": counts.get(n, 0)} for n in names]


def as_dict(r: sqlite3.Row) -> dict:
    d = dict(r)
    d["extra"] = json.loads(d.get("extra") or "{}")
    d["pinned"] = bool(d["pinned"])
    d.pop("archived", None)
    return {k: v for k, v in d.items() if v not in (None, {}, "")}


def strength(r: sqlite3.Row, today: date) -> float:
    """0..1: how often it was actually used, recent use counting more than many uses. It ranks; it never hides."""
    if not r["uses"] or not r["last_used"]:
        return 0.0
    days = (today - date.fromisoformat(r["last_used"])).days
    return min(math.log1p(r["uses"]) / math.log1p(20), 1.0) * math.exp(-max(days, 0) / 60)


def search(path: Path, inputs: dict) -> list[dict]:
    """The rows a run gets, from its inputs: `open`/`id` one row; `key` the fact open under that key; else full-text
    `words` with subject, kind and dates as filters. Facts: only those true now, or true on `as_of` (`history`: every
    one, open or closed). Archived: never,
    unless asked by id. Ranked by text match nudged by strength; pinned wins ties."""
    if not path.exists():
        return []
    q = {k: inputs.get(k) for k in SEARCH_BY if inputs.get(k) not in (None, "")}
    today = date.today()
    with connect(path) as db:
        one = q.get("open") or q.get("id")
        if one is not None:
            rows = [as_dict(r) for r in db.execute("select * from items where id = ?", (int(one),)).fetchall()]
            for r in rows if q.get("open") else []:  # opened: a note's own words, a document's card (never the file)
                note = path.parent / r["file"] if r.get("kind") == "note" and r.get("file") else None
                card = path.parent / r["card"] if r.get("card") else None
                if note and note.is_file():
                    r["words"] = note.read_text(encoding="utf-8")
                if card and card.is_file():
                    r["card_text"] = card.read_text(encoding="utf-8")
            return rows
        if q.get("key"):
            rows = db.execute("select * from items where kind = 'fact' and lower(key) = lower(?) and true_until is null "
                              "and archived = 0", (str(q["key"]),)).fetchall()
            return [as_dict(r) for r in rows]
        where, args = ["archived = 0"], []
        for f in ("subject", "kind"):
            if q.get(f):
                where.append(f"lower({f}) = lower(?)")
                args.append(str(q[f]))
        if q.get("frame"):  # What guides us: one frame, or `any` for every line that guides us
            # `any` leaves the council out: it's heard only when asked (owner, 2026-12-02), never weighed on its own
            where.append("json_extract(extra, '$.frame') is not null and json_extract(extra, '$.frame') != 'council'"
                         if q["frame"] == "any" else "json_extract(extra, '$.frame') = ?")
            args += [] if q["frame"] == "any" else [str(q["frame"])]
        as_of = str(q.get("as_of") or today.isoformat())
        if not q.get("history"):  # history: facts closed since too, so a skill can see how a number changed (23b slice 11c)
            where.append("(kind != 'fact' or (coalesce(true_from, date) <= ? and (true_until is null or true_until > ?)))")
            args += [as_of, as_of]
        if q.get("as_of"):  # facts go by true from / until (above); everything else by its date
            where.append("(kind = 'fact' or date <= ?)")
            args.append(as_of)
        if q.get("since"):
            where.append("date >= ?")
            args.append(str(q["since"]))
        if q.get("until"):
            where.append("date <= ?")
            args.append(str(q["until"]))
        answered = []
        if q.get("review"):  # HQ review: a line you answered stays out until its ask-again date (*review everything* doesn't pass this);
            # it comes back marked `answered`, so the same question isn't asked again through another line
            answered = db.execute(f"select * from items where {' and '.join(where)} and (json_extract(extra, '$.ask_again') = 'never' "
                                  "or json_extract(extra, '$.ask_again') > ?)", args + [today.isoformat()]).fetchall()
            where.append("(json_extract(extra, '$.ask_again') is null or (json_extract(extra, '$.ask_again') != 'never' "
                         "and json_extract(extra, '$.ask_again') <= ?))")
            args.append(today.isoformat())
        words = re.findall(r"\w+", str(q.get("words") or ""))
        sql = f"select items.*, {{rank}} as rank from items {{join}} where {' and '.join(where)}"
        if words:
            match = " OR ".join(f'"{w}"' for w in words)
            rows = db.execute(sql.format(rank="bm25(items_fts)", join="join items_fts on items_fts.rowid = items.id")
                              + " and items_fts match ?", args + [match]).fetchall()
        else:
            rows = db.execute(sql.format(rank="0", join=""), args).fetchall()
        # bm25: lower is better (0 with no words). Strength nudges it (up to one point), pinned breaks ties, then the newest.
        rows = sorted(rows, key=lambda r: r["date"], reverse=True)
        rows = sorted(rows, key=lambda r: (round(r["rank"] - strength(r, today), 6), -r["pinned"]))
        limit = int(q.get("limit") or 10)  # score: lower is better, so rows from two domains' memories rank together
        return [{k: v for k, v in as_dict(r).items() if k != "rank"} | {"score": round(r["rank"] - strength(r, today), 4)}
                for r in rows[:limit]] + [as_dict(r) | {"score": 0, "answered": True} for r in answered]


def check(action: dict, name: str, sname: str, deny) -> dict:
    """One memory action, checked before anything is done (all or nothing): what it does and what it names."""
    do = action.get("do")
    if do not in NEEDS:
        deny(f"{name} asked {sname} to {do}, which memory doesn't do ({', '.join(NEEDS)})")
    out = {"source": sname, "do": do}
    if do == "add":
        row = action.get("row") or {}
        extra = [k for k in row if k not in FIELDS]
        if extra:
            deny(f"{', '.join(extra)} isn't a memory field ({', '.join(FIELDS)})")
        if row.get("kind") not in KINDS:
            deny(f"{name} added a {row.get('kind')} to {sname}; a memory is one of: {', '.join(KINDS)}")
        if not str(row.get("title") or "").strip():
            deny(f"{name} added to {sname} without a title")
        out["row"] = row | {"date": row.get("date") or date.today().isoformat()}
        for k in ("file_text", "file_from", "card"):
            if action.get(k):
                out[k] = str(action[k])
        if out.get("file_from") and not Path(out["file_from"]).is_file():
            deny(f"{name} wants to keep {out['file_from']}, but there's no such file")
    elif do == "bump":
        out["ids"] = [int(i) for i in action.get("ids") or []]
    else:
        if action.get("id") is None:
            deny(f"{name} asked {sname} to {do} without an id")
        out["id"] = int(action["id"])
        if do == "close":
            out["true_until"] = str(action.get("true_until") or date.today().isoformat())
        elif do == "status":
            out["status"] = str(action.get("status") or "")
        elif do == "pin":
            out["pinned"] = bool(action.get("pinned", True))
        elif do == "frame":
            out["frame"] = str(action.get("frame") or "")
            if out["frame"] and out["frame"] not in FRAMES:
                deny(f"{name} asked for frame {out['frame']}; a frame is one of: {', '.join(FRAMES)}")
        elif do == "checked":
            out["ask_again"] = str(action.get("ask_again") or "")
            if out["ask_again"] != "never":
                try:
                    date.fromisoformat(out["ask_again"])
                except ValueError:
                    deny(f"{name} asked for ask_again {out['ask_again'] or '(none)'}; it's a date or never")
    if do == "add" and (out["row"].get("extra") or {}).get("frame") not in [None, *FRAMES]:
        deny(f"{name} added frame {out['row']['extra']['frame']}; a frame is one of: {', '.join(FRAMES)}")
    return out


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "item"


def do(path: Path, a: dict) -> dict:
    """Do one checked action; returns what History shows (no text, just what changed and which row)."""
    today = date.today().isoformat()
    with connect(path) as db:
        if a["do"] == "add":
            row = dict(a["row"])
            row["extra"] = json.dumps(row.get("extra") or {}, ensure_ascii=False)
            row["pinned"] = int(bool(row.get("pinned")))
            if row["kind"] == "fact":
                row["true_from"] = row.get("true_from") or row["date"]
            cols = list(row)
            rid = db.execute(f"insert into items ({', '.join(cols)}) values ({', '.join('?' * len(cols))})",
                             [row[c] for c in cols]).lastrowid
            files = path.parent / "files"
            stem = f"{rid}-{slug(row['title'])}"
            if a.get("file_text"):
                files.mkdir(exist_ok=True)
                (files / f"{stem}.md").write_text(a["file_text"] + "\n", encoding="utf-8", newline="\n")
                db.execute("update items set file = ? where id = ?", (f"files/{stem}.md", rid))
            if a.get("file_from"):
                files.mkdir(exist_ok=True)
                src = Path(a["file_from"])
                shutil.copyfile(src, files / f"{stem}{src.suffix}")
                db.execute("update items set file = ? where id = ?", (f"files/{stem}{src.suffix}", rid))
            if a.get("card"):
                files.mkdir(exist_ok=True)
                (files / f"{stem}.card.md").write_text(a["card"] + "\n", encoding="utf-8", newline="\n")
                db.execute("update items set card = ? where id = ?", (f"files/{stem}.card.md", rid))
            extra = json.loads(row["extra"])
            db.execute("insert into items_fts (rowid, title, text, gist, topics) values (?, ?, ?, ?, ?)",
                       (rid, row["title"], row.get("text") or "", extra.get("gist") or "",
                        " ".join(extra.get("topics") or []) if isinstance(extra.get("topics"), list) else str(extra.get("topics") or "")))
            return {"memory": "add", "id": rid, "kind": row["kind"], "title": row["title"]}
        if a["do"] == "bump":
            for i in a["ids"]:
                db.execute("update items set uses = uses + 1, last_used = ? where id = ?", (today, i))
            return {"memory": "bump", "ids": a["ids"]}
        found = db.execute("select * from items where id = ?", (a["id"],)).fetchone()
        if found is None:
            return {"memory": a["do"], "id": a["id"], "missing": True}
        if a["do"] == "close":
            db.execute("update items set true_until = ? where id = ?", (a["true_until"], a["id"]))
        elif a["do"] == "status":
            extra = json.loads(found["extra"] or "{}") | {"status": a["status"]}
            db.execute("update items set extra = ? where id = ?", (json.dumps(extra, ensure_ascii=False), a["id"]))
        elif a["do"] == "pin":
            db.execute("update items set pinned = ? where id = ?", (int(a["pinned"]), a["id"]))
        elif a["do"] == "frame":  # set or take off; the row itself stays as it is
            extra = {k: v for k, v in json.loads(found["extra"] or "{}").items() if k != "frame"}
            extra |= {"frame": a["frame"]} if a["frame"] else {}
            db.execute("update items set extra = ? where id = ?", (json.dumps(extra, ensure_ascii=False), a["id"]))
        elif a["do"] == "checked":  # HQ review: you answered it today, and it isn't asked again until then
            extra = json.loads(found["extra"] or "{}") | {"checked": today, "ask_again": a["ask_again"]}
            db.execute("update items set extra = ? where id = ?", (json.dumps(extra, ensure_ascii=False), a["id"]))
        elif a["do"] == "archive":
            db.execute("update items set archived = 1 where id = ?", (a["id"],))
        elif a["do"] == "restore":  # HQ review's Undo (owner, 2026-11-06): live again; a fact a change closed opens again,
            # unless another fact is open under its key
            db.execute("update items set archived = 0 where id = ?", (a["id"],))
            if found["kind"] == "fact" and found["true_until"] and not db.execute(
                    "select 1 from items where kind = 'fact' and lower(key) = lower(?) and true_until is null and archived = 0 and id != ?",
                    (found["key"] or "", a["id"])).fetchone():
                db.execute("update items set true_until = null where id = ?", (a["id"],))
        return {"memory": a["do"], "id": a["id"], "title": found["title"]} | (
            {"true_until": a["true_until"]} if a["do"] == "close" else {"status": a["status"]} if a["do"] == "status" else
            {"pinned": a["pinned"]} if a["do"] == "pin" else {"frame": a["frame"]} if a["do"] == "frame" else
            {"ask_again": a["ask_again"]} if a["do"] == "checked" else {})


def line(d: dict) -> str:
    """One History line for a done memory action."""
    title = f" {d['title']}" if d.get("title") else ""
    if d.get("missing"):
        return f"{d['memory']} #{d['id']}: no such item"
    return {"add": f"added #{d.get('id')} ({d.get('kind')}){title}",
            "close": f"closed #{d.get('id')}{title} (true until {d.get('true_until')})",
            "status": f"#{d.get('id')}{title} is now {d.get('status')}",
            "pin": f"{'pinned' if d.get('pinned') else 'unpinned'} #{d.get('id')}{title}",
            "frame": f"#{d.get('id')}{title} " + (f"guides us as {d['frame']}" if d.get("frame") else "taken off What guides us"),
            "checked": f"checked #{d.get('id')}{title}: " + ("not asked again" if d.get("ask_again") == "never" else f"asked again {d.get('ask_again')}"),
            "archive": f"archived #{d.get('id')}{title}",
            "restore": f"restored #{d.get('id')}{title}",
            "bump": "used " + ", ".join(f"#{i}" for i in d.get("ids") or [])}[d["memory"]]
