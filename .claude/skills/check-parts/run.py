"""check-parts: run every check on a draft, as if it were written. Writes nothing."""
import json
import site
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # HQ's folder, for hq.drafts
sys.path.append(site.getusersitepackages())  # HQ's own packages (yaml): a skill runs isolated (-I), without them

from hq.drafts import DraftError, checked, describe, failure_lines, parse  # noqa: E402

job = json.load(sys.stdin)
try:
    files = parse(job["inputs"]["draft"])
except DraftError as e:
    print(json.dumps({"errors": {"draft": str(e)}}))
    sys.exit()
fails = checked(files)
what = describe(files)
if fails:
    lines = "\n".join(f"- {l}" for l in failure_lines(fails))
    print(json.dumps({"result": f"## Summary\n{len(fails)} check{'s' if len(fails) != 1 else ''} would fail ({what}).\n\n## Fails\n{lines}\n\n## Outcome\nfail",
                      "summary": f"{len(fails)} check{'s' if len(fails) != 1 else ''} would fail: {job['inputs']['change']}"[:90]}))
else:
    print(json.dumps({"result": f"## Summary\nEvery check passes with this draft ({what}).\n\n## Outcome\npass",
                      "summary": f"Checks pass: {job['inputs']['change']}"[:90]}))
