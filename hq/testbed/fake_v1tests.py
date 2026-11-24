"""T131's stand-in for python -m hq.v1tests (HQ_TEST_V1TESTS): three quick tests, the second fails, written to HQ's
data/tests-run.json the way the real run writes them."""
import subprocess
import sys
import time

from hq.domains import ROOT
from hq.testrun import Progress

# Like the real run (hq/v1tests.py outer), it starts a Python of its own that prints, handing it nothing for its output.
# Under pythonw that one has no output at all and died on its first line, so the run never started (owner, 2026-11-24):
# here it must answer, or nothing is written and T131 fails.
mark = ROOT / "data" / "fake-v1tests-inner.txt"
mark.unlink(missing_ok=True)
subprocess.run([sys.executable, "-c", "import sys; sys.stdout.reconfigure(encoding='utf-8'); print('inner'); "
                f"open({str(mark)!r}, 'w').write('inner')"], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
if not mark.exists():
    sys.exit(f"the tests' own Python died at once ({sys.executable})")
mark.unlink()
time.sleep(8)  # the real run makes its scratch copy first, writing nothing: the chat's card says starting meanwhile


def ok():
    """Add a domain: a stand-in."""


def bad():
    """Crossing domains: a stand-in that fails."""


TESTS = [("T1", ok), ("T13", bad), ("T130", ok)]
p = Progress(ROOT / "data" / "tests-run.json", "fast", TESTS)
for tid, fn in TESTS:
    p.start(tid)
    time.sleep(4)
    p.end(tid, fn is ok, 4, "" if fn is ok else "helper's write wasn't denied")
p.finish()
