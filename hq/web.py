"""The HQ web page. Every page has the top bar; the rest grows step by step."""
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from hq.about import parse_about, read_about
from hq.access import install_hooks
from hq.checks import checks_now, run_checks
from hq.connectors import HEALTH_WORDS, check_soon, health, label, load_connectors, watch_health
from hq.desktop import open_on_desktop
from hq.mcp import router as mcp_router
from hq.sessions import reopen_session, session_name
from hq.asks import chat_mode, chat_model
from hq.chat import CHATS, close_chat, open_chat, past, start_chat
from hq.live import restart_skill, resume_leftovers, start_skill, stop_skill, wait
from hq.after import HELD, one_list, pause_list, resume_list, stop_blocked, stop_list, todo_lists, watch as watch_after
from hq.record import current_runs, get_current, get_run, looked, runs_for, runs_in_ask, runs_started_by, to_look, update_current
from hq.workflows import decide, doer, hq_gate, load_gate, load_workflows, pause, resume, sections_of, start_workflow, stop, tokens_text
from hq.runner import Refused, act_case, check_inputs, parse_tokens, run_skill as run_a_skill
from hq.domains import ROOT, front_matter, load_domains, load_groups, path_title, within
from hq.memory import is_memory, memory_path, sections as memory_sections
from hq.guides import FRAMES, read_guides
from hq.reviewing import review_progress
from hq.toolkits import (base_sections, decide as decide_base, find_toolkit, load_toolkits, pending_changes, review as review_base,
                         used_by as toolkit_users, versions_in)
from hq.parts import (KINDS, is_definitions, agent_sections, chats_with_you, load_agents, load_skills, load_sources,
                      skill_sections, source_path, source_sections, you_can_run)

HERE = Path(__file__).parent
app = FastAPI(title="HQ")


@app.middleware("http")
async def own_pages_only(request: Request, call_next):
    """Only HQ's own pages press HQ's buttons (3d, owner 2026-11-28): a page HQ shows you (a made file's Preview, fenced
    off as its own origin) or any other site can't send HQ a POST. A browser names the page a press comes from (Origin);
    HQ's agents and tools send none. Phone 1 (owner 2026-11-30): HQ's private Tailscale address counts as its own page,
    and anything that came through Tailscale Funnel (the public internet) is refused, every method (hq/phone.py)."""
    from hq.phone import from_funnel, own_origins, private_name
    if from_funnel(request.headers):
        return JSONResponse({"detail": "HQ is private: never reached from the public internet"}, status_code=403)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        port = os.environ.get("HQ_PORT") or "8765"
        if origin is not None and origin not in own_origins(port, private_name()):
            return JSONResponse({"detail": "HQ only takes presses from its own pages"}, status_code=403)
    return await call_next(request)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
app.include_router(mcp_router)  # HQ's own tool server, /mcp (hq/mcp.py)
templates = Jinja2Templates(directory=HERE / "templates")
__import__("hq.blockfmt", fromlist=["add_to"]).add_to(templates.env)  # 12e-4a: what block.html needs (a table's number cells)
class Stamp:
    """Stamps CSS and JS links with when a static file last changed, so a browser never keeps a stale copy (23b 11d-3:
    a fold.js change without a restart left the old one cached, and a budget category's ▾ did nothing)."""
    def __str__(self) -> str:
        return str(int(max(f.stat().st_mtime for f in (HERE / "static").iterdir())))


templates.env.globals["v"] = Stamp()
STARTED = str(time.time_ns())  # when this HQ started: an open page from before a restart reloads (static/restart.js)
templates.env.globals["started"] = STARTED
templates.env.globals["test_port"] = "" if os.environ.get("HQ_PORT", "8765") == "8765" else os.environ["HQ_PORT"]  # a Test HQ shows its band (test_band.html)

install_hooks()  # every domain with agents gets the permission hook (hq/hook.py)
watch_health()  # each connector's health, as Claude Code reports it, every 10 minutes and when a page shows it
resume_leftovers()  # every run that was going when HQ stopped picks up where it was (step 15b)
watch_after()  # each blocked run starts when what it waits for is done, or is stopped with it (step 16)
from hq.triggers import watch_schedules  # noqa: E402
from hq.weather import watch as watch_weather  # noqa: E402
watch_weather()  # the forecast, kept fresh in the background (owner, 2026-12-02)
from hq.plan import watch_lesson  # noqa: E402
watch_lesson()  # the lesson of the day, written about 05:00 (owner, 2026-12-13, work item #50)
watch_schedules()  # each schedule's due time starts once; one HQ was off for is missed, never run (step 12c-2)

HOME = {"id": "home", "name": "Home", "icon": "home", "href": "/",
        "line": "Everything across your groups", "about": ROOT / "home" / "about.md"}


def pages() -> list[dict]:
    """Home first, then HQ, then each domain: what the top bar lists and each header shows."""
    return [HOME] + [{"id": d["name"], "name": d["title"], "icon": d["icon"], "href": f"/d/{d['name']}",
                      "line": d["purpose"], "about": d["folder"] / "about.md", "domain": d} for d in load_domains()]


def ready_items(failures: list[dict], live: list[dict]) -> list[dict]:
    """Everything waiting on you, each with its domain and its Ready-for-you row: gates and stopped runs first (a stopped
    run's row is red), then failed checks."""
    gates = [{"domain": r["domain"], "row": {"icon": "error", "tone": "fail"} | ready_title(r) if (r.get("saved") or {}).get("stopped")
              else {"icon": "approval"} | ready_title(r)} for r in live if r["state"] == "waiting" and not r["kind"].startswith("improve")]
    bases = [{"domain": "hq", "row": {"icon": "approval", "title": f"{p['toolkit']}/{p['part']} base changed · review",
                                      "href": f"/toolkit/{p['toolkit']}/{p['part']}/change"}} for p in pending_changes()]  # 20d
    from hq.plan import HOME as PLAN_HOME, ready_rows
    looks = []
    for r in to_look():  # 23b slice 11
        if r["what"] == "plan" and r["domain"] == PLAN_HOME and r["started_by"] == "schedule":
            looks += ready_rows(r)  # 12d-6: the check-in (and review) the Sunday schedule brought, each opening a chat
            continue
        if r["what"] == "remind" or r["started_by"] == "watch" or (r["kind"] == "session" and r["started_by"] == "schedule"):
            looks.append({"domain": r["domain"], "row": scheduled_row(r)})  # 12c-5: a reminder, or a session an agent's schedule started
            continue
        bad = r["what"] == "v1-tests" and " failed" in r["title"]  # owner, 2026-11-24: a test run with failures is red
        looks.append({"domain": r["domain"], "row": {"icon": "error" if bad else "visibility", "tone": "fail" if bad else None,
                                                     "title": f"{r['title']} · "
                                                     + ("started by its schedule · look" if r["started_by"] == "schedule" else "look"),
                                                     "href": f"/d/{r['domain']}/run/{r['id']}"}})
    from hq.plan import due_reviews  # 12d: a check-in or season review when it's due, gone once you Start
    shown = {x["row"]["href"] for x in looks}
    late = [x for x in due_reviews() if x["row"]["href"] not in shown]  # one row each: the schedule's, else the overdue one
    from hq.plan import plan_ready  # the day's planning (owner, 2026-11-23): sprint, week, today on a sprint's first Sunday, week and today mid-sprint, else the brief
    from hq.improve import ready as improve_ready  # the Work items that need you, with their try steps (step 8, owner 2026-12-11)
    return gates + improve_ready() + plan_ready() + looks + late + bases + [{"domain": f["domain"], "row": ready_row(f)} for f in failures]


def scheduled_row(r: dict) -> dict:
    """Ready for you (12c-5): a reminder says its text, with Done (back at its next time); a session an agent's schedule
    started opens that chat (opening it is enough)."""
    from datetime import datetime
    from hq.triggers import past_text
    at = past_text(datetime.fromtimestamp(r["started"]), datetime.now())
    if r["kind"] == "session":
        name = r["title"] if r["title"] != f"Session with {r['what']}" else "session"
        return {"icon": "forum", "title": f"{r['what']} · {name}", "note": f"started by its schedule · {at}",
                "href": f"/d/{r['domain']}/chat/{r['id']}"}
    if r["started_by"] == "watch":  # 12c-6: a watch's match, with Done
        low = f" {r['title'].lower()} "
        return {"icon": "trending_down" if " down " in low or " under " in low else "trending_up" if " up " in low or " over " in low else "visibility",
                "title": r["title"], "note": f"watch · {at}", "href": f"/d/{r['domain']}/run/{r['id']}",
                "buttons": [{"label": "Done", "icon": "check", "action": f"/d/{r['domain']}/run/{r['id']}/done"}]}
    said = r["input"] if isinstance(r["input"], dict) else json.loads(r["input"] or "{}")
    return {"icon": "notifications", "title": str(said.get("text") or r["title"]), "note": f"reminder · {at}",
            "href": f"/d/{r['domain']}/run/{r['id']}",
            "buttons": [{"label": "Done", "icon": "check", "action": f"/d/{r['domain']}/run/{r['id']}/done"}]}


def ready_title(r: dict) -> dict:
    saved = r.get("saved") or {}
    draft = ((saved.get("outputs") or {}).get("draft") if r["what"] == "part-rollout" and r["step"] == "review"
             else (saved.get("show") or {}).get("files") if saved.get("source") == "definitions" else None)
    size = draft_size(draft) if draft else None  # a definition change says big or small here too (18b)
    return {"title": f"{r['title']} · {r['step']}" + (f" · {size[0]}" if size and size[0] not in r["step"] else ""),
            "href": f"/d/{r['domain']}/run/{r['id']}"}


def group_pages(items: list[dict]) -> list[dict]:
    """Each group as a page (step 2a): /g/<name>, its summary as its line, its ready count its domains' together, also
    the domains in the groups inside it (step 2f)."""
    groups = load_groups([i["domain"] for i in items if "domain" in i])
    out = []
    for g in groups:
        every = {d["name"] for d in within(g, groups)}
        out.append({"id": f"g:{g['name']}", "name": g["title"], "icon": g["icon"], "href": f"/g/{g['name']}", "line": g["summary"],
                    "ready": sum(i["ready"] for i in items if i["id"] in every), "group": g})
    return out


def holds(g: dict) -> str:
    """1 group · 2 domains: what a group holds, on its row (step 2f)."""
    n, m = len(g["groups"]), len(g["domains"])
    return " · ".join(([f"{n} group" + ("" if n == 1 else "s")] if n else []) + ([f"{m} domain" + ("" if m == 1 else "s")] if m or not n else []))


def page_for(current: str, failures: list[dict] | None = None) -> tuple[dict, dict]:
    """The top bar for a page, and the page itself. Counts are what's ready for you: waiting gates and failed checks.
    The top bar has no menu (step 2a): you get around from Home's Groups, never a list of every domain."""
    items = pages()
    failures = ready_items(checks_now(), current_runs()) if failures is None else failures
    for i in items:
        i["ready"] = sum(1 for f in failures if f["domain"] == i["id"]) if i["id"] != "home" else len(failures)
    groups = group_pages(items)
    cur = next((i for i in items + groups if i["id"] == current), None)
    if cur is None:
        raise HTTPException(404, f"No domain named {current}")
    total, mine = len(failures), cur["ready"]
    if current == "home":
        sum_ready, sum_rest = (f"{total} ready", "") if total else ("", "nothing ready")
    else:
        others = total - mine
        sum_ready, sum_rest = (f"{others} ready", " elsewhere") if others else ("", "nothing ready elsewhere")
    return {"items": items, "groups": groups, "cur": cur, "sum_ready": sum_ready, "sum_rest": sum_rest}, cur


def loud(r: dict) -> bool:
    """Whether a run going reloads open pages (owner, 2026-12-06: 4 tabs reloading at every run made HQ slow). Quiet while
    it's running: a chat (it keeps itself current), what an agent started inside one, and your own plan changes (the page
    you made them on already shows them). Anything waiting on you, paused or blocked is always loud."""
    if r.get("state") != "running":
        return True
    return not (r.get("kind") == "session" or str(r.get("started_by") or "").startswith("agent:")
                or (r.get("kind") == "skill" and r.get("what") == "plan"))


def live_sig(runs: list[dict]) -> str:
    """What's going, as one string: each loud run's ID, state and step. Pages reload when it changes."""
    return ",".join(f"{r['id']}:{r['state']}:{r.get('step') or ''}" for r in runs if loud(r))


def running_row(r: dict, todo: dict | None = None) -> dict:
    """One run that's going: it spins (a paused one shows pause, a blocked one a lock); it opens its run page, which
    keeps itself current. On a to-do list (todo): numbered, with what it waits for ("2 · follow-up · Sam · after 1")."""
    href = f"/d/{r['domain']}/run/{r['id']}"
    num = f"{todo['pos'][r['id']]} · " if todo else ""
    where = f" ({r['domain']})" if todo and len(todo["domains"]) > 1 else ""
    if r["state"] == "blocked" or (r.get("saved") or {}).get("held"):
        after = [str(todo["pos"].get(a, f"#{a}")) for a in r.get("after") or []] if todo else [f"#{a}" for a in r.get("after") or []]
        held = " · paused" if r["state"] == "paused" else ""
        return {"icon": "lock_clock", "title": f"{num}{r['title']}{where} · after {', '.join(after)}{held}", "href": href}
    if r["state"] in ("paused", "pausing"):
        return {"icon": "pause_circle", "title": f"{num}{r['title']}{where} · {r['state']}", "href": href}
    if r["kind"] == "skill" and r["what"] == "v1-tests" and (t := live_tests(r, r["domain"])):  # owner, 2026-11-24
        n = t["n"]
        return {"icon": "progress_activity", "spin": True, "href": href,
                "title": f"{num}v1-tests · {t['which']} · " + (f"{n['passed'] + n['failed']} of {t['total']}" if t["total"] else "starting")
                         + (f" · {n['failed']} failed" if n["failed"] else "")}
    step = f" · {r['step']}" if r.get("step") and (r["kind"] == "workflow" or r["step"] == "revising") else ""
    if r["state"] == "waiting":  # on a to-do list only: waiting on you (it's in Ready for you too)
        return {"icon": "approval", "title": f"{num}{r['title']}{where}{step} · waits for you", "href": href}
    return {"icon": "progress_activity", "spin": True, "title": num + r["title"] + where + step, "href": href}


def list_group(l: dict, runs: list[dict] | None = None) -> dict:
    """A to-do list in Running: a subsection with a go arrow to its To-do list page, its runs in order."""
    rs = l["runs"] if runs is None else runs
    return {"name": l["name"], "count": len(rs), "href": f"/todo/{l['id']}", "rows": [running_row(r, l) for r in rs]}


def running_section(runs: list[dict], lists: list[dict] | None = None) -> dict:
    """Running on a domain page (and a Workflow page): the runs going, then each to-do list with a run here as a
    subsection. Waiting on you is in Ready for you, unless it's on a to-do list."""
    lists = [l for l in lists or [] if any(r["domain"] == runs[0]["domain"] for r in l["runs"])] if runs else []
    on_list = {r["id"] for l in lists for r in l["runs"]}
    plain = [r for r in runs if r["state"] != "waiting" and r["id"] not in on_list]
    if not plain and not lists:
        return {"title": "Running", "icon": "directions_run", "count": 0, "blocks": [{"type": "text", "text": "Nothing running"}]}
    return {"title": "Running", "icon": "directions_run", "count": len(plain) + sum(len(l["runs"]) for l in lists),
            "rows": [running_row(r) for r in plain], "groups": [list_group(l) for l in lists]}


def home_running(live: list[dict], items: list[dict]) -> dict:
    """Running on Home: one subsection per domain (its runs, then its own to-do lists, one step in); lists that cross
    domains all under one To-do subsection, each its own subsection inside it."""
    lists = todo_lists(live)
    on_list = {r["id"] for l in lists for r in l["runs"]}
    groups = []
    for p in items:
        rs = [r for r in live if r["domain"] == p["id"] and r["state"] != "waiting" and r["id"] not in on_list]
        mine = [l for l in lists if l["domains"] == [p["id"]]]
        if rs or mine:
            groups.append({"name": p["name"], "count": len(rs) + sum(len(l["runs"]) for l in mine),
                           "rows": [running_row(r) for r in rs], "groups": [list_group(l) for l in mine]})
    across = [l for l in lists if len(l["domains"]) > 1]
    if across:
        groups.append({"name": "To-do", "count": len(across), "rows": [], "groups": [list_group(l) for l in across]})
    if not groups:
        return running_section([])
    total = sum(g["count"] for g in groups if g["name"] != "To-do") + sum(len(l["runs"]) for l in across)
    return {"title": "Running", "icon": "directions_run", "count": total, "groups": groups}


@app.get("/api/started")
def started():
    """When this HQ started: pages open from before a restart reload once (static/restart.js, owner 2026-12-09)."""
    return JSONResponse({"started": STARTED}, headers={"Cache-Control": "no-store"})


@app.get("/api/live")
def live_ids():
    """What's going right now, by ID: pages poll it and reload when it changes."""
    from hq import testrun
    from hq import drop
    return JSONResponse({"ids": live_sig(current_runs()) + testrun.sig() + drop.sig()})  # a new Drop row shows on the other device too


@app.get("/api/busy")
def busy():
    """What a restart would cut off now (step 6b-2, owner 2026-12-08), for hq/status: chats in the middle of a reply and
    runs that are working. A run that waits (for you, a gate, a time) survives a restart, so it isn't here."""
    chats = [{"session": c.sid, "domain": c.domain["name"], "agent": c.agent} for c in list(CHATS.values())
             if c.replying and c.proc.poll() is None]
    runs = [{"id": r["id"], "domain": r["domain"], "kind": r["kind"], "what": r["what"], "title": r["title"]}
            for r in current_runs() if r["state"] in ("running", "pausing")]
    return JSONResponse({"chats": chats, "runs": runs})


@app.get("/tests/block", response_class=HTMLResponse)
def tests_block(request: Request):
    """The Tests block alone (owner, 2026-11-23): Home fetches it every few seconds while a test run goes; empty once
    there's no run to show."""
    from hq import testrun
    run = testrun.read()
    return templates.TemplateResponse(request, "tests_block.html", {"b": testrun.block(run)}) if run else HTMLResponse("")


def live_tests(r: dict | None, name: str) -> dict | None:
    """A v1-tests run that's going: the Tests block from its progress file (hq/testrun.py), else None."""
    from hq import testrun
    if not r or r["domain"] != name or r["kind"] != "skill" or r["what"] != "v1-tests":
        return None
    run = testrun.read()
    if run and run["started"] >= r["started"] - 5:
        b = testrun.block(run)
    else:  # its scratch copy is still being made: a starting card, which keeps itself current (owner, 2026-11-24)
        b = testrun.starting(r.get("input") or {})
    return b | {"src": f"/d/{name}/run/{r['id']}/tests"}


@app.get("/d/{name}/run/{rid}/tests", response_class=HTMLResponse)
def run_tests_block(request: Request, name: str, rid: int):
    """A v1-tests run's Tests block alone, for its card in a chat and its run page to fetch every few seconds: live (or
    starting) while it goes, then the one it ended with; empty when it has none."""
    b = live_tests(get_current(rid), name)
    if b is None:
        r = get_run(rid)
        mine = parse_about(r.get("result") or "") if r and r["domain"] == name else []
        b = next((x for sec in mine for x in sec["blocks"] if x.get("type") == "tests"), None)
        b = b | tests_ok(r) if b else None
    return templates.TemplateResponse(request, "tests_block.html", {"b": b}) if b else HTMLResponse("")


def tests_ok(r: dict) -> dict:
    """A finished v1-tests run's card in the chat: OK there takes it out of Ready for you (owner, 2026-11-24: no need
    to go there when you watched it end in the chat); once OK'd it says so."""
    if r.get("look") == "waiting":
        return {"ok": f"/d/{r['domain']}/run/{r['id']}/looked"}
    return {"okd": True} if r.get("look") == "seen" else {}


def with_tests(sec: dict) -> dict:
    """Running on Home, with the Tests block on top while python -m hq.v1tests runs and for an hour after (open while
    it goes, counted as one thing running)."""
    from hq import testrun
    run = testrun.read()
    if not run:
        return sec
    b = testrun.block(run)
    if "blocks" in sec:
        sec["blocks"] = [b]
    else:
        sec["lead"] = [b] + (sec.get("lead") or [])
    if not b["ended"]:
        sec["count"] += 1
        sec["open"] = True
    return sec


def ready_row(f: dict) -> dict:
    return {"icon": "error", "tone": "fail", "title": f["what"], "href": f"/d/{f['domain']}/check/{f['id']}"}


def show(request: Request, template: str, current: str, **ctx):
    live = current_runs()
    failures = ready_items(checks_now(), live)
    bar, cur = page_for(current, failures)
    from hq import testrun
    from hq import drop
    ctx |= {"bar": bar, "page": cur, "live": live_sig(live) + testrun.sig() + drop.sig()}
    everything = live
    live = [r for r in live if r["state"] != "waiting"]  # below, live is what's running
    if template == "about.html":
        ctx["sections"] = read_about(cur["about"])
    ctx["side"] = {"total": len(failures), "recent": last_conversations(bar["items"][1:]), "more": MORE,  # the sidebar (face-lift slice 2)
                   "over": template == "chat.html"}  # on the chat it lies over the page and starts closed (owner, 2026-12-01)
    ctx.setdefault("nav", ctx.get("title") or NAV_NAMES.get(template) or cur["name"])
    if template == "domain.html" and current == "home":
        groups = [{"name": p["name"], "count": p["ready"], "rows": [f["row"] for f in failures if f["domain"] == p["id"]]}
                  for p in bar["items"][1:] if p["ready"]]
        want = request.query_params.get("open", "")
        if ctx.get("more"):  # face-lift slice 2 (owner, 2026-12-01: *I want each of the other sections to be their own page*)
            key = ctx["more"]
            m = next(x for x in MORE if x["key"] == key)
            ctx["sections"] = [more_sections(request, bar, everything, key) | {"open": True}]
            ctx |= {"page_title": m["title"], "page_line": m["line"], "nav": m["title"], "nav_on": f"more:{key}"}
        else:  # Home: Talk to an agent, Ready for you, What guides us (owner, 2026-12-01)
            talk = talk_section(bar["items"][1:])
            ready = {"title": "Ready for you", "icon": "inbox", "count": len(failures), "ready": True, "groups": groups}
            if want == "ready":
                talk.pop("open", None)
                ready["open"] = True
            ctx["sections"] = [talk, ready, guides_section(read_guides())]  # What guides us (step 23b slice 12)
            from hq.plan import home_row  # step 12d-1: the season we're in (or setting it up), first in What guides us (owner, 2026-11-16)
            from hq.plan import sprint_row  # step 12d-2: the sprint we're in, under it
            from hq.plan import brief_row  # the day page under the sprint (owner, 2026-11-24: one page, so no Week row)
            from hq.plan import era_row  # step 12d-5b: the era we're in, above them (owner, 2026-11-17: Era, Season, Sprint, then the title)
            season = home_row()
            if season:
                g = ctx["sections"][-1]
                levels = [r for r in [era_row(), season, sprint_row(), brief_row()] if r]  # one dropdown, Our plan (owner, 2026-12-02, drawn in chat)
                g |= {"groups_first": True, "groups": [{"name": "Our plan", "icon": "map", "keep": "our-plan", "rows": levels,
                      "count": levels[-1]["note"] if levels[-1]["kind"] == "Today" else "",
                      "note": " · ".join(r["title"] for r in reversed(levels) if r["kind"] != "Today")}]}
                g["rows"] = (g.get("rows") or [{"icon": "explore", "title": "What guides us", "note": "nothing yet: added as we go", "href": "/guides"}])
                g.pop("blocks", None)
            ctx |= {"nav": "Home", "nav_on": "ready" if want == "ready" else "home"}
    if template == "domain.html" and current.startswith("g:"):  # a group's page (step 2a): its groups (2f), its domains
        g = cur["group"]
        by = {x["group"]["name"]: x for x in bar["groups"]}
        ds = [i for d in g["domains"] for i in bar["items"] if i["id"] == d["name"]]
        ups = []  # Home › Work: the way back up (step 2f)
        up = g.get("parent")
        while up in by:
            ups.insert(0, {"title": by[up]["name"], "href": by[up]["href"]})
            up = by[up]["group"].get("parent")
        ctx["crumbs"] = [{"title": "Home", "href": "/"}] + ups
        ctx["back"] = ctx["crumbs"][-1]["href"]
        ctx["sections"] = []
        if g["groups"]:
            ctx["sections"].append({"title": "Groups", "icon": "category", "count": len(g["groups"]), "open": True, "rows": [
                {"icon": by[k]["icon"], "title": by[k]["name"], "href": by[k]["href"], "ready": by[k]["ready"],
                 "note": holds(by[k]["group"])} for k in g["groups"]]})
        ctx["sections"].append({"title": "Domains", "icon": "folder", "count": len(ds), "open": True, "rows": [
            {"icon": i["icon"], "title": i["name"], "href": i["href"], "ready": i["ready"]} for i in ds]} if ds else
            {"title": "Domains", "icon": "folder", "count": 0, "open": True, "blocks": [{"type": "text", "text": "No domains yet"}]})
        from hq.archiving import said_when
        if g.get("archived"):  # step 2j: folded at the bottom, each with Bring back
            ctx["sections"].append({"title": "Archived", "icon": "archive", "count": len(g["archived"]), "blocks": [
                {"type": "archived-list", "items": [{"name": d["name"], "title": d["title"], "when": said_when(d["archived"])} for d in g["archived"]]}]})
    if template == "domain.html" and current != "home" and not current.startswith("g:"):
        mine = [f for f in failures if f["domain"] == current]
        ctx["sections"] = [{"title": "Ready for you", "icon": "inbox", "count": len(mine), "ready": True,
                            "rows": [f["row"] for f in mine]}]
        ctx["sections"].append(running_section([r for r in everything if r["domain"] == current], todo_lists(everything)))
        live = [r for r in live if r["state"] != "blocked" and not (r.get("saved") or {}).get("held")]  # what's working
        here = [r for r in live if r["domain"] == current]
        busy_skills = {r["what"] for r in here if r["kind"] == "skill"}
        busy_agents = set()  # an agent spins while a run it started is going, in any domain
        for r in live:
            home, _, agent = r["started_by"][6:].rpartition("/") if r["started_by"].startswith("agent:") else ("-", "", "")
            if home == current or (home == "" and r["domain"] == current):
                busy_agents.add(agent)
        agents = [a for a in load_agents(cur["domain"]) if chats_with_you(a)]
        ctx["sections"].append({"title": "Agents", "icon": "group", "count": len(agents), "rows": [
            {"icon": "support_agent", "title": a["name"], "href": f"{cur['href']}/agent/{a['name']}",
             "spin": a["name"] in busy_agents} for a in agents]})
        skills = load_skills(cur["domain"])
        ctx["sections"].append({"title": "Skills", "icon": "bolt", "count": len(skills), "rows": [
            {"icon": "bolt" if you_can_run(k) else "offline_bolt", "title": k["name"],
             "href": f"{cur['href']}/skill/{k['name']}", "spin": k["name"] in busy_skills} for k in skills]})
        flows = load_workflows(cur["domain"])
        busy_flows = {r["what"] for r in here if r["kind"] == "workflow"}
        ctx["sections"].append({"title": "Workflows", "icon": "account_tree", "count": len(flows), "rows": [
            {"icon": "account_tree", "title": w["name"], "href": f"{cur['href']}/workflow/{w['name']}", "spin": w["name"] in busy_flows}
            for w in flows]})
        from hq.triggers import domain_section  # step 12c-1: only this domain's
        ctx["sections"].append(domain_section(cur["domain"]))
        kits = front_matter(cur["domain"]["folder"] / "domain.md").get("toolkits") or []  # the ones this domain turned on
        ctx["sections"].append({"title": "Toolkits", "icon": "extension", "count": len(kits), "rows": [
            {"icon": "extension", "title": tk, "href": f"{cur['href']}/toolkit/{tk}"} for tk in kits]} if kits else
            {"title": "Toolkits", "icon": "extension", "count": 0, "blocks": [{"type": "text", "text": "No toolkits turned on"}]})
        sources = load_sources(cur["domain"])
        ctx["sections"].append({"title": "Data", "icon": "database", "count": len(sources), "groups_first": True,
                                "groups": [memory_group(cur, src) for src in sources if is_memory(src)], "rows": [
            {"icon": KINDS.get(src.get("kind"), ("database",))[0], "title": src["name"],
             "href": f"{cur['href']}/source/{src['name']}"} for src in sources if not is_memory(src)]})
        from hq import archiving  # step 2j: archive or merge it, at the bottom; an archived one says so on top
        if cur["domain"].get("archived"):
            ctx["sections"].insert(0, {"title": "Archived", "icon": "archive", "open": True, "blocks": [
                {"type": "archived", "domain": current, "when": archiving.said_when(cur["domain"]["archived"]), "done": archiving.last_done(current)}]})
        runs = runs_for(current)
        ctx["sections"].append({"title": "History", "icon": "history", "count": len(runs), "whats": ["Any", "Skill", "Workflow", "Ask", "Decision", "Session", "Denied"],
                                "table": [history_row(cur["domain"], r) for r in runs]})
    if ctx.get("side"):
        ctx["side"]["all"] = any(ctx.get("nav_on") == f"more:{m['key']}" for m in MORE[3:])
    return templates.TemplateResponse(request, template, ctx)


