"""work: the Work list, for advisor (step 8, owner 2026-12-11; was improve, 2026-12-07): add, list, close, open
(hq/helping.py). No tokens of its own: an added item starts its own chat in HQ, or waits Queued."""
import json
import os
import site
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # HQ's folder, for hq.helping
sys.path.append(site.getusersitepackages())  # HQ's own packages (yaml): a skill runs isolated (-I), without them

from hq import helping  # noqa: E402

i = (json.load(sys.stdin).get("inputs") or {})
do = str(i.get("do") or "")
say = lambda summary, result=None: print(json.dumps({"summary": summary[:120], "result": result or summary}))


def errors(e: dict) -> None:
    print(json.dumps({"errors": e}))
    sys.exit()


if do == "add":
    text, place = str(i.get("text") or "").strip(), str(i.get("place") or "hq").strip().lower()
    bad = {k: why for k, why, no in (("text", "what it is, in their words", not text),
                                    ("place", "a place's short name: hq, a domain (careatc), or a new one (lowercase, dashes)", not helping.PLACE.fullmatch(place))) if no}
    if bad:
        errors(bad)
    req = urllib.request.Request(f"http://127.0.0.1:{os.environ.get('HQ_PORT', '8765')}/api/work", method="POST",
                                 data=json.dumps({"text": text, "place": place}).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            got = json.loads(r.read())
    except Exception as x:
        errors({"text": f"HQ didn't take it ({x})"})
    status = helping.STATUSES.get(got["status"], got["status"])
    say(f"Added #{got['id']} to the Work list ({place}), {status}", f"Added #{got['id']} to the Work list, in {place}, {status}: {text}")
elif do == "list":
    closed = str(i.get("closed") or "no").lower() in ("yes", "true", "1")
    place = str(i.get("place") or "").strip().lower()
    first = helping.find(["closed"] if closed else list(helping.OPEN_STATUSES), [place] if place else [], "", 0)
    rows = list(first["lines"])
    for page in range(1, first["last"] + 1):
        rows += helping.find(first["statuses"], first["places"], "", page)["lines"]
    lines = [f"#{r['id']} · {r['place'] or 'to sort'} · {r['status_name']}"
             + ((f" {r['when_closed']}" + (f" ({r['why']})" if r["why"] else "")) if closed else f" · since {r['when']}") + f": {r['text']}" for r in rows]
    what = ("closed" if closed else "open") + (f" in {place}" if place else "")
    say(f"{len(rows)} {what} on the Work list", (f"{len(rows)} {what} on the Work list:\n" + "\n".join(lines)) if rows else f"Nothing {what} on the Work list")
elif do == "place":  # its agent picked an item's place (the Work area, owner 2026-12-13); for hq HQ makes its copy now
    place = str(i.get("place") or "").strip().lower()
    try:
        n = int(float(str(i.get("item") or "")))
    except ValueError:
        errors({"item": "the item's number"})
    if not helping.PLACE.fullmatch(place):
        errors({"place": "a place's short name: hq, a domain (careatc), or a new one (lowercase, dashes)"})
    req = urllib.request.Request(f"http://127.0.0.1:{os.environ.get('HQ_PORT', '8765')}/api/work/{n}/place", method="POST",
                                 data=json.dumps({"place": place}).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            got = json.loads(r.read())
    except urllib.error.HTTPError:
        errors({"item": f"no open item #{n}"})
    except Exception as x:
        errors({"place": f"HQ didn't take it ({x})"})
    say(f"Put #{n} in {place}", f"Put #{n} in {place}.\n\n{got['notes']}" + (f"\n\n{got['copy']}" if got["copy"] else ""))
elif do in ("close", "open"):
    try:
        n = int(float(str(i.get("item") or "")))
    except ValueError:
        errors({"item": "the item's number, from list"})
    if not helping.set_state(n, "closed" if do == "close" else "open", str(i.get("why") or "")):
        errors({"item": f"no item #{n}, or it's already {'closed' if do == 'close' else 'open'}"})
    say(f"{'Closed' if do == 'close' else 'Opened again'} #{n} on the Work list")
else:
    errors({"do": "add, list, close or open"})
