"""check-parts: run every check on a draft, as if it were written. Writes nothing."""
import json
import site
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # HQ's folder, for hq.drafts
sys.path.append(site.getusersitepackages())  # HQ's own packages (yaml): a skill runs isolated (-I), without them

from hq.drafts import DraftError, checked, describe, failure_lines, parse  # noqa: E402

job = json.load(sys.stdin)
if not (job["inputs"].get("draft") or "").strip():  # no draft (owner, 2026-12-07): the parts as they are now, after part-manager's job wrote them
    from hq.checks import run_checks  # noqa: E402
    found = [f for f in run_checks() if not (f.get("rule") == "C18" and f.get("part") == "the record")]
    if found:
        lines = "\n".join(f"- {f['rule']} · {f.get('domain', '')}/{f.get('part', '')}: {f.get('what', '')}" for f in found[:40])
        print(json.dumps({"result": f"## Summary\n{len(found)} check{'s' if len(found) != 1 else ''} fail as things are now.\n\n## Fails\n{lines}\n\n## Outcome\nfail",
                          "summary": f"{len(found)} check{'s' if len(found) != 1 else ''} fail as things are now"}))
    else:
        print(json.dumps({"result": "## Summary\nEvery check passes as things are now.\n\n## Outcome\npass", "summary": "Every check passes as things are now"}))
    sys.exit()
try:
    files = parse(job["inputs"]["draft"])
except DraftError as e:  # a fail, not a refusal: in part-rollout it goes back to part-manager to fix
    print(json.dumps({"result": f"## Summary\nThe draft can't be read: {e}.\n\n## Fails\n- {e}\n\n## Outcome\nfail",
                      "summary": f"The draft can't be read: {e}"[:90]}))
    sys.exit()
fails = checked(files)
what = describe(files)
if fails:
    lines = "\n".join(f"- {l}" for l in failure_lines(fails))
    print(json.dumps({"result": f"## Summary\n{len(fails)} check{'s' if len(fails) != 1 else ''} would fail ({what}).\n\n## Fails\n{lines}\n\n## Outcome\nfail",
                      "summary": f"{len(fails)} check{'s' if len(fails) != 1 else ''} would fail: {job['inputs'].get('change') or 'the change'}"[:90]}))
else:
    print(json.dumps({"result": f"## Summary\nEvery check passes with this draft ({what}).\n\n## Outcome\npass",
                      "summary": f"Checks pass: {job['inputs'].get('change') or 'the change'}"[:90]}))