MORE = [{"key": "drop", "title": "Drop", "icon": "content_paste", "line": "words, links, photos and files to keep"},
        {"key": "groups", "title": "Groups", "icon": "category", "line": "every group and its domains"},
        {"key": "running", "title": "Running", "icon": "pending", "line": "what's running now"},
        {"key": "schedules", "title": "Schedules", "icon": "schedule", "line": "what starts on its own"},
        {"key": "map", "title": "Map", "icon": "account_tree", "line": "how everything is connected"},
        {"key": "connectors", "title": "Connectors", "icon": "cable", "line": "the services HQ reads from"},
        {"key": "toolkits", "title": "Toolkits", "icon": "extension", "line": "parts any domain can turn on"},
        {"key": "statistics", "title": "Statistics", "icon": "bar_chart", "line": "how HQ is used, sprint by sprint"}]  # the sidebar's More, in this order (owner, 2026-12-01); each its own page
NAV_NAMES = {"map.html": "Map", "today.html": "Today", "sprint.html": "Sprint", "season.html": "Season", "era.html": "Era",
             "week.html": "Week", "checkin.html": "Check-in", "review.html": "Review", "suzy_list.html": "Suzy's activities",
             "suzy_week.html": "Suzy's week"}  # the nav bar's name for a page with no title of its own


def more_sections(request: Request, bar: dict, everything: list[dict], key: str) -> dict:
    """A More page's section (face-lift slice 2, owner 2026-12-01): one of Home's sections that aren't used day to
    day, as it was on Home, alone on its own page (/more/connectors)."""
    from hq.drop import section as drop_section
    from hq.triggers import home_section  # step 12c-1: the big picture of every domain's schedules and watches
    drop_page = request.query_params.get("drop", "1")
    if key == "connectors":
        check_soon()
    conns = sorted(load_connectors(), key=lambda k: (health(k) not in ("signin", "failed"), k["name"])) if key == "connectors" else []  # needs you first
    kits = load_toolkits() if key == "toolkits" else []  # every toolkit; they belong to no domain
    secs = {
        "drop": lambda: drop_section(when, int(drop_page) if drop_page.isdigit() else 1),
        "groups": lambda: groups_section(bar["groups"], [i for i in bar["items"] if i["id"] == "hq"]),
        "running": lambda: with_tests(home_running(everything, bar["items"][1:])),
        "schedules": lambda: home_section(load_domains()),
        "map": lambda: {"title": "Map", "icon": "account_tree", "blocks": [  # step 12b-2
            {"type": "link", "label": "Map", "note": "how everything is connected", "icon": "account_tree", "href": "/map"}]},
        "connectors": lambda: {"title": "Connectors", "icon": "cable", "count": len(conns), "rows": [
            {"icon": CONN_ICONS[health(k)][0], "tone": CONN_ICONS[health(k)][1], "title": k["name"], "href": f"/connector/{k['name']}"}
            for k in conns]},
        "toolkits": lambda: {"title": "Toolkits", "icon": "extension", "count": len(kits), "rows": [
            {"icon": "extension", "title": t["name"], "href": f"/toolkit/{t['name']}"} for t in kits]} if kits else
            {"title": "Toolkits", "icon": "extension", "count": 0, "blocks": [{"type": "text", "text": "No toolkits yet"}]}}
    return secs[key]() | {"key": key}


def memory_group(cur: dict, src: dict) -> dict:
    """A memory in Data (step 2b): it folds open to its sections, each with its card and live count; its go arrow opens
    the memory's own page. A section is a label on lines in this one database, not a database of its own."""
    secs = memory_sections(cur["domain"], memory_path(cur["domain"], src))
    href = f"{cur['href']}/source/{src['name']}"
    lines = sum(x["count"] for x in secs)
    return {"name": src["name"], "href": href, "count": f"{len(secs)} sections · {lines} lines", "rows": [  # a section opens its rows (12b-2)
        {"icon": "label", "title": x["name"], "href": f"{href}/rows?section={x['name']}", "note": " · ".join(filter(None, [x["card"], str(x["count"])]))}
        for x in secs]}


def groups_section(groups: list[dict], hq: list[dict]) -> dict:
    """Home's Groups (step 2a): one row per group, opening its page; how many domains, and what's ready in them. HQ
    last: it's in no group, and with no menu in the top bar this is the way to it."""
    tops = [g for g in groups if not g["group"].get("parent")]  # groups inside groups show on their group's page (2f)
    return {"title": "Groups", "icon": "category", "count": len(tops), "rows": [  # starts closed (owner)
        {"icon": g["icon"], "title": g["name"], "href": g["href"], "ready": g["ready"], "note": holds(g["group"])} for g in tops] + [
        {"icon": i["icon"], "title": i["name"], "href": i["href"], "ready": i["ready"], "note": "builds HQ itself"} for i in hq]}


def council_row(guides: dict[str, list[dict]]) -> dict:
    """Home's Council row, like Era's (owner, 2026-12-02): how many voices, and today's lesson once it's written."""
    from hq.plan import lessons_kept
    from datetime import date
    n = len(guides["council"])
    l = lessons_kept().get(date.today().isoformat()) or {}
    today = f"today: {l['title']}, {l['from']}" if l.get("title") and l.get("from") else ""
    return {"icon": "groups", "kind": "Council", "title": f"{n} voice{'' if n == 1 else 's'}" if n else "Who we listen to", "href": "/council",
            "note": today or ("people, books and stories we listen to" if n else "add people, books and stories we listen to")}


def guides_section(guides: dict[str, list[dict]]) -> dict:
    """Home's What guides us (owner, 2026-12-02, drawn in chat): after Era, Season, Sprint and Today (added by Home), the
    Council row, then What we stand for, Lessons and Someday, each opening its part of /guides. Goals show in Era."""
    from hq.guides import grouped
    rows = [council_row(guides)] + [{"icon": g["icon"], "kind": g["title"], "href": f"/guides#{g['key']}",
                                     "title": f"{len(g['lines'])} line{'' if len(g['lines']) == 1 else 's'}" if g["lines"] else "nothing yet", "note": g["note"]}
                                    for g in grouped(guides)]
    return {"title": "What guides us", "icon": "explore", "count": sum(len(v) for v in guides.values()),
            "rows": rows} if rows else {"title": "What guides us", "icon": "explore", "count": 0, "blocks": [
                {"type": "link", "label": "What guides us", "note": "nothing yet: added as we go", "icon": "explore",
                 "href": "/guides"}]}


@app.get("/map", response_class=HTMLResponse)
def map_page(request: Request):
    """The map (step 12b-2, owner 2026-11-14): how HQ's information is laid out, drawn from the files each time."""
    from hq.mapping import access, info_tree
    return show(request, "map.html", "home", tree=info_tree(), access=access())


@app.get("/guides", response_class=HTMLResponse)
def guides_page(request: Request):
    """What we stand for, Lessons and Someday (owner, 2026-12-02; was every frame, 2026-10-30), folding, each line tagged
    with its kind where a group has several, and the area it comes from. The council has its own page; goals are on Era."""
    from hq.guides import grouped
    sections = [{"title": g["title"], "icon": g["icon"], "count": len(g["lines"]), "open": bool(g["lines"]), "blocks": [
        {"type": "guides", "lines": g["lines"]} if g["lines"] else {"type": "text", "text": f"Nothing yet: {g['note']}, added as we go"}]}
        for g in grouped(read_guides())]
    return show(request, "details.html", "home", title="What guides us", line="what we stand for, what we've learned, someday",
                sections=sections)


@app.get("/council", response_class=HTMLResponse)
def council_page(request: Request):
    """The council (owner, 2026-12-02: a row like Era's): its voices by kind, People, Books, Stories, Lenses, each with
    what we take from them; today's lesson on top. Added by telling advisor."""
    from datetime import date
    from hq.guides import COUNCIL_KINDS, council_kind
    from hq.plan import lessons_kept
    lines = read_guides()["council"]
    kinds = [k for k, _ in COUNCIL_KINDS] + ["Others"]
    by = {k: [{**l, "sub": l["text"]} for l in lines if council_kind(l["text"]) == k] for k in kinds}
    l = lessons_kept().get(date.today().isoformat()) or {}
    sections = ([{"title": "Today's lesson", "icon": "menu_book", "open": True, "blocks": [
        {"type": "text", "text": f"{l['title']} · {l['from']}: {l['text']}"}]}] if l.get("text") and l.get("title") else [])
    sections += [{"title": k, "icon": "groups", "count": len(by[k]), "open": True, "blocks": [{"type": "guides", "lines": by[k]}]}
                 for k in kinds if by[k]]
    if not lines:
        sections = [{"title": "Council", "icon": "groups", "open": True, "blocks": [{"type": "text", "text":
                    "Nothing yet: tell advisor who you listen to (Add Dave Ramsey to the council, for staying out of debt)"}]}]
    return show(request, "details.html", "home", title="Council", line="people, books and stories we listen to: asked when it matters",
                sections=sections)


def talk_section(items: list[dict]) -> dict:
    """Talk to an agent (Home, owner 2026-10-25, step 23b 3b): every agent you can chat with, by domain, leaving out
    broken ones (like New session); advisor first picked, as it hands things on (front-door until 23b slice 18, general until 23a)."""
    broken = {(f["domain"], f["part"]) for f in checks_now()}
    groups = [{"id": p["id"], "name": p["name"], "icon": p["icon"],
               "agents": [a["name"] for a in load_agents(p["domain"]) if chats_with_you(a) and (p["id"], a["name"]) not in broken]}
              for p in items if not p["domain"].get("archived")]
    groups = [g for g in groups if g["agents"]]
    every = [f"{g['id']}/{a}" for g in groups for a in g["agents"]]
    pick = next((x for x in every if x == "general/advisor"), every[0] if every else "")
    return {"title": "Talk to an agent", "icon": "chat", "open": True,
            "talk": {"groups": groups, "pick": pick, "recent": last_conversations(items)}}


def last_conversations(items: list[dict], n: int = 3, day=None, only=None) -> list[dict]:
    """Last conversations (owner, 2026-11-06): under the box, our last n sessions in any domain, newest message first,
    so you get back to where you left off. Last used is when Claude Code last wrote its file (when it started, if it
    has none here); a row is "agent · its name" and opens its chat page. With day (Today's Advisor section, owner
    2026-11-29: *show us our last few sessions on that day just for that day*), only the ones last used that day; with
    only, only those runs."""
    from hq.record import connect
    from hq.sessions import session_file
    folders = {p["id"]: p["domain"]["folder"] for p in items}
    with connect() as db:
        rows = db.execute("SELECT id, domain, what, input, started, title FROM runs WHERE kind = 'session'").fetchall()
    found = []
    for rid, domain, agent, inp, started, title in rows:
        sid = (json.loads(inp) if inp else {}).get("session")
        if domain not in folders or not sid or (only is not None and rid not in only):
            continue
        f = session_file(folders[domain], sid)
        t = f.stat().st_mtime if f.exists() else started
        if day is not None and time.strftime("%Y-%m-%d", time.localtime(t)) != day.isoformat():
            continue
        found.append((t, rid, domain, agent, sid, title))
    found.sort(reverse=True)
    return [{"title": f"{agent} · {session_name(folders[domain], sid) or title or f'Session with {agent}'}", "when": when(t),
             "href": f"/d/{domain}/chat/{rid}", "domain": domain, "agent": agent, "t": t} for t, rid, domain, agent, sid, title in found[:n]]


CHATS_PAGE = 8  # chats a page on All chats
CHATS_WHEN = {"today": "Today", "week": "This week"}


