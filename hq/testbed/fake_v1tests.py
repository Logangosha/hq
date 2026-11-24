"""T131's stand-in for python -m hq.v1tests (HQ_TEST_V1TESTS): three quick tests, the second fails, written to HQ's
data/tests-run.json the way the real run writes them."""
import time

from hq.domains import ROOT
from hq.testrun import Progress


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
