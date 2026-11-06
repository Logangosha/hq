"""recall (memory toolkit): the memories HQ's search found, as short lines. This domain's memory is `memory`; another
domain's it may read comes as "<domain>/memory", and its lines say where they're from (gauchat-finances #3).
`used` comes back as a bump (strength) to each memory it names; with nothing else asked, it only does that."""
import json
import sys

got = json.load(sys.stdin)
i = got["inputs"]
mems = {k: v.get("rows") or [] for k, v in got["sources"].items() if isinstance(v, dict) and "rows" in v}
home = {k.rpartition("/")[0]: k for k in mems if "/" in k}  # another domain -> its memory's source name

rows = sorted((r | {"from": k} for k, rs in mems.items() for r in rs), key=lambda r: r.get("score", 0))
answered = [r for r in rows if r.get("answered")]  # review: lines you answered, not due yet
rows = [r for r in rows if not r.get("answered")]
limit = int(i.get("limit") or 10)

bumps = {}
for x in str(i.get("used") or "").replace(" ", "").replace("#", "/").split(","):
    dom, _, n = x.rpartition("/")
    src = home.get(dom) if dom else "memory"
    if n.isdigit() and src:
        bumps.setdefault(src, []).append(int(n))
actions = [{"memory": {"source": s, "do": "bump", "ids": ids}} for s, ids in bumps.items()]


def ref(r: dict) -> str:
    return f"{r['domain']} #{r['id']}" if r.get("domain") else f"#{r['id']}"


def line(r: dict) -> str:
    extra = r.get("extra") or {}
    if r["kind"] == "fact":
        what = f"{r['title']}: {r.get('text') or ''}".rstrip(": ")
        until = f" until {r['true_until']}" if r.get("true_until") else ""
        when = f"since {r.get('true_from') or r['date']}{until}"
    else:
        what = r["title"] + (f" ({extra['status']})" if extra.get("status") else "")
        when = r["date"]
    gist = extra.get("gist") or (r.get("text") if r["kind"] != "fact" else "") or ""
    gist = f" · {gist[:120]}" if gist and gist != r["title"] else ""
    pin = " · pinned" if r.get("pinned") else ""
    guide = f" · guides us: {extra['frame']}" if extra.get("frame") else ""
    checked = f" · checked {extra['checked']}, " + ("not asked again" if extra.get("ask_again") == "never" else f"asked again {extra.get('ask_again')}") if extra.get("checked") else ""
    used = ""
    if i.get("review"):  # HQ review 3a: how much a line is used, so hardly used ones can come up
        used = f" · used {r['uses']}×, last {r['last_used']}" if r.get("uses") and r.get("last_used") else f" · never used, saved {r['date']}"
    return f"- {ref(r)} {r['kind']} · {what}{gist} · {when}{guide}{checked}{used}{pin}"


def answered_line(r: dict) -> str:
    extra = r.get("extra") or {}
    text = f": {r['text'][:80]}" if r.get("text") else ""
    again = "not asked again" if extra.get("ask_again") == "never" else f"asked again {extra.get('ask_again')}"
    return f"- {ref(r)} {r['title']}{text} · {again}"


only_used = bumps and not any(i.get(k) not in (None, "") for k in ("words", "subject", "kind", "frame", "since", "until", "as_of",
                                                                   "open", "review"))
if only_used:  # just marking what went into an answer: no search lines back (23b 4: they cost tokens no one reads)
    summary = result = ""
elif i.get("open") is not None:
    mine = mems.get("memory") or []  # open: this domain's memory, by id
    if not mine:
        print(json.dumps({"errors": {"open": f"there's no memory #{i['open']}"}}))
        sys.exit()
    r = mine[0]
    body = [line(r)]
    if r.get("kind") == "document":  # a document: its card only, never the file
        body += ["", r.get("card_text") or "(no card)", "", f"File: {r.get('file')}"]
    elif r.get("words"):
        body += ["", r["words"].strip()]
    elif r.get("text"):
        body += ["", r["text"]]
    result = f"## Summary\n#{r['id']} {r['title']}\n\n## Memory\n" + "\n".join(body) + "\n"
    summary = f"Opened #{r['id']} {r['title']}"
else:
    rows = rows[:limit]
    asked = i.get("words") or (f"what guides us ({i['frame']})" if i.get("frame") else "everything")
    when = f" as of {i['as_of']}" if i.get("as_of") else ""
    summary = f"Found {len(rows)} for {asked}{when}" if rows else f"Nothing found for {asked}{when}"
    result = f"## Summary\n{summary}.\n" + ("\n## Found\n" + "\n".join(line(r) for r in rows) + "\n" if rows else "")
    if answered:
        result += "\n## Answered, not due yet\nDon't ask these again through another line.\n" + "\n".join(answered_line(r) for r in answered) + "\n"
if bumps:
    used = ", ".join(f"{s.rpartition('/')[0] + ' ' if '/' in s else ''}#{n}" for s, ids in bumps.items() for n in ids)
    summary = f"Used {used}" if only_used else f"{summary}; used {used}"
    result = result or f"## Summary\n{summary}.\n"
print(json.dumps({"actions": actions, "summary": summary, "result": result}, ensure_ascii=False))
