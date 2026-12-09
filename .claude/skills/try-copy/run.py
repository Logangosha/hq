"""try-copy: a copy of HQ to build and try a change in (step 6b-3, owner 2026-12-08; hq/trycopy.py). No tokens."""
import json
import site
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # HQ's folder, for hq.trycopy
sys.path.append(site.getusersitepackages())  # HQ's own packages (yaml): a skill runs isolated (-I), without them

from hq import trycopy  # noqa: E402

do = str((json.load(sys.stdin).get("inputs") or {}).get("do") or "")
say = lambda summary, result=None: print(json.dumps({"summary": summary[:120], "result": result or summary}))
if do in ("start", "fresh"):
    if do == "fresh":
        trycopy.remove()
    at = trycopy.start()
    s = trycopy.state()
    if not s["running"]:
        say("The try copy didn't start", f"The try copy is made at {s['folder']} but its HQ didn't answer at {at}")
    else:
        up_to = trycopy.LAST
        note = (f" It caught up with HQ's newer commits ({len(up_to['caught'])} files), its own work kept." if up_to.get("caught") else
                f" It couldn't catch up with HQ: HQ changed the same lines in {', '.join(up_to['clash'])}; it's as it was. Tell the person." if up_to.get("clash") else "")
        say(f"Try copy running at {at}", f"The try copy runs at {at} (sample data only). Its folder, the place for the job: {s['folder']}." + note)
elif do == "changes":
    c = trycopy.changes()
    if not c["files"]:
        say("Nothing changed in the try copy yet")
    else:
        diff = c["diff"] if len(c["diff"]) <= 8000 else c["diff"][:8000] + "\n… (cut: the rest is in the copy)"
        say(f"{len(c['files'])} changed in the try copy: " + ", ".join(c["files"])[:80],
            f"Changed in the try copy ({len(c['files'])}): " + ", ".join(c["files"]) + "\n\n" + diff)
elif do == "stop":
    trycopy.stop()
    say("Stopped the try copy's HQ (the copy is kept)")
elif do == "remove":
    trycopy.remove()
    say("Removed the try copy")
else:
    print(json.dumps({"errors": {"do": "start, changes, stop, fresh or remove"}}))
