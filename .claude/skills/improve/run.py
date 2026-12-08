"""improve: Improve HQ's list, for advisor (owner, 2026-12-07): add, list, close, open (hq/helping.py). No tokens."""
import json
import site
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # HQ's folder, for hq.helping
sys.path.append(site.getusersitepackages())  # HQ's own packages (yaml): a skill runs isolated (-I), without them

from hq import helping  # noqa: E402

i = (json.load(sys.stdin).get("inputs") or {})
do = str(i.get("do") or "")
say = lambda summary, result=None: print(json.dumps({"summary": summary[:120], "result": result or summary}))
if do == "add":
    kind, text = str(i.get("kind") or ""), str(i.get("text") or "").strip()
    errors = {k: why for k, why, bad in (("kind", "broke, friction or idea", kind not in helping.KINDS), ("text", "what it is, in their words", not text)) if bad}
    if errors:
        print(json.dumps({"errors": errors}))
        sys.exit()
    n = helping.send(kind, text, "", page="Advisor")
    say(f"Added #{n} to Improve HQ: {text[:80]}", f"Added line #{n} to Improve HQ ({helping.KINDS[kind][0]}), open: {text}")
elif do == "list":
    closed = str(i.get("closed") or "no").lower() in ("yes", "true", "1")
    rows = helping.items(closed)
    lines = [f"#{r['id']} · {r['kind_name']} · " + (f"closed {r['when_closed']}" + (f" ({r['why']})" if r["why"] else "") if closed else f"open since {r['when']}")
             + (f" · from {r['page']}" if r["page"] else "") + f": {r['text']}" for r in rows]
    what = "closed" if closed else "open"
    say(f"{len(rows)} {what} on Improve HQ", (f"{len(rows)} {what} on Improve HQ:\n" + "\n".join(lines)) if rows else f"Nothing {what} on Improve HQ")
elif do in ("close", "open"):
    try:
        n = int(float(str(i.get("line") or "")))
    except ValueError:
        print(json.dumps({"errors": {"line": "the line's number, from list"}}))
        sys.exit()
    if not helping.set_state(n, "closed" if do == "close" else "open", str(i.get("why") or "")):
        print(json.dumps({"errors": {"line": f"no line #{n}, or it's already {'closed' if do == 'close' else 'open'}"}}))
        sys.exit()
    say(f"{'Closed' if do == 'close' else 'Opened again'} #{n} on Improve HQ")
else:
    print(json.dumps({"errors": {"do": "add, list, close or open"}}))
