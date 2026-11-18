"""What guides us (step 23b slice 12): the memory lines labelled with a frame (`extra.frame`), read from every domain's
memory and shown together on General's page, tagged by area. Never copied: each line stays in its own domain."""
import json

from hq import memory
from hq.domains import load_domains
from hq.parts import load_sources

FRAMES = [(f, {"season": "This season"}.get(f, f.capitalize())) for f in memory.FRAMES]  # (frame, what the page says)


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
