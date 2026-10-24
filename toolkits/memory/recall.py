"""recall (memory toolkit): the memories HQ's search found, as short lines. `used` comes back as a bump (strength)."""
import json
import sys

got = json.load(sys.stdin)
i, rows = got["inputs"], (got["sources"].get("memory") or {}).get("rows") or []
used = [int(x) for x in str(i.get("used") or "").replace(" ", "").split(",") if x.isdigit()]
actions = [{"memory": {"source": "memory", "do": "bump", "ids": used}}] if used else []


def line(r: dict) -> str:
    extra = r.get("extra") or {}
    if r["kind"] == "fact":
        what = f"{r['title']}: {r.get('text') or ''}".rstrip(": ")
        until = f" until {r['true_until']}" if r.get("true_until") else ""
        when = f"since {r.get('true_from') or r['date']}{until}"
    else:
        what = r["title"] + (f" ({extra['status']})" if extra.get("status") else "")
        when = r["date"]
    gist = extra.get("gist") or (r.get("text") if r["kind"] not in ("fact",) else "") or ""
    gist = f" · {gist[:120]}" if gist and gist != r["title"] else ""
    pin = " · pinned" if r.get("pinned") else ""
    return f"- #{r['id']} {r['kind']} · {what}{gist} · {when}{pin}"


if i.get("open") is not None:
    if not rows:
        print(json.dumps({"errors": {"open": f"there's no memory #{i['open']}"}}))
        sys.exit()
    r = rows[0]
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
    asked = i.get("words") or "everything"
    when = f" as of {i['as_of']}" if i.get("as_of") else ""
    summary = f"Found {len(rows)} for {asked}{when}" if rows else f"Nothing found for {asked}{when}"
    result = f"## Summary\n{summary}.\n" + ("\n## Found\n" + "\n".join(line(r) for r in rows) + "\n" if rows else "")
if used:
    summary += f"; used {', '.join(f'#{x}' for x in used)}"
print(json.dumps({"actions": actions, "summary": summary, "result": result}, ensure_ascii=False))
