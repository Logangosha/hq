"""run-tests: HQ runs the tester's tests on a drafted change, in a scratch copy (hq/trial.py)."""
import json
import site
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # HQ's folder, for hq.trial
sys.path.append(site.getusersitepackages())  # HQ's own packages (yaml): a skill runs isolated (-I), without them

from hq.trial import BadTests, report, run_tests  # noqa: E402

job = json.load(sys.stdin)
try:
    got = run_tests(job["inputs"]["draft"], job["inputs"]["tests"])
except BadTests as e:
    print(json.dumps({"result": f"## Summary\nHQ couldn't run the tests: {e}.\n\n## Test-results\nNot run: {e}.\n\n"
                                f"## Failures\nnone\n\n## Test-problems\n{e}\n\n## Outcome\nbad",
                      "summary": f"Tests can't be run: {e}"[:90]}))
    sys.exit()
results = got["results"]
failed = [r for r in results if not r["ok"]]
summary = (f"All {len(results)} tests passed" if not failed else f"{len(failed)} of {len(results)} tests failed") \
          + f" ({got['tokens']:,} tokens)."
print(json.dumps({"result": f"## Summary\n{summary}\n\n## Test-results\n{report(results)}\n\n## Failures\n"
                            f"{report(results, only_failed=True) if failed else 'none'}\n\n## Test-problems\nnone\n\n"
                            f"## Outcome\n{'fail' if failed else 'pass'}",
                  "summary": summary[:90]}))
