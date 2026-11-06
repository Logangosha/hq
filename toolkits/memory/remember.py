"""remember (memory toolkit): one memory, the standard way. Reads its inputs and what HQ found in memory (the open fact
under the same key, or the row named by id); returns memory actions. HQ checks and does them."""
import calendar
import json
import re
import sys
from datetime import date, timedelta

got = json.load(sys.stdin)
i, found = got["inputs"], (got["sources"].get("memory") or {}).get("rows") or []
say = lambda a, s: print(json.dumps({"actions": a, "summary": s}, ensure_ascii=False))
mem = lambda **a: {"memory": {"source": "memory", **a}}
split = lambda v: [x.strip() for x in str(v or "").split(",") if x.strip()]


def ask_again(v: str) -> str | None:
    """HQ review's time (1 week, 3 months, 2 years, never) as the date a line comes back; None if it isn't one."""
    v = str(v).strip().lower()
    if v == "never":
        return v
    m = re.fullmatch(r"(\d+) (week|month|year)s?", v)
    if not m:
        return None
    n, unit, today = int(m[1]), m[2], date.today()
    if unit == "week":
        return (today + timedelta(weeks=n)).isoformat()
    months = today.year * 12 + today.month - 1 + n * (12 if unit == "year" else 1)
    y, mo = divmod(months, 12)
    return date(y, mo + 1, min(today.day, calendar.monthrange(y, mo + 1)[1])).isoformat()


if i.get("checked"):  # HQ review: the lines you answered, each with its time: 41 1 year, 57 2 weeks, 60 never
    acts, said = [], []
    for x in split(i["checked"]):
        rid, _, t = x.partition(" ")
        when = ask_again(t)
        if not rid.lstrip("#").isdigit() or not when:
            print(json.dumps({"errors": {"checked": f"{x}: an id and a time, like 41 1 year or 60 never"}}))
            sys.exit()
        acts.append(mem(do="checked", id=int(rid.lstrip("#")), ask_again=when))
        said.append(f"#{rid.lstrip('#')} {t.strip()}")
    say(acts, "Checked " + ", ".join(said) + ".")
    sys.exit()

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
    elif c == "restore":  # HQ review's Undo: an archived line back as it was
        say([mem(do="restore", id=row["id"])], f"Restored {name}.")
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

again = ask_again(i["ask_again"]) if i.get("ask_again") else None
if i.get("ask_again") and not again:
    print(json.dumps({"errors": {"ask_again": "a time, like 3 months or never"}}))
    sys.exit()
kind, today = i["kind"], date.today().isoformat()
extra = {k: v for k, v in {"status": i.get("status") or ("raw" if kind == "idea" else None), "gist": i.get("gist"),
                           "topics": split(i.get("topics")), "people": split(i.get("people")),
                           "frame": i.get("frame") if i.get("frame") != "none" else None,
                           "checked": today if again else None, "ask_again": again}.items() if v}
row = {"kind": kind, "subject": i["subject"], "title": i["title"], "date": i.get("date") or today,
       "source": i.get("source") or "you", "extra": extra, "pinned": i.get("pin") == "yes"}
add = {"do": "add", "row": row}
actions, said = [], ""
if kind == "fact":
    row["key"] = (i.get("key") or i["title"]).strip().lower()
    row["true_from"] = i.get("true_from") or today
    row["text"] = i.get("text")
    # HQ found the fact open under this key: it's true until the new one starts. Only that key: with no `key` given HQ
    # finds the whole subject, and closing all of it hid live lines (owner, 2026-11-06: *Wife's name*, the work skills)
    found = [r for r in found if r.get("kind") == "fact" and not r.get("true_until") and str(r.get("key") or "").strip().lower() == row["key"]]
    for old in found:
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
