"""add-part: check a draft that adds parts, then hand it to HQ as an act on hq/definitions (it waits at part-check)."""
import json
import site
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # HQ's folder, for hq.drafts
sys.path.append(site.getusersitepackages())  # HQ's own packages (yaml): a skill runs isolated (-I), without them

from hq.drafts import DraftError, checked, describe, failure_lines, is_new, parse  # noqa: E402

job = json.load(sys.stdin)
change, draft = job["inputs"]["change"], job["inputs"]["draft"]
try:
    files = parse(draft)
except DraftError as e:
    print(json.dumps({"errors": {"draft": str(e)}}))
    sys.exit()
if not any(is_new(f) for f in files):
    print(json.dumps({"errors": {"draft": "add-part adds a part, but every file in this draft already exists"}}))
    sys.exit()
fails = checked(files)
if fails:
    print(json.dumps({"errors": {"draft": "checks would fail, so nothing was sent for an OK: " + "; ".join(failure_lines(fails))}}))
    sys.exit()
print(json.dumps({"actions": [{"act": {"source": "definitions", "act": "add", "row": {
    "change": change, "files": draft, "checks": f"Every check (C0–C18) passes with this change ({describe(files)})"}}}],
    "summary": change[:90]}))
