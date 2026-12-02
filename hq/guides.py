"""What guides us (step 23b slice 12): the memory lines labelled with a frame (`extra.frame`), read from every domain's
memory and shown together on General's page, tagged by area. Never copied: each line stays in its own domain."""
import json

from hq import memory
from hq.domains import load_domains
from hq.parts import load_sources

FRAMES = [(f, {"season": "This season"}.get(f, f.capitalize())) for f in memory.FRAMES]  # (frame, what the page says)

# How What guides us is shown (owner, 2026-12-02, drawn in chat: *the section we could show someone to show how and what
# guides us*): Era, Season, Sprint and Today, then Council, then three groups. Lines keep their own frame (nothing moves);
# goals show in Era (it already shows the big goals) and This season in Season.
GROUPS = [("stand", "What we stand for", "explore", "values, principles, commitments, avoid", ["values", "principles", "commitments", "avoid"]),
          ("lessons", "Lessons", "school", "what past choices taught us", ["lessons"]),
          ("someday", "Someday", "star", "dreams and aspirations", ["aspirations", "dreams"])]
KIND = {"values": "value", "principles": "principle", "commitments": "commitment", "avoid": "avoid", "aspirations": "aspiration", "dreams": "dream"}
COUNCIL_KINDS = [("People", ("person",)), ("Books", ("book",)), ("Stories", ("story", "movie", "character")), ("Lenses", ("lens",))]


def council_kind(text: str) -> str:
    """People, Books, Stories, Lenses (or Others), from how the line starts: *Book by Cal Newport. We take: …*"""
    first = text.strip().split(" ", 1)[0].strip(".").lower()
    return next((name for name, starts in COUNCIL_KINDS if first in starts), "Others")


def grouped(guides: dict[str, list[dict]]) -> list[dict]:
    """The three groups, each with its lines (a line keeps its frame, shown as a small tag where the group has several)."""
    return [{"key": k, "title": t, "icon": i, "note": n,
             "lines": [{**l, "sub": KIND[f]} if len(fs) > 1 else l for f in fs for l in guides.get(f) or []]}
            for k, t, i, n, fs in GROUPS]


def area(name: str) -> str:
    return name.removeprefix("gauchat-")  # gauchat-finances reads as finances


def read_guides() -> dict[str, list[dict]]:
    """Each frame's lines, from every domain: open (not archived, not closed), the title without its *Goal:* prefix."""
    out = {f: [] for f, _ in FRAMES}
    for d in load_domains():
        mem = next((s for s in load_sources(d) if memory.is_memory(s)), None)
        path = memory.memory_path(d, mem) if mem else None
        if path is None or not path.exists():
            continue
        with memory.connect(path) as db:
            rows = db.execute("select id, title, text, kind, subject, key, extra from items where archived = 0 and true_until is null"
                              " and json_extract(extra, '$.frame') is not null order by id").fetchall()
        for r in rows:
            extra = json.loads(r["extra"])
            frame = extra["frame"]
            if frame in out:
                title = r["title"].removeprefix("Goal: ")
                out[frame].append({"title": title[:1].upper() + title[1:], "area": area(d["name"]),
                                   "domain": d["name"], "id": r["id"],  # what a season goal names (12d-1)
                                   "text": r["text"] or "", "kind": r["kind"], "subject": r["subject"], "mkey": r["key"] or "",
                                   "done": extra.get("gist") or ""})  # a big goal's done looks like (12d-5b-2)
    return out
