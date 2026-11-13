"""Moving memory lines to another domain (step 2g, owner 2026-11-13): copy first, then archive the old line, so nothing
is lost or doubled. Each copy keeps everything the line had (kind, title, text, dates, key, uses, pin, frame, its file
and card) and goes into the section you pick; the copy says where it came from (moved_from: work#4) and the old line,
archived, where it went (moved_to: tinker#1). A line already moved is never moved again. Within the same domain
(step 2h: finances' accounts into balances and statements) the line stays itself and only changes section; it notes
the section it was in (was_in: accounts)."""
import json
import shutil
from pathlib import Path

from hq.domains import load_domains
from hq.memory import connect, is_memory, memory_path, sections
from hq.parts import load_sources

COPY = ["kind", "title", "text", "date", "source", "key", "true_from", "true_until", "uses", "last_used", "pinned"]


def memory_of(name: str) -> tuple[dict, Path]:
    d = next((x for x in load_domains() if x["name"] == name), None)
    if d is None:
        raise ValueError(f"there's no domain {name}")
    src = next((s for s in load_sources(d) if is_memory(s)), None)
    if src is None:
        raise ValueError(f"{name} has no memory")
    return d, memory_path(d, src)


def move(source: str, plan: list[tuple[int, str, str]]) -> list[dict]:
    """plan: (line id in source, domain it goes to, section there). Checks every line and section first; then, one line
    at a time, copies it and archives the old one. Returns what happened to each line."""
    _, from_path = memory_of(source)
    places = {}
    for _, to, section in plan:
        if to not in places:
            d, path = memory_of(to)
            places[to] = (path, {s["name"] for s in sections(d, path)})
        if section not in places[to][1]:
            raise ValueError(f"{to} has no section {section}")
    with connect(from_path) as db:
        rows = {r["id"]: r for r in db.execute(f"select * from items where id in ({','.join('?' * len(plan))})",
                                               [i for i, _, _ in plan])}
    missing = [i for i, _, _ in plan if i not in rows]
    if missing:
        raise ValueError(f"{source} has no line {', '.join(f'#{i}' for i in missing)}")
    done = []
    for i, to, section in plan:
        row = rows[i]
        extra = json.loads(row["extra"] or "{}")
        if extra.get("moved_to"):
            done.append({"id": i, "to": extra["moved_to"], "already": True})
            continue
        if row["archived"]:
            raise ValueError(f"{source}#{i} is archived: only live lines move")
        if to == source:  # a new section in the same domain: the line itself, its section changed
            if row["subject"] != section:
                with connect(from_path) as db:
                    db.execute("update items set subject = ?, extra = ? where id = ?",
                               (section, json.dumps(extra | {"was_in": row["subject"]}, ensure_ascii=False), i))
            done.append({"id": i, "to": f"{to}#{i}", "section": section, "title": row["title"]})
            continue
        to_path = places[to][0]
        with connect(to_path) as db:
            vals = {c: row[c] for c in COPY} | {"subject": section,
                                                "extra": json.dumps(extra | {"moved_from": f"{source}#{i}"}, ensure_ascii=False)}
            new = db.execute(f"insert into items ({', '.join(vals)}) values ({', '.join('?' * len(vals))})", list(vals.values())).lastrowid
            for col in ("file", "card"):  # its file and card come along
                if row[col]:
                    old = from_path.parent / row[col]
                    if old.exists():
                        rel = f"files/{new}-{old.name.split('-', 1)[-1]}"
                        (to_path.parent / "files").mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(old, to_path.parent / rel)
                        db.execute(f"update items set {col} = ? where id = ?", (rel, new))
            db.execute("insert into items_fts (rowid, title, text, gist, topics) values (?, ?, ?, ?, ?)",
                       (new, row["title"], row["text"] or "", extra.get("gist") or "",
                        " ".join(extra.get("topics") or []) if isinstance(extra.get("topics"), list) else str(extra.get("topics") or "")))
        with connect(from_path) as db:
            db.execute("update items set archived = 1, extra = ? where id = ?",
                       (json.dumps(extra | {"moved_to": f"{to}#{new}"}, ensure_ascii=False), i))
        done.append({"id": i, "to": f"{to}#{new}", "section": section, "title": row["title"]})
    return done
