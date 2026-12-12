"""restart-hq: bring the try copy's change into HQ, restart HQ when it's safe (step 6b-5, owner 2026-12-08; hq/golive.py)."""
import json
import site
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # HQ's folder, for hq.golive
sys.path.append(site.getusersitepackages())  # HQ's own packages (yaml): a skill runs isolated (-I), without them

from hq import golive  # noqa: E402

got = json.load(sys.stdin)
i = got.get("inputs") or {}
do, why = str(i.get("do") or ""), str(i.get("why") or "").strip()
say = lambda summary, result=None: print(json.dumps({"summary": summary[:120], "result": result or summary}))
if do == "bring":
    if not why:
        print(json.dumps({"errors": {"why": "the change in a few words, with the line's number"}}))
        sys.exit()
    r = golive.bring(why)
    if "live" in r:  # a Work item with its own copy: it waits its turn, HQ makes it live by itself (step 9 slice 4)
        say(r["live"][:120], r["live"])
    elif "refused" in r:
        say("Nothing brought: " + r["refused"][:100], "Nothing was brought: " + r["refused"])
    else:
        say(f"Brought {len(r['brought'])} into HQ (commit {r['commit']})",
            f"Brought into HQ and committed ({r['commit']}): " + ", ".join(r["brought"]) + ". It's live once HQ restarts (do restart).")
elif do == "restart":
    try:
        busy = golive.working(str(got.get("session") or ""))
    except OSError as e:
        say("HQ didn't answer", f"HQ didn't answer ({e}): not restarting")
        sys.exit()
    if busy:
        say("Not restarting: something is working", "Not restarting, something is working: " + ", ".join(busy) + ". Try again when it's done.")
    else:
        golive.restart_later()
        say(f"HQ restarts in {golive.WAIT} s", f"HQ restarts in {golive.WAIT} s; this reply ends with it, and their next message picks the chat up again.")
else:
    print(json.dumps({"errors": {"do": "bring or restart"}}))
