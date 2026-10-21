"""Runs in the background (step 13a). A run starts at once, sits in the current-runs table while it goes (Running),
and lands in the record under the same ID when it ends (History). Pages never wait for it.

Whoever started a run may wait a moment for it (Run waits 0.8 s, so a fast script skill still answers on the form;
an agent's run_skill waits to the end). Input errors reach whoever is still waiting; if no one is, the run is
recorded as stopped with them, so they're never lost."""
import threading
import time

from hq.record import add_current, end_current, reserve_id, write_run

THREADS: dict[int, threading.Thread] = {}
WAITING: set[int] = set()        # runs someone is waiting on right now
ERRORS: dict[int, dict] = {}     # input errors for whoever is waiting


def first_value(values: dict) -> str:
    v = next((str(x) for x in values.values() if x not in (None, "")), "")
    return v if len(v) <= 40 else v[:37] + "…"


def start_skill(domain: dict, skill: dict, values: dict, started_by: str = "human") -> int:
    """Start a skill run in the background; returns its ID at once."""
    rid = reserve_id()
    lead = first_value(values)
    add_current(id=rid, domain=domain["name"], kind="skill", what=skill["name"],
                title=f"{skill['name']} · {lead}" if lead else skill["name"], started_by=started_by, input=values,
                state="running", started=time.time())
    t = threading.Thread(target=work, args=(rid, domain, skill, values, started_by), daemon=True)
    THREADS[rid] = t
    WAITING.add(rid)  # whoever started it waits a moment first (see wait)
    t.start()
    return rid


def work(rid: int, domain: dict, skill: dict, values: dict, started_by: str) -> None:
    from hq.runner import Refused, run_skill
    started = time.time()
    try:
        _, errors = run_skill(domain, skill, values, started_by, rid=rid)
        if errors:
            if rid in WAITING:
                ERRORS[rid] = errors
            else:
                why = "; ".join(f"{k}: {v}" for k, v in errors.items())
                write_run(id=rid, domain=domain["name"], kind="skill", what=skill["name"], title=f"{skill['name']}: inputs need fixing",
                          started_by=started_by, input=values, did=[], outcome=f"denied: the inputs need fixing ({why})",
                          state="stopped", started=started)
    except Refused:
        pass  # already recorded, under this ID
    except Exception as e:  # never leave a run hanging in Running
        write_run(id=rid, domain=domain["name"], kind="skill", what=skill["name"], title=f"{skill['name']}: stopped",
                  started_by=started_by, input=values, did=[], outcome=f"denied: HQ hit an error ({type(e).__name__}: {e})",
                  state="stopped", started=started)
    finally:
        end_current(rid)
        THREADS.pop(rid, None)


def wait(rid: int, seconds: float | None, until_gate: bool = False) -> tuple[bool, dict | None]:
    """Wait for a run (None: to the end; until_gate: or until it waits at a gate for you).
    Returns (finished, input errors if it stopped on them)."""
    from hq.record import get_current
    t = THREADS.get(rid)
    try:
        if t is not None and until_gate:
            while t.is_alive() and (get_current(rid) or {}).get("state") != "waiting":
                t.join(0.3)
        elif t is not None:
            t.join(seconds)
        done = t is None or not t.is_alive()
    finally:
        WAITING.discard(rid)
    return done, ERRORS.pop(rid, None) if done else None


def clear_leftovers() -> None:
    """At start: a run still marked current was cut off when HQ stopped. Record it as stopped (step 15 will resume them)."""
    from hq.record import current_runs
    for r in current_runs():
        write_run(id=r["id"], domain=r["domain"], kind=r["kind"], what=r["what"], title=f"{r['what']}: stopped",
                  started_by=r["started_by"], input=r["input"], did=[], outcome="denied: HQ was restarted while it ran; nothing was written",
                  state="stopped", started=r["started"])
        end_current(r["id"])
