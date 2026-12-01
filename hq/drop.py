"""Drop (owner, 2026-12-01): one board on Home, the same on phone and laptop, for moving things between them instead of
emailing yourself. You paste, type or attach something in the box at the top; it shows as a row below, newest first,
on both. Each row: copy (text), open (link) or save (photo, file), give to an agent, and clear.

Built to hold years of rows (owner, 2026-12-01: *imagine we use this for years and drop becomes huge*): rows live in
`data/drop.sqlite`, read a page (3 rows) at a time, never the whole board; files in `data/drop/`, each photo with a
small preview (about 20 KB) the browser made when you added it, so a page loads previews, never 2 MB photos. Never in
git. A first start moves the rows of the earlier `data/drop.json` in."""
import json
import re
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from hq.domains import ROOT

DB = ROOT / "data" / "drop.sqlite"
OLD = ROOT / "data" / "drop.json"  # slice 1's first store, moved in once
STAMP = ROOT / "data" / "drop.stamp"  # touched on every change: pages watch it (sig)
FILES = ROOT / "data" / "drop"
FILE_MAX = 25 * 1024 * 1024  # each file: a phone photo is a few MB
THUMB_MAX = 300 * 1024  # a preview the browser made
TEXT_MAX = 200_000  # characters of pasted text (a long note or article)
IMAGES = ("image/png", "image/jpeg", "image/gif", "image/webp", "image/heic")
PER_PAGE = 3  # rows a page (owner, 2026-12-01: *we do not want a huge drop row count, lets say 3 max*)
LINK = re.compile(r"^https?://\S+$")
COLS = ("id", "kind", "text", "name", "type", "size", "note", "came", "at", "thumb")
_lock = threading.Lock()


