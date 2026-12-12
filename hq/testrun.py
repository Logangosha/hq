"""The live Tests block (owner, 2026-11-23): python -m hq.v1tests writes how its run is going to data/tests-run.json in
your HQ (never the scratch copy's): which set, every test in order (id, short name, status, seconds), what HQ saw when one
failed, start and end. Home shows it under Running while the run goes and for an hour after; the block keeps itself
current every few seconds. hq.v1tests imports this, so it never imports hq.web."""
import json
import os
import re
import time
from pathlib import Path

from hq.domains import ROOT

FILE = ROOT / "data" / "tests-run.json"
KEEP = 3600  # an ended run shows for an hour
STALE = 1800  # no word from a run for half an hour: it was stopped (its window closed)


def short_name(doc: str | None) -> str:
    """A test's short name: the first phrase of its docstring ("Lewis reads aloud (12e-8c, ...": Lewis reads aloud)."""
    first = re.split(r" \(|: |\. |;", " ".join((doc or "").split()), maxsplit=1)[0]
    return first.rstrip(".:") or "?"


class Progress:
    """The run's file, written at the start (all to do), as each test starts and ends, and at the end."""

    def __init__(self, path: Path | str | None, which: str, tests: list[tuple[str, object]], folder: str = "", live: bool = False):
        self.path = Path(path) if path else None
        self.run = {"which": which, "folder": folder, "live": live, "started": time.time(), "updated": time.time(), "ended": None,
                    "tests": [{"id": tid, "name": short_name(getattr(fn, "__doc__", "")), "status": "todo", "seconds": None,
                               "saw": ""} for tid, fn in tests]}
        self.write()

    def _test(self, tid: str) -> dict:
        return next(t for t in self.run["tests"] if t["id"] == tid)

    def start(self, tid: str) -> None:
        self._test(tid)["status"] = "running"
        self.write()

    def end(self, tid: str, ok: bool, seconds: float, saw: str = "") -> None:
        self._test(tid).update(status="passed" if ok else "failed", seconds=round(seconds), saw="" if ok else saw)
        self.write()

    def finish(self) -> None:
        for t in self.run["tests"]:
            if t["status"] == "running":
                t["status"] = "todo"  # stopped inside it
        self.run["ended"] = time.time()
        self.write()

    def write(self) -> None:
        if not self.path:
            return
        self.run["updated"] = time.time()
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.run, indent=1), encoding="utf-8")
            os.replace(tmp, self.path)
            if self.run.get("folder"):  # a run in an item's copy is kept, so its chat shows each run in its place (step 9)
                keep = self.path.parent / "test-runs" / f"{self.run['started'] * 1000:.0f}.json"
                keep.parent.mkdir(exist_ok=True)
                tmp.write_text(json.dumps(self.run), encoding="utf-8")
                os.replace(tmp, keep)
        except OSError:
            pass  # HQ's page misses one update; the tests go on


KEPT = FILE.parent / "test-runs"


def runs_in(folder: str, kept: Path = KEPT) -> list[dict]:
    """Every kept run in this folder (an item's copy), oldest first; one that stopped without a word counts as ended."""
    out = []
    for f in sorted(kept.glob("*.json")) if kept.is_dir() and folder else []:
        try:
            run = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if Path(run.get("folder") or "-") == Path(folder):
            if not run.get("ended") and time.time() - run.get("updated", 0) > STALE:
                run["ended"], run["stopped"] = run.get("updated", 0), True
            out.append(run)
    return out


def read(path: Path = FILE, now: float | None = None) -> dict | None:
    """The run to show: going, or ended less than an hour ago. A run that stopped without saying so counts as ended
    when it was last heard from."""
    try:
        run = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    now = time.time() if now is None else now
    if not run.get("ended") and now - run.get("updated", 0) > STALE:
        run["ended"], run["stopped"] = run.get("updated", 0), True
    if run.get("ended") and now - run["ended"] > KEEP:
        return None
    return run


def sig(path: Path = FILE) -> str:
    """For Home's reload: changes when a run starts or ends, not per test (the block refreshes itself)."""
    run = read(path)
    return f"tests:{run['started']:.0f}:{'ended' if run.get('ended') else 'going'}" if run else ""


WHICH = {"fast": "the fast set", "all": "everything", "ai": "the ones with AI"}


def starting(inputs: dict) -> dict:
    """The Tests block before a v1-tests run's first word (it makes its scratch copy first): no rows yet, still going."""
    just = [t.upper() for t in re.findall(r"[Tt]\d+", inputs.get("just") or "")]
    which = ("just " + ", ".join(["T1"] + [t for t in just if t != "T1"])) if just else         {"fast": "the fast set", "everything": "everything", "ai": "the ones with AI"}.get(inputs.get("set") or "fast", "the fast set")
    return {"type": "tests", "which": which, "state": "starting", "ended": False, "counts": "Making a scratch copy of HQ…",
            "n": {"passed": 0, "failed": 0, "running": 0, "todo": 0}, "total": 0, "pass_pct": 0, "fail_pct": 0, "rows": []}


def block(run: dict) -> dict:
    """The Tests block: header, count line, bar, filters, one row per test (failures first)."""
    tests = run["tests"]
    n = {s: sum(t["status"] == s for t in tests) for s in ("passed", "failed", "running", "todo")}
    rows = [t for t in tests if t["status"] == "failed"] + [t for t in tests if t["status"] != "failed"]
    if run.get("ended"):
        mins = round((run["ended"] - run["started"]) / 60)
        state = ("stopped " if run.get("stopped") else "ended ") + time.strftime("%H:%M", time.localtime(run["ended"])) + f" · {mins} min"
    else:
        state = f"{round((time.time() - run['started']) / 60)} min so far"
    total = len(tests) or 1
    return {"type": "tests", "which": WHICH.get(run["which"], run["which"]), "state": state, "ended": bool(run.get("ended")),
            "counts": f"{n['passed']} passed · {n['failed']} failed · {n['running']} running · {n['todo']} to do",
            "n": n, "total": len(tests), "pass_pct": round(100 * n["passed"] / total, 1),
            "fail_pct": round(100 * n["failed"] / total, 1), "rows": rows}