@app.get("/chats", response_class=HTMLResponse)
def chats_page(request: Request, q: str = "", p: int = 0):
    """All chats (owner, 2026-12-08: More chats under the sidebar's 3 recent ones): every chat, newest first, 8 a page,
    with a search (its name, agent or domain) and a Filter (domains; today, this week), in Improve HQ's look."""
    from datetime import date, datetime, timedelta
    from urllib.parse import urlencode
    items = page_for("home", [])[0]["items"][1:]
    names = {x["id"]: x["name"] for x in items}
    picked = request.query_params
    doms = [d for d in dict.fromkeys(picked.getlist("d")) if d in names]
    whens = [w for w in CHATS_WHEN if w in picked.getlist("w")]
    words = " ".join(str(q or "").split())[:100]
    rows = last_conversations(items, 10 ** 9)
    if doms:
        rows = [r for r in rows if r["domain"] in doms]
    if whens:  # this week holds today
        start = date.today() - timedelta(days=date.today().weekday() if "week" in whens else 0)
        rows = [r for r in rows if r["t"] >= datetime.combine(start, datetime.min.time()).timestamp()]
    for r in rows:
        r["name"] = r["title"].partition(" · ")[2] or r["title"]
        r["dname"] = names.get(r["domain"], r["domain"])
    if words:
        w = words.lower()
        rows = [r for r in rows if w in r["title"].lower() or w in r["dname"].lower() or w in r["domain"].lower()]
        for r in rows:
            k = r["name"].lower().find(w)
            r["hit"] = (r["name"][:k], r["name"][k:k + len(w)], r["name"][k + len(w):]) if k >= 0 else None
    total = len(rows)
    last = max(0, (total - 1) // CHATS_PAGE)
    page = min(max(0, p), last)
    at = lambda n: "/chats?" + urlencode([*[("d", x) for x in doms], *[("w", x) for x in whens]]
                                         + ([("q", words)] if words else []) + ([("p", n)] if n else []))
    label = ", ".join([names[d] for d in doms] + [CHATS_WHEN[x] for x in whens]) or "All"
    return show(request, "chats.html", "home", rows=rows[page * CHATS_PAGE:(page + 1) * CHATS_PAGE], total=total, words=words,
                doms=doms, whens=whens, domains=[(x["id"], x["name"]) for x in items], when_names=CHATS_WHEN, label=label,
                first=page * CHATS_PAGE + 1 if total else 0, upto=min(total, (page + 1) * CHATS_PAGE),
                newer=at(page - 1) if page else "", older=at(page + 1) if page < last else "", nav="All chats")


CONN_ICONS = {"ok": ("cable", None), "signin": ("link_off", "fail"), "failed": ("error", "fail"), "off": ("power_off", None),
              "checking": ("cable", None)}  # red only when it needs you


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return show(request, "domain.html", "home")


@app.get("/help")
def help_page(request: Request):
    """HQ help is part of Work now (owner, 2026-12-04; Improve HQ became Work, 2026-12-13): old links still land there."""
    return RedirectResponse("/work" + (f"?{request.url.query}" if request.url.query else ""), status_code=303)


@app.post("/help")
async def help_send(request: Request):
    """Tell HQ: kept as an open line on Improve HQ (owner, 2026-12-07: a plain list, open or closed)."""
    from urllib.parse import quote
    from hq.helping import send, add_work
    form = await request.form()
    try:
        files = await said_files(form)  # + on Add work: photos, screenshots, files, kept with it (owner, 2026-12-11)
    except HTTPException as e:
        return RedirectResponse(f"/work?nofile={quote(str(e.detail))}", status_code=303)
    if form.get("kind"):  # an old kind of line (broke, friction, idea): kept as before, Waiting
        rid = await run_in_threadpool(send, str(form.get("kind")), str(form.get("text") or ""), str(form.get("came") or ""))
    else:  # work, to sort: its agent picks the place first (the Work area, owner 2026-12-13: *the agent will decide that for us*)
        rid = await run_in_threadpool(add_work, str(form.get("text") or ""), "", str(form.get("came") or ""), "", files)
    return RedirectResponse("/work?sent=1" if rid else "/work?empty=1", status_code=303)


@app.post("/api/work")
async def work_add_api(request: Request):
    """Advisor's hq/work add (step 8): work in a place it picked (a new one too), started here, in HQ, so its chat opens
    (or it's Queued). JSON {text, place}; back {id, status} or {error}."""
    from hq import helping
    got = await request.json()
    iid = await run_in_threadpool(helping.add_work, str(got.get("text") or ""), str(got.get("place") or "hq"), "", "Advisor")
    if not iid:
        return JSONResponse({"error": "what it is, and a place's short name (lowercase, dashes)"}, status_code=400)
    return {"id": iid, "status": helping.one(iid)["status"]}


@app.post("/api/work/{iid}/place")
async def work_place_api(request: Request, iid: int):
    """Advisor's hq/work place (the Work area, owner 2026-12-13): an item's agent picked its place; for hq its own copy
    is made here, in HQ, so its HQ keeps running. JSON {place}; back {place, notes, copy} or {error}."""
    from hq import helping
    got = await request.json()
    done = await run_in_threadpool(helping.set_place, iid, str(got.get("place") or ""))
    if not done:
        return JSONResponse({"error": "an open item's number, and a place's short name (lowercase, dashes)"}, status_code=400)
    return done


@app.post("/api/work/next")
async def work_next_api():
    """Start the next Queued item, if there's room (step 8): for a close or a turn that happened outside HQ."""
    from hq import helping
    return {"id": await run_in_threadpool(helping.start_next)}


@app.get("/work/{iid}/tests", response_class=HTMLResponse)
def work_tests_block(request: Request, iid: int):
    """An item going live, its Tests block alone (step 9 slice 4): its chat's card fetches it every few seconds."""
    from hq import helping
    if not helping.one(iid):
        return HTMLResponse("")
    return templates.TemplateResponse(request, "tests_block.html", {"b": helping.tests_card(iid)})


@app.get("/d/{name}/chat/{rid}/tests")
def chat_tests_list(name: str, rid: int):
    """The test runs in this chat's item's own copy (step 9): when each started and whether it ended, for the chat to
    put each one's block in its place and keep a going one current."""
    from hq import helping
    cur, r = find_session(name, rid)
    return [{"key": t["key"], "started": t["started"], "ended": t["ended"]} for t in helping.chat_tests(r["input"]["session"])]


@app.get("/d/{name}/chat/{rid}/sync", response_class=HTMLResponse)
def chat_sync_band(request: Request, name: str, rid: int):
    """This chat's item band (step 9 slice 6): behind HQ, or another item in its files; empty once it's caught up."""
    from hq import helping
    cur, r = find_session(name, rid)
    return templates.TemplateResponse(request, "sync_band.html", {"band": helping.chat_band(r["input"]["session"])})


@app.get("/d/{name}/chat/{rid}/tests/{key}", response_class=HTMLResponse)
def chat_tests_block(request: Request, name: str, rid: int, key: str):
    """One of them, its Tests block alone; the chat keeps it current itself, so fold.js's own loop leaves it (data-ended)."""
    from hq import helping
    cur, r = find_session(name, rid)
    t = next((t for t in helping.chat_tests(r["input"]["session"]) if t["key"] == key), None)
    return templates.TemplateResponse(request, "tests_block.html", {"b": t["block"] | {"ended": True, "src": ""}}) if t else HTMLResponse("")


@app.post("/api/work/live")
async def work_live_api():
    """Go live with the waiting items, one at a time (step 9 slice 4): restart-hq's bring asks HQ to, from outside."""
    from hq import helping
    helping.live_soon()
    return {"ok": True}


@app.post("/help/{iid}")
async def help_state(request: Request, iid: int):
    """Close a line, or open it again, as `python -m hq.helping` does (owner, 2026-12-07)."""
    from hq.helping import set_state
    form = await request.form()
    if not await run_in_threadpool(set_state, iid, str(form.get("state") or ""), str(form.get("why") or "")):
        raise HTTPException(404, "No such line, or it's already so")
    return RedirectResponse(str(form.get("back")) if str(form.get("back") or "").startswith(("/work", "/improve")) else "/work", status_code=303)



@app.get("/improve")
def improve_old(request: Request):
    """Improve HQ is Work now (owner, 2026-12-13): old links land there."""
    return RedirectResponse("/work" + (f"?{request.url.query}" if request.url.query else ""), status_code=303)


@app.get("/improve/line/{iid}")
def improve_line_old(iid: int):
    return RedirectResponse(f"/work/{iid}", status_code=303)


@app.get("/work", response_class=HTMLResponse)
def improve_page(request: Request, empty: bool = False, sent: bool = False, q: str = "", p: int = 0, nofile: str = ""):
    """Improve HQ, hq's view of the one Work list (owner, 2026-12-11, from the mockups): Add work (words only), then a
    table (#, item, place, status) with a search and a Filter (the statuses, the places), newest first, 8 a page. The
    search and the filter are in the address; by default every open status, in hq."""
    from urllib.parse import urlencode
    from hq import helping
    picked = request.query_params
    statuses = picked.getlist("s") if "f" in picked else list(helping.OPEN_STATUSES)
    where = picked.getlist("pl") if "f" in picked else []  # every place (the Work area, owner 2026-12-13)
    v = helping.find(statuses, where, q, p)
    at = lambda n: "/work?" + urlencode([("f", "1"), *[("s", x) for x in v["statuses"]], *[("pl", x) for x in v["places"]]]
                                           + ([("q", v["words"])] if v["words"] else []) + ([("p", n)] if n else []))
    st = v["statuses"]
    label = ("Open" if st == list(helping.OPEN_STATUSES) else "Every status" if len(st) == len(helping.STATUSES)
             else ", ".join(helping.STATUSES[x] for x in st)) + " · " + ("every place" if len(v["places"]) == len(v["all_places"]) else ", ".join(v["places"]))
    return show(request, "improve.html", "home", statuses=helping.STATUSES, empty=empty, sent=sent, nofile=nofile[:200], wl=v, label=label,
                here=at(v["page"]), newer=at(v["page"] - 1) if v["page"] else "", older=at(v["page"] + 1) if v["page"] < v["last"] else "",
                nav="Work", nav_on="help")


@app.get("/work/{iid}/file/{fname}")
@app.get("/improve/line/{iid}/file/{fname}")
def improve_line_file(iid: int, fname: str):
    """One of the files that came with it (+ on Add work, owner 2026-12-11), to look at."""
    from fastapi.responses import FileResponse
    from hq import helping
    if fname not in helping.file_names(iid):
        raise HTTPException(404, "No such file with this item")
    return FileResponse(helping.FILES / str(iid) / fname)


@app.get("/work/{iid}", response_class=HTMLResponse)
def improve_line_page(request: Request, iid: int):
    """An item's page (owner, 2026-12-07; statuses 2026-12-11): what it is, its place and status, Start (Waiting) or
    Open its chat, and Close or Open again."""
    from hq import helping
    i = helping.one(iid)
    if not i:
        raise HTTPException(404, "No such item on Work")
    helping.copy_notes([i])  # how far behind, and who else (step 9 slice 6)
    helping.queue_notes([i])  # a Queued one: why it waits (step 9 slice 7)
    return show(request, "improve_line.html", "home", i=i, title=f"#{iid} · Work", back="/work", nav=f"#{iid}", nav_on="help")


@app.post("/work/{iid}/session")
@app.post("/improve/line/{iid}/session")
def improve_line_session(iid: int):
    """Start: a chat with advisor, the line as its subject; the line is Working, with its chat (owner, 2026-12-11).
    Started before: you land in its chat again."""
    from hq import helping
    i = helping.one(iid)
    if not i:
        raise HTTPException(404, "No such item on Work")
    if i["chat"]:
        return RedirectResponse(i["chat"], status_code=303)
    return RedirectResponse(work_start(iid), status_code=303)


def work_no_ai() -> bool:
    """In the v1 tests' copy only: an item's chat is a stand-in (the fast set, HQ_TEST_NO_AI), or, with every test
    (--all), while a test that wants it says so (data/test-work-no-ai: T224 checks the queue without AI; T225 opens a
    real chat). Never in your HQ."""
    return bool(os.environ.get("HQ_TEST_NO_AI")) or ((ROOT / ".v1tests-copy").exists() and (ROOT / "data" / "test-work-no-ai").exists())


def work_start(iid: int) -> str:
    """An item's chat: advisor, the item its subject with the general guideline and its place's, its files attached; the
    item is Working with its chat and session (step 8: also when it's added, or its turn in the queue comes). Its address.
    In the v1 tests' copy (HQ_TEST_NO_AI) no chat opens: it's Working with a stand-in address, so the queue is tried
    without AI (T224 runs the real one)."""
    from hq import helping
    i = helping.one(iid)
    if i["chat"] and i["session"]:  # it had its chat (Queued again after an HQ restart, step 9): it goes on in it
        if i["folder"] and i["port"]:  # its own copy's HQ, running again
            __import__("hq.workcopy", fromlist=["up"]).up(iid, i["port"])
        if not work_no_ai():
            cur, _ = find_agent("general", "advisor")
            open_chat(cur["domain"], "advisor", i["session"]).send(helping.RESTARTED.format(n=iid))
        helping.set_status(iid, "working")
        return i["chat"]
    if work_no_ai():
        helping.set_status(iid, "working", f"/sample-chat/{iid}", f"sample-session-{iid}")
        return f"/sample-chat/{iid}"
    if helping.copy_for(iid):  # its own branch, folder and port, when its place's notes say so (step 9 slice 3)
        i = helping.one(iid)
    cur, _ = find_agent("general", "advisor")
    rid = start_chat(cur["domain"], "advisor", helping.subject(i), title=f"Work #{iid} · {i['text'][:50]}", files=helping.files_of(iid))
    helping.set_status(iid, "working", f"{cur['href']}/chat/{rid}", get_run(rid)["input"]["session"])
    return f"{cur['href']}/chat/{rid}"


SERVING = getattr(getattr(sys.modules.get("__main__"), "__spec__", None), "name", "") == "hq.__main__"  # HQ itself, not a test importing this
if SERVING:
    __import__("hq.helping", fromlist=["STARTER"]).STARTER = work_start  # step 8: added work starts, the queue moves on


def work_tell(iid: int, text: str) -> None:
    """HQ's words in an item's chat (step 9 slice 4: why going live stopped); its agent answers. In the v1 tests' copy
    (no AI) it just Needs you."""
    from hq import helping
    i = helping.one(iid)
    if work_no_ai() or not i["session"]:
        helping.set_status(iid, "needs")
        return
    cur, _ = find_agent("general", "advisor")
    open_chat(cur["domain"], "advisor", i["session"]).send(text)


if SERVING:
    __import__("hq.helping", fromlist=["TELL"]).TELL = work_tell
if SERVING:
    _back = threading.Timer(5, __import__("hq.helping", fromlist=["after_restart"]).after_restart)  # step 9: Working ones go on
    _back.daemon = True
    _back.start()
    __import__("hq.sweep", fromlist=["start"]).start()  # slice 4b: the sweep, now and every hour


def improve_run_page(request: Request, name: str, r: dict):
    """A line's or a read's run from before the plain list (owner, 2026-12-07), in History: what it was, no buttons."""
    from hq import improve
    v = improve.run_view(r)
    return show(request, "improve_run.html", name, r=r, v=v, title=r["title"], back="/work", nav=r["title"],
                track_path="/improve/line" if r["kind"] == improve.ITEM_KIND else "/improve/read")


@app.get("/more/statistics", response_class=HTMLResponse)
def statistics_page(request: Request, n: int | None = None):
    """Statistics (HQ learns piece 1, owner 2026-12-03): what HQ counted, this sprint beside the ones before it."""
    from hq.stats import statistics_for
    return show(request, "stats.html", "home", st=statistics_for(n), nav="Statistics", nav_on="more:statistics")


@app.post("/api/tracked")
async def page_tracked(request: Request):
    """What a page saw (static/track.js): opened, how long it took, what was used; kept by name only, for Statistics."""
    from hq.stats import tracked
    try:
        said = await request.json()
        path, events = said["path"], said["events"]
    except (ValueError, KeyError, TypeError):
        raise HTTPException(400, "No page named")
    if not isinstance(path, str) or not isinstance(events, list):
        raise HTTPException(400, "No page named")
    await run_in_threadpool(tracked, path, events[:50])
    return {"ok": True}


@app.get("/more/{key}", response_class=HTMLResponse)
def more_page(request: Request, key: str):
    """A More page (face-lift slice 2, owner 2026-12-01): one of what left Home, on its own page, open."""
    if key not in {m["key"] for m in MORE}:
        raise HTTPException(404, f"No page named {key}")
    return show(request, "domain.html", "home", more=key)


@app.get("/about", response_class=HTMLResponse)
def home_about(request: Request):
    return show(request, "about.html", "home")


@app.get("/g/{name}", response_class=HTMLResponse)
def group_page(request: Request, name: str):
    return show(request, "domain.html", f"g:{name}")


@app.get("/d/{name}", response_class=HTMLResponse)
def domain_page(request: Request, name: str):
    return show(request, "domain.html", name)


@app.get("/d/{name}/about", response_class=HTMLResponse)
def domain_about(request: Request, name: str):
    return show(request, "about.html", name)


def domain_of(name: str) -> dict:
    """A domain's page entry (name, href, domain) without the top bar's counts: what a chat or agent lookup needs. Its
    poll runs every few seconds, so it skips the checks (speed fix, owner 2026-11-12)."""
    cur = next((i for i in pages() if i["id"] == name and i["id"] != "home"), None)
    if cur is None:
        raise HTTPException(404, f"No domain named {name}")
    return cur


def find_agent(name: str, agent: str) -> tuple[dict, dict]:
    cur = domain_of(name)
    a = next((a for a in load_agents(cur["domain"]) if a["name"] == agent), None)
    if a is None:
        raise HTTPException(404, f"No agent named {agent} in {name}")
    return cur, a


@app.get("/d/{name}/agent/{agent}", response_class=HTMLResponse)
def agent_page(request: Request, name: str, agent: str):
    """The Agent detail type: its sections, with Sessions (your sessions with it, newest first) second; New session."""
    cur, a = find_agent(name, agent)
    sections = agent_sections(a)
    mine = [r for r in runs_for(name) if r["kind"] == "session" and r["what"] == agent]
    sections.insert(1, {"title": "Sessions", "icon": "forum", "count": len(mine), "whats": None, "empty": "No sessions yet",
                        "search": "Search sessions", "table": [history_row(cur["domain"], r) for r in mine]})
    broken = [f for f in checks_now() if f["domain"] == name and f["part"] == agent]
    if broken or not chats_with_you(a):
        return show(request, "details.html", name, title=agent, line=f"{name} · agent", sections=sections)
    return show(request, "details.html", name, title=agent, line=f"{name} · agent", sections=sections,
                buttons=[{"label": "New session", "icon": "history_edu", "primary": True, "go": True,  # straight to its chat page
                          "action": f"{cur['href']}/agent/{agent}/session"}],
                does="New session: opens a chat with this agent, here in HQ")


@app.post("/d/{name}/agent/{agent}/session")
def new_session(name: str, agent: str):
    """New session: an empty chat page with this agent (23b slice 22c); HQ records only that it started."""
    cur, a = find_agent(name, agent)
    if any(f["domain"] == name and f["part"] == agent for f in checks_now()):
        raise HTTPException(409, f"{agent} has a failed check; fix it first")
    rid = start_chat(cur["domain"], agent)
    return RedirectResponse(f"{cur['href']}/chat/{rid}", status_code=303)


@app.post("/talk")
async def talk(request: Request):
    """Talk to an agent on Home: a new session with that agent, your message already sent, in its chat page (23b slice 22)."""
    form = await request.form()
    name, _, agent = str(form.get("agent") or "").partition("/")
    message = str(form.get("message") or "").strip()
    if not message:
        raise HTTPException(400, "Type a message first")
    cur, a = find_agent(name, agent)
    if not chats_with_you(a) or any(f["domain"] == name and f["part"] == agent for f in checks_now()):
        raise HTTPException(409, f"{agent} can't take a session now")
    rid = start_chat(cur["domain"], agent, message, pair=True)
    return RedirectResponse(f"{cur['href']}/chat/{rid}", status_code=303)


@app.post("/drop")
async def drop_add(request: Request):
    """Drop (owner, 2026-12-01): what you pasted, typed or attached in Home's Drop box becomes a row on the board, the
    same on phone and laptop. A web address alone is a link; each file its own row, the words its note; a photo's
    small preview (thumbN, made by the browser) goes with it."""
    from hq import drop
    form = await request.form()
    files = []
    for n, f in enumerate(form.getlist("files")):
        if getattr(f, "filename", None):
            t = form.get(f"thumb{n}")
            files.append({"name": f.filename, "type": f.content_type or "", "data": await f.read(),
                          "thumb": await t.read() if getattr(t, "filename", None) else b""})
    try:
        drop.add(str(form.get("text") or ""), files, drop.where_from(request.headers.get("user-agent", "")))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return Response(status_code=204)


@app.get("/drop/rows", response_class=HTMLResponse)
def drop_rows(request: Request, page: int = 1):
    """The Drop's rows alone, one page: what the page fetches after an add, a clear, a page turn or a change on the
    other device, instead of all of Home (owner, 2026-12-01: *make the drop part faster*). X-Count: how many in all."""
    from hq import drop
    b = drop.board(when, page)
    r = templates.TemplateResponse(request, "drop_rows.html", {"b": b})
    r.headers["X-Count"] = str(b["count"])
    r.headers["X-Page"] = str(b["pager"]["page"] if b["pager"] else 1)
    return r


@app.get("/drop/{iid}/thumb")
def drop_thumb(iid: str):
    """A photo's small preview (about 20 KB), shown in its row instead of the photo itself."""
    from hq import drop, made
    x = drop.get(iid)
    if not x or not x.get("thumb") or not drop.thumb_of(x).exists():
        raise HTTPException(404, "No preview")
    return Response(drop.thumb_of(x).read_bytes(), media_type="image/jpeg",
                    headers={"Content-Security-Policy": made.FENCE, "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})


@app.get("/drop/{iid}/file")
def drop_file(iid: str, download: int = 0):
    """A row's photo or file: a photo shows as itself, anything else is saved; fenced off like a made file."""
    from hq import drop, made
    x = drop.get(iid)
    if not x or not x.get("name") or not drop.file_of(x).exists():
        raise HTTPException(404, "That's no longer on the board")
    photo = x["kind"] == "photo" and x.get("type") in drop.IMAGES
    head = {"Content-Security-Policy": made.FENCE, "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"}
    if download or not photo:
        head["Content-Disposition"] = f'attachment; filename="{x["name"]}"'
    return Response(drop.file_of(x).read_bytes(), media_type=x["type"] if photo else "application/octet-stream", headers=head)


@app.post("/drop/{iid}/clear")
def drop_clear(iid: str):
    from hq import drop
    if not drop.clear(iid):
        raise HTTPException(404, "That's no longer on the board")
    return Response(status_code=204)


@app.post("/drop/{iid}/agent")
def drop_agent(iid: str):
    """Give to an agent: a new chat with advisor (the door; it hands on to the right agent) with the row in its first
    message, the file attached. A file the agent can't read is refused with a note, nothing started."""
    from hq import drop
    from hq.chat import readable
    x = drop.get(iid)
    if not x:
        raise HTTPException(404, "That's no longer on the board")
    if x.get("name") and (why := readable(x["name"], x.get("type") or "")):
        raise HTTPException(415, why)
    cur, a = find_agent("general", "advisor")
    msg, files = drop.handed(x)
    rid = start_chat(cur["domain"], "advisor")
    CHATS[get_run(rid)["input"]["session"]].send(msg, files)
    return RedirectResponse(f"{cur['href']}/chat/{rid}", status_code=303)


def find_session(name: str, rid: int) -> tuple[dict, dict]:
    cur = domain_of(name)
    r = get_run(rid)
    if r is None or r["domain"] != name or r["kind"] != "session":
        raise HTTPException(404, f"No session #{rid} in {name}")
    return cur, r


@app.get("/d/{name}/chat/{rid}", response_class=HTMLResponse)
def chat_page(request: Request, name: str, rid: int):
    """A session's chat page (23b slice 22): its title, then its messages as blocks, filled in by the page."""
    cur, r = find_session(name, rid)
    sid = r["input"]["session"]
    title = session_name(cur["domain"]["folder"], sid) or r["title"]
    from hq.chat import hq_names
    from hq.thumbs import PICKS as THUMB_PICKS, of_chat
    from hq.pairs import of_chat as pairs_of
    named = hq_names().get(sid) or {}  # 12e-8j: renamed after N exchanges, when HQ's name is the one showing
    if r.get("look") == "waiting":
        looked(rid, "chat")  # 12c-5: a session its schedule started; opening it is enough
    return show(request, "chat.html", name, title=title, agent=r["what"], agent_href=f"{cur['href']}/agent/{r['what']}",
                by_schedule=r["started_by"] == "schedule",
                events=f"{cur['href']}/chat/{rid}/events", say=f"{cur['href']}/chat/{rid}/say",
                terminal=f"{cur['href']}/chat/{rid}/terminal", base=f"{cur['href']}/chat/{rid}",
                mode=chat_mode(sid) or "once", model=chat_model(sid) or agent_model(cur["domain"], r["what"]),
                thumbs=of_chat(sid), thumb_picks=THUMB_PICKS, pairs=pairs_of(sid),
                renamed=named.get("at") if named.get("name") == title else None,
                band=__import__("hq.helping", fromlist=["chat_band"]).chat_band(sid))


def agent_model(domain: dict, agent: str) -> str:
    """The model an agent is set to ("" when it has none: Claude Code's default)."""
    return str(next((a.get("model") or "" for a in load_agents(domain) if a["name"] == agent), ""))


@app.get("/d/{name}/chat/{rid}/events")
def chat_events(name: str, rid: int, n: int = 0):
    """What happened in the chat after the page's first n events; waits up to 20 s for something new."""
    cur, r = find_session(name, rid)
    chat = CHATS.get(r["input"]["session"])
    if chat is None:  # not open in HQ: what was said so far, from Claude Code's file (22c)
        return JSONResponse({"events": past(cur["domain"], r["what"], r["input"]["session"])[n:], "open": False})
    events = chat.since(n, 0 if chat.proc.poll() is not None else 20)
    return JSONResponse({"events": events, "gen": chat.gen, "open": chat.proc.poll() is None or bool(events)})


@app.post("/d/{name}/chat/{rid}/newchat")
async def chat_newchat(request: Request, name: str, rid: int):
    """Start new chat on the agent's card (12e-8i, owner 2026-11-22): a new chat with the same agent, its first message
    the opening prompt as you left it; the card then links to it. Nothing starts before your click."""
    cur, r = find_session(name, rid)
    prompt = str((await request.form()).get("prompt") or "").strip()
    if not prompt:
        raise HTTPException(400, "Write how the new chat starts first")
    agent = r["what"]
    if any(f["domain"] == name and f["part"] == agent for f in checks_now()):
        raise HTTPException(409, f"{agent} has a failed check; fix it first")
    new = start_chat(cur["domain"], agent, prompt)
    return JSONResponse({"href": f"{cur['href']}/chat/{new}", "agent": agent})


@app.post("/d/{name}/chat/{rid}/thumb")
async def chat_thumb(request: Request, name: str, rid: int):
    """👍 or 👎 on a reply (HQ learns piece 4, owner 2026-12-03), with why if you like; "" takes it back. Only kept."""
    from starlette.background import BackgroundTask
    from hq.thumbs import copy, keep
    cur, r = find_session(name, rid)
    form = await request.form()
    turn = str(form.get("turn") or "")
    ok = turn.isascii() and turn.isdigit() and len(turn) < 7 and await run_in_threadpool(
        keep, r["input"]["session"], int(turn), rid, cur["domain"]["name"], r["what"], str(form.get("thumb") or ""),
        [str(p) for p in form.getlist("pick")], str(form.get("why") or ""))
    if not ok:
        raise HTTPException(400, "Not a thumb on a reply")
    return Response(status_code=204, background=BackgroundTask(copy, r["input"]["session"], int(turn)))  # what was said, kept with it


@app.post("/d/{name}/chat/{rid}/pair")
async def chat_pair(request: Request, name: str, rid: int):
    """Pick one of two (HQ learns piece 5, owner 2026-12-03): open the two, pick one, why, or undo, until your next message."""
    from hq.pairs import act
    _, r = find_session(name, rid)
    form = await request.form()
    turn = str(form.get("turn") or "")
    ok = turn.isascii() and turn.isdigit() and len(turn) < 7 and await run_in_threadpool(
        act, r["input"]["session"], int(turn), str(form.get("do") or ""), str(form.get("pick") or ""), str(form.get("why") or ""))
    if not ok:
        raise HTTPException(409, "It can't be changed any more")
    return Response(status_code=204)


@app.post("/d/{name}/chat/{rid}/rewind")
async def chat_rewind(request: Request, name: str, rid: int):
    """Rewind (12e-8k, owner 2026-11-22): ✎ on a message of yours, changed and sent (before=N: the agent goes back to
    before your message N), or your message while an older version shows (after=N: it goes on from the end of message
    N's answer). Either way the agent knows only that path, and the other stays in the chat as a version."""
    from hq.chat import rewind_chat
    cur, r = find_session(name, rid)
    form = await request.form()
    message = str(form.get("message") or "").strip()
    if not message:
        raise HTTPException(400, "Type a message first")
    try:
        before, after = (int(form[k]) if form.get(k) not in (None, "") else None for k in ("before", "after"))
    except ValueError:
        raise HTTPException(400, "before or after is a number")
    if (before is None) == (after is None):
        raise HTTPException(400, "before or after, one of them")
    files = await said_files(form)
    got = rewind_chat(cur["domain"], r["what"], r["input"]["session"], message, files, before=before, after=after)
    if got == "busy":
        raise HTTPException(409, "It's still replying; wait for it or stop it first")
    if got == "gone":
        raise HTTPException(409, "That message isn't in the chat any more")
    return Response(status_code=204)


@app.post("/d/{name}/chat/{rid}/stop")
def chat_stop(name: str, rid: int):
    """Stop (22i): the agent stops its reply; what it did so far stays."""
    _, r = find_session(name, rid)
    chat = CHATS.get(r["input"]["session"])
    if chat is not None:
        chat.stop_steps()  # owner, 2026-11-22: an ask or skill run it started ends too
        threading.Thread(target=chat.stop, daemon=True).start()
    return Response(status_code=204)


@app.post("/d/{name}/chat/{rid}/step/{sid}/stop")
def chat_step_stop(name: str, rid: int, sid: str, text: str = ""):
    """Stop on one step (owner, 2026-11-22): what it started ends; the agent hears it was stopped and the chat goes on."""
    _, r = find_session(name, rid)
    chat = CHATS.get(r["input"]["session"])
    if chat is not None:
        chat.stop_step(sid, text)
    return Response(status_code=204)


# HQ page links in the agent's words (12e-8g, owner 2026-11-22, drawn in chat): an agent links a page it names the
# Markdown way, [run #2041](/d/gauchat-finances/run/2041); the chat page asks here which of those pages really exist
# and draws only those as links, so a made-up name or a run that isn't there stays plain text.
HQ_LINK = re.compile(r"^/(?:g/(?P<g>[\w-]+)|todo/(?P<todo>\d+)|d/(?P<d>[\w-]+)(?:/(?P<part>agent|skill|workflow|source)/(?P<name>[\w.-]+)"
                     r"|/(?P<rk>run|chat)/(?P<rid>\d+))?)$")


def link_kind(path: str) -> str | None:
    """What an HQ page link points at (domain, group, agent, skill, workflow, source, run, chat, todo), or None when it
    isn't a page that exists."""
    m = HQ_LINK.match(str(path or ""))
    if not m:
        return None
    try:
        if m["g"]:
            return "group" if any(g["name"] == m["g"] for g in load_groups()) else None
        if m["todo"]:
            return "todo" if one_list(int(m["todo"])) is not None else None
        d = m["d"]
        if m["part"]:
            {"agent": find_agent, "skill": find_skill, "workflow": find_workflow, "source": find_source}[m["part"]](d, m["name"])
            return m["part"]
        if m["rk"] == "chat":
            find_session(d, int(m["rid"]))
            return "chat"
        if m["rk"] == "run":
            domain_of(d)
            r = get_run(int(m["rid"])) or get_current(int(m["rid"]))
            return "run" if r and r["domain"] == d else None
        domain_of(d)
        return "domain"
    except HTTPException:
        return None


@app.post("/links")
async def links(request: Request):
    """Which of a reply's HQ page links are real: {path: kind or null}, at most 50 at once."""
    try:
        paths = (await request.json()).get("paths") or []
    except Exception:
        paths = []
    paths = [str(p) for p in paths if isinstance(p, str)][:50]
    return await run_in_threadpool(lambda: {p: link_kind(p) for p in paths})


@app.post("/speak")
async def speak_one(request: Request):
    """12e-8c: one sentence in Lewis's voice (Kokoro, on this computer), as WAV; 503 when Kokoro isn't there, so the
    page reads with the browser's voice instead."""
    from hq import voice
    body = await request.json()
    wav = await run_in_threadpool(voice.speak, body.get("text", ""), bool(body.get("first")))
    if wav is None:
        return Response(status_code=503 if not voice.available() else 204)
    return Response(wav, media_type="audio/wav")


@app.post("/speak/warm")
def speak_warm():
    """A chat page opened: load Lewis's model now, so the first press doesn't wait for it."""
    from hq import voice
    threading.Thread(target=voice.warm, daemon=True).start()
    return Response(status_code=204)


@app.get("/d/{name}/run/{rid}/charts", response_class=HTMLResponse)
def run_charts(request: Request, name: str, rid: int):
    """A skill run's charts (the budget's bars, net worth, the calendar), for the chat page to show under its step (22f): the blocks
    from its record, drawn as on its page. An ask shows the charts of the skills the asked agent ran. Nothing when none."""
    r = get_run(rid)
    if r is None:  # v1-tests while it goes (owner, 2026-11-24): its live Tests block, which keeps itself current
        b = live_tests(get_current(rid), name)
        return HTMLResponse(templates.env.get_template("block.html").render(b=b) if b else "")
    if r["domain"] != name:
        return HTMLResponse("")
    runs = runs_in_ask(r) if r["kind"] == "ask" else [r]
    blocks = []
    for x in runs:
        mine = [b for sec in parse_about(x.get("result") or "") for b in sec["blocks"] if b.get("type") in ("buckets", "networth", "investments", "transactions", "calendar", "review", "review-auto", "review-balance", "review-archive", "plan-card", "tests", "teach")]
        for b in mine:
            b["fresh"] = fresh_line(x) if b["type"] not in ("calendar", "review", "review-auto", "review-balance", "review-archive", "plan-card", "tests", "teach") else None
            if b["type"] == "review":
                b.update(review_progress(x))
            if b["type"] == "review-balance":
                from hq.balancing import done_for
                b["done"] = done_for(x["id"])  # a Submit done: the block shows what it did (owner, 2026-11-14)
            if b["type"] == "review-archive":
                from hq.archiving import done_for as archive_done
                b["done"] = archive_done(x["id"])
        for b in (b for b in mine if b["type"] == "tests"):
            b.update(tests_ok(x))  # v1-tests: you OK it in the chat, so seeing it there isn't enough
        if mine and x.get("look") == "waiting" and any(b["type"] != "tests" for b in mine):
            looked(x["id"], "chat")  # you saw it in the chat: it leaves Ready for you (owner, 2026-10-29)
        blocks += mine
    tpl = templates.env.get_template("block.html")
    return HTMLResponse("".join(tpl.render(b=b) for b in blocks))


def fresh_line(view: dict) -> dict | None:
    """Fresh data first (owner, 2026-10-31): how fresh a money view's data was when it ran, from the accounts' last
    refresh (update-accounts) before it. Refreshed within a few minutes: *refreshed at 1:10 PM* (owner, 2026-10-31: not
    *just now*, which reads wrong a few minutes later); within the hour: *up to
    date*; a refresh that failed, or none for longer: a heads up."""
    from hq.runner import last_refresh
    last = last_refresh(view["domain"], "update-accounts", view["started"])
    if last is None:
        return {"tone": "off", "icon": "warning", "text": "Not refreshed yet: these are the saved numbers"}
    ago = lambda s: f"{round(s / 60)} min" if s < 5400 else f"{round(s / 3600)} h" if s < 172800 else f"{round(s / 86400)} days"
    at = time.strftime("%I:%M %p", time.localtime(last["started"])).lstrip("0")
    since = view["started"] - last["started"]
    if last["state"] != "done":
        good = last_refresh(view["domain"], "update-accounts", last["started"])
        while good and good["state"] != "done":
            good = last_refresh(view["domain"], "update-accounts", good["started"])
        old = f", showing data from {ago(view['started'] - good['started'])} ago" if good else ""
        return {"tone": "off", "icon": "warning", "text": f"Couldn't refresh at {at}{old}"}
    if since < 300:
        before = last_refresh(view["domain"], "update-accounts", last["started"])
        was = f" · the last was {ago(last['started'] - before['started'])} before" if before else ""
        return {"tone": "ok", "icon": "refresh", "text": f"Refreshed at {at}{was}"}
    if since < 3600:
        return {"tone": "ok", "icon": "check_circle", "text": f"Up to date · refreshed {at}, {ago(since)} before this"}
    return {"tone": "off", "icon": "warning", "text": f"Not refreshed: data from {ago(since)} before this ({at})"}


@app.get("/d/{name}/chat/{rid}/ask/{gate}")
def chat_ask_state(name: str, rid: int, gate: int):
    """A Yes/No card (22h): is its first-ask still waiting, or what did you choose."""
    find_session(name, rid)
    live = get_current(gate)
    if live is not None and live["kind"] == "ask" and live["state"] == "waiting":
        s = live.get("saved") or {}
        return JSONResponse({"state": "waiting", "asker": live["what"], "target": s.get("target", ""),
                             "question": (live.get("input") or {}).get("question", ""), "send": bool(s.get("send")),
                             "read": bool(s.get("read")), "scope": s.get("scope", "")})
    r = get_run(gate)
    if r is None or r["kind"] != "gate":
        raise HTTPException(404, f"No ask #{gate}")
    inp = r["input"] or {}
    return JSONResponse({"state": r["outcome"], "asker": (r["started_by"] or "").removeprefix("agent:"),
                         "target": inp.get("who it asks") or inp.get("the chat it reads", ""),
                         "question": inp.get("the question") or inp.get("why", ""),
                         "send": bool(inp.get("send")), "read": bool(inp.get("read")), "scope": inp.get("scope", "")})


@app.post("/d/{name}/chat/{rid}/ask/{gate}")
def chat_ask_decide(name: str, rid: int, gate: int, choice: str):
    """Yes or No on the card (22h): decides the first-ask gate, then sends your answer as your reply so the agent
    asks again (or doesn't); while it's still replying, the answer waits until it's done."""
    from hq.asks import decide_first_ask
    if choice not in ("ok", "no"):
        raise HTTPException(400, "Yes or No")
    cur, r = find_session(name, rid)
    saved = (get_current(gate) or {}).get("saved") or {}
    send, read, once = bool(saved.get("send")), bool(saved.get("read")), saved.get("scope") == "once"
    if not decide_first_ask(gate, choice, "in the chat"):
        raise HTTPException(409, "Already answered")
    chat = open_chat(cur["domain"], r["what"], r["input"]["session"])
    if read:  # owner, 2026-11-18: one chat reads another
        said = (("Yes, read chats here." if once else "Yes, read it.") if choice == "ok"
                else "No, don't read chats in this chat." if once else "No, don't read that chat.")
    elif send:  # 12c-7: a change sent to builder
        said = "Yes, send it." if choice == "ok" else "No, don't send it."
    else:
        said = "Yes, go ahead and ask." if choice == "ok" else "No, don't ask other agents."

    def send():
        for _ in range(600):  # up to 10 minutes
            if not chat.replying:
                chat.send(said)
                return
            time.sleep(1)
    threading.Thread(target=send, daemon=True).start()
    return Response(status_code=204)


@app.get("/d/{name}/chat/{rid}/change/{run}")
def chat_change_state(name: str, rid: int, run: int):
    """A part change's card in the chat (owner, 2026-11-15): what it changes while it waits, else how it's going or ended."""
    from hq.changecard import change_card
    find_session(name, rid)
    return JSONResponse(change_card(run))


@app.post("/d/{name}/chat/{rid}/change/{run}")
def chat_change_decide(name: str, rid: int, run: int, choice: str, comment: str = ""):
    """OK, Change or No on the card: the same decision as in Ready for you; then the card as it is now."""
    from hq.changecard import change_card, decide_change
    find_session(name, rid)
    why = decide_change(run, choice, comment)
    if why:
        return JSONResponse({"error": why} | change_card(run), status_code=409 if "decided" in why else 400)
    for _ in range(50):  # a moment, so the card shows it done (or, after Change, being made)
        now = get_current(run)
        if now is None or now.get("step") == "revising" or (now["state"] == "waiting" and now.get("step") != "small-change"):
            break
        time.sleep(0.1)
    return JSONResponse(change_card(run))


@app.get("/d/{name}/chat/{rid}/budget/{ask}")
def chat_budget_state(name: str, rid: int, ask: int):
    """The over-budget card (owner, 2026-11-13): an ask paused at its token limit, or what you chose."""
    from hq.asks import paused_state
    find_session(name, rid)
    s = paused_state(ask)
    if s is None:
        raise HTTPException(404, f"No ask #{ask}")
    return JSONResponse(s)


@app.post("/d/{name}/chat/{rid}/budget/{ask}")
def chat_budget_decide(name: str, rid: int, ask: int, choice: str):
    """Keep going or Stop on the card: recorded on the paused ask, then sent as your reply so the agent asks again and
    the ask picks up its same session (Stop: it answers with what it found so far)."""
    from hq.asks import decide_paused
    if choice not in ("keep", "stop"):
        raise HTTPException(400, "Keep going or Stop")
    cur, r = find_session(name, rid)
    if not decide_paused(ask, choice):
        raise HTTPException(409, "Already chosen")
    chat = open_chat(cur["domain"], r["what"], r["input"]["session"])
    said = ("Keep going: ask again with the same question." if choice == "keep" else
            "Stop: ask again with the same question, so it answers with what it found so far.")

    def send():
        for _ in range(600):  # up to 10 minutes
            if not chat.replying:
                chat.send(said)
                return
            time.sleep(1)
    threading.Thread(target=send, daemon=True).start()
    return Response(status_code=204)


def find_offer(name: str, rid: int, oid: str) -> tuple[dict, dict, dict]:
    from hq import offers
    cur, r = find_session(name, rid)
    try:
        offer = offers.load(oid)
    except (KeyError, OSError, ValueError):
        raise HTTPException(404, f"No Save tray {oid}")
    if offer.get("session") != r["input"]["session"]:
        raise HTTPException(404, f"No Save tray {oid} in this chat")
    return cur, r, offer


@app.get("/d/{name}/chat/{rid}/save/{oid}")
def chat_save_state(name: str, rid: int, oid: str):
    """A Save tray (step 2d): its lines and where each stands, and every place it could go instead (for edit)."""
    from hq import offers
    _, _, offer = find_offer(name, rid, oid)
    domains = {d["name"]: d for d in load_domains()}
    home = domains.get(offer["home"])
    agent = next((a for a in load_agents(home) if a["name"] == offer["agent"]), None) if home else None
    groups = [{"name": g["name"], "title": path_title(g)} for g in load_groups() if g["name"] != "other"]  # 2e/2f: edit's group list
    return JSONResponse(offers.view(offer) | {"places": offers.places(agent, offer["home"]) if agent else [], "groups": groups})


@app.post("/d/{name}/chat/{rid}/save/{oid}")
async def chat_save_decide(request: Request, name: str, rid: int, oid: str, i: int, choice: str):
    """Your button on one line of a Save tray (step 2d): ok saves it (with your edits: domain, section, what), no
    skips it, undo brings a skipped one back until your next message."""
    from starlette.concurrency import run_in_threadpool
    from hq import offers
    find_offer(name, rid, oid)
    form = await request.form()
    try:
        tray = await run_in_threadpool(offers.decide, oid, i, choice, str(form.get("domain") or ""),
                                       str(form.get("section") or ""), str(form.get("what") or ""),
                                       {k: str(form.get(k) or "") for k in ("name", "title", "card", "group", "sections", "done")}
                                       | ({"reads": str(form.get("reads") or "")} if "reads" in form else {}))
    except KeyError:
        raise HTTPException(404, "No such line")
    except ValueError as e:
        raise HTTPException(409, str(e))
    except Exception as e:  # anything else still reaches the card in words, never as "invalid json" (owner, 2026-11-13)
        import logging; logging.getLogger("hq").exception("deciding offer %s", oid)
        raise HTTPException(500, f"Something went wrong: {e}")
    return JSONResponse(tray)


@app.get("/d/{name}/chat/{rid}/terminal/{cid}")
def chat_terminal_state(name: str, rid: int, cid: int):
    """A terminal card (3c): what would run, where, why, what it changes, and whether you answered."""
    from hq import terminal
    _, r = find_session(name, rid)
    try:
        c = terminal.load(cid)
    except (OSError, ValueError):
        raise HTTPException(404, f"No terminal card #{cid}")
    if r["input"]["session"] not in (c.get("session"), c.get("asked_in")):  # 3c-2: or the chat that asked terminal
        raise HTTPException(404, f"No terminal card #{cid} in this chat")
    return JSONResponse(terminal.view(c))


@app.post("/d/{name}/chat/{rid}/terminal/{cid}")
def chat_terminal_decide(name: str, rid: int, cid: int, choice: str):
    """Your Run it (ok) or No on a terminal card (3c); the page then tells the agent, as your reply."""
    from hq import terminal
    _, r = find_session(name, rid)
    try:
        return JSONResponse(terminal.decide(cid, choice, r["input"]["session"]))
    except (KeyError, OSError):
        raise HTTPException(404, f"No terminal card #{cid} in this chat")
    except ValueError as e:
        raise HTTPException(409, str(e))


@app.post("/d/{name}/chat/{rid}/terminal/{cid}/stop")
def chat_job_stop(name: str, rid: int, cid: int):
    """Stop on a job card (Permissions, step 12 slice 3): the job ends (anything more asks you again) and the agent
    stops its reply, as the chat's Stop does."""
    from hq import terminal
    _, r = find_session(name, rid)
    try:
        c = terminal.stop_job(cid, r["input"]["session"])
    except (KeyError, OSError):
        raise HTTPException(404, f"No job card #{cid} in this chat")
    except ValueError as e:
        raise HTTPException(409, str(e))
    chat = CHATS.get(r["input"]["session"])
    if chat is not None and chat.replying:
        chat.stop_steps()
        threading.Thread(target=chat.stop, daemon=True).start()
    return JSONResponse(c)


@app.post("/d/{name}/chat/{rid}/balance")
async def chat_balance(request: Request, name: str, rid: int):
    """Step 2i: your Submit on a domain's balance cards. HQ does the OK'd ones (only suggestions HQ review drew for that
    domain), puts off Keep as is, and gives back what it did, which the page sends as your reply."""
    from starlette.concurrency import run_in_threadpool
    from hq import balancing
    find_session(name, rid)
    body = await request.json()
    domain, choices = str(body.get("domain") or ""), body.get("choices") or []
    why = balancing.check(domain, choices)
    if why:
        raise HTTPException(409, why)
    try:
        said = await run_in_threadpool(balancing.apply, domain, choices)
        done = balancing.done_for(balancing._drawn_run(domain)[0])
    except Exception as e:
        import logging; logging.getLogger("hq").exception("balancing %s", domain)
        raise HTTPException(500, f"Something went wrong: {e}")
    return JSONResponse({"said": said, "done": done or []})


@app.post("/d/{name}/chat/{rid}/archive")
async def chat_archive(request: Request, name: str, rid: int):
    """Step 2j: your Submit on a domain's Archive or merge card in HQ review (owner, 2026-11-14: part of review, not
    the domain's page). HQ archives it, merges it where you picked (any domains) then archives it, keeps it 6 months,
    or leaves it; gives back what it did, which the page sends as your reply."""
    from hq import archiving
    find_session(name, rid)
    body = await request.json()
    domain, choice = str(body.get("domain") or ""), str(body.get("choice") or "")
    if choice == "merge":
        why = archiving.check_merge(domain, body.get("moves") or [])
        if why:
            raise HTTPException(409, why)
    try:
        said, done = await run_in_threadpool(archiving.decide, domain, choice, body.get("moves") or [])
    except ValueError as e:
        raise HTTPException(409, str(e))
    return JSONResponse({"said": said, "done": done})


@app.post("/d/{name}/bring-back")
async def bring_back_domain(name: str):
    """Step 2j: back on Home, in its group, saving and review again."""
    from hq import archiving
    try:
        archiving.bring_back(name)
    except ValueError as e:
        raise HTTPException(409, str(e))
    return JSONResponse({"ok": True})


@app.post("/d/{name}/chat/{rid}/mode")
def chat_ask_mode(name: str, rid: int, mode: str):
    """Permissions (22h; step 12, owner 2026-12-13): Ask every time · Ask once · Auto, for this chat."""
    from hq.asks import MODES, set_chat_mode
    if mode not in MODES:
        raise HTTPException(400, "every, once or auto")
    _, r = find_session(name, rid)
    set_chat_mode(r["input"]["session"], mode)
    return Response(status_code=204)


@app.post("/d/{name}/chat/{rid}/model")
def chat_set_model(name: str, rid: int, model: str):
    """The Model dropdown (22i): Opus, Sonnet or Haiku for this chat, from your next message on."""
    from hq.asks import MODELS, set_chat_model
    if model not in MODELS:
        raise HTTPException(400, "opus, sonnet or haiku")
    _, r = find_session(name, rid)
    set_chat_model(r["input"]["session"], model)
    chat = CHATS.get(r["input"]["session"])
    if chat is not None:
        chat.set_model(model)
    return Response(status_code=204)


@app.post("/d/{name}/chat/{rid}/open")
def chat_open_file(name: str, rid: int, file: str):
    """A Wrote or Changed step (22g): that file opens on your PC; only a file in the session's domain folder."""
    cur, r = find_session(name, rid)
    folder = Path(cur["domain"]["folder"]).resolve()
    path = (folder / file).resolve()
    if not path.is_relative_to(folder) or not path.exists():
        raise HTTPException(404, f"No file {file} in {name}")
    open_on_desktop(path)
    return Response(status_code=204)


async def said_files(form) -> list[dict]:
    """Your files (22g), inside your message."""
    from hq.chat import FILE_MAX, readable
    files = []
    for f in form.getlist("files"):
        if not getattr(f, "filename", None):
            continue
        data = await f.read()
        if len(data) > FILE_MAX:
            raise HTTPException(413, f"{f.filename} is over 10 MB")
        if why := readable(f.filename, f.content_type or ""):
            raise HTTPException(415, why)
        files.append({"name": f.filename, "type": f.content_type or "", "data": data})
    return files


@app.post("/d/{name}/chat/{rid}/say")
async def chat_say(request: Request, name: str, rid: int):
    """Your reply in the chat page (22b). A chat that isn't open in HQ (e.g. after a restart) is opened again first."""
    cur, r = find_session(name, rid)
    form = await request.form()
    message = str(form.get("message") or "").strip()
    if not message:
        raise HTTPException(400, "Type a message first")
    files = await said_files(form)
    chat = open_chat(cur["domain"], r["what"], r["input"]["session"])
    chat.send(message, files, pair=True)  # send anytime: also while it's still replying; pair: may get a second version
    return Response(status_code=204)


@app.post("/d/{name}/chat/{rid}/terminal")
def chat_terminal(name: str, rid: int):
    """Open in terminal (22c): the same session in Claude Code, in a terminal window. HQ's own copy of it closes
    first, so only one of them writes it. No content back: the chat page stays as it is."""
    cur, r = find_session(name, rid)
    close_chat(r["input"]["session"])
    reopen_session(cur["domain"], r["what"], r["input"]["session"])
    return Response(status_code=204)


def find_skill(name: str, skill: str) -> tuple[dict, dict]:
    _, cur = page_for(name)
    k = next((k for k in load_skills(cur["domain"]) if k["name"] == skill), None)
    if k is None:
        raise HTTPException(404, f"No skill named {skill} in {name}")
    return cur, k


def skill_form(k: dict, values: dict | None = None, errors: dict | None = None) -> list[dict]:
    """One Field per input, in the skill's order; a date that starts as today does."""
    values, errors, fields = values or {}, errors or {}, []
    for n, spec in (k.get("inputs") or {}).items():
        spec = spec or {}
        start = time.strftime("%Y-%m-%d") if spec.get("default") == "today" else spec.get("default", "")
        value = values.get(n, start)
        fields.append({"name": n, "label": spec.get("label") or n.replace("-", " ").replace("_", " ").capitalize(),
                       "kind": spec.get("kind", "text"), "unit": spec.get("unit", ""), "options": spec.get("options") or [],
                       "optional": spec.get("optional"), "more": bool(spec.get("more")),  # folded under More (23b)
                       "changed": str(value or "") != str(start or ""),
                       "value": "" if value is None else value, "hint": spec.get("check", ""), "error": errors.get(n, "")})
    return fields


def show_skill(request: Request, name: str, k: dict, values=None, errors=None, refused=None):
    cur = page_for(name)[1]
    sections = skill_sections(k)
    sections.insert(1, running_section([r for r in current_runs(name) if r["kind"] == "skill" and r["what"] == k["name"]]))
    ctx = dict(title=k["name"], line=f"{name} · skill", sections=sections)
    if you_can_run(k):
        ctx |= dict(buttons=[{"label": "Run", "icon": "play_arrow", "primary": True}], refused=refused,
                    form={"action": f"{cur['href']}/skill/{k['name']}/run", "fields": skill_form(k, values, errors)})
    return show(request, "details.html", name, **ctx)


@app.get("/d/{name}/skill/{skill}", response_class=HTMLResponse)
def skill_page(request: Request, name: str, skill: str):
    _, k = find_skill(name, skill)
    return show_skill(request, name, k)


@app.post("/d/{name}/skill/{skill}/run", response_class=HTMLResponse)
async def run_skill(request: Request, name: str, skill: str):
    """Run: check the inputs, then start it in the background and go to its run page, which shows it running and
    turns Done by itself. A script skill gets 0.8 s first, so a mistake or a refusal goes back to the form, as before."""
    cur, k = find_skill(name, skill)
    raw = {key: str(v) for key, v in (await request.form()).items()}
    values, errors = check_inputs(k, raw)
    if errors:
        return show_skill(request, name, k, raw, errors)
    rid = start_skill(cur["domain"], k, values)
    model = k.get("steps") == "model"  # a model skill goes straight to its running page; a script skill is done in 0.8 s
    done, errors = await run_in_threadpool(wait, rid, 0 if model else 0.8)
    if errors:
        return show_skill(request, name, k, raw, errors)
    r = get_run(rid) if done else None
    if r and r["outcome"].startswith("denied"):
        return show_skill(request, name, k, raw, refused=r["outcome"][8:])
    return RedirectResponse(f"{cur['href']}/run/{rid}", status_code=303)


def when(t: float) -> str:
    """Today 10:12 · Mon 10:12 · Oct 12."""
    now, lt = time.localtime(), time.localtime(t)
    if lt[:3] == now[:3]:
        return time.strftime("today %H:%M", lt)
    return time.strftime("%a %H:%M" if time.time() - t < 6 * 86400 else "%b %d", lt)


def who(started_by: str) -> str:
    return "you" if started_by == "human" else started_by.split(":", 1)[-1]


def history_row(domain: dict, r: dict) -> dict:
    """One History (or Sessions) row. A session reads "agent · its name", the name read live from Claude Code."""
    by = {"by": who(r["started_by"]),
          "by_group": {"human": "You", "schedule": "A schedule", "watch": "A watch"}.get(r["started_by"], "An agent")}  # 12c-2: A schedule
    if r["kind"] == "session":
        inp = json.loads(r["input"]) if isinstance(r["input"], str) else r["input"] or {}
        name = session_name(domain["folder"], inp["session"]) if inp.get("session") else None
        return by | {"icon": "forum", "title": f"{r['what']} · {name}" if name else f"Session with {r['what']}", "what": "Session",
                     "when": when(r["started"]), "denied": False, "href": f"/d/{domain['name']}/chat/{r['id']}"}
    denied = r["outcome"].startswith("denied")
    return by | {"icon": {"denial": "block", "workflow": "account_tree", "ask": "support_agent", "gate": "approval"}.get(r["kind"], "bolt"),
                 "title": r["title"],
                 "what": {"denial": "Denied", "workflow": "Workflow", "ask": "Ask", "gate": "Decision"}.get(r["kind"], "Skill"),
                 "when": when(r["started"]) + (" · denied" if denied else ""), "denied": denied,
                 "href": f"/d/{domain['name']}/run/{r['id']}"}


def draft_size(draft) -> tuple[str, str] | None:
    """("big" or "small", why) for a draft, as HQ decides it (step 18a), or None if it can't be read."""
    from hq.drafts import DraftError, parse, speed
    try:
        return speed(parse(str(draft or "")))
    except DraftError:
        return None


def size_section(draft) -> dict | None:
    """Size, first on a definition change's page (owner, 2026-10-22: make big or small plain to see)."""
    size = draft_size(draft)
    if size is None:
        return None
    how, why = size
    text = (f"Big change: {why}. It goes through part-rollout: checked, tested (a separate tester writes the tests, HQ runs them), then your review here." if how == "big" else
            f"Small change: only {why} changes. It's checked; small changes need no tester.")
    return {"title": f"Size: {how}", "icon": "straighten", "open": True, "blocks": [{"type": "text", "text": text}]}


def used_by_section(draft) -> dict | None:
    """Used by (step 18c, T10): for a removal, what named the part before and the line the draft takes it out of."""
    from hq.drafts import used_by
    rows = [[ref, f"had: {line}  →  taken out"] for ref, line in used_by(str(draft or ""))]
    if not rows and "=== remove " not in str(draft or ""):
        return None
    return {"title": "Used by", "icon": "link", "open": True, "blocks": [
        {"type": "keyvalue", "rows": rows} if rows else {"type": "text", "text": "Nothing else named it."}]}


def rollout_changes(rid: int) -> dict | None:
    """Your changes on a part-rollout run (step 18b): each time it went back to propose (your Change at review, a failed
    check or a failed test, with only what failed) and what builder said it did then."""
    rows, n = [], 0
    for c in runs_started_by(rid):
        if c["kind"] == "gate" and c["what"] == "rollout-review" and c["outcome"] == "change":
            n += 1
            rows.append([f"{n} · You", ((c["did"] or [{}])[0]).get("comment") or ""])
        elif c["kind"] == "skill" and c["what"] == "check-parts" and "## Outcome\nfail" in (c.get("result") or ""):
            n += 1
            rows.append([f"{n} · Checks", sections_of(c["result"]).get("summary") or "a check failed"])
        elif c["kind"] == "skill" and c["what"] == "run-tests" and "## Outcome\nfail" in (c.get("result") or ""):
            n += 1
            rows.append([f"{n} · Tests", sections_of(c["result"]).get("failures") or "a test failed"])
        elif c["kind"] == "agent" and c["what"] in ("builder", "part-manager") and rows and rows[-1][0].endswith(("You", "Checks", "Tests")):
            rows.append([c["what"], (c.get("result") or "").partition("## Summary")[2].partition("\n## ")[0].strip() or c["title"]])
    return {"title": "Your changes", "icon": "edit_note", "open": True, "blocks": [{"type": "keyvalue", "rows": rows}]} if rows else None


def changes_section(rid: int, working: str | None = None) -> dict | None:
    """Your changes (step 18b): each Change you chose at small-change, with what the agent said it did, so you see your
    comment arrived and how it was read. working: the comment being worked on now."""
    rows = []
    for c in runs_started_by(rid):
        if c["started_by"] != "rule:small-change":
            continue
        said = (c.get("result") or "").partition("## Summary")[2].strip() or c["title"]  # whole, not History's one line
        rows += [[f"{len(rows) // 2 + 1} · You", (c["input"] or {}).get("comment") or ""], [c["what"], said]]
    if working is not None:
        rows += [[f"{len(rows) // 2 + 1} · You", working], ["builder", "working on it…"]]
    return {"title": "Your changes", "icon": "edit_note", "open": True, "blocks": [{"type": "keyvalue", "rows": rows}]} if rows else None


@app.get("/d/{name}/run/{rid}", response_class=HTMLResponse)
def run_page(request: Request, name: str, rid: int):
    """A finished skill run (the Skill run type): Status · Context · Input · Output. No buttons."""
    r = get_run(rid)
    if r is None:
        live = get_current(rid)
        if live and live["domain"] == name and live["kind"].startswith("improve"):
            return improve_run_page(request, name, live)
        if live and live["domain"] == name:
            if live["state"] == "waiting" and (live.get("saved") or {}).get("stopped"):
                return stopped_page(request, name, live)
            if live["state"] == "waiting" and (live.get("saved") or {}).get("rule"):
                return rule_decision_page(request, name, live)
            if live["kind"] == "workflow" and live["state"] == "waiting":
                return decision_page(request, name, live)
            if live["state"] == "waiting":
                return act_decision_page(request, name, live)
            return workflow_page_run(request, name, live, True) if live["kind"] == "workflow" else live_page(request, name, live)
    if r is None or r["domain"] != name:
        raise HTTPException(404, f"No run #{rid} in {name}")
    if r["kind"].startswith("improve"):
        return improve_run_page(request, name, r)
    if r["kind"] == "denial":
        return denial_page(request, name, r)
    if r["kind"] == "workflow":
        return workflow_page_run(request, name, r, False)
    if r["kind"] == "gate":
        return decided_page(request, name, r)
    kv = lambda rows: {"type": "keyvalue", "rows": rows}
    took = max(r["ended"] - r["started"], 0)
    denied = r["outcome"].startswith("denied")
    said_no = r["outcome"].startswith("denied: you chose")
    status = ({"type": "status", "state": "failed", "text": f"{'Not done' if said_no else 'Refused'} {when(r['ended'])}: {r['outcome'][8:]}"} if denied else
              {"type": "status", "state": "ok", "text": f"Done {when(r['ended'])} · took {took:.1f} s"})
    inputs = [[k, "" if v is None else str(v)] for k, v in (r["input"] or {}).items()]
    did = [d for d in r["did"] or [] if "add_row" in d]
    output = [{"type": "text", "text": r["outcome"] if denied else
               f"Added {len(did)} row{'s' if len(did) != 1 else ''} to " + ", ".join(sorted({d['add_row'] for d in did}))}] if did or denied else \
             [{"type": "text", "text": "Nothing changed"}]
    remembered = [d for d in r["did"] or [] if "memory" in d]
    if remembered and not denied:
        from hq.memory import line
        src = remembered[0]["source"]
        output = [b for b in output if did] + [kv([["Memory", f"{src if '/' in src else name + '/' + src}: "
                                                    + "; ".join(line(d) for d in remembered)],
                                                   ["Allowed by", "; ".join(sorted({d["allowed_by"] for d in remembered}))]])]
    acted = [d for d in r["did"] or [] if "act" in d and "allowed_by" in d]
    if acted and not denied:
        output = [b for b in output if did] + [kv([["Did", f"{d['act']} on {name}/{d['source']}" + act_case(d.get("row"))],
                                                   ["Allowed by", d["allowed_by"]]]) for d in acted]
    sections = [
        {"title": "Status", "icon": "info", "blocks": [status]},
        {"title": "Context", "icon": "account_tree", "blocks": [kv([
            ["From", f"{name} › {r['what']}"], ["Started by", "you, with Run" if r["started_by"] == "human" else who(r["started_by"])],
            ["Run", f"#{r['id']}"]] + ([["Part of", f"run #{r['parent']}"]] if r.get("parent") else [])
            + ([["Cost", cost_line(r["cost"])]] if r["cost"] else []))]},
        {"title": "Input", "icon": "input", "blocks": [kv(inputs) if inputs else {"type": "text", "text": "Nothing"}]},
        {"title": "Output", "icon": "output", "blocks": output},
    ]
    sections[2:2] = [c for c in [changes_section(r["id"])] if c]
    agent = parse_about(r["result"]) if r.get("result") else []
    if agent and agent[0]["title"].lower() != "summary":  # a Summary is required; say so rather than hide it
        agent.insert(0, {"title": "Summary", "icon": "short_text", "blocks": [{"type": "text", "text": "[no Summary: the agent left it out]"}]})
    for sec in agent:
        sec["icon"] = "short_text" if sec["title"].lower() == "summary" else sec["icon"]
    big = ("buckets", "networth", "investments", "transactions", "calendar", "review", "review-balance", "review-archive", "tests")  # the budget review, net worth, investments, transactions, the calendar: first, open (23b slices 11, 11c, 11f, 11g, 9a)
    budget = any(b.get("type") in big for sec in agent for b in sec["blocks"])
    shown = [sec for sec in agent if budget and (any(b.get("type") in big for b in sec["blocks"])
                                                 or sec["title"] in ("Saved", "Questions"))]
    for b in (b for sec in shown for b in sec["blocks"] if b.get("type") in big and b["type"] != "calendar"):
        b["fresh"] = fresh_line(r) if b["type"] not in ("review", "review-balance", "review-archive", "tests") else None
        if b["type"] == "review":
            b.update(review_progress(r))
    for b in (b for sec in agent for b in sec["blocks"] if b.get("type") in ("review-balance", "review-archive")):
        from hq.archiving import done_for as archive_done
        from hq.balancing import done_for
        b["done"] = (done_for if b["type"] == "review-balance" else archive_done)(r["id"])
    sections[:0] = [sec | {"open": True} for sec in shown]
    agent = [sec for sec in agent if sec not in shown]
    look = r.get("look") == "waiting"  # it asked you to look at it: OK takes it out of Ready for you (23b slice 11)
    return show(request, "details.html", name, title=r["title"], back=f"/d/{name}",
                buttons=[{"label": "OK", "icon": "check", "primary": True, "action": f"/d/{name}/run/{rid}/looked"}] if look else None,
                does="OK takes it out of Ready for you; it stays in History" if look else None,
                line=f"{name} · {r['what']} · {'not done' if said_no else 'refused' if denied else 'done'} {when(r['ended'])}"
                     + (" · seen in a chat" if r.get("look") == "chat" else ""), sections=sections,
                agent=agent)


def workflow_page_run(request: Request, name: str, r: dict, live: bool):
    """A workflow run (the Run type): Status · Steps · Context · Input, and what its last step made.
    While it goes: Pause or Resume, and Stop; the page keeps itself current. Done or stopped: no buttons."""
    kv = lambda rows: {"type": "keyvalue", "rows": rows}
    _, cur = page_for(name)
    wf = next((w for w in load_workflows(cur["domain"]) if w["name"] == r["what"]), {"steps": {}, "paths": {}})
    if live:
        taken = (r.get("saved") or {}).get("taken") or []
        tokens = (r.get("saved") or {}).get("tokens", 0)
        limit = (r.get("saved") or {}).get("limit")
        paused = r["state"] == "paused"
        blocked = r["state"] == "blocked" or (r.get("saved") or {}).get("held")
        waits = ", ".join(f"#{a} {(get_current(a) or get_run(a) or {}).get('title', '')}".strip() for a in r.get("after") or []
                          if not (get_run(a) or {}).get("state") == "done")
        status = {"type": "status", "state": "blocked" if blocked else "waiting" if paused else "running", "since": None if paused or blocked else r["started"],
                  "text": f"Blocked, paused: it won't start until you press Resume (it waits for {waits})" if blocked and paused else
                          f"Blocked: waits for {waits} to reach its end, then starts by itself" if blocked else
                          f"Paused before {r['step']}: press Resume to go on" if paused else
                          f"Pausing: {r['step']} finishes first, then the run holds" if r["state"] == "pausing" else f"Running {r['step']}"}
    else:
        taken, tokens = r["did"] or [], (r["cost"] or {}).get("tokens", 0)
        limit = (r["cost"] or {}).get("budget")
        stopped = r["outcome"].startswith("denied")
        status = {"type": "status", "state": "failed" if stopped else "ok",
                  "text": f"Stopped {when(r['ended'])}: {r['outcome'][8:]}" if stopped else
                          f"Done {when(r['ended'])} · took {max(r['ended'] - r['started'], 0):.0f} s"}
    rows = steps_rows(name, r, taken)
    if live and r.get("step") and r["state"] in ("running", "pausing"):
        kind, who_ = doer((wf.get("steps") or {}).get(r["step"]))
        rows.append({"icon": "progress_activity", "spin": True, "title": f"{r['step']} · {who_} · working",
                     "href": part_href(name, kind, who_)})
    budget = tokens_text(limit) if limit else (wf.get("budget") or {}).get("tokens")  # with what you added at over-budget
    sections = [
        {"title": "Status", "icon": "info", "open": live, "blocks": [status]},
        {"title": "Steps", "icon": "account_tree", "open": live, "count": len(rows), "rows": rows} if rows else
        {"title": "Steps", "icon": "account_tree", "blocks": [{"type": "text", "text": "Not started yet: it's blocked" if live and
                                                                                 (r["state"] == "blocked" or (r.get("saved") or {}).get("held")) else "Starting"}]},
        {"title": "Context", "icon": "account_tree", "blocks": [kv([
            ["From", f"{name} › {r['what']}"], ["Started by", "you, with Start" if r["started_by"] == "human" else who(r["started_by"])],
            ["Run", f"#{r['id']}"]] + after_rows(r) + [["Cost", f"{tokens:,} tokens" + (f" of {budget}" if budget else "") + " so far" * live]])]},
        {"title": "Input", "icon": "input", "blocks": [kv([[k, "" if v is None else str(v)] for k, v in (r["input"] or {}).items()])]},
    ]
    started = started_runs(r["id"])
    if started:  # Runs it started (only if any): each its own run, going or finished
        sections.insert(3, {"title": "Runs it started", "icon": "call_split", "count": len(started), "rows": started})
    agent = parse_about(r["result"]) if not live and r.get("result") else []
    for sec in agent:
        sec["icon"] = "short_text" if sec["title"].lower() == "summary" else sec["icon"]
    buttons = None
    if live and (r["state"] == "blocked" or (r.get("saved") or {}).get("held")):
        base = f"/d/{name}/run/{r['id']}"
        buttons = [{"label": "Resume", "icon": "play_arrow", "primary": True, "action": f"{base}/resume"} if r["state"] == "paused" else
                   {"label": "Pause", "icon": "pause", "action": f"{base}/pause"},
                   {"label": "Stop", "icon": "stop", "action": f"{base}/stop"}]
        return show(request, "details.html", name, title=r["title"], back=f"/d/{name}", sections=sections,
                    line=f"{name} · {r['what']} · blocked since {when(r['started'])}", buttons=buttons,
                    does="Pause: it won't start, even when what it waits for is done · Stop: it never starts, and nor does anything waiting on it")
    if live:
        base = f"/d/{name}/run/{r['id']}"
        buttons = [{"label": "Resume", "icon": "play_arrow", "primary": True, "action": f"{base}/resume"} if r["state"] in ("paused", "pausing") else
                   {"label": "Pause", "icon": "pause", "action": f"{base}/pause"},
                   {"label": "Stop", "icon": "stop", "action": f"{base}/stop"}]
    state = r["state"] if live else ("stopped" if r["outcome"].startswith("denied") else "done")
    return show(request, "details.html", name, title=r["title"], back=f"/d/{name}", sections=sections, agent=agent,
                line=f"{name} · {r['what']} · {state} {when(r['started'] if live else r['ended'])}", buttons=buttons,
                does=("Pause: the step that's working finishes, then the run holds · Stop: ends it now; the working step writes nothing"
                      if live else None))


def started_runs(rid: int) -> list[dict]:
    """The runs a workflow run's agent step started (a fan-out, step 16b), in order: going ones as in Running,
    finished ones ticked (or crossed, if stopped)."""
    going = [running_row(r) | {"id": r["id"]} for r in current_runs() if r.get("parent") == rid]
    done = [{"id": r["id"], "icon": "cancel" if r["outcome"].startswith("denied") else "check_circle", "title": r["title"],
             "href": f"/d/{r['domain']}/run/{r['id']}"}
            for r in runs_started_by(rid) if r["started_by"].startswith("agent:")]
    return [{k: v for k, v in x.items() if k != "id"} for x in sorted(going + done, key=lambda x: x["id"])]


def after_rows(r: dict) -> list[list[str]]:
    """Context lines: the run whose step started it (a fan-out), and on a to-do list what it waited for and the list."""
    rows = [["Part of", f"run #{r['parent']}"]] if r.get("parent") else []
    rows += [["After", ", ".join(f"run #{a}" for a in r["after"])]] if r.get("after") else []
    return rows + ([["To-do", r["todo"]["name"]]] if r.get("todo") else [])


def steps_rows(name: str, r: dict, taken: list[dict]) -> list[dict]:
    icons = {"agent": "support_agent", "skill": "bolt", "gate": "approval"}
    rows = []
    for t in taken:
        bad = t["outcome"] in ("stopped", "refused", "cut off")
        rows.append({"icon": "error" if bad else icons.get(t["kind"], "circle"), "tone": "fail" if bad else None,
                     "title": f"{t['step']}{'' if t['who'] == t['step'] else ' · ' + t['who']} · {t['outcome']}" + (f" → {t['next']}" if t.get("next") else ""),
                     "href": f"/d/{name}/run/{t['run']}" if t.get("run") else f"/d/{name}/workflow/{r['what']}"})
    return rows


def paragraphs(v) -> list[dict]:
    """What a gate shows: one text block per paragraph, as on a run page."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", str(v or "").strip()) if p.strip()]
    return [{"type": "text", "text": p} for p in paras] or [{"type": "text", "text": "(empty)"}]


def rollout_blocks(i: str, v) -> list[dict]:
    """What rollout-review shows (step 18b): the draft as its files, the check results without their headings, and each
    test HQ ran with what it saw (and an agent's answer under it)."""
    if i == "draft":
        return shown_blocks({"source": "definitions"}, "files", v)
    if i == "check-results":
        secs = sections_of(v)
        return paragraphs("\n\n".join(x for x in (secs.get("summary"), secs.get("fails")) if x) or v)
    if i == "test-results":  # each test HQ ran, then the agent's answer under it (step 18c)
        blocks = []
        for line in str(v or "").splitlines():
            if line.startswith(("✓", "✗")) or line.strip().startswith("Its answer:") or not blocks:
                blocks.append({"type": "text", "text": line.strip()})
            elif line.strip():
                blocks[-1]["text"] += " " + line.strip()
        return blocks or paragraphs(v)
    return paragraphs(v)


def choice_label(c: str) -> str:
    return "OK" if c == "ok" else c.capitalize()


def what_choices_do(wf: dict, step: str, gate: dict) -> str:
    """One line HQ writes from the gate's choices and the workflow's paths: "No ends the run · Change sends it back
    to draft, with your comment · OK goes on to send" (Gate › Rules)."""
    order, paths, need = list(wf.get("steps") or {}), (wf.get("paths") or {}).get(step) or {}, gate.get("comment") or {}
    out = []
    for c in reversed(list(gate.get("choices") or {})):
        to = paths.get(c, "end")
        does = ("ends the run" if to == "end" else
                f"sends it back to {to}" if to in order and order.index(to) < order.index(step) else f"goes on to {to}")
        out.append(f"{choice_label(c)} {does}" + (", with your comment" if need.get(c) == "required" else ""))
    return " · ".join(out)


def decision_page(request: Request, name: str, r: dict, comment: str = "", error: str = ""):
    """A workflow run waiting at a gate (the Decision type): Steps · Context, then what the gate shows; its choices as
    buttons, the line saying what each does, and the comment box when a choice takes one."""
    _, cur = page_for(name)
    wf = next((w for w in load_workflows(cur["domain"]) if w["name"] == r["what"]), {})
    spec = (wf.get("steps") or {}).get(r["step"]) or {}
    gate = load_gate(cur["domain"], spec.get("gate", "")) or {"choices": {}, "name": spec.get("gate", "?")}
    saved = r.get("saved") or {}
    outputs = saved.get("outputs") or {}
    rows = steps_rows(name, r, saved.get("taken") or [])
    rows.append({"icon": "approval", "title": f"{r['step']} · {gate['name']} · waiting for you", "href": f"/d/{name}/run/{r['id']}"})
    sections = [
        {"title": "Steps", "icon": "account_tree", "count": len(rows), "rows": rows},
        {"title": "Context", "icon": "account_tree", "blocks": [{"type": "keyvalue", "rows": [
            ["From", f"{name} › {r['what']} › {r['step']}"], ["Started by", "you, with Start" if r["started_by"] == "human" else who(r["started_by"])],
            ["Waiting", f"since {when(saved.get('since') or r['started'])}"], ["Run", f"#{r['id']}"]]}]},
    ]
    shown = [{"title": i.capitalize(), "icon": "short_text", "open": True, "blocks": rollout_blocks(i, outputs.get(i))
              if r["what"] == "part-rollout" else paragraphs(outputs.get(i))} for i in spec.get("input") or []]
    size = None
    if r["what"] == "part-rollout":  # Size first, then what you asked for so far (step 18b)
        size = draft_size(outputs.get("draft"))
        sections = ([c for c in [size_section(outputs.get("draft")), used_by_section(outputs.get("draft"))] if c] + sections
                    + [c for c in [rollout_changes(r["id"])] if c])
    need = [c for c, v in (gate.get("comment") or {}).items() if v == "required"]
    buttons = [{"label": choice_label(c), "icon": {"ok": "check", "no": "close", "change": "edit"}.get(c, "arrow_forward"),
                "primary": c == "ok", "value": c} for c in reversed(list(gate.get("choices") or {}))]
    label = "Comment" + (f" (needed for {', '.join(choice_label(c) for c in need)})" if need else "")
    fields = [{"name": "comment", "label": label, "kind": "long-text", "optional": not need, "value": comment,
               "error": error, "hint": ""}] if gate.get("comment") else []
    return show(request, "details.html", name, title=f"{r['title']} · {r['step']}", back=f"/d/{name}",
                line=f"{name} · {r['what']} · " + (f"{size[0]} change · " if size else "") + "waiting for you",
                sections=sections, agent=shown, buttons=buttons,
                form={"action": f"/d/{name}/run/{r['id']}/decide", "title": "Comment", "fields": fields},
                refused=error if error and not fields else None, does=what_choices_do(wf, r["step"], gate))


@app.get("/d/{name}/season", response_class=HTMLResponse)
def season_now(request: Request, name: str, said: str = ""):
    """The season we're in (step 12d-1): its page, or its setup until it's started."""
    from hq.plan import season_of
    from datetime import date
    return season_page(request, name, season_of(date.today()), said=said)


@app.get("/d/{name}/season/{sid}", response_class=HTMLResponse)
def season_page(request: Request, name: str, sid: str, said: str = "", setup: bool = False, embed: bool = False):
    """A season (step 12d-1, drawn 2026-11-16): focus, limits, the big goal tiles, progress, the season goals board or
    its sprints, one Add a season goal. Until it's started it's its setup: a draft with suggestions (no AI)."""
    from hq import plan
    if name != plan.HOME or not plan.has_plan() or not re.fullmatch(r"\d{4}-(winter|spring|summer|fall)", sid):
        raise HTTPException(404)
    v = plan.season_view(sid)
    setup = setup or v["state"] in ("new", "draft")
    sug = plan.suggestions(v) if setup else None
    return show(request, "season.html", name, sn=v, setup=setup, sug=sug, said=said, embed=embed,
                back="/", here=f"/d/{name}/season/{sid}" + ("/setup" if setup and v["state"] == "on" else "") + ("?embed=1" if embed else ""))


@app.get("/d/{name}/era", response_class=HTMLResponse)
def era_page(request: Request, name: str, said: str = "", embed: bool = False):
    """The era we're in (step 12d-5b, drawn 2026-11-17): the season page's shape, high level: its name and about when it
    ends, focus, limits, its big goals. No board, no review. With no era yet, naming it starts one."""
    from hq import plan
    if name != plan.HOME or not plan.has_plan():
        raise HTTPException(404)
    return show(request, "era.html", name, er=plan.era_view(), said=said, back="/", embed=embed,  # embed: the card in advisor's chat (12d-5b-4)
                here=f"/d/{name}/era" + ("?embed=1" if embed else ""))


@app.post("/d/{name}/era/goal")
async def era_goal(request: Request, name: str):
    """A big goal changed, added or archived from its tile on the era page (step 12d-5b-2): its domain's remember, as you."""
    from hq import plan
    from urllib.parse import quote
    if name != plan.HOME:
        raise HTTPException(404)
    form = {k: str(v) for k, v in (await request.form()).items()}
    said = await run_in_threadpool(plan.save_big, form)
    embed = form.get("back", "").endswith("?embed=1")  # from the era's card in a chat: it stays in its frame
    return RedirectResponse(f"/d/{name}/era?said={quote(said)}" + ("&embed=1" if embed else ""), status_code=303)


@app.get("/d/{name}/season/{sid}/setup", response_class=HTMLResponse)
def season_setup(request: Request, name: str, sid: str, said: str = ""):
    return season_page(request, name, sid, said=said, setup=True)


@app.get("/d/{name}/sprint", response_class=HTMLResponse)
def sprint_now(request: Request, name: str, said: str = ""):
    """The sprint we're in (step 12d-2)."""
    from hq.plan import sprint_of
    from datetime import date
    return sprint_page(request, name, sprint_of(date.today()), said=said)


@app.get("/d/{name}/sprint/{n}", response_class=HTMLResponse)
def sprint_page(request: Request, name: str, n: int, said: str = "", embed: bool = False):
    """A sprint (step 12d-2, drawn 2026-11-16): focus, its season's goals as tiles, progress, one Add a to-do, the Board
    and Two weeks (with the calendar)."""
    from hq import plan
    if name != plan.HOME or not plan.has_plan() or n < 1:
        raise HTTPException(404)
    return show(request, "sprint.html", name, sp=plan.sprint_view(n), said=said, back="/", embed=embed, planned=plan.sprint_planned(n),
                here=f"/d/{name}/sprint/{n}" + ("?embed=1" if embed else ""))


def _a_day(day: str):
    from datetime import date
    try:
        return date.fromisoformat(day) if day else None
    except ValueError:
        raise HTTPException(404)


@app.get("/today", response_class=HTMLResponse)
def today_page(request: Request, day: str = "", embed: bool = False):
    """The day page (owner, 2026-11-24, drawn in chat: one page instead of the sprint page, the week plan and the brief):
    Open as chat and Done on top; the steps for where we are (the sprint's on its first Sunday, the week's every Sunday,
    the day's every morning); the board, the sprint's 14 day tabs, the chosen day with Suzy's day, Suzy's week, the
    calendar for both weeks. ?day= picks the tab; ?embed=1: the blocks alone, as the card in the day's chat."""
    from hq import plan
    if not plan.has_plan():
        raise HTTPException(404)
    if not embed:
        plan.brief_seen()
    return show(request, "today.html", plan.HOME, dv=plan.day_view(_a_day(day)), back="/", embed=embed, nav_on="today")


DAY_SIG_SKIP = {"brief-seen.json", "schedules.json", "hq.log", "record.sqlite", "record.sqlite-wal", "record.sqlite-shm",
                "stats.sqlite", "stats.sqlite-wal", "stats.sqlite-shm", "help.sqlite", "help.sqlite-wal", "help.sqlite-shm",
                "tests-run.json"}  # HQ's own files that change on their own; the record counts by its runs, below


def day_sig() -> str:
    """Whether what the day page shows may have changed (owner, 2026-12-06: it fetched everything every 5 s): the day,
    each data file's change time and size (every domain's data/, HQ's own but its busy ones), the newest run, and every
    run going. Quick: no file is read."""
    import hashlib
    from datetime import date
    from hq.record import connect
    parts = [date.today().isoformat()]
    for d in load_domains():
        top = d["folder"] / "data"
        try:
            with os.scandir(top) as it:
                parts += [f"{e.path}:{e.stat().st_mtime_ns}:{e.stat().st_size}" for e in sorted(it, key=lambda e: e.name)
                          if e.is_file() and not (d["folder"] == ROOT and e.name in DAY_SIG_SKIP)]
        except OSError:
            continue
    with connect() as db:
        parts.append(str(db.execute("SELECT max(id) FROM runs").fetchone()[0]))
        parts += [f"{r[0]}:{r[1]}:{r[2] or ''}" for r in db.execute("SELECT id, state, step FROM current ORDER BY id")]
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:16]


@app.get("/today/sig")
def today_sig():
    """The day page asks this every few seconds and fetches its blocks only when it changed."""
    return JSONResponse({"sig": day_sig()})


@app.get("/today/blocks", response_class=HTMLResponse)
def today_blocks(request: Request, day: str = ""):
    """The day page's blocks alone: the page fetches them again after a change, its own or the chat's, and for a day tab."""
    from hq import plan
    if not plan.has_plan():
        raise HTTPException(404)
    return templates.TemplateResponse(request, "today_blocks.html", {"dv": plan.day_view(_a_day(day))})


@app.get("/today/day", response_class=HTMLResponse)
def today_day(request: Request, day: str = ""):
    """The Days section alone, for a day tab (owner, 2026-12-06): about a quarter of the whole page's work, so a day
    shows first; the page fetches the rest only after a change."""
    from hq import plan
    if not plan.has_plan():
        raise HTTPException(404)
    return templates.TemplateResponse(request, "today_days.html", {"dv": plan.days_view(_a_day(day))})


@app.get("/today/lesson")
def today_lesson():
    """The lesson of the day (owner, 2026-12-02): one lesson from the council, written once a day; busy while it comes."""
    from hq import plan
    return JSONResponse(plan.lesson_of_day())


@app.post("/today/lesson/say")
async def today_lesson_say(request: Request):
    """The lesson's bar (owner, 2026-12-03: *the ability to chat with the agent about it*): the first Send starts the
    lesson's chat with advisor, the lesson and its question in it; later ones that day go on in the same chat."""
    from hq import plan
    from datetime import date
    message = str((await request.form()).get("message") or "").strip()
    day = date.today().isoformat()
    lesson = plan.lessons_kept().get(day) or {}
    cur, a = find_agent(plan.HOME, "advisor")
    key = f"lesson:{day}"
    rid = plan.brief_chat(key)
    try:
        r = find_session(plan.HOME, rid)[1] if rid else None
    except HTTPException:
        r = None
    if not message or not lesson.get("text"):
        return RedirectResponse(f"{cur['href']}/chat/{rid}" if r else "/today", status_code=303)
    if r:
        open_chat(cur["domain"], r["what"], r["input"]["session"]).send(message)
    else:
        if not chats_with_you(a) or any(f["domain"] == plan.HOME and f["part"] == "advisor" for f in checks_now()):
            raise HTTPException(409, "advisor can't take a session now")
        rid = start_chat(cur["domain"], "advisor", plan.lesson_message(message, lesson), title=f"Lesson · {lesson.get('title') or lesson.get('from')}")
        plan.set_brief_chat(key, rid)
    return RedirectResponse(f"{cur['href']}/chat/{rid}", status_code=303)


@app.post("/today/done")
def today_done():
    """Done on the day page: the day's steps are done, so its row leaves Ready for you until tomorrow at 5:00."""
    from hq import plan
    if not plan.has_plan():
        raise HTTPException(404)
    return JSONResponse({"steps": plan.finish_day(), "said": "Done for today"})


@app.get("/today/suzy", response_class=HTMLResponse)
def today_suzy(request: Request):
    """Suzy's activities (owner, 2026-11-23): the Edit list page under her block on the brief."""
    from hq import plan
    if not plan.has_plan():
        raise HTTPException(404)
    return show(request, "suzy_list.html", plan.HOME, acts=plan.suzy_list())


@app.get("/week", response_class=HTMLResponse)
def week_page(request: Request, day: str = "", embed: bool = False):
    """The week plan (owner, 2026-11-23, drawn in chat: like the daily): Open as chat and Done planning on top, the Sprint
    block, what the week is about, seven day tabs, the chosen day's checklist and Suzy's block. ?day= picks the day (and
    its week); ?embed=1 is the card in its chat."""
    from hq import plan
    from datetime import date
    if not plan.has_plan():
        raise HTTPException(404)
    try:
        d = date.fromisoformat(day) if day else None
    except ValueError:
        raise HTTPException(404)
    if not embed:  # owner, 2026-11-24: the week is planned on the day page now; its card in an old chat still draws
        return RedirectResponse("/today" + (f"?day={d.isoformat()}" if d else ""), status_code=303)
    return show(request, "week.html", plan.HOME, wk=plan.week_view(d), back="/", embed=embed)


@app.get("/week/blocks", response_class=HTMLResponse)
def week_blocks(request: Request, day: str = ""):
    """The week plan's blocks alone, drawn again after a change."""
    from hq import plan
    from datetime import date
    if not plan.has_plan():
        raise HTTPException(404)
    try:
        d = date.fromisoformat(day) if day else None
    except ValueError:
        raise HTTPException(404)
    return templates.TemplateResponse(request, "week_blocks.html", {"wk": plan.week_view(d)})


@app.get("/week/chat")
def week_chat(day: str = ""):
    """Open as chat on the week plan: the week's chat with advisor, started with the week in it the first time."""
    from hq import plan
    from datetime import date
    try:
        d = date.fromisoformat(day) if day else date.today()
    except ValueError:
        raise HTTPException(404)
    sun = plan.week_of(d)
    key = f"week:{sun.isoformat()}"
    cur, a = find_agent(plan.HOME, "advisor")
    rid = plan.brief_chat(key)
    try:
        r = find_session(plan.HOME, rid)[1] if rid else None
    except HTTPException:
        r = None
    if not r:
        if not chats_with_you(a) or any(f["domain"] == plan.HOME and f["part"] == "advisor" for f in checks_now()):
            raise HTTPException(409, "advisor can't take a session now")
        rid = start_chat(cur["domain"], "advisor", plan.week_message(d), title=f"Week plan · {sun:%a} {plan.md(sun)}")
        plan.set_brief_chat(key, rid)
    return RedirectResponse(f"{cur['href']}/chat/{rid}", status_code=303)


@app.post("/d/{name}/sprint/{n}/planned")
def sprint_planned(name: str, n: int):
    """The sprint's Done planning (owner, 2026-11-23): its row leaves Ready for you."""
    from hq import plan
    if name != plan.HOME or not plan.has_plan() or n < 1:
        raise HTTPException(404)
    plan.mark_step("sprint", plan.sprint_start(n).isoformat())
    return RedirectResponse(f"/d/{name}/sprint/{n}", status_code=303)


@app.get("/suzy/week", response_class=HTMLResponse)
def suzy_week(request: Request, day: str = ""):
    """Suzy's week (owner, 2026-11-23): her seven days on one page, on its own (from her block's *Plan her week*), with Fill
    the empty ones."""
    from hq import plan
    from datetime import date
    if not plan.has_plan():
        raise HTTPException(404)
    try:
        d = date.fromisoformat(day) if day else None
    except ValueError:
        raise HTTPException(404)
    return show(request, "suzy_week.html", plan.HOME, sw=plan.suzy_week_view(d), back="/today")


@app.get("/suzy/week/blocks", response_class=HTMLResponse)
def suzy_week_blocks(request: Request, day: str = ""):
    from hq import plan
    from datetime import date
    try:
        d = date.fromisoformat(day) if day else None
    except ValueError:
        raise HTTPException(404)
    return templates.TemplateResponse(request, "suzy_week_blocks.html", {"sw": plan.suzy_week_view(d)})


@app.post("/suzy/week/suggest")
async def suzy_week_suggest(request: Request):
    """Plan with AI on Suzy's week: General's suggest skill suggests picks for the empty ones, her rules checked by a
    script; nothing is saved. {items, said, run, left_out}."""
    from hq import plan
    from datetime import date
    form = await request.form()
    try:
        d = date.fromisoformat(str(form.get("day") or "")) if form.get("day") else None
    except ValueError:
        raise HTTPException(400, "a day like 2026-11-29")
    return JSONResponse(await run_in_threadpool(plan.run_suzy_suggest, d, str(form.get("ask") or "")[:500]))


@app.post("/suzy/week/keep")
async def suzy_week_keep(request: Request):
    """Keep all: the suggestions (JSON list of {day, slot, title}) that still keep her rules are saved as plan runs."""
    from hq import plan
    from datetime import date
    form = await request.form()
    try:
        d = date.fromisoformat(str(form.get("day") or "")) if form.get("day") else None
        picks = json.loads(str(form.get("picks") or "[]"))
        assert isinstance(picks, list) and all(isinstance(x, dict) for x in picks)
    except (ValueError, AssertionError):
        raise HTTPException(400, "picks: a list of {day, slot, title}")
    kept, broken = await run_in_threadpool(plan.suzy_keep, picks, d)
    n = len(kept)
    said = f"Kept {n} pick{'s' if n != 1 else ''}" + (f"; left out {len(broken)} that broke her rules" if broken else "")
    return JSONResponse({"kept": n, "broken": broken, "said": said})


def today_chat_rid(start: bool) -> tuple[dict, int | None]:
    """The day's chat with advisor (*Brief · Sun 11-29*), started the first time when start is set."""
    from hq import plan
    day = plan.brief_view()["day"]
    cur, a = find_agent(plan.HOME, "advisor")
    rid = plan.brief_chat(day)
    try:
        r = find_session(plan.HOME, rid)[1] if rid else None
    except HTTPException:
        r = None
    if not r:
        if not start:
            return cur, None
        if not chats_with_you(a) or any(f["domain"] == plan.HOME and f["part"] == "advisor" for f in checks_now()):
            raise HTTPException(409, "advisor can't take a session now")
        rid = start_chat(cur["domain"], "advisor", plan.brief_message(), title=f"Brief · {plan.brief_view()['date']}")
        plan.set_brief_chat(day, rid)
    return cur, rid


@app.get("/today/chat")
def today_chat():
    """The day's chat with advisor, whole; the first time, it starts it (*Brief · Mon 11-23*) with the brief in it."""
    cur, rid = today_chat_rid(True)
    return RedirectResponse(f"{cur['href']}/chat/{rid}", status_code=303)


def today_take_now(cur: dict, rid: int) -> dict:
    """Advisor's latest take: its words after the latest take ask (the opener or ↻), and whether it's still coming."""
    from hq import plan
    from hq.chat import suggestions
    _, r = find_session(plan.HOME, rid)
    chat = CHATS.get(r["input"]["session"])
    events = chat.since(0, 0) if chat is not None else past(cur["domain"], r["what"], r["input"]["session"])
    asks = [k for k, e in enumerate(events) if e["t"] == "you" and str(e.get("text") or "").startswith(plan.BRIEF_MARK)]
    after = events[asks[-1] + 1:] if asks else events
    nxt = next((k for k, e in enumerate(after) if e["t"] == "you"), len(after))  # only its answer to that ask
    words = "".join(e.get("text") or "" for e in after[:nxt] if e["t"] == "text")
    words = re.sub(r"<block>[\s\S]*?</block>", "", suggestions(words)[0]).strip()
    running = chat is not None and chat.proc.poll() is None
    return {"text": words, "busy": running and not any(e["t"] == "done" for e in after[:nxt]), "chat": f"{cur['href']}/chat/{rid}",
            "recent": today_chats(), "replied": nxt < len(after)}  # you've answered this take already


def today_chats() -> list[dict]:
    """Today's chats under the Advisor section: the last 3 it started today (owner, 2026-11-29: *only chats that were
    started by this today reply to advisor chat window*), drawn as Home's Last conversations."""
    from datetime import date
    from hq import plan
    return last_conversations(page_for("home", [])[0]["items"][1:], 3, only=set(plan.brief_chats(date.today().isoformat())))


@app.get("/today/take")
def today_take_get():
    """The Advisor section (Advisor's take, owner 2026-11-29: *just a small message and a chat bar*): the day's chat
    with advisor, started the first time you open Today (its first reply is the take), and its latest take."""
    try:
        cur, rid = today_chat_rid(True)
    except HTTPException as e:
        return JSONResponse({"text": "", "busy": False, "said": e.detail})
    return JSONResponse(today_take_now(cur, rid))


@app.post("/today/take")
def today_take():
    """↻ on the Advisor section (owner, 2026-11-29: *if we refresh the advisor message on today then we send a message
    back that should be a new session*): a new chat with advisor, started with the brief now, its first reply the take;
    the section follows it (the day's chat is now this one). Also each time you open Today (owner, 2026-11-29: *every
    time I come on to here it should generate a new advisor message*), unless a take is still coming."""
    from hq import plan
    cur, rid = today_chat_rid(False)
    if rid and today_take_now(cur, rid)["busy"]:
        return Response(status_code=204)
    cur, a = find_agent(plan.HOME, "advisor")
    if not chats_with_you(a) or any(f["domain"] == plan.HOME and f["part"] == "advisor" for f in checks_now()):
        raise HTTPException(409, "advisor can't take a session now")
    day = plan.brief_view()["day"]
    rid = start_chat(cur["domain"], "advisor", plan.brief_message(), title=f"Fresh take · {plan.brief_view()['date']} {time.strftime('%H:%M')}")
    plan.set_brief_chat(day, rid)
    return Response(status_code=204)


@app.post("/today/say")
async def today_say(request: Request):
    """The Advisor section's bar: the whole chat opens with your reply in it (*if they want big they can click send to
    do more*). Your first reply to a take goes into the take's chat; after that (owner, 2026-11-29: *Yes, new chat*) each
    Send starts a new chat with the brief and the take in it, so every talk from Today is its own row in Today's chats."""
    from hq import plan
    message = str((await request.form()).get("message") or "").strip()
    cur, rid = today_chat_rid(True)
    if message:
        take = today_take_now(cur, rid)
        if take["replied"]:
            rid = start_chat(cur["domain"], "advisor", plan.reply_message(message, take["text"]),
                             title=f"From Today · {plan.brief_view()['date']} {time.strftime('%H:%M')}")
        else:
            _, r = find_session(plan.HOME, rid)
            open_chat(cur["domain"], r["what"], r["input"]["session"]).send(message)
        plan.add_brief_chat(plan.brief_view()["day"], rid)  # you talked in it: it's in Today's chats
    return RedirectResponse(f"{cur['href']}/chat/{rid}", status_code=303)


# ---- advisor's take on Sprint, Season and Era (owner, 2026-11-30): Today's Advisor section, only the prompt differs ----

def _take_ctx(scope: str, ref: str) -> dict:
    from hq import plan
    if scope not in ("sprint", "season", "era") or not plan.has_plan():
        raise HTTPException(404)
    try:
        if scope == "season" and ref and not re.fullmatch(r"\d{4}-(winter|spring|summer|fall)", ref):
            raise ValueError(ref)
        return plan.take_ctx(scope, ref)
    except ValueError:
        raise HTTPException(404)


def take_chat_rid(ctx: dict, start: bool) -> tuple[dict, int | None]:
    """The period's chat with advisor, started the first time when start is set."""
    from hq import plan
    cur, a = find_agent(plan.HOME, "advisor")
    rid = plan.brief_chat(ctx["key"])
    try:
        r = find_session(plan.HOME, rid)[1] if rid else None
    except HTTPException:
        r = None
    if not r:
        if not start:
            return cur, None
        if not chats_with_you(a) or any(f["domain"] == plan.HOME and f["part"] == "advisor" for f in checks_now()):
            raise HTTPException(409, "advisor can't take a session now")
        rid = start_chat(cur["domain"], "advisor", ctx["message"](), title=ctx["first_title"])
        plan.set_brief_chat(ctx["key"], rid)
    return cur, rid


def take_now(cur: dict, rid: int, ctx: dict) -> dict:
    """Advisor's latest take on this page, like Today's, with this period's chats."""
    out = today_take_now(cur, rid)
    out["recent"] = _take_recent(ctx)
    return out


def _take_recent(ctx: dict) -> list[dict]:
    from hq import plan
    return last_conversations(page_for("home", [])[0]["items"][1:], 3, only=set(plan.brief_chats(ctx["key"])))


@app.get("/advisor/{scope}/{ref}/take")
def advisor_take_get(scope: str, ref: str):
    ctx = _take_ctx(scope, "" if ref == "now" else ref)
    try:
        cur, rid = take_chat_rid(ctx, True)
    except HTTPException as e:
        return JSONResponse({"text": "", "busy": False, "said": e.detail})
    return JSONResponse(take_now(cur, rid, ctx))


@app.post("/advisor/{scope}/{ref}/take")
def advisor_take_post(scope: str, ref: str):
    """↻, and each visit: a new chat with advisor with this page's take as its first reply (not while one is coming)."""
    from hq import plan
    ctx = _take_ctx(scope, "" if ref == "now" else ref)
    cur, rid = take_chat_rid(ctx, False)
    if rid and take_now(cur, rid, ctx)["busy"]:
        return Response(status_code=204)
    cur, a = find_agent(plan.HOME, "advisor")
    if not chats_with_you(a) or any(f["domain"] == plan.HOME and f["part"] == "advisor" for f in checks_now()):
        raise HTTPException(409, "advisor can't take a session now")
    rid = start_chat(cur["domain"], "advisor", ctx["message"](), title=ctx["fresh_title"]())
    plan.set_brief_chat(ctx["key"], rid)
    return Response(status_code=204)


@app.post("/advisor/{scope}/{ref}/say")
async def advisor_say(request: Request, scope: str, ref: str):
    """The bar: your first reply goes into the take's chat; a later one starts a new chat with your words (as on Today)."""
    from hq import plan
    ctx = _take_ctx(scope, "" if ref == "now" else ref)
    message = str((await request.form()).get("message") or "").strip()
    cur, rid = take_chat_rid(ctx, True)
    if message:
        take = take_now(cur, rid, ctx)
        if take["replied"]:
            rid = start_chat(cur["domain"], "advisor", ctx["reply"](message, take["text"]), title=ctx["from_title"]())
        else:
            _, r = find_session(plan.HOME, rid)
            open_chat(cur["domain"], r["what"], r["input"]["session"]).send(message)
        plan.add_brief_chat(ctx["key"], rid)
    return RedirectResponse(f"{cur['href']}/chat/{rid}", status_code=303)


@app.get("/d/{name}/checkin", response_class=HTMLResponse)
def checkin_now(request: Request, name: str, said: str = ""):
    """The check-in of the sprint we're in (step 12d-4)."""
    from hq.plan import sprint_of
    from datetime import date
    return checkin_page(request, name, sprint_of(date.today()), said=said)


@app.get("/d/{name}/checkin/{n}", response_class=HTMLResponse)
def checkin_page(request: Request, name: str, n: int, said: str = "", embed: bool = False):
    """A sprint's check-in (step 12d-4, drawn 2026-11-16): look back, then the next sprint in draft."""
    from hq import plan
    if name != plan.HOME or not plan.has_plan() or n < 1:
        raise HTTPException(404)
    return show(request, "checkin.html", name, ck=plan.checkin_view(n), said=said, back="/", embed=embed, talk=f"/d/{name}/checkin/{n}/talk",
                here=f"/d/{name}/checkin/{n}" + ("?embed=1" if embed else ""))


@app.post("/d/{name}/checkin/{n}/money")
async def checkin_money(request: Request, name: str, n: int):
    """Refresh money (12d-4): budget and transactions for the sprint, and net worth, as you (script skills, no tokens)."""
    from hq import plan
    from urllib.parse import quote
    if name != plan.HOME:
        raise HTTPException(404)
    said = "; ".join(await run_in_threadpool(plan.refresh_money, n)) or "No money skills found"
    if request.headers.get("x-hq-fetch"):
        return JSONResponse({"ok": True, "said": said})
    return RedirectResponse(f"/d/{name}/checkin/{n}?said={quote(said)}", status_code=303)


@app.get("/d/{name}/review", response_class=HTMLResponse)
def review_now(request: Request, name: str, said: str = ""):
    """The review of the season we're in (step 12d-5)."""
    from hq.plan import season_of
    from datetime import date
    return review_page(request, name, season_of(date.today()), said=said)


@app.get("/d/{name}/review/{sid}", response_class=HTMLResponse)
def review_page(request: Request, name: str, sid: str, said: str = "", embed: bool = False):
    """A season's review (step 12d-5, drawn 2026-11-16): look back with money, then the next season."""
    from hq import plan
    if name != plan.HOME or not plan.has_plan() or not re.fullmatch(r"\d{4}-(winter|spring|summer|fall)", sid):
        raise HTTPException(404)
    return show(request, "review.html", name, rv=plan.review_view(sid), said=said, back="/", embed=embed, talk=f"/d/{name}/review/{sid}/talk",
                here=f"/d/{name}/review/{sid}" + ("?embed=1" if embed else ""))


@app.post("/d/{name}/review/{sid}/money")
async def review_money(request: Request, name: str, sid: str):
    """Refresh money for the season review: budget and transactions (their panes hold every sprint) and net worth."""
    from hq import plan
    from datetime import date
    from urllib.parse import quote
    if name != plan.HOME:
        raise HTTPException(404)
    said = "; ".join(await run_in_threadpool(plan.refresh_money, plan.sprint_of(date.today()))) or "No money skills found"
    if request.headers.get("x-hq-fetch"):
        return JSONResponse({"ok": True, "said": said})
    return RedirectResponse(f"/d/{name}/review/{sid}?said={quote(said)}", status_code=303)


@app.post("/d/{name}/review/{sid}/lesson")
async def review_lesson(request: Request, name: str, sid: str):
    """A lesson from the season review: a Lessons line in What guides us, via General's remember, as you."""
    from hq import plan
    from urllib.parse import quote
    if name != plan.HOME:
        raise HTTPException(404)
    text = str((await request.form()).get("text") or "").strip()
    rid, said = await run_in_threadpool(plan.save_lesson, text, sid) if text else (None, "Write the lesson first")
    if request.headers.get("x-hq-fetch"):
        return JSONResponse({"ok": bool(rid), "said": said})
    return RedirectResponse(f"/d/{name}/review/{sid}?said={quote(said)}", status_code=303)


@app.get("/d/{name}/checkin/{n}/talk")
def checkin_talk(name: str, n: int):
    """The check-in, in a chat (owner, 2026-11-16: it shows up in the chat, not out of it): a new chat with advisor, already
    asked to do it; advisor shows the whole check-in there and goes through it with you."""
    return plan_talk(name, f"Let's do the check-in for sprint {n}.")


@app.get("/d/{name}/review/{sid}/talk")
def review_talk(name: str, sid: str):
    """The season review, in a chat with advisor (owner, 2026-11-16)."""
    from hq.plan import season_span
    if not re.fullmatch(r"\d{4}-(winter|spring|summer|fall)", sid):
        raise HTTPException(404)
    return plan_talk(name, f"Let's do the {season_span(sid)['name']} season review ({sid}).")


def plan_talk(name: str, message: str):
    from hq import plan
    if name != plan.HOME:
        raise HTTPException(404)
    cur, a = find_agent(name, "advisor")
    if not chats_with_you(a) or any(f["domain"] == name and f["part"] == "advisor" for f in checks_now()):
        raise HTTPException(409, "advisor can't take a session now")
    rid = start_chat(cur["domain"], "advisor", message)
    return RedirectResponse(f"{cur['href']}/chat/{rid}", status_code=303)


@app.post("/d/{name}/plan/suggest")
async def plan_suggest(request: Request, name: str):
    """A Suggest button on the season page (owner, 2026-11-16): General's suggest skill (AI) from our own data; what it
    suggests only fills the boxes, nothing is saved. {items, said, run}."""
    from hq import plan
    if name != plan.HOME:
        raise HTTPException(404)
    form = await request.form()
    what, sid = str(form.get("what") or ""), str(form.get("season") or "")
    sprint = int(form.get("sprint")) if str(form.get("sprint") or "").isdigit() else None
    if what not in ("focus", "limits", "goal", "sprint-focus", "todos", "lessons") or not re.fullmatch(r"\d{4}-(winter|spring|summer|fall)", sid):
        raise HTTPException(400)
    return JSONResponse(await run_in_threadpool(plan.run_suggest, what, sid, sprint))


@app.post("/d/{name}/plan")
async def plan_do(request: Request, name: str):
    """A change on the season page (step 12d-1): it runs General's plan skill as you, so it's in History, then goes
    back to the page with what it did (or why not)."""
    from hq import plan
    from urllib.parse import quote
    if name != plan.HOME:
        raise HTTPException(404)
    form = {k: str(v) for k, v in (await request.form()).items()}
    back = form.pop("back", "") or f"/d/{name}/season"
    if not back.startswith("/d/"):
        back = f"/d/{name}/season"
    rid, errors, refused = await run_in_threadpool(plan.run_plan, form)
    r = get_run(rid) if rid else None
    said = refused or "; ".join(f"{k}: {v}" for k, v in (errors or {}).items()) or (r["outcome"] if r else "")
    if request.headers.get("x-hq-fetch"):  # a card dragged to another column: no page, just how it went
        return JSONResponse({"ok": not (errors or refused), "said": said})
    return RedirectResponse(f"{back.split('?')[0]}?said={quote(said)}" + ("&embed=1" if back.endswith("?embed=1") else ""), status_code=303)  # a card in a chat stays in its frame


@app.post("/d/{name}/{kind}/{part}/trigger/{n}/{action}")
def trigger_do(name: str, kind: str, part: str, n: int, action: str, request: Request):
    """A schedule row's Off, On or Run now (step 12c-3), then back to the page it was pressed on. Run now waits a
    moment, so a quick run already shows how it went."""
    from hq.triggers import find, run_now, settle_now, still_going, turn
    domain = next((d for d in load_domains() if d["name"] == name), None)
    t = find(domain, kind, part, n) if domain else None
    if t is None or t["error"] or action not in ("off", "on", "run"):
        raise HTTPException(404)
    if action == "run":
        rid, _ = run_now(t)
        end = time.time() + 2
        while rid is not None and still_going(rid) and time.time() < end:
            time.sleep(0.2)
        settle_now()
    else:
        turn(t, on=action == "on")
    back = request.headers.get("referer") or f"/d/{name}"
    return RedirectResponse(back, status_code=303)


@app.post("/d/{name}/run/{rid}/decide", response_class=HTMLResponse)
async def decide_gate(request: Request, name: str, rid: int):
    """Your choice at a gate. A choice that needs a comment and has none comes back, saying so."""
    live = get_current(rid)
    if live is None or live["domain"] != name or live["state"] != "waiting":
        return RedirectResponse(f"/d/{name}/run/{rid}", status_code=303)  # decided or stopped meanwhile: its page says how
    form = await request.form()
    choice, comment = str(form.get("choice") or ""), str(form.get("comment") or "").strip()
    if (live.get("saved") or {}).get("stopped") and live["kind"] == "skill":  # a skill run's Stopped page
        if choice == "try":
            restart_skill(live)
        elif choice == "stop":
            stop_skill(live, comment)
        return RedirectResponse(f"/d/{name}/run/{rid}", status_code=303)
    if (live.get("saved") or {}).get("stopped"):  # a Stopped page: Try again (from the step you pick) or Stop run
        stopped_at, to = live["saved"]["stopped"]["step"], str(form.get("to") or "") or live["saved"]["stopped"]["step"]
        if choice not in ("try", "stop"):
            return stopped_page(request, name, live, comment, to, "pick one of the buttons")
        if choice == "try" and to not in send_back_steps(name, live):
            return stopped_page(request, name, live, comment, to, "pick a step to send it back to")
        if choice == "try" and to != stopped_at and not comment:
            return stopped_page(request, name, live, comment, to, f"sending it back to {to} needs a comment: say what to change")
        decide(rid, choice, comment, to)
        for _ in range(30):  # a moment, so the page shows the run going on (or ended)
            now = get_current(rid)
            if now is None or now["state"] != "waiting" or not (now.get("saved") or {}).get("stopped"):
                break
            time.sleep(0.1)
        return RedirectResponse(f"/d/{name}/run/{rid}", status_code=303)
    if (live.get("saved") or {}).get("rule"):  # one of HQ's rule gates: over-budget, first-ask
        gate = hq_gate(live["saved"]["rule"]) or {}
        need = rule_comment(gate)
        if choice not in (gate.get("choices") or {}):
            return rule_decision_page(request, name, live, comment, "pick one of the buttons")
        if gate.get("name") == "over-budget" and choice in need and not parse_tokens(comment):
            return rule_decision_page(request, name, live, comment, f"{choice_label(choice)} needs an amount in "
                                                                    f"{need[choice]}: how many more tokens, e.g. 10k")
        if live["kind"] == "ask":
            from hq.asks import decide_first_ask
            decide_first_ask(rid, choice, comment)
            return RedirectResponse(f"/d/{name}/run/{rid}", status_code=303)
        decide(rid, choice, comment)
        for _ in range(30):
            now = get_current(rid)
            if now is None or now["state"] != "waiting":
                break
            time.sleep(0.1)
        return RedirectResponse(f"/d/{name}/run/{rid}", status_code=303)
    if live["kind"] != "workflow":  # a skill run at an action gate
        from hq.runner import decide_act
        gate = action_gate_of(name, live)
        if choice not in (gate.get("choices") or {}):
            return act_decision_page(request, name, live, comment, "pick one of the buttons")
        if (gate.get("comment") or {}).get(choice) == "required" and not comment:
            return act_decision_page(request, name, live, comment, f"{choice_label(choice)} needs a comment: say why")
        decide_act(rid, choice, comment)
        for _ in range(30):  # a moment, so the page shows it done
            if get_current(rid) is None:
                break
            time.sleep(0.1)
        return RedirectResponse(f"/d/{name}/run/{rid}", status_code=303)
    _, cur = page_for(name)
    wf = next((w for w in load_workflows(cur["domain"]) if w["name"] == live["what"]), {})
    gate = load_gate(cur["domain"], ((wf.get("steps") or {}).get(live["step"]) or {}).get("gate", "")) or {}
    if choice not in (gate.get("choices") or {}):
        return decision_page(request, name, live, comment, "pick one of the buttons")
    if (gate.get("comment") or {}).get(choice) == "required" and not comment:
        return decision_page(request, name, live, comment, f"{choice_label(choice)} needs a comment: say what to change")
    decide(rid, choice, comment)
    for _ in range(30):  # a moment, so the page shows the run going on
        now = get_current(rid)
        if now is None or now["state"] != "waiting":
            break
        time.sleep(0.1)
    return RedirectResponse(f"/d/{name}/run/{rid}", status_code=303)


def send_back_steps(name: str, r: dict) -> list[str]:
    """Where a stopped run can go: the step that stopped, then each earlier step, back to the start."""
    _, cur = page_for(name)
    wf = next((w for w in load_workflows(cur["domain"]) if w["name"] == r["what"]), {})
    order, at = list(wf.get("steps") or {}), (r.get("saved") or {}).get("stopped", {}).get("step")
    return list(reversed(order[:order.index(at) + 1])) if at in order else []


def stopped_page(request: Request, name: str, r: dict, comment: str = "", to: str = "", error: str = ""):
    """A workflow run whose step failed, waiting for you (the Stopped type): Steps · What went wrong · Context; above the
    buttons, Send back to (the step that stopped, an earlier one, the start) and a Comment; Stop run · Try again."""
    saved = r.get("saved") or {}
    at, why = saved["stopped"]["step"], saved["stopped"]["why"]
    if r["kind"] == "skill":  # a skill run on its own: no steps to send it back to; Try again runs it again from the start
        sections = [
            {"title": "What went wrong", "icon": "error", "open": True, "blocks": [{"type": "callout", "text": why}]},
            {"title": "Context", "icon": "account_tree", "blocks": [{"type": "keyvalue", "rows": [
                ["From", f"{name} › {r['what']}"], ["Started by", "you, with Run" if r["started_by"] == "human" else who(r["started_by"])],
                ["Waiting", f"since {when(saved.get('since') or r['started'])}"], ["Run", f"#{r['id']}"]]}]},
            {"title": "Input", "icon": "input", "blocks": [{"type": "keyvalue", "rows": [
                [k, "" if v is None else str(v)] for k, v in (r["input"] or {}).items()]}]},
        ]
        buttons = [{"label": "Stop run", "icon": "stop", "value": "stop"},
                   {"label": "Try again", "icon": "refresh", "primary": True, "value": "try"}]
        return show(request, "details.html", name, title=f"{r['title']}", back=f"/d/{name}",
                    line=f"{name} · {r['what']} · stopped, waiting for you", sections=sections, buttons=buttons,
                    form={"action": f"/d/{name}/run/{r['id']}/decide", "fields": []},
                    does="Try again: runs it again from the start, with the same input · Stop run: ends it; nothing more is done")
    rows = steps_rows(name, r, saved.get("taken") or [])
    sections = [
        {"title": "Steps", "icon": "account_tree", "count": len(rows), "rows": rows},
        {"title": "What went wrong", "icon": "error", "open": True, "blocks": [{"type": "callout", "text": why}]},
        {"title": "Context", "icon": "account_tree", "blocks": [{"type": "keyvalue", "rows": [
            ["From", f"{name} › {r['what']} › {at}"], ["Started by", "you, with Start" if r["started_by"] == "human" else who(r["started_by"])],
            ["Waiting", f"since {when(saved.get('since') or r['started'])}"], ["Run", f"#{r['id']}"]]}]},
    ]
    back = send_back_steps(name, r)
    hint = f"{at} is where it stopped" + (f"; {back[-1]} is the start" if len(back) > 1 else "")
    fields = [{"name": "to", "label": "Step", "kind": "pick-one", "options": back, "value": to or at, "hint": hint},
              {"name": "comment", "label": "Comment", "kind": "long-text", "optional": True, "value": comment,
               "error": error, "hint": "needed to send it back to an earlier step"}]
    buttons = [{"label": "Stop run", "icon": "stop", "value": "stop"},
               {"label": "Try again", "icon": "refresh", "primary": True, "value": "try"}]
    return show(request, "details.html", name, title=f"{r['title']} · {at}", back=f"/d/{name}",
                line=f"{name} · {r['what']} · stopped, waiting for you", sections=sections, buttons=buttons,
                form={"action": f"/d/{name}/run/{r['id']}/decide", "title": "Send back to", "fields": fields},
                does="Try again: the step you pick runs again, with your comment · Stop run: ends it; nothing more is done")


def rule_comment(gate: dict) -> dict:
    """A rule gate's comment line: each choice that needs one, with its label, e.g. {extend: "Extend by"}."""
    return {c: v for c, v in (gate.get("comment") or {}).items() if v not in ("optional", None)}


def rule_decision_page(request: Request, name: str, r: dict, comment: str = "", error: str = ""):
    """A run waiting at one of HQ's rule gates (the Decision type): a workflow run at over-budget (Steps · Context; the
    run, what it used, its limit) or an agent's first ask in a session (who asks, who it asks, the question);
    the gate's choices as buttons, and the comment box."""
    saved = r.get("saved") or {}
    gate = hq_gate(saved["rule"]) or {"name": saved["rule"], "choices": {}}
    rows = steps_rows(name, r, saved.get("taken") or [])
    rows.append({"icon": "approval", "title": f"{gate['name']} · waiting for you", "href": f"/d/{name}/run/{r['id']}"})
    sections = [
        {"title": "Steps", "icon": "account_tree", "count": len(rows), "rows": rows},
    ] * (r["kind"] == "workflow") + [
        {"title": "Context", "icon": "account_tree", "blocks": [{"type": "keyvalue", "rows": [
            ["From", f"{name} › {r['what']}" + (" › session" if r["kind"] == "ask" else "") + f" › {gate['name']} (HQ's rule gate)"],
            ["Started by", "you, with Start" if r["started_by"] == "human" else who(r["started_by"])],
            ["Waiting", f"since {when(saved.get('since') or r['started'])}"], ["Run", f"#{r['id']}"]]}]},
    ]
    show_ = saved.get("show") or {}
    shown = [{"title": i[:1].upper() + i[1:], "icon": "short_text", "open": True, "blocks": paragraphs(show_.get(i))}
             for i in gate.get("input") or show_]
    need = rule_comment(gate)
    choices = list(gate.get("choices") or {})  # in the file's order; the last (Extend) on the right, primary
    buttons = [{"label": choice_label(c), "icon": {"stop": "stop", "extend": "add", "ok": "check", "no": "close"}.get(c, "arrow_forward"),
                "primary": c == choices[-1], "value": c} for c in choices]
    label = " · ".join(f"{v} (needed for {choice_label(c)})" for c, v in need.items()) or "Comment"
    fields = [{"name": "comment", "label": label, "kind": "text", "optional": not need, "value": comment, "error": error,
               "hint": "an amount of tokens, e.g. 10k" if gate["name"] == "over-budget" else ""}]
    nxt = saved.get("next")
    if gate["name"] == "over-budget":
        does = ("Stop ends the run, nothing more is done · Extend raises its limit by the amount you write and "
                + (f"goes on to {nxt}" if nxt and nxt != "end" else "lets it finish"))
    else:
        does = (f"No: {r['what']} may not ask other agents this session · OK: it may ask agents on its list for the rest "
                "of this session without asking you again; nothing is asked until it asks again")
    return show(request, "details.html", name, title=f"{r['title']} · {gate['name']}", back=f"/d/{name}",
                line=f"{name} · {r['what']} · waiting for you", sections=sections, agent=shown, buttons=buttons,
                form={"action": f"/d/{name}/run/{r['id']}/decide", "title": "Comment", "fields": fields},
                refused=None, does=does)


def action_gate_of(name: str, r: dict) -> dict:
    from hq.runner import gates_of
    _, cur = page_for(name)
    gname = (r.get("saved") or {}).get("gate") or r.get("step")
    return next((g for g in gates_of(cur["domain"]) if g["name"] == gname), None) or {"name": gname, "choices": {}}


def shown_blocks(saved: dict, i: str, v) -> list[dict]:
    """What an action gate shows for one input: a definition change's files as change blocks (step 17), else paragraphs."""
    if i == "files" and saved.get("source") == "definitions":
        from hq.drafts import change_blocks
        return change_blocks(v)
    return paragraphs(v)


def act_decision_page(request: Request, name: str, r: dict, comment: str = "", error: str = ""):
    """A skill run waiting at an action gate (the Decision type): what it's about to do, with the gate's choices as
    buttons and the line saying what each does, written from the gate's choices ("No: don't send · OK: send")."""
    gate = action_gate_of(name, r)
    saved = r.get("saved") or {}
    show_ = saved.get("show") or {}
    sections = [
        {"title": "Context", "icon": "account_tree", "blocks": [{"type": "keyvalue", "rows": [
            ["From", f"{name} › {r['what']} › {saved.get('act')} on {name}/{saved.get('source')}"],
            ["Started by", "you, with Run" if r["started_by"] == "human" else who(r["started_by"])],
            ["Waiting", f"since {when(saved.get('since') or r['started'])}"], ["Run", f"#{r['id']}"]]}]},
    ] + [c for c in [changes_section(r["id"])] if c]
    size = draft_size(show_.get("files")) if saved.get("source") == "definitions" else None
    if size:
        sections = [size_section(show_.get("files"))] + sections
    shown = [{"title": i.capitalize(), "icon": "short_text", "open": True, "blocks": shown_blocks(saved, i, show_.get(i))}
             for i in gate.get("input") or show_]
    choices = list(gate.get("choices") or {})
    need = [c for c, v in (gate.get("comment") or {}).items() if v == "required"]
    buttons = [{"label": choice_label(c), "icon": {"ok": "check", "no": "close"}.get(c, "arrow_forward"),
                "primary": c == "ok", "value": c} for c in reversed(choices)]
    label = "Comment" + (f" (needed for {', '.join(choice_label(c) for c in need)})" if need else "")
    fields = [{"name": "comment", "label": label, "kind": "long-text", "optional": not need, "value": comment,
               "error": error, "hint": ""}] if gate.get("comment") else []
    does = " · ".join(f"{choice_label(c)}: {gate['choices'][c]}" + (", with your comment" if c in need else "")
                      for c in reversed(choices))
    return show(request, "details.html", name, title=f"{r['title']} · {gate['name']}", back=f"/d/{name}",
                line=f"{name} · {r['what']} · " + (f"{size[0]} change · " if size else "") + "waiting for you", sections=sections, agent=shown, buttons=buttons,
                form={"action": f"/d/{name}/run/{r['id']}/decide", "title": "Comment", "fields": fields},
                refused=error if error and not fields else None, does=does)


def decided_page(request: Request, name: str, r: dict):
    """A gate you decided (a child of a workflow run): what you saw, what you chose and why. No buttons."""
    d = (r["did"] or [{}])[0]
    sections = [
        {"title": "Status", "icon": "info", "blocks": [{"type": "status", "state": "ok",
                                                        "text": f"You chose {choice_label(r['outcome'])} {when(r['ended'])}"}]},
        {"title": "Context", "icon": "account_tree", "blocks": [{"type": "keyvalue", "rows": [
            ["From", f"{name} › {r['started_by'].split(':', 1)[-1]} › " + ("its Stopped page" if r["what"] == "stopped" else f"gate {r['what']}")],
            ["Decided by", d.get("by", "you")],
            ["Waited", f"{max(r['ended'] - r['started'], 0):.0f} s"]]
            + ([["Part of", f"run #{r['parent']}"]] if r.get("parent") else [["Run", f"#{r['id']}"]])}]},
        {"title": "Comment", "icon": "comment", "blocks": [{"type": "text", "text": d.get("comment") or "None"}]},
    ]
    shown = [{"title": k.capitalize(), "icon": "short_text", "blocks": paragraphs(v)}
             for k, v in (r["input"] or {}).items() if k != "session"]  # a first-ask's session ID: only HQ needs it
    return show(request, "details.html", name, title=r["title"], back=f"/d/{name}/run/{r['parent']}" if r.get("parent") else f"/d/{name}",
                line=f"{name} · {r['what']} · decided {when(r['ended'])}", sections=sections, agent=shown)


def part_href(domain: str, kind: str, who_: str) -> str:
    dom, _, part = who_.rpartition("/")
    return f"/d/{dom or domain}/{kind}/{part}" if kind in ("agent", "skill") else f"/d/{domain}"


@app.post("/d/{name}/run/{rid}/{action}")
def control_run(name: str, rid: int, action: str, request: Request):
    """Pause · Resume · Stop a workflow run (Runner › Human controls), then back to its page. Looked: your OK on a
    run that asked you to look at it (23b slice 11), then back to the domain page. Done: a reminder's (12c-5), back
    to the page it was pressed on."""
    if action == "done":
        looked(rid, "done")
        return RedirectResponse(request.headers.get("referer") or f"/d/{name}", status_code=303)
    if action == "looked":
        looked(rid)
        return RedirectResponse(f"/d/{name}", status_code=303)
    live = get_current(rid)
    if live is None or live["domain"] != name or live["kind"] != "workflow":
        return RedirectResponse(f"/d/{name}/run/{rid}", status_code=303)  # it ended meanwhile: its page says how
    if live["state"] == "blocked" or (live.get("saved") or {}).get("held"):  # it hasn't started (step 16)
        if action == "stop":
            stop_blocked(live, "stopped by you before it started")
        elif action in ("pause", "resume"):
            update_current(rid, state="paused" if action == "pause" else "blocked", saved=HELD if action == "pause" else None)
        return RedirectResponse(f"/d/{name}/run/{rid}", status_code=303)
    {"pause": pause, "resume": resume, "stop": stop}.get(action, lambda _: None)(rid)
    if action == "stop":
        for _ in range(50):  # give it a moment to record the stop, so the page shows it
            if get_current(rid) is None:
                break
            time.sleep(0.1)
    return RedirectResponse(f"/d/{name}/run/{rid}", status_code=303)


@app.get("/todo/{tid}", response_class=HTMLResponse)
def todo_page(request: Request, tid: int):
    """The To-do list detail type: Status (2 of 4 done) · The list, in order; Pause/Resume · Stop for the whole list.
    Stopped runs have left the list (History keeps them)."""
    l = one_list(tid)
    if l is None:
        raise HTTPException(404, f"No to-do list #{tid}")
    lst = {"pos": l["pos"], "domains": l["domains"]}
    total = len(l["live"]) + len(l["done"])
    blocked = [r for r in l["live"] if r["state"] == "blocked" or (r.get("saved") or {}).get("held")]
    waiting = [r for r in l["live"] if r["state"] == "waiting"]
    held = any((r.get("saved") or {}).get("held") or r["state"] in ("paused", "pausing") for r in l["live"])
    going = len(l["live"]) - len(blocked) - len(waiting)
    parts = [f"{len(l['done'])} of {total + len(l['stopped'])} done"] + [f"{n} {w}" for n, w in ((going, "running"), (len(waiting), "waiting for you"),
                                                                            (len(blocked), "blocked")) if n]
    if l["stopped"]:
        parts.append(f"{len(l['stopped'])} stopped (in History)")
    state = "running" if going else "waiting" if l["live"] else "ok" if l["done"] else "failed"
    text = " · ".join(parts) if l["live"] else ("Done: " if not l["stopped"] else "Ended: ") + " · ".join(parts)
    done_rows = [{"icon": "check_circle", "title": f"{l['pos'][d['id']]} · {d['title']}" + (f" ({d['domain']})" if len(l["domains"]) > 1 else ""),
                  "href": f"/d/{d['domain']}/run/{d['id']}"} for d in l["done"]]
    rows = sorted(done_rows + [running_row(r, lst) for r in l["live"]], key=lambda x: int(x["title"].split(" · ")[0]))
    sections = [
        {"title": "Status", "icon": "info", "open": True, "blocks": [{"type": "status", "state": state, "text": text}]},
        {"title": "The list", "icon": "checklist", "open": True, "count": len(rows), "rows": rows} if rows else
        {"title": "The list", "icon": "checklist", "blocks": [{"type": "text", "text": "Nothing left on it: every run was stopped"}]},
    ]
    buttons = None
    if l["live"]:
        base = f"/todo/{tid}"
        buttons = [{"label": "Resume", "icon": "play_arrow", "primary": True, "action": f"{base}/resume"} if held else
                   {"label": "Pause", "icon": "pause", "action": f"{base}/pause"},
                   {"label": "Stop", "icon": "stop", "action": f"{base}/stop"}]
    return show(request, "details.html", "home", title=f"To-do: {l['name']}", back="/", sections=sections, buttons=buttons,
                line=f"{', '.join(l['domains'])} · {total} run{'s' * (total != 1)}" + (f" · {len(l['stopped'])} stopped" if l["stopped"] else ""),
                does=("Pause: running runs hold after their step, and blocked ones don't start · Stop: ends every run on the list now"
                      if l["live"] else None))


@app.post("/todo/{tid}/{action}")
def control_todo(tid: int, action: str):
    """Pause · Resume · Stop a whole to-do list, then back to its page."""
    {"pause": pause_list, "resume": resume_list, "stop": stop_list}.get(action, lambda _: None)(tid)
    if action == "stop":
        for _ in range(50):  # give its runs a moment to record the stop
            if not (one_list(tid) or {}).get("live"):
                break
            time.sleep(0.1)
    return RedirectResponse(f"/todo/{tid}", status_code=303)


def workflow_sections(domain: dict, wf: dict) -> list[dict]:
    """The Workflow detail type: Status · What it is · What it takes · Steps · Running · Started by · Limits."""
    from hq.parts import input_rule, starter
    kv = lambda rows: {"type": "keyvalue", "rows": rows}
    mine = [r for r in current_runs(domain["name"]) if r["kind"] == "workflow" and r["what"] == wf["name"]]
    icons = {"agent": "support_agent", "skill": "bolt", "gate": "approval"}
    steps = []
    for sname, spec in (wf.get("steps") or {}).items():
        kind, who_ = doer(spec)
        ways = " · ".join(f"{o} → {n}" for o, n in ((wf.get("paths") or {}).get(sname) or {}).items())
        steps.append({"icon": icons.get(kind, "circle"), "title": f"{sname} · {kind} {who_}" + (f" · {ways}" if ways else ""),
                      "href": part_href(domain["name"], kind, who_)})
    inputs = wf.get("inputs") or {}
    b = wf.get("budget") or {}
    return [
        {"title": "Status", "icon": "info", "blocks": [{"type": "status", "state": "running" if mine else "ok",
                                                        "text": f"{len(mine)} running" if mine else "Ready: nothing running"}]},
        {"title": "What it is", "icon": "badge", "blocks": [kv([["Purpose", wf.get("purpose", "")]])]},
        {"title": "What it takes", "icon": "input", "blocks": [kv([[n, input_rule(i or {})] for n, i in inputs.items()])
                                                               if inputs else {"type": "text", "text": "Nothing"}]},
        {"title": "Steps", "icon": "account_tree", "count": len(steps), "rows": steps},
        running_section(mine),
        {"title": "Started by", "icon": "start", "blocks": [{"type": "list", "items": [
            starter(x, "you, with Start") for x in wf.get("started_by") or []]}]},
        {"title": "Limits", "icon": "data_usage", "blocks": [kv([["Per run", f"{b.get('tokens', '?')} tokens"],
                                                                 ["Loops", f"each step may come round {b.get('loops', 0)} more time(s)"]])]},
    ]


def find_workflow(name: str, workflow: str) -> tuple[dict, dict]:
    _, cur = page_for(name)
    w = next((w for w in load_workflows(cur["domain"]) if w["name"] == workflow), None)
    if w is None:
        raise HTTPException(404, f"No workflow named {workflow} in {name}")
    return cur, w


def show_workflow(request: Request, name: str, w: dict, values=None, errors=None, refused=None):
    cur = page_for(name)[1]
    ctx = dict(title=w["name"], line=f"{name} · workflow", sections=workflow_sections(cur["domain"], w))
    if "human" in (w.get("started_by") or []):
        ctx |= dict(buttons=[{"label": "Start", "icon": "play_arrow", "primary": True}], refused=refused,
                    form={"action": f"{cur['href']}/workflow/{w['name']}/start", "fields": skill_form(w, values, errors)})
    return show(request, "details.html", name, **ctx)


@app.get("/d/{name}/workflow/{workflow}", response_class=HTMLResponse)
def workflow_page(request: Request, name: str, workflow: str):
    _, w = find_workflow(name, workflow)
    return show_workflow(request, name, w)


@app.post("/d/{name}/workflow/{workflow}/start", response_class=HTMLResponse)
async def start_a_workflow(request: Request, name: str, workflow: str):
    """Start: check the inputs, start the run in the background, go to its run page."""
    cur, w = find_workflow(name, workflow)
    raw = {key: str(v) for key, v in (await request.form()).items()}
    values, errors = check_inputs(w, raw)
    if errors:
        return show_workflow(request, name, w, raw, errors)
    broken = [f for f in checks_now() if f["domain"] == name and f["part"] == workflow]
    if broken:
        return show_workflow(request, name, w, raw, refused=f"{workflow} has a failed check: {broken[0]['what']}")
    rid = start_workflow(cur["domain"], w, values)
    return RedirectResponse(f"{cur['href']}/run/{rid}", status_code=303)


def live_page(request: Request, name: str, r: dict):
    """A run that's still going: Status counts up; the page reloads by itself when it ends (fold.js, /api/live)."""
    kv = lambda rows: {"type": "keyvalue", "rows": rows}
    inputs = [[k, "" if v is None else str(v)] for k, v in (r["input"] or {}).items()]
    revising = (r.get("saved") or {}).get("revising") if r.get("step") == "revising" else None  # Change at small-change
    status = (f"Making your change: {revising}. It comes back to Ready for you once it passes every check"
              if revising is not None else "Running")
    sections = [
        {"title": "Status", "icon": "info", "open": True, "blocks": [{"type": "status", "state": "running", "since": r["started"],
                                                        "text": status}]},
        {"title": "Context", "icon": "account_tree", "blocks": [kv([
            ["From", f"{name} › {r['what']}"], ["Started by", "you, with Run" if r["started_by"] == "human" else who(r["started_by"])],
            ["Run", f"#{r['id']}"]])]},
        {"title": "Input", "icon": "input", "blocks": [kv(inputs) if inputs else {"type": "text", "text": "Nothing"}]},
    ]
    sections[1:1] = [c for c in [changes_section(r["id"], revising)] if c]
    tests = live_tests(r, name)
    if tests:  # v1-tests (owner, 2026-11-24): its Tests block, live, under Status
        sections.insert(1, {"title": "Tests", "icon": "checklist", "open": True, "blocks": [tests]})
    return show(request, "details.html", name, title=r["title"], back=f"/d/{name}",
                line=f"{name} · {r['what']} · running since {when(r['started'])}", sections=sections)


def denial_page(request: Request, name: str, r: dict):
    """A tool call the permission hook denied, in an agent's session: what it reached for and why it was denied."""
    kv = lambda rows: {"type": "keyvalue", "rows": rows}
    sections = [
        {"title": "Status", "icon": "info", "blocks": [{"type": "status", "state": "failed", "text": f"Denied {when(r['ended'])}: {r['outcome'][8:]}"}]},
        {"title": "Context", "icon": "account_tree", "blocks": [kv([
            ["From", f"{name} › {r['what']}, in a session with you"], ["Checked by", "the permission hook, against its access card"],
            ["Record", f"#{r['id']}"]])]},
        {"title": "What it tried", "icon": "input", "blocks": [kv([["Tool", r["input"]["tool"]], ["On", r["input"]["target"] or "—"]])]},
        {"title": "Output", "icon": "output", "blocks": [{"type": "text", "text": "Nothing changed"}]},
    ]
    return show(request, "details.html", name, title=r["title"], back=f"/d/{name}",
                line=f"{name} · {r['what']} · denied {when(r['ended'])}", sections=sections)


def cost_line(c: dict) -> str:
    used = f"{c.get('tokens', 0):,} tokens"
    return f"{used} of {c['budget']:,} ({c.get('model')})" if c.get("budget") else f"{used} ({c.get('model')})"


@app.get("/connector/{cname}", response_class=HTMLResponse)
def connector_page(request: Request, cname: str):
    """The Connector detail type: Status · Logins · Tools · Used by · Context. Claude Code manages it; HQ only shows it."""
    k = next((k for k in load_connectors() if k["name"] == cname), None)
    if k is None:
        raise HTTPException(404, f"No connector named {cname}")
    check_soon()
    kv = lambda rows: {"type": "keyvalue", "rows": rows}
    h = health(k)
    tools = k.get("tools") or {}
    order = {"read": 0, "write": 1, "act": 2}
    used = [(d, src) for d in load_domains() for src in load_sources(d)
            if isinstance(src.get("where"), dict) and src["where"].get("connector") == cname]
    state = {"ok": "ok", "checking": "waiting"}.get(h, "failed")
    logins = [[k.get("account") or k.get("mcp", cname), "signed in" if h == "ok" else HEALTH_WORDS[h].lower()]]
    if k.get("link"):  # plaid (step 23b slice 5): each linked bank, names only, from the link helper's list
        from hq.plaid import FREE, links
        got = links()
        logins += [[g["bank"], f"linked {g['linked']}" + (f", removed {g['removed']}" if g.get("removed") else "")] for g in got]             + [["Free connections", f"{len(got)} of {FREE} used (a removed one keeps its slot)"]]
    sections = [
        {"title": "Status", "icon": "info", "blocks": [{"type": "status", "state": state,
                                                        "text": HEALTH_WORDS[h] + (f": {k.get('account') or k.get('mcp')} is connected" if h == "ok" else "")}]},
        {"title": "Logins", "icon": "key", "blocks": [kv(logins), {"type": "text", "text": k.get("login", "")}]},
        {"title": "Tools", "icon": "build", "blocks": [kv(
            [[t, label(k, t)] for t in sorted(tools, key=lambda t: (order.get(label(k, t), 3), t))]),
            {"type": "text", "text": "A tool not listed here counts as act."}]},
        {"title": "Used by", "icon": "database", "rows": [
            {"icon": KINDS.get(src.get("kind"), ("database",))[0], "title": f"{d['name']}/{src['name']}",
             "href": f"/d/{d['name']}/source/{src['name']}"} for d, src in used]} if used else
        {"title": "Used by", "icon": "database", "blocks": [{"type": "text", "text": "No source is behind it yet"}]},
        {"title": "Context", "icon": "account_tree", "blocks": [kv([
            ["Defined in", f"Claude Code, as {k.get('mcp', cname)}; its tool labels in connectors/{k['file'].name}"],
            ["Managed by", "Claude Code: config, sign-in, status, permissions"]])]},
    ]
    buttons = [{"label": k["link"], "icon": "add_link", "primary": True, "action": f"/connector/{cname}/link"}] if k.get("link") else []
    return show(request, "details.html", "home", title=cname, back="/", line=f"{k.get('service', '')} · connector",
                sections=sections, buttons=buttons)


@app.post("/connector/{cname}/link")
def link_connector(cname: str):
    """Link a bank: the connector's own program serves Plaid's window on localhost and keeps the key; HQ only starts it."""
    k = next((k for k in load_connectors() if k["name"] == cname and k.get("link")), None)
    if k is None:
        raise HTTPException(404, f"{cname} has nothing to link")
    from hq.runner import NO_WINDOW, clean_env
    subprocess.Popen([sys.executable, "-m", f"hq.{cname}", "link"], cwd=ROOT, env=clean_env(), creationflags=NO_WINDOW,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return RedirectResponse(f"/connector/{cname}", status_code=303)


PART_ICONS = {"agent": "support_agent", "skill": "bolt"}


def toolkit_or_404(tk: str) -> dict:
    t = find_toolkit(tk)
    if t is None:
        raise HTTPException(404, f"No toolkit named {tk}")
    return t


def version_line(d: dict, tk: str) -> str:
    """What a domain made of a toolkit: "lawyer, review-contract, as is" or "lawyer: made more specific · review-contract, as is"."""
    vs = [v for v in versions_in(d) if v["toolkit"] == tk]
    if not any(v["specific"] for v in vs):
        return ", ".join(v["name"] for v in vs) + ", as is"
    return " · ".join(f"{v['name']}: made more specific" if v["specific"] else f"{v['name']}, as is" for v in vs)


@app.get("/toolkit/{tk}", response_class=HTMLResponse)
def toolkit_page(request: Request, tk: str):
    """The Toolkit detail type, from Home: What it is · Parts (each opening its base page) · Used by · Context. No buttons:
    a toolkit is used only through a domain that turns it on."""
    t = toolkit_or_404(tk)
    kv = lambda rows: {"type": "keyvalue", "rows": rows}
    users = toolkit_users(tk)
    sections = [
        {"title": "What it is", "icon": "badge", "blocks": [kv([
            ["Purpose", t.get("purpose", "")], ["Kind", "Toolkit: generic agents and skills · no data · belongs to no domain"]])]},
        {"title": "Parts", "icon": "extension", "count": len(t["parts"]), "rows": [
            {"icon": PART_ICONS[p["kind"]], "title": f"{p['name']} · base", "href": f"/toolkit/{tk}/{p['name']}"} for p in t["parts"]]},
        {"title": "Used by", "icon": "domain", "blocks": [kv([[d["title"], version_line(d, tk)] for d in users]) if users else
                                                          {"type": "text", "text": "No domain has it on yet"}]},
        {"title": "Context", "icon": "account_tree", "blocks": [kv([
            ["Kept in", f"toolkits/{tk}, in HQ's folder"],
            ["Used", "only through a domain that turns it on; each run belongs to that domain"],
            ["Changed through", "builder"],
            ["Removed", "here, once no domain has it on"]])]},
    ]
    buttons = [] if users else [{"label": "Remove", "icon": "delete", "action": f"/remove-toolkit/{tk}"}]  # 20e
    return show(request, "details.html", "home", title=tk, back="/", line="home · toolkit", sections=sections, buttons=buttons,
                does="Remove: shows what goes first; nothing changes until you OK it" if buttons else None)


@app.get("/toolkit/{tk}/{part}", response_class=HTMLResponse)
def base_page(request: Request, tk: str, part: str):
    """A base's page: only what it is. No runs and no buttons."""
    t = toolkit_or_404(tk)
    p = next((p for p in t["parts"] if p["name"] == part), None)
    if p is None:
        raise HTTPException(404, f"No part named {part} in the {tk} toolkit")
    return show(request, "details.html", "home", title=part, back=f"/toolkit/{tk}", line=f"{tk} toolkit · {p['kind']}",
                sections=base_sections(p["kind"], p["info"]))


@app.get("/toolkit/{tk}/{part}/change", response_class=HTMLResponse)
def base_change_page(request: Request, tk: str, part: str):
    """A changed base, waiting for you (step 20d): Change (the base, old → new) · one section per domain that has the
    toolkit on (its checks, HQ's tests and what changes in its built files) · No · OK. No OK while any domain fails."""
    p = next((p for p in pending_changes() if p["toolkit"] == tk and p["part"] == part), None)
    if p is None:  # decided, or put back by hand: nothing waits
        return RedirectResponse(f"/toolkit/{tk}/{part}", status_code=303)
    from hq.toolkits import text_diff
    r = review_base(tk, part)
    kv = lambda rows: {"type": "keyvalue", "rows": rows}
    sections = [{"title": "Change", "icon": "difference", "blocks": [
        {"type": "change", "file": f"toolkits/{tk}/{part}.md", "note": "since you last OK'd it", "lines": text_diff(p["ok"], p["now"])}]}]
    if r["base"]:
        sections.append({"title": "The base itself", "icon": "error", "blocks": [
            {"type": "status", "state": "failed", "text": f"{f['rule']} · {f['what']}"} for f in r["base"]]})
    for d in r["domains"]:
        passed = sum(t["passed"] for t in d["tests"])
        good = not d["fails"] and passed == len(d["tests"])
        blocks = [{"type": "status", "state": "ok" if good else "failed", "text":
                   ("Every check passes" if not d["fails"] else f"{len(d['fails'])} check{'s' if len(d['fails']) != 1 else ''} would fail")
                   + f" · {passed} of {len(d['tests'])} tests pass"}]
        blocks += [{"type": "callout", "text": f"{f['rule']} · {f['part']}: {f['what']}"} for f in d["fails"]]
        blocks.append({"type": "list", "items": [("✓ " if t["passed"] else "✗ ") + t["test"].split(" · ", 1)[1]
                                                  + ("" if t["passed"] else f" (HQ saw: {t['got']})") for t in d["tests"]]})
        blocks += [{"type": "change", "file": c["file"], "note": "built by HQ", "lines": c["lines"]} for c in d["changes"]] or [
            {"type": "text", "text": "Its built files don't change"}]
        sections.append({"title": d["title"], "icon": "domain", "blocks": blocks})
    if not r["domains"]:
        sections.append({"title": "Domains", "icon": "domain", "blocks": [{"type": "text", "text": "No domain has it on"}]})
    buttons = [{"label": "No", "icon": "close", "value": "no"}] + (
        [{"label": "OK", "icon": "check", "value": "ok", "primary": True}] if r["ok"] else [])
    does = ("OK: every domain's version is rebuilt with it, together · No: the base goes back to what you last OK'd" if r["ok"] else
            "Something would fail, so nothing can change yet: fix the base or that domain's version (this page checks again "
            "each time it opens) · No: the base goes back to what you last OK'd")
    return show(request, "details.html", "hq", title=f"{tk}/{part} base changed", back=f"/toolkit/{tk}/{part}",
                line="hq · toolkit base change · waits for you", sections=sections, buttons=buttons, does=does,
                form={"action": f"/toolkit/{tk}/{part}/change", "fields": []})


@app.post("/toolkit/{tk}/{part}/change")
async def base_change_decide(request: Request, tk: str, part: str):
    choice = str((await request.form()).get("choice") or "")
    p = next((p for p in pending_changes() if p["toolkit"] == tk and p["part"] == part), None)
    if p is None or choice not in ("ok", "no"):
        return RedirectResponse(f"/toolkit/{tk}/{part}", status_code=303)
    from hq.record import write_run
    from hq.toolkits import text_diff
    r = review_base(tk, part)
    if choice == "ok" and not r["ok"]:  # it broke since the page was drawn: show it again
        return RedirectResponse(f"/toolkit/{tk}/{part}/change", status_code=303)
    decide_base(tk, part, choice)
    now = time.time()
    domains_line = "; ".join(f"{d['title']}: " + ("passes" if not d["fails"] and all(t["passed"] for t in d["tests"]) else "fails")
                             for d in r["domains"]) or "no domain has it on"
    write_run(domain="hq", kind="gate", what="base-change", title=f"{tk}/{part} base change: {'OK' if choice == 'ok' else 'No'}"[:90],
              started_by=f"toolkit:{tk}/{part}", input={"change": "\n".join(text_diff(p["ok"], p["now"])), "domains": domains_line},
              did=[{"by": "you"}], outcome=choice, state="done", started=now, ended=now)
    return RedirectResponse(f"/toolkit/{tk}/{part}", status_code=303)


@app.get("/d/{name}/toolkit/{tk}", response_class=HTMLResponse)
def domain_toolkit_page(request: Request, name: str, tk: str):
    """The Toolkit detail type, from a domain: What it is · Parts (each opening this domain's page for it) · Context."""
    cur = page_for(name)[1]
    if tk not in (front_matter(cur["domain"]["folder"] / "domain.md").get("toolkits") or []):
        raise HTTPException(404, f"{name} hasn't turned on a toolkit named {tk}")
    t = toolkit_or_404(tk)
    kv = lambda rows: {"type": "keyvalue", "rows": rows}
    vs = [v for v in versions_in(cur["domain"]) if v["toolkit"] == tk]
    sections = [
        {"title": "What it is", "icon": "badge", "blocks": [kv([["Purpose", t.get("purpose", "")]])]},
        {"title": "Parts", "icon": "extension", "count": len(vs), "rows": [
            {"icon": PART_ICONS[v["kind"]], "title": f"{v['name']} · {'made more specific' if v['specific'] else 'as is'}",
             "href": f"{cur['href']}/{v['kind']}/{v['name']}"} for v in vs]},
        {"title": "Context", "icon": "account_tree", "blocks": [kv([
            ["Turned on in", f"{cur['name']}'s domain.md (toolkits)"],
            ["This domain's versions", f"toolkits/{tk}/, in {cur['name']}'s folder: only what this domain adds"],
            ["The base", f"the {tk} toolkit, kept in HQ's folder"]])]},
    ]
    return show(request, "details.html", name, title=tk, line=f"{name} · toolkit", sections=sections,
                buttons=[{"label": "Turn off", "icon": "toggle_off", "action": f"{cur['href']}/toolkit/{tk}/off"}],
                does="Turn off: shows what goes and what still uses it first; nothing changes until you OK it")


def plan_sections(plan: dict, after: list[dict], what: str) -> list[dict]:
    """A turn-off or removal review (20e): what still uses it (must change first) · what goes · what HQ also changes ·
    the checks after."""
    from hq.toolkits import text_diff
    secs = []
    if plan["blockers"]:
        secs.append({"title": "Still uses it", "icon": "error", "count": len(plan["blockers"]), "blocks": [
            {"type": "callout", "text": f"{b}. Change that first; until then {what} stays as it is."} for b in plan["blockers"]]})
    secs.append({"title": "What goes", "icon": "delete", "count": len(plan["goes"]), "blocks": [
        {"type": "list", "items": [p.relative_to(ROOT).as_posix() if p.is_relative_to(ROOT) else str(p) for p in plan["goes"]]},
        {"type": "text", "text": "Past runs stay in History."}]})
    secs.append({"title": "HQ also changes", "icon": "edit_note", "count": len(plan["edits"]), "blocks": [
        {"type": "change", "file": p.relative_to(ROOT).as_posix() if p.is_relative_to(ROOT) else str(p),
         "lines": text_diff(p.read_text(encoding="utf-8").replace("\r\n", "\n"), t)} for p, t in plan["edits"].items()]
        or [{"type": "text", "text": "Nothing else"}]})
    left = [f for f in after if not plan["blockers"]]  # with blockers left, their own failures are already listed above
    secs.append({"title": "Checks after", "icon": "checklist", "blocks": [
        {"type": "status", "state": "failed", "text": f"{f['rule']} · {f['domain']}/{f['part']}: {f['what']}"} for f in left] or [
        {"type": "status", "state": "ok" if not plan["blockers"] else "failed",
         "text": "Every check passes" if not plan["blockers"] else "Not checked until what still uses it is changed"}]})
    return secs


def plan_buttons(plan: dict, after: list[dict]) -> list[dict]:
    ok = not plan["blockers"] and not after
    return [{"label": "No", "icon": "close", "value": "no"}] + ([{"label": "OK", "icon": "check", "value": "ok", "primary": True}] if ok else [])


@app.post("/d/{name}/toolkit/{tk}/off")
def turn_off_start(name: str, tk: str):
    return RedirectResponse(f"/d/{name}/toolkit/{tk}/off", status_code=303)


@app.get("/d/{name}/toolkit/{tk}/off", response_class=HTMLResponse)
def turn_off_page(request: Request, name: str, tk: str):
    """Turn a toolkit off in this domain (20e): the review, then No · OK. No OK while anything still uses its parts."""
    from hq.toolkits import checks_after, turn_off_plan
    cur = page_for(name)[1]
    if tk not in (front_matter(cur["domain"]["folder"] / "domain.md").get("toolkits") or []):
        return RedirectResponse(cur["href"], status_code=303)
    plan = turn_off_plan(cur["domain"], tk)
    after = checks_after(plan)
    buttons = plan_buttons(plan, after)
    does = ("OK: these go and HQ makes these changes, all at once · No: nothing changes" if len(buttons) > 1 else
            f"Something still uses it, so there's no OK: {tk} stays on until that's changed · No: nothing changes")
    return show(request, "details.html", name, title=f"Turn {tk} off in {cur['name']}", back=f"{cur['href']}/toolkit/{tk}",
                line=f"{name} · toolkit · waits for you", sections=plan_sections(plan, after, f"{tk} stays on and"),
                buttons=buttons, does=does, form={"action": f"{cur['href']}/toolkit/{tk}/off/decide", "fields": []})


@app.post("/d/{name}/toolkit/{tk}/off/decide")
async def turn_off_decide(request: Request, name: str, tk: str):
    from hq.record import write_run
    from hq.toolkits import carry_out, checks_after, turn_off_plan
    cur = page_for(name)[1]
    choice = str((await request.form()).get("choice") or "")
    if tk not in (front_matter(cur["domain"]["folder"] / "domain.md").get("toolkits") or []) or choice not in ("ok", "no"):
        return RedirectResponse(cur["href"], status_code=303)
    plan = turn_off_plan(cur["domain"], tk)
    if choice == "ok":
        if plan["blockers"] or checks_after(plan):  # something changed since the page was drawn: show it again
            return RedirectResponse(f"{cur['href']}/toolkit/{tk}/off", status_code=303)
        carry_out(plan)
    now = time.time()
    write_run(domain=name, kind="gate", what="turn-off", title=f"Turn {tk} off: {'OK' if choice == 'ok' else 'No'}",
              started_by=f"toolkit:{tk}", input={"goes": "\n".join(p.relative_to(ROOT).as_posix() if p.is_relative_to(ROOT) else str(p)
                                                                      for p in plan["goes"]),
                                                  "still uses it": "\n".join(plan["blockers"]) or "nothing",
                                                  "also changed": "\n".join(plan["links"]) or "nothing"},
              did=[{"by": "you"}], outcome=choice, state="done", started=now, ended=now)
    return RedirectResponse(cur["href"] if choice == "ok" else f"{cur['href']}/toolkit/{tk}", status_code=303)


@app.post("/remove-toolkit/{tk}")
def remove_start(tk: str):
    return RedirectResponse(f"/remove-toolkit/{tk}", status_code=303)


@app.get("/remove-toolkit/{tk}", response_class=HTMLResponse)
def remove_page(request: Request, tk: str):
    """Remove a toolkit (20e): only once no domain has it on."""
    from hq.toolkits import checks_after, remove_plan
    toolkit_or_404(tk)
    plan = remove_plan(tk)
    after = checks_after(plan) if not plan["blockers"] else []
    buttons = plan_buttons(plan, after)
    return show(request, "details.html", "home", title=f"Remove the {tk} toolkit", back=f"/toolkit/{tk}",
                line="home · toolkit · waits for you", sections=plan_sections(plan, after, f"the {tk} toolkit stays and"),
                buttons=buttons, does=("OK: these go, all at once · No: nothing changes" if len(buttons) > 1 else
                                       "A domain still has it on, so there's no OK · No: nothing changes"),
                form={"action": f"/remove-toolkit/{tk}/decide", "fields": []})


@app.post("/remove-toolkit/{tk}/decide")
async def remove_decide(request: Request, tk: str):
    from hq.record import write_run
    from hq.toolkits import carry_out, checks_after, remove_plan
    choice = str((await request.form()).get("choice") or "")
    toolkit_or_404(tk)
    plan = remove_plan(tk)
    if choice == "ok":
        if plan["blockers"] or checks_after(plan):
            return RedirectResponse(f"/remove-toolkit/{tk}", status_code=303)
        carry_out(plan)
    elif choice != "no":
        return RedirectResponse(f"/toolkit/{tk}", status_code=303)
    now = time.time()
    write_run(domain="hq", kind="gate", what="remove-toolkit", title=f"Remove the {tk} toolkit: {'OK' if choice == 'ok' else 'No'}",
              started_by=f"toolkit:{tk}", input={"goes": "\n".join(p.relative_to(ROOT).as_posix() for p in plan["goes"])},
              did=[{"by": "you"}], outcome=choice, state="done", started=now, ended=now)
    return RedirectResponse("/" if choice == "ok" else f"/toolkit/{tk}", status_code=303)


def find_source(name: str, source: str) -> tuple[dict, dict]:
    _, cur = page_for(name)
    src = next((s for s in load_sources(cur["domain"]) if s["name"] == source), None)
    if src is None:
        raise HTTPException(404, f"No source named {source} in {name}")
    return cur, src


@app.get("/d/{name}/source/{source}", response_class=HTMLResponse)
def source_page(request: Request, name: str, source: str):
    cur, src = find_source(name, source)
    where = src.get("where") if isinstance(src.get("where"), dict) else {}
    conn = next((k for k in load_connectors() if k["name"] == where.get("connector")), None)
    opens = not is_definitions(src) and (conn is None or conn.get("opens"))  # definitions: only through builder; a
    from hq.rows import has_rows                                              # connector with nowhere to open: none
    rows = has_rows(cur["domain"], src)  # step 12b-2: View rows shows them in HQ; memory has no Open (no app opens it)
    buttons = ([{"label": "View rows", "icon": "table_rows", "primary": True, "action": f"{cur['href']}/source/{source}/rows"}] if rows else []) + (
        [{"label": "Open", "icon": "open_in_new", "primary": not rows, "action": f"{cur['href']}/source/{source}/open"}]
        if opens and not memory_src(src) else [])
    if src.get("update"):  # bank (step 23b slice 5): Update runs the skill that asks the accounts and saves them
        buttons.append({"label": "Update", "icon": "refresh", "primary": True,
                        "action": f"{cur['href']}/skill/{src['update']}/run"})
    return show(request, "details.html", name, title=source, line=f"{name} · source",
                sections=saved_sections(cur["domain"], src) + source_sections(cur["domain"], src), buttons=buttons)


def saved_sections(domain: dict, src: dict) -> list[dict]:
    """A source with an update skill (bank): the balances it last saved, read from the domain's memory at once (owner,
    2026-10-25: asking the banks on every open was slow). Update asks them again."""
    if not src.get("update"):
        return []
    from hq import memory
    mem = next((s for s in load_sources(domain) if memory.is_memory(s)), None)
    rows = memory.search(memory.memory_path(domain, mem), {"words": "balance", "kind": "fact", "subject": "accounts",
                                                            "limit": 50}) if mem else []
    rows = sorted((r for r in rows if str(r.get("key", "")).startswith("balance-")), key=lambda r: r["title"])
    table = [[r["title"].removesuffix(" balance"), f"{r['text']} · since {r.get('true_from') or r['date']}"] for r in rows]
    return [{"title": "Accounts", "icon": "account_balance", "open": True, "blocks": [
        {"type": "keyvalue", "rows": table} if table else {"type": "text", "text": "Nothing saved yet: press Update."},
        {"type": "text", "text": f"As last saved by {src['update']}; Update asks every linked account again."}]}]


def memory_src(src: dict) -> bool:
    from hq.memory import is_memory as _m
    return _m(src)


@app.get("/d/{name}/source/{source}/rows", response_class=HTMLResponse)
def source_rows(request: Request, name: str, source: str, section: str = "", q: str = "", n: int = 50):
    """A source's rows, read only (step 12b-2, owner 2026-11-14): memory by section, or a local file's rows."""
    from hq.rows import has_rows, rows_of
    cur, src = find_source(name, source)
    if not has_rows(cur["domain"], src):
        raise HTTPException(404, f"{source} keeps no rows HQ can show")
    return show(request, "rows.html", name, source=source, domain_name=name, back=f"{cur['href']}/source/{source}",
                r=rows_of(cur["domain"], src, section, q.strip(), n))


@app.post("/d/{name}/source/{source}/rows")
def source_rows_go(name: str, source: str):
    """The source page's View rows button."""
    return RedirectResponse(f"/d/{name}/source/{source}/rows", status_code=303)


@app.post("/d/{name}/source/{source}/open")
def open_source(name: str, source: str):
    """Open goes to the data itself: a local source opens on this PC with its usual app, in front."""
    cur, src = find_source(name, source)
    where = src.get("where") if isinstance(src.get("where"), dict) else {}
    conn = next((k for k in load_connectors() if k["name"] == where.get("connector")), None)
    if conn and conn.get("opens"):  # behind a connector: open the service itself, in the browser
        os.startfile(conn["opens"])
        return RedirectResponse(f"{cur['href']}/source/{source}", status_code=303)
    path = source_path(cur["domain"], src)
    if path is None or not path.exists():
        raise HTTPException(404, f"{source} can't be reached")
    open_on_desktop(path)
    return RedirectResponse(f"{cur['href']}/source/{source}", status_code=303)


def check_sections(f: dict) -> list[dict]:
    """A failed check: the Stopped type with no run (decisions › Display › Library)."""
    found = time.strftime("%a %d %b, %H:%M", time.localtime(f["found"]))
    return [
        {"title": "What went wrong", "icon": "error", "blocks": [{"type": "callout", "text": f["what"]}]},
        {"title": "Context", "icon": "account_tree", "blocks": [{"type": "keyvalue", "rows": [
            ["Part", f"{f['domain']} › {f['part']}"], ["File", f"{f['file']}, line {f['line']}"],
            ["Rule", f"{f['rule_text']} ({f['rule']})"], ["Blocked", f["blocked"]], ["Found", found]]}]},
    ]


@app.get("/d/{name}/check/{fid}", response_class=HTMLResponse)
def check_page(request: Request, name: str, fid: str):
    f = next((f for f in checks_now() if f["id"] == fid), None)
    if f is None:  # it passes now: nothing left to show
        return RedirectResponse(f"/d/{name}", status_code=303)
    buttons = [{"label": "Check again", "icon": "refresh", "primary": True, "action": f"/d/{name}/check/{fid}"}]
    return show(request, "details.html", name, title=f["what"],
                line=f"{name} · {f['part']} · check failed", sections=check_sections(f), buttons=buttons,
                does="Check again: HQ reads the files again; once the check passes, this leaves Ready for you")


@app.post("/d/{name}/check/{fid}")
def check_again(name: str, fid: str):
    """Check again: read the files again. Passes: back to the domain. Still failing: back to this page."""
    still = any(f["id"] == fid for f in run_checks())
    return RedirectResponse(f"/d/{name}/check/{fid}" if still else f"/d/{name}", status_code=303)



# 3d (owner, 2026-11-28): the files a visuals skill made, each shown in the chat as a block with Preview and Download
@app.get("/made/{run}")
def made_list(run: int):
    """A run's made files, for the chat's file block: name, kind, note, size, and where to see or save each."""
    from hq import made
    r = get_run(run)
    d = next((x for x in load_domains() if r and x["name"] == r["domain"]), None)
    if d is None:
        raise HTTPException(404, f"No run #{run}")
    return JSONResponse([f | {"size_text": made.size_text(f["size"]), "href": f"/made/{run}/{f['name']}"} for f in made.shown(d, run)])


@app.get("/made/{run}/{name}")
def made_file(run: int, name: str, download: int = 0):
    """Preview: the file as itself, fenced off (sandbox, its own origin: it can't use HQ). Download: saved as a file."""
    from hq import made
    r = get_run(run)
    d = next((x for x in load_domains() if r and x["name"] == r["domain"]), None)
    p = made.path_of(d, run, name) if d else None
    if p is None:
        raise HTTPException(404, f"No file {name} in run #{run}")
    kind = made.TYPES.get(p.suffix.lower(), "text/plain")
    head = {"Content-Security-Policy": made.FENCE, "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"}
    if download:
        head["Content-Disposition"] = f'attachment; filename="{p.name}"'
    body = p.read_bytes()
    if not download and p.suffix.lower() in (".html", ".htm"):
        body = made.with_hq_look(body.decode("utf-8", "replace")).encode("utf-8")  # a mockup in HQ's look, still fenced
    return Response(body, media_type=kind + ("; charset=utf-8" if kind.startswith("text") else ""), headers=head)
