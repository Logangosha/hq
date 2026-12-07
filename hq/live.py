"""Runs in the background (step 13a). A run starts at once, sits in the current-runs table while it goes (Running),
and lands in the record under the same ID when it ends (History). Pages never wait for it.

Whoever started a run may wait a moment for it (Run waits 0.8 s, so a fast script skill still answers on the form;
an agent's run_skill waits to the end). Input errors reach whoever is still waiting; if no one is, the run is
recorded as stopped with them, so they're never lost.

When HQ starts, every run still current picks up where it was (resume_leftovers, step 15b)."""
import threading
import time

from hq.record import add_current, end_current, reserve_id, update_current, write_run

THREADS: dict[int, threading.Thread] = {}
WAITING: set[int] = set()        # runs someone is waiting on right now
ERRORS: dict[int, dict] = {}     # input errors for whoever is waiting
CTLS: dict[int, object] = {}     # each run's controls (Stop in the chat, owner 2026-11-22)
FROM_CHAT: dict[int, tuple] = {}  # runs an agent started in a chat: (session, domain, skill)


def first_value(values: dict) -> str:
    v = next((str(x) for x in values.values() if x not in (None, "")), "")
    v = (v.strip().splitlines() or [""])[0].strip()  # a long text by its first line (build's one box, owner 2026-12-07)
    return v if len(v) <= 40 else v[:37] + "…"


def start_skill(domain: dict, skill: dict, values: dict, started_by: str = "human", session: str | None = None) -> int:
    """Start a skill run in the background; returns its ID at once."""
    rid = reserve_id()
    lead = first_value(values)
    add_current(id=rid, domain=domain["name"], kind="skill", what=skill["name"],
                title=f"{skill['name']} · {lead}" if lead else skill["name"], started_by=started_by, input=values,
                state="running", started=time.time())
    t = threading.Thread(target=work, args=(rid, domain, skill, values, started_by, session), daemon=True)
    THREADS[rid] = t
    if session:
        FROM_CHAT[rid] = (session, domain["name"], skill["name"])
    WAITING.add(rid)  # whoever started it waits a moment first (see wait)
    t.start()
    return rid


def stop_from_chat(session: str, dom: str, skill: str) -> bool:
    """Stop on its step in the chat (owner, 2026-11-22): the run is cut off, writes nothing, and is recorded as stopped
    by you. False if no such run is going."""
    hit = False
    for rid, key in list(FROM_CHAT.items()):
        if key == (session, dom, skill) and rid in CTLS:
            CTLS[rid].stop()
            hit = True
    return hit


def work(rid: int, domain: dict, skill: dict, values: dict, started_by: str, session: str | None = None) -> None:
    from hq.runner import Ctl, Refused, StoppedRun, run_skill
    started = time.time()
    CTLS[rid] = ctl = Ctl()
    try:
        _, errors = run_skill(domain, skill, values, started_by, rid=rid, session=session, ctl=ctl)
        if errors:
            if rid in WAITING:
                ERRORS[rid] = errors
            else:
                why = "; ".join(f"{k}: {v}" for k, v in errors.items())
                write_run(id=rid, domain=domain["name"], kind="skill", what=skill["name"], title=f"{skill['name']}: inputs need fixing",
                          started_by=started_by, input=values, did=[], outcome=f"denied: the inputs need fixing ({why})",
                          state="stopped", started=started)
    except (Refused, StoppedRun):
        pass  # already recorded, under this ID
    except Exception as e:  # never leave a run hanging in Running
        write_run(id=rid, domain=domain["name"], kind="skill", what=skill["name"], title=f"{skill['name']}: stopped",
                  started_by=started_by, input=values, did=[], outcome=f"denied: HQ hit an error ({type(e).__name__}: {e})",
                  state="stopped", started=started)
    finally:
        end_current(rid)
        THREADS.pop(rid, None)
        CTLS.pop(rid, None)
        FROM_CHAT.pop(rid, None)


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


def restart_skill(r: dict) -> bool:
    """Start a skill run over from its beginning, under the same ID (after a restart, or Try again on its Stopped page).
    False if the skill is gone."""
    from hq.domains import load_domains
    from hq.parts import load_skills
    domain = next((d for d in load_domains() if d["name"] == r["domain"]), None)
    skill = next((k for k in load_skills(domain) if k["name"] == r["what"]), None) if domain else None
    if skill is None:
        return False
    update_current(r["id"], state="running", step=None, saved=None)
    t = threading.Thread(target=work, args=(r["id"], domain, skill, r["input"] or {}, r["started_by"]), daemon=True)
    THREADS[r["id"]] = t
    t.start()
    return True


def stop_skill(r: dict, comment: str) -> None:
    """Stop run on a skill run's Stopped page: it ends stopped, with the reason and your comment."""
    why = (r.get("saved") or {}).get("stopped", {}).get("why", "")
    write_run(id=r["id"], domain=r["domain"], kind="skill", what=r["what"], title=f"{r['what']}: stopped", started_by=r["started_by"],
              input=r["input"], did=[], state="stopped", started=r["started"],
              outcome=f"denied: you chose Stop run ({why})" + (f"; your comment: {comment}" if comment else ""))
    end_current(r["id"])


