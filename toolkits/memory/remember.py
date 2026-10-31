"""remember (memory toolkit): one memory, the standard way. Reads its inputs and what HQ found in memory (the open fact
under the same key, or the row named by id); returns memory actions. HQ checks and does them."""
import json
import sys
from datetime import date

got = json.load(sys.stdin)
i, found = got["inputs"], (got["sources"].get("memory") or {}).get("rows") or []
say = lambda a, s: print(json.dumps({"actions": a, "summary": s}, ensure_ascii=False))
mem = lambda **a: {"memory": {"source": "memory", **a}}
split = lambda v: [x.strip() for x in str(v or "").split(",") if x.strip()]

if i.get("id") is not None or i.get("change"):
    if i.get("id") is None or not i.get("change"):
        print(json.dumps({"errors": {"id" if i.get("id") is None else "change": "needed to change a memory"}}))
        sys.exit()
    row = next((r for r in found if r["id"] == i["id"]), None)
    if row is None:
        print(json.dumps({"errors": {"id": f"there's no memory #{i['id']}"}}))
        sys.exit()
    c, name = i["change"], f"#{row['id']} {row['title']}"
    if c == "status":
        if not i.get("status"):
            print(json.dumps({"errors": {"status": "needed to change the status"}}))
            sys.exit()
        say([mem(do="status", id=row["id"], status=i["status"])], f"{name} is now {i['status']}.")
    elif c == "frame":
        if not i.get("frame"):
            print(json.dumps({"errors": {"frame": "needed to change the frame (none takes it off)"}}))
            sys.exit()
        off = i["frame"] == "none"
        say([mem(do="frame", id=row["id"], frame="" if off else i["frame"])],
            f"{name} {'taken off What guides us' if off else 'guides us as ' + i['frame']}.")
    elif c in ("pin", "unpin"):
        say([mem(do="pin", id=row["id"], pinned=c == "pin")], f"{'Pinned' if c == 'pin' else 'Unpinned'} {name}.")
    else:
        say([mem(do="archive", id=row["id"])], f"Undone: {name} archived.")
    sys.exit()

missing = {k: "needed to add a memory" for k in ("kind", "subject", "title") if not i.get(k)}
if i.get("kind") == "document" and not i.get("file"):
    missing["file"] = "a document needs its file"
if i.get("kind") == "fact" and not i.get("text"):
    missing["text"] = "a fact needs its value (10, $550)"
if missing:
    print(json.dumps({"errors": missing}))
    sys.exit()

kind, today = i["kind"], date.today().isoformat()
extra = {k: v for k, v in {"status": i.get("status") or ("raw" if kind == "idea" else None), "gist": i.get("gist"),
                           "topics": split(i.get("topics")), "people": split(i.get("people")),
                           "frame": i.get("frame") if i.get("frame") != "none" else None}.items() if v}
row = {"kind": kind, "subject": i["subject"], "title": i["title"], "date": i.get("date") or today,
       "source": i.get("source") or "you", "extra": extra, "pinned": i.get("pin") == "yes"}
add = {"do": "add", "row": row}
actions, said = [], ""
if kind == "fact":
    row["key"] = (i.get("key") or i["title"]).strip().lower()
    row["true_from"] = i.get("true_from") or today
    row["text"] = i.get("text")
    for old in found:  # HQ found the fact open under this key: it's true until the new one starts
        actions.append(mem(do="close", id=old["id"], true_until=row["true_from"]))
        said = f" (was {old.get('text') or old['title']})"
        if (old.get("extra") or {}).get("frame") and not i.get("frame"):  # a new value still guides us
            extra["frame"] = old["extra"]["frame"]
    when = "today" if row["true_from"] == today else row["true_from"]
    summary = f"Saved: {row['title']} {row['text'] or ''} from {when}{said}.".replace("  ", " ")
elif kind == "note":
    row["text"] = i.get("gist") or (i.get("text") or "")[:200]
    add["file_text"] = i.get("text") or ""
    summary = f"Saved the note: {row['title']}."
elif kind == "document":
    row["text"] = i.get("gist") or ""
    add["file_from"] = i["file"]
    if i.get("card"):
        add["card"] = i["card"]
    summary = f"Kept the document: {row['title']}."
else:
    row["text"] = i.get("text")
    summary = f"Saved the {kind}: {row['title']}."
if extra.get("frame"):
    summary = summary[:-1] + f"; guides us as {extra['frame']}."
say(actions + [mem(**add)], summary)
