"""Show it, don't just tell it (3d, owner 2026-11-27/28: a three.js page of the sauna shell came back as pasted code).
A skill of the visuals toolkit (make-visual) returns a `made` action, a file to show you: its name, kind, one-line note
and contents. HQ checks it and writes it, and only there: <domain>/made/<run>/<name>, never HQ's gate files, a domain's
data/ or anywhere else. The chat draws it as a file block with Preview (a new window, served by HQ fenced off with a
sandbox, so its scripts can't use HQ: no cookies, no same origin, and HQ refuses presses from any other page) and
Download."""
import json
import re
from pathlib import Path

KINDS = ("page", "diagram", "image", "3d", "other")
TYPES = {".html": "text/html", ".htm": "text/html", ".svg": "image/svg+xml", ".md": "text/markdown", ".txt": "text/plain",
         ".json": "application/json", ".csv": "text/csv", ".js": "text/javascript", ".css": "text/css"}
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,80}$")
MAX = 2_000_000  # characters: a page or a drawing, not a video
LIST = ".made.json"  # what's in a run's folder: each file's name, kind, note and size, for the chat's block
FENCE = "sandbox allow-scripts allow-popups allow-pointer-lock allow-modals allow-downloads"  # no allow-same-origin: never HQ's


def check(m: dict, skill: str, deny) -> dict:
    """One made action, checked before anything is written (all or nothing, like every action)."""
    m = m if isinstance(m, dict) else {}
    name = " ".join(str(m.get("name") or "").split())
    if not NAME.match(name) or ".." in name:
        deny(f"{skill} made a file named {name!r}: a plain name with letters, numbers, - and _, and its kind's ending")
    ext = Path(name).suffix.lower()
    if ext not in TYPES:
        deny(f"{skill} made {name}: HQ shows {', '.join(TYPES)} files")
    content = m.get("content")
    if not isinstance(content, str) or not content.strip():
        deny(f"{skill} made {name} with nothing in it")
    if len(content) > MAX:
        deny(f"{skill} made {name} at {len(content):,} characters: {MAX:,} at most")
    kind = str(m.get("kind") or "other").lower()
    return {"name": name, "kind": kind if kind in KINDS else "other", "note": " ".join(str(m.get("note") or "").split())[:200],
            "content": content}


def folder(domain: dict, rid: int) -> Path:
    return Path(domain["folder"]) / "made" / str(int(rid))


def write(domain: dict, rid: int, items: list[dict], session: str = "") -> list[dict]:
    """Write the checked files into the run's folder; what was written, without the contents. The same name made again
    in the same chat is that file's next version (owner, 2026-11-29: *instead of a whole new one, modify the original*);
    every version stays, each in its own run's folder."""
    out = folder(domain, rid)
    out.mkdir(parents=True, exist_ok=True)
    shown = []
    for m in items:
        p = out / m["name"]
        p.write_text(m["content"], encoding="utf-8", newline="\n")
        before = versions(domain, session, m["name"]) if session else []
        shown.append({"name": m["name"], "kind": m["kind"], "note": m["note"], "size": p.stat().st_size, "session": session,
                      "version": len(before) + 1})
    (out / LIST).write_text(json.dumps(shown, ensure_ascii=False, indent=1), encoding="utf-8")
    return shown


def files(domain: dict, rid: int) -> list[dict]:
    try:
        return json.loads((folder(domain, rid) / LIST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def versions(domain: dict, session: str, name: str) -> list[int]:
    """The runs that made this name in this chat, oldest first: its versions."""
    out = []
    for d in (Path(domain["folder"]) / "made").glob("*") if (Path(domain["folder"]) / "made").exists() else []:
        if d.name.isdigit() and any(f["name"] == name and f.get("session") == session for f in files(domain, int(d.name))):
            out.append(int(d.name))
    return sorted(out)


def shown(domain: dict, rid: int) -> list[dict]:
    """A run's files as the chat's block draws them: each with its version and, when a newer one came, which run has it."""
    out = []
    for f in files(domain, rid):
        later = [r for r in versions(domain, f.get("session") or "", f["name"]) if r > rid] if f.get("session") else []
        out.append({k: v for k, v in f.items() if k != "session"} | {"version": f.get("version") or 1, "replaced_by": later[-1] if later else None,
                                                                      "latest_version": (f.get("version") or 1) + len(later)})
    return out


def path_of(domain: dict, rid: int, name: str) -> Path | None:
    """A made file's path, only if it's one HQ listed for that run (never anything else in the folder or above it)."""
    if name not in {f["name"] for f in files(domain, rid)}:
        return None
    p = folder(domain, rid) / name
    return p if p.is_file() and p.resolve().parent == folder(domain, rid).resolve() else None


def size_text(n: int) -> str:
    return f"{n} B" if n < 1024 else f"{n / 1024:.0f} KB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.1f} MB"


HQ_CSS = ("bundle.css", "hq-views.css", "hq.css")
FONTS = ('<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&amp;family=IBM+Plex+Sans:wght@400;500&amp;display=swap">'
         '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:opsz,wght,FILL,GRAD@20..24,300,0,0&amp;display=block">')
LINK = re.compile(r"""<link\b[^>]*?href\s*=\s*["']?(?:https?://(?:localhost|127\.0\.0\.1)(?::\d+)?)?/static/([\w.-]+\.css)(?:\?[^"'\s>]*)?["']?[^>]*>""", re.I)


def with_hq_look(html: str) -> str:
    """A page that links HQ's own stylesheets (a mockup, step 6b-4) gets them inside it, with HQ's fonts: fenced off, a
    Preview can't fetch anything from HQ (owner, 2026-12-08: the first mockup showed plain, with none of HQ's look)."""
    static = Path(__file__).with_name("static")
    used = False

    def inline(m):
        nonlocal used
        name = m.group(1)
        if name not in HQ_CSS:
            return m.group(0)
        used = True
        return "<style>" + (static / name).read_text(encoding="utf-8") + "</style>"
    out = LINK.sub(inline, html)
    if used and "fonts.googleapis.com" not in out:
        out = re.sub(r"(?i)<head[^>]*>", lambda h: h.group(0) + FONTS, out, count=1) if re.search(r"(?i)<head", out) else FONTS + out
    if used:  # HQ's styles hang on class hq, on every real page's body (page.html: class="hq v-dpage")
        out = re.sub(r"(?i)<body\b([^>]*)>", lambda b: f"<body{body_hq(b.group(1))}>", out, count=1)
    return out


def body_hq(attrs: str) -> str:
    m = re.search(r"""(?i)\bclass\s*=\s*(["'])(.*?)\1""", attrs)
    if not m:
        return attrs + ' class="hq"'
    names = m.group(2).split()
    return attrs if "hq" in names else attrs[:m.start(2)] + " ".join(["hq", *names]) + attrs[m.end(2):]
