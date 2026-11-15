"""A source's rows, read only (step 12b-2, owner 2026-11-14): what's in a domain's memory (by section) or in a local
file source (transactions, calendar …), newest first, 50 at a time, with a search. Opened from the map's leaves, a
domain's memory sections and the source page's bottom button. Nothing here changes anything: changes still go through
an agent."""
import json
import sqlite3
from pathlib import Path

from hq.memory import is_memory, memory_path, sections as memory_sections
from hq.parts import is_definitions, source_path

STEP = 50
SAYS = 70  # how much of a line's text shows in its row; the whole line opens under it


def has_rows(domain: dict, src: dict) -> bool:
    """Memory, or a local file source that's there (not definitions, not behind a connector)."""
    if is_memory(src):
        return True
    path = source_path(domain, src)
    return bool(path and path.is_file() and path.suffix == ".json" and not is_definitions(src))


def short(v, n: int = SAYS) -> str:
    s = "" if v is None else json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else str(v)
    s = " ".join(s.split())
    return s if len(s) <= n else s[:n - 1] + "…"


def memory_rows(domain: dict, src: dict, section: str, q: str, n: int) -> dict:
    path = memory_path(domain, src)
    secs = memory_sections(domain, path)
    chips = [{"name": "all", "count": sum(s["count"] for s in secs)}] + [s for s in secs if s["count"]]
    if not path.exists():
        return {"columns": [], "rows": [], "total": 0, "chips": chips}
    where, args = ["archived = 0"], []
    if section and section != "all":
        where.append("subject = ?"); args.append(section)
    if q:
        where.append("(title like ? or text like ? or key like ?)"); args += [f"%{q}%"] * 3
    db = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=30)
    db.row_factory = sqlite3.Row
    try:
        total = db.execute(f"select count(*) from items where {' and '.join(where)}", args).fetchone()[0]
        got = db.execute(f"select * from items where {' and '.join(where)} order by id desc limit ?", args + [n]).fetchall()
    finally:
        db.close()
    rows = []
    for r in got:
        closed = f" · closed {r['true_until']}" if r["true_until"] else ""
        detail = [[k, short(r[k], 2000)] for k in ("kind", "subject", "title", "text", "key", "date", "true_from", "true_until", "source", "uses", "last_used")
                  if r[k] not in (None, "", 0) or k == "uses"]
        extra = json.loads(r["extra"] or "{}")
        detail += [[k, short(v, 400)] for k, v in extra.items() if v not in (None, "", [], {})]
        rows.append({"num": r["id"], "cells": [r["kind"], short(r["title"], 60), short(r["text"]) + closed, r["true_from"] or r["date"]],
                     "detail": detail})
    return {"columns": ["kind", "title", "says", "from"], "rows": rows, "total": total, "chips": chips}


def file_rows(domain: dict, src: dict, q: str, n: int) -> dict:
    path = source_path(domain, src)
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = []
    items = data if isinstance(data, list) else data.get("rows", []) if isinstance(data, dict) else []
    shape = src.get("shape") if isinstance(src.get("shape"), dict) else {}
    cols = [str(c) for c in shape.get("row") or []] or list(dict.fromkeys(k for r in items[:50] if isinstance(r, dict) for k in r))
    numbered = [(i, r) for i, r in enumerate(items, 1) if isinstance(r, dict)]
    if q:
        ql = q.lower()
        numbered = [(i, r) for i, r in numbered if ql in json.dumps(r, ensure_ascii=False).lower()]
    shown = list(reversed(numbered))[:n]
    show = cols[:6]
    rows = [{"num": i, "cells": [short(r.get(c), 40) for c in show], "detail": [[c, short(r.get(c), 2000)] for c in cols if r.get(c) not in (None, "")] +
             [[k, short(v, 2000)] for k, v in r.items() if k not in cols and v not in (None, "")]} for i, r in shown]
    return {"columns": show, "rows": rows, "total": len(numbered), "chips": None}


def rows_of(domain: dict, src: dict, section: str = "", q: str = "", n: int = STEP) -> dict:
    n = max(STEP, min(int(n or STEP), 5000))
    out = memory_rows(domain, src, section, q, n) if is_memory(src) else file_rows(domain, src, q, n)
    return out | {"section": section or "all", "q": q, "n": n, "more": out["total"] > len(out["rows"])}
