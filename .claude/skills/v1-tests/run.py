"""v1-tests: runs python -m hq.v1tests (hq/v1tests.py) from HQ's folder; its progress goes to HQ's data/tests-run.json
(hq/testrun.py), which HQ shows live. Replies with the Tests block for the run page and the chat, and asks you to look."""
import json
import os
import re
import site
import subprocess
import sys
from pathlib import Path

HQ = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(HQ))  # HQ's folder, for hq.testrun
sys.path.append(site.getusersitepackages())  # HQ's own packages (yaml): a skill runs isolated (-I), without them

from hq import testrun  # noqa: E402

job = json.load(sys.stdin)
inputs = job.get("inputs") or {}
which = inputs.get("set") or "fast"
just = [t.upper() for t in re.findall(r"[Tt]\d+", inputs.get("just") or "")]
if (inputs.get("just") or "").strip() and not just:
    print(json.dumps({"errors": {"just": "test ids like T2 T130"}}))
    sys.exit()
run = testrun.read()
if run and not run.get("ended"):
    print(json.dumps({"errors": {"set": "a test run is already going; it shows under Running on Home"}}))
    sys.exit()
args = {"fast": [], "everything": ["--all"], "ai": ["--ai"]}[which] + just
env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_", "HQ_PORT"))}
module = os.environ.get("HQ_TEST_V1TESTS") or "hq.v1tests"  # test only (T131): a quick stand-in for the real run
out = subprocess.run([sys.executable, "-m", module, *args], cwd=HQ, env=env | {"PYTHONIOENCODING": "utf-8"},
                     capture_output=True, text=True, encoding="utf-8", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
run = testrun.read()
if run is None:
    last = (out.stderr or out.stdout).strip().splitlines()[-1:] or ["no output"]
    print(json.dumps({"result": f"## Summary\nThe tests didn't start: {last[0]}\n\n## Outcome\nfail",
                      "summary": "v1-tests · didn't start", "review": True}))
    sys.exit()
b = testrun.block(run)
n, total = b["n"], b["total"]
summary = (f"v1-tests · {n['failed']} of {total} failed" if n["failed"] else
           f"v1-tests · {n['passed']} of {total} passed" + (f", {n['todo']} not run" if n["todo"] else ""))
print(json.dumps({"result": f"## Summary\n{summary[11:].capitalize()} ({b['which']}, {b['state']}).\n\n## Tests\n```hq-block\n"
                            f"{json.dumps(b)}\n```\n\n## Outcome\n{'fail' if n['failed'] or n['todo'] else 'pass'}",
                  "summary": summary, "review": True}))
