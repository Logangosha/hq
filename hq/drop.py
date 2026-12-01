"""Drop (owner, 2026-12-01): one board on Home, the same on phone and laptop, for moving things between them instead of
emailing yourself. You paste, type or attach something in the box at the top; it shows as a row below, newest first,
on both. Each row: copy (text), open (link) or save (photo, file), give to an agent, and clear.

Kept in `data/drop.json` (newest first) with its files in `data/drop/`; never in git."""
import json
import re
import threading
import time
import uuid
from pathlib import Path

from hq.domains import ROOT

STORE = ROOT / "data" / "drop.json"
FILES = ROOT / "data" / "drop"
FILE_MAX = 25 * 1024 * 1024  # each file: a phone photo is a few MB
TEXT_MAX = 200_000  # characters of pasted text (a long note or article)
IMAGES = ("image/png", "image/jpeg", "image/gif", "image/webp", "image/heic")
_lock = threading.Lock()
LINK = re.compile(r"^https?://\S+$")


def items() -> list[dict]:
    try:
        return json.loads(STORE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save(rows: list[dict]) -> None:
    STORE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STORE.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    tmp.replace(STORE)


def sig() -> str:
    """Changes when the board does, so an open page on the other device reloads (fold.js, /api/live)."""
    try:
        return f" drop{STORE.stat().st_mtime_ns}"
    except OSError:
        return ""


def where_from(user_agent: str) -> str:
    """phone or laptop, from the browser that added it."""
    return "phone" if re.search(r"iPhone|iPad|Android|Mobile", user_agent or "") else "laptop"


def safe_name(name: str) -> str:
    name = re.sub(r"[^\w.\- ]+", "_", Path(name or "file").name).strip(" .") or "file"
    return name[:120]


def add(text: str = "", files: list[dict] | None = None, came: str = "laptop") -> list[dict]:
    """Adds what you put in the box: the text as one row (a link when it's just a web address), each file as its own
    row with the text as its note. Returns the new rows. Raises ValueError with a plain reason."""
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
        for f in files:
            iid = uuid.uuid4().hex[:12]
            name = safe_name(f["name"])
            (FILES / f"{iid}-{name}").write_bytes(f["data"])
            kind = f.get("type") or ""
            new.append({"id": iid, "kind": "photo" if kind in IMAGES or re.search(r"\.(png|jpe?g|gif|webp|heic)$", name, re.I) else "file",
                        "name": name, "type": kind, "size": len(f["data"]), "note": text, "from": came, "at": now})
    else:
        new.append({"id": uuid.uuid4().hex[:12], "kind": "link" if LINK.match(text) else "text", "text": text,
                    "from": came, "at": now})
    with _lock:
        _save(new + items())
    return new


def get(iid: str) -> dict | None:
    return next((x for x in items() if x["id"] == iid), None)


def file_of(item: dict) -> Path:
    return FILES / f"{item['id']}-{item['name']}"


def clear(iid: str) -> bool:
    """Takes a row off the board, with its file."""
    with _lock:
        rows = items()
        gone = [x for x in rows if x["id"] == iid]
        if not gone:
            return False
        _save([x for x in rows if x["id"] != iid])
    if gone[0].get("name"):
        file_of(gone[0]).unlink(missing_ok=True)
    return True


def handed(item: dict) -> tuple[str, list[dict]]:
    """What giving a row to an agent sends: a first message and the file, when there is one."""
    if item["kind"] in ("text", "link"):
        return f"From my Drop:\n\n{item['text']}", []
    msg = f"From my Drop: {item['name']}" + (f" ({item['note']})" if item.get("note") else "")
    return msg, [{"name": item["name"], "type": item.get("type") or "", "data": file_of(item).read_bytes()}]


def size(n: int) -> str:
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{max(1, round(n / 1024))} KB"


def section(when) -> dict:
    """Home's Drop section: closed until you open it (owner, 2026-12-01), the box on top, then the rows."""
    rows = []
    for x in items():
        r = {"id": x["id"], "kind": x["kind"], "came": f"{x['from']} · {when(x['at'])}"}
        if x["kind"] in ("text", "link"):
            r["text"] = x["text"]
        else:
            r |= {"name": x["name"], "note": x.get("note") or "", "size": size(x["size"]), "href": f"/drop/{x['id']}/file"}
        rows.append(r)
    return {"title": "Drop", "icon": "content_paste", "count": len(rows), "drop": {"rows": rows}}