def connect() -> sqlite3.Connection:
    DB.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY, kind TEXT, text TEXT, name TEXT, type TEXT,"
               " size INTEGER, note TEXT, came TEXT, at REAL, thumb INTEGER DEFAULT 0)")
    db.execute("CREATE INDEX IF NOT EXISTS items_at ON items (at DESC)")
    if OLD.exists():
        try:
            rows = json.loads(OLD.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            rows = []
        with db:
            db.executemany("INSERT OR IGNORE INTO items VALUES (?,?,?,?,?,?,?,?,?,0)",
                           [(x["id"], x["kind"], x.get("text"), x.get("name"), x.get("type"), x.get("size"),
                             x.get("note") or "", x.get("from", "laptop"), x["at"]) for x in rows])
        OLD.replace(OLD.with_suffix(".json.moved"))
    return db


@contextmanager
def _db():
    """A connection for one read or change, committed and closed after."""
    db = connect()
    try:
        with db:
            yield db
    finally:
        db.close()


def _row(r: sqlite3.Row) -> dict:
    x = dict(r)
    x["from"] = x.pop("came")
    return x


def _changed() -> None:
    STAMP.parent.mkdir(parents=True, exist_ok=True)
    STAMP.write_text(str(time.time_ns()), encoding="utf-8")


def sig() -> str:
    """Changes when the board does, so an open page on the other device brings the Drop up to date (fold.js,
    /api/live). Only a file's date is read: cheap however big the board gets."""
    try:
        return f" drop{STAMP.stat().st_mtime_ns}"
    except OSError:
        return ""


def count() -> int:
    with _db() as db:
        return db.execute("SELECT COUNT(*) FROM items").fetchone()[0]


def page_of(page: int) -> list[dict]:
    with _db() as db:
        return [_row(r) for r in db.execute("SELECT * FROM items ORDER BY at DESC, rowid DESC LIMIT ? OFFSET ?",
                                            (PER_PAGE, (page - 1) * PER_PAGE))]


def items() -> list[dict]:
    """Every row, newest first (tests and small lists; the page reads one page at a time)."""
    with _db() as db:
        return [_row(r) for r in db.execute("SELECT * FROM items ORDER BY at DESC, rowid DESC")]


def where_from(user_agent: str) -> str:
    """phone or laptop, from the browser that added it."""
    return "phone" if re.search(r"iPhone|iPad|Android|Mobile", user_agent or "") else "laptop"


def safe_name(name: str) -> str:
    name = re.sub(r"[^\w.\- ]+", "_", Path(name or "file").name).strip(" .") or "file"
    return name[:120]


def add(text: str = "", files: list[dict] | None = None, came: str = "laptop") -> list[dict]:
    """Adds what you put in the box: the text as one row (a link when it's just a web address), each file as its own
    row with the text as its note, and a photo's preview when the browser made one (`thumb`: JPEG bytes). Returns the
    new rows. Raises ValueError with a plain reason."""
    text = (text or "").strip()
    files = files or []
    if not text and not files:
        raise ValueError("Paste or type something first")
    if len(text) > TEXT_MAX:
        raise ValueError("That's over 200,000 characters")
    for f in files:
        if len(f["data"]) > FILE_MAX:
            raise ValueError(f"{f['name']} is over 25 MB")
    now = time.time()
    new = []
    if files:
        FILES.mkdir(parents=True, exist_ok=True)
        for n, f in enumerate(files):
            iid = uuid.uuid4().hex[:12]
            name = safe_name(f["name"])
            (FILES / f"{iid}-{name}").write_bytes(f["data"])
            kind = f.get("type") or ""
            photo = kind in IMAGES or bool(re.search(r"\.(png|jpe?g|gif|webp|heic)$", name, re.I))
            thumb = photo and bool(f.get("thumb")) and len(f["thumb"]) <= THUMB_MAX and f["thumb"][:3] == b"\xff\xd8\xff"
            if thumb:
                (FILES / f"{iid}-thumb.jpg").write_bytes(f["thumb"])
            new.append({"id": iid, "kind": "photo" if photo else "file", "text": None, "name": name, "type": kind,
                        "size": len(f["data"]), "note": text, "from": came, "at": now + n / 1000, "thumb": int(thumb)})
    else:
        new.append({"id": uuid.uuid4().hex[:12], "kind": "link" if LINK.match(text) else "text", "text": text,
                    "name": None, "type": None, "size": None, "note": "", "from": came, "at": now, "thumb": 0})
    with _lock, _db() as db:
        db.executemany("INSERT INTO items VALUES (?,?,?,?,?,?,?,?,?,?)",
                       [tuple(x["from"] if c == "came" else x[c] for c in COLS) for x in new])
    _changed()
    return new


def get(iid: str) -> dict | None:
    with _db() as db:
        r = db.execute("SELECT * FROM items WHERE id = ?", (iid,)).fetchone()
    return _row(r) if r else None


def file_of(item: dict) -> Path:
    return FILES / f"{item['id']}-{item['name']}"


def thumb_of(item: dict) -> Path:
    return FILES / f"{item['id']}-thumb.jpg"


def clear(iid: str) -> bool:
    """Takes a row off the board, with its file and preview."""
    x = get(iid)
    if not x:
        return False
    with _lock, _db() as db:
        db.execute("DELETE FROM items WHERE id = ?", (iid,))
    if x.get("name"):
        file_of(x).unlink(missing_ok=True)
        thumb_of(x).unlink(missing_ok=True)
    _changed()
    return True


def handed(item: dict) -> tuple[str, list[dict]]:
    """What giving a row to an agent sends: a first message and the file, when there is one."""
    if item["kind"] in ("text", "link"):
        return f"From my Drop:\n\n{item['text']}", []
    msg = f"From my Drop: {item['name']}" + (f" ({item['note']})" if item.get("note") else "")
    return msg, [{"name": item["name"], "type": item.get("type") or "", "data": file_of(item).read_bytes()}]


def size(n: int) -> str:
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{max(1, round(n / 1024))} KB"


def board(when, page: int = 1) -> dict:
    """One page of the board: its rows (3, newest first) and the pager (‹ newer · 1–3 of 40 · older ›)."""
    total = count()
    pages = max(1, -(-total // PER_PAGE))
    page = min(max(1, page), pages)
    rows = []
    for x in page_of(page):
        r = {"id": x["id"], "kind": x["kind"], "came": f"{x['from']} · {when(x['at'])}", "note": x.get("note") or ""}
        if x["kind"] in ("text", "link"):
            r["text"] = x["text"]
        else:
            r |= {"name": x["name"], "size": size(x["size"]), "href": f"/drop/{x['id']}/file",
                  "thumb": f"/drop/{x['id']}/thumb" if x.get("thumb") else f"/drop/{x['id']}/file"}
        rows.append(r)
    first = (page - 1) * PER_PAGE + 1
    pager = {"what": f"{first}–{first + len(rows) - 1} of {total}", "page": page,
             "newer": page - 1 if page > 1 else 0, "older": page + 1 if page < pages else 0} if pages > 1 else None
    return {"rows": rows, "pager": pager, "count": total}


def section(when, page: int = 1) -> dict:
    """Home's Drop section: closed until you open it (owner, 2026-12-01), the box on top, then a page of rows; ‹ and ›
    turn pages in place (Home's ?drop=N opens on that page, the section open)."""
    b = board(when, page)
    return {"title": "Drop", "icon": "content_paste", "count": b["count"], "drop": b} | ({"open": True} if page > 1 else {})