def wait_again_at_gate(r: dict) -> None:
    """A skill run that waited at an action gate when HQ stopped: it waits there again, with what it saved."""
    from hq.domains import load_domains
    from hq.runner import Refused, settle
    saved = r.get("saved") or {}
    record = dict(id=r["id"], domain=r["domain"], kind="skill", what=r["what"], started_by=r["started_by"], input=r["input"],
                  started=r["started"])
    domain = next((d for d in load_domains() if d["name"] == r["domain"]), None)
    try:
        settle(domain, r["what"], record, {k: v for k, v in saved["plan"].items() if k != "parent"}, r["id"], None,
               r["started_by"], r["input"] or {}, None, saved.get("since"))
    except Refused:
        pass
    except Exception as e:  # never leave a run hanging in Ready for you
        write_run(**record, title=f"{r['what']}: stopped", did=[], outcome=f"denied: HQ hit an error ({type(e).__name__}: {e})",
                  state="stopped")
    finally:
        end_current(r["id"])


def stop_leftover(r: dict, why: str) -> None:
    write_run(id=r["id"], domain=r["domain"], kind=r["kind"], what=r["what"], title=f"{r['what']}: stopped",
              started_by=r["started_by"], input=r["input"], did=(r.get("saved") or {}).get("taken") or [],
              outcome=f"denied: {why}", state="stopped", started=r["started"])
    end_current(r["id"])


def lost_drafts(runs: list[dict]) -> dict[int, int]:
    """The part changes an ask's agent drafted while it answered, when a restart cuts that ask off (owner, 2026-11-24: a
    restart at 12:51 left three drafts in Ready for you with no card in any chat, and asking again made copies):
    {draft run: its ask}. Only ones that wrote nothing yet: a draft already writing (apply, or acting) goes on."""
    from hq.changecard import changes_in_ask
    from hq.record import get_run
    live = {r["id"]: r for r in runs}
    out = {}
    for a in runs:
        if a["kind"] != "ask" or a["state"] == "waiting" or get_run(a["id"]):
            continue  # an ask at first-ask, or one written down just before HQ stopped, wasn't cut off
        for d in changes_in_ask(a["domain"], a["what"], a["started"]):
            x = live.get(d)
            writing = x and (x["step"] == "apply" or (x["step"] == "small-change" and x["state"] != "waiting")
                             or (x.get("saved") or {}).get("acting"))
            if x and not writing:
                out[d] = a["id"]
    return out


def resume_leftovers() -> None:
    """At start (Runner › After a restart): every run still current picks up where it was. Waiting and paused runs are
    as they were; a step that was working starts over (an agent step from its saved session); a run cut off in the
    middle of an act waits on a Stopped page and asks, instead of doing it again."""
    from hq.record import current_runs, get_run
    from hq.workflows import resume_workflow
    runs = current_runs()
    orphans = lost_drafts(runs)
    for r in runs:
        saved = r.get("saved") or {}
        try:
            if get_run(r["id"]):  # it was written down just before HQ stopped
                end_current(r["id"])
            elif r["id"] in orphans:
                stop_leftover(r, f"HQ was restarted while the ask that made it (run #{orphans[r['id']]}) was answering, so it "
                                 "never reached your chat; nothing was written. Ask again")
            elif r["state"] == "blocked" or saved.get("held"):
                pass  # waiting on other runs: the watcher starts it when they're done (hq/after.py)
            elif r["kind"].startswith("improve"):
                __import__("hq.improve", fromlist=["resume"]).resume(r)  # a line's or a read's run: as its line or read says
            elif r["kind"] == "workflow":
                resume_workflow(r)
            elif r["kind"] == "ask" and r["state"] == "waiting":
                pass  # at first-ask: your choice needs no thread
            elif r["kind"] == "ask":
                stop_leftover(r, "HQ was restarted while it answered; the session that asked lost the answer, so ask again")
            elif r["kind"] != "skill":
                stop_leftover(r, "HQ was restarted while it ran; nothing was written")
            elif (saved.get("plan") or {}).get("parent"):
                end_current(r["id"])  # a workflow step's skill at an action gate: the step starts over with its workflow
            elif r["state"] == "waiting" and saved.get("stopped"):
                pass  # on its Stopped page: your choice needs no thread
            elif saved.get("acting"):
                a = saved["acting"]
                update_current(r["id"], state="waiting", step=r["what"], saved={"since": time.time(), "stopped": {
                    "step": r["what"], "why": f"HQ was restarted while {r['what']} was doing {a['act']} on {a['source']}"
                                             f"{a.get('case', '')}. It may already have happened, so HQ didn't do it again: "
                                             f"look at {a['source']} first. Try again runs it again"}})
            elif r["state"] == "waiting" and saved.get("plan"):
                threading.Thread(target=wait_again_at_gate, args=(r,), daemon=True).start()
            elif not restart_skill(r):
                stop_leftover(r, f"HQ was restarted while it ran, and {r['what']} no longer exists; nothing was written")
        except Exception as e:  # one run that can't pick up never keeps the others from it
            stop_leftover(r, f"HQ was restarted and couldn't pick it up ({type(e).__name__}: {e})")
