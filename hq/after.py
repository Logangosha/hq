"""Waiting on other runs (decisions › Runner › Waiting on other runs; step 16). A workflow run started with `after`
(a list of run IDs) is **blocked** until every one of them reaches `end`, then starts by itself. If one of them is
stopped, it is stopped too, and so is every run waiting on it: they leave the to-do list; the record keeps them.

Runs chained with `after` make a **to-do list**: each run on it carries {"id": the list's first run, "name": ...}.
A blocked run needs no thread: one watcher looks at every blocked run each second, so it also picks up after a
restart. A to-do list paused by you holds its blocked runs (state paused, saved {"held": true}) until you Resume."""
import threading
import time

from hq.record import current_runs, end_current, get_current, get_run, runs_on_list, update_current, write_run

WAITING = ("blocked",)
HELD = {"held": True}


def blocker_state(rid: int) -> str:
    """done · stopped · going · gone, for one run another waits on."""
    r = get_run(rid)
    if r is not None:  # done = it reached end; a refused or stopped run never will
        return "done" if r["state"] == "done" and not str(r["outcome"]).startswith("denied") else "stopped"
    return "going" if get_current(rid) else "gone"


def check_after(after: list) -> tuple[list[int], str | None]:
    """The run IDs, or why they can't be waited on. Only runs that exist can be named, so no circle can be made."""
    ids = []
    for a in after or []:
        try:
            ids.append(int(str(a.get("run") if isinstance(a, dict) else a).lstrip("#")))
        except (TypeError, ValueError):
            return [], f"after: {a} isn't a run ID (give run numbers, e.g. [212])"
    for rid in ids:
        s = blocker_state(rid)
        if s == "gone":
            return [], f"after: there's no run #{rid}"
        if s == "stopped":
            return [], f"after: run #{rid} was stopped, so it will never reach end"
    return list(dict.fromkeys(ids)), None


def list_for(rid: int, ids: list[int], name: str | None, title: str) -> dict | None:
    """The to-do list a new run joins: its first blocker's (making one there if it has none); else a list still going
    with that name (runs on a list needn't wait for each other); else a new one named name."""
    for b in ids:
        live, done = get_current(b), get_run(b)
        todo = (live or {}).get("todo") or (done or {}).get("todo")
        if todo:
            return todo
    head = next((b for b in ids if get_current(b)), None)
    if head is not None:
        live = get_current(head)
        todo = {"id": head, "name": name or live["title"]}
        update_current(head, todo=todo)  # the run it waits on heads the list
        return todo
    same = next((r["todo"] for r in current_runs() if name and (r.get("todo") or {}).get("name") == name), None)
    return same or ({"id": rid, "name": name} if name else None)


def stop_blocked(r: dict, why: str) -> None:
    """A run that never started ends stopped, with the reason."""
    write_run(id=r["id"], domain=r["domain"], kind=r["kind"], what=r["what"], title=r["title"], started_by=r["started_by"],
              input=r["input"], did=[], outcome=f"denied: {why}", state="stopped", started=r["started"])
    end_current(r["id"])


def look() -> None:
    """One pass: each blocked (or held) run whose blocker was stopped is stopped; each blocked run whose blockers are
    all done starts."""
    from hq.workflows import start_now
    for r in current_runs():
        held = r["state"] == "paused" and (r.get("saved") or {}).get("held")
        if r["state"] not in WAITING and not held:
            continue
        states = {b: blocker_state(b) for b in r.get("after") or []}
        bad = next((b for b, s in states.items() if s in ("stopped", "gone")), None)
        if bad is not None:
            b = get_run(bad) or {}
            stop_blocked(r, f"run #{bad} it was waiting on ({b.get('title', 'gone')}) was stopped, so it can't start")
        elif not held and all(s == "done" for s in states.values()):
            start_now(r)


def watch() -> None:
    def loop():
        while True:
            try:
                look()
            except Exception as e:  # one bad pass never stops the watcher
                print(f"HQ: waiting runs: {type(e).__name__}: {e}", flush=True)
            time.sleep(1)
    threading.Thread(target=loop, daemon=True).start()


def todo_lists(live: list[dict]) -> list[dict]:
    """Every to-do list with a run still going: {id, name, runs (current, in order, numbered), domains}."""
    lists = {}
    for r in live:
        if r.get("todo"):
            lists.setdefault(r["todo"]["id"], {"id": r["todo"]["id"], "name": r["todo"]["name"], "runs": []})["runs"].append(r)
    for l in lists.values():
        done = [d for d in runs_on_list(l["id"]) if d["state"] == "done"]
        order = sorted({r["id"] for r in l["runs"]} | {d["id"] for d in done} | {l["id"]})
        l["pos"] = {rid: i + 1 for i, rid in enumerate(order)}
        l["done"] = done
        l["domains"] = sorted({r["domain"] for r in l["runs"]} | {d["domain"] for d in done})
        l["runs"].sort(key=lambda r: r["id"])
    return sorted(lists.values(), key=lambda l: l["id"])


def one_list(todo: int) -> dict | None:
    """One to-do list, live or finished: its runs in order (done and going; stopped ones have left it)."""
    live = [r for r in current_runs() if (r.get("todo") or {}).get("id") == todo]
    past = runs_on_list(todo)
    if not live and not past:
        return None
    name = (live or past)[0]["todo"]["name"]
    order = sorted({r["id"] for r in live} | {d["id"] for d in past})
    return {"id": todo, "name": name, "live": live, "done": [d for d in past if d["state"] == "done"],
            "stopped": [d for d in past if d["state"] != "done"], "pos": {rid: i + 1 for i, rid in enumerate(order)},
            "domains": sorted({r["domain"] for r in live} | {d["domain"] for d in past})}


def pause_list(todo: int) -> None:
    """Running runs pause after their step; blocked ones hold and won't start until you Resume."""
    from hq.workflows import RUNS, pause
    for r in current_runs():
        if (r.get("todo") or {}).get("id") != todo:
            continue
        if r["state"] == "blocked":
            update_current(r["id"], state="paused", saved=HELD)
        elif r["state"] == "running" and r["id"] in RUNS:
            pause(r["id"])


def resume_list(todo: int) -> None:
    from hq.workflows import RUNS, resume
    for r in current_runs():
        if (r.get("todo") or {}).get("id") != todo:
            continue
        if (r.get("saved") or {}).get("held"):
            update_current(r["id"], state="blocked", saved=None)
        elif r["state"] in ("paused", "pausing") and r["id"] in RUNS:
            resume(r["id"])


def stop_list(todo: int) -> None:
    """Ends every run on the list now: blocked ones never start; going ones stop as Stop does."""
    from hq.workflows import stop
    for r in current_runs():
        if (r.get("todo") or {}).get("id") != todo:
            continue
        if r["state"] == "blocked" or (r.get("saved") or {}).get("held"):
            stop_blocked(r, "you stopped its to-do list before it started")
        else:
            stop(r["id"])
