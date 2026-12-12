"""setup-work: a place's notes, for advisor (step 9 slice 2, owner 2026-12-12): read, save, add, list (hq/helping.py).
No tokens."""
import json
import site
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # HQ's folder, for hq.helping
sys.path.append(site.getusersitepackages())  # HQ's own packages (yaml): a skill runs isolated (-I), without them

from hq import helping  # noqa: E402

i = (json.load(sys.stdin).get("inputs") or {})
do, place, text = str(i.get("do") or ""), str(i.get("place") or "").strip().lower(), str(i.get("text") or "").strip()
say = lambda summary, result=None: print(json.dumps({"summary": summary[:120], "result": result or summary}))


def errors(e: dict) -> None:
    print(json.dumps({"errors": e}))
    sys.exit()


if do == "list":
    got = helping.noted_places()
    say(f"Places with notes: {len(got)}", "Places with notes: " + ", ".join(got) if got else "No place has notes yet")
    sys.exit()
if do not in ("read", "save", "add"):
    errors({"do": "read, save, add or list"})
if not helping.PLACE.fullmatch(place):
    errors({"place": "a place's short name: hq, a domain (careatc), or a one-off (resume)"})
if do == "read":
    notes = helping.place_guide(place)
    say(f"{place}'s notes" if notes else f"{place} has no notes yet", notes or f"{place} has no notes yet: ask how we work there before a change")
elif not text:
    errors({"text": "the whole notes, in their words" if do == "save" else "the one line to add"})
elif do == "save":
    f = helping.save_notes(place, text)
    say(f"Saved {place}'s notes", f"Saved {place}'s notes ({f})")
else:
    f = helping.add_note(place, text)
    say(f"Added a line to {place}'s notes", f"Added to {place}'s notes ({f}): {text}")
