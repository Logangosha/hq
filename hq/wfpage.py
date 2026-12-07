"""The workflow page (owner, 2026-12-05: *design the general template considering all of our possible users then make
the specific users view*): one template for every workflow run, any domain, in four slots.

1 Header: what it's doing in plain words (the workflow's `title`, e.g. "Set up building on {domain}"), who started it,
  when, its state, its round.
2 Progress: its steps along the usual route (pass, ok, done), each by its `label` if it has one: done, now, next, to come,
  or where it went wrong.
3 Now: one card that changes with the state: Working · Needs you · On hold · Went wrong · Done (or Stopped). Each page
  that shows a run (web.py) fills in its content and buttons.
4 Details (folded): first how it got here (owner, 2026-12-06), a new round each time it comes back to a step, your
  choices with your comment; then what it was asked, who started it, the workflow it follows, cost, each step's own run, runs it
  started.

A workflow needs nothing new for it: `title` and each step's `label` only make the words plainer (without them it uses
the names it has), and a gate's `show` says how its inputs are drawn (web.py)."""
import re
import time

from hq.record import get_run

TAGS = {"working": "Working", "needs": "Needs you", "hold": "On hold", "wrong": "Went wrong", "done": "Done", "stopped": "Stopped"}


def label(wf: dict, step: str) -> str:
    spec = (wf.get("steps") or {}).get(step) or {}
    return str(spec.get("label") or step) if isinstance(spec, dict) else step


def plain_title(wf: dict, r: dict) -> str:
    """The workflow's `title` with the run's input in it ("Set up building on {domain}" → "Set up building on testbed");
    without one, the run's title as before."""
    t = wf.get("title")
    if not t:
        return r["title"]
    line = lambda v: (str(v).strip().splitlines() or [""])[0].strip()  # a long text by its first line, cut short
    ins = {k: "" if v is None else (x if len(x := line(v)) <= 60 else x[:57].rstrip() + "…") for k, v in (r.get("input") or {}).items()}
    if ins.get("domain"):  # a domain by its title: "Set up building on HQ"
        from hq.domains import load_domains
        ins["domain"] = next((d.get("title") or d["name"] for d in load_domains() if d["name"] == ins["domain"]), ins["domain"])
    if any(not ins.get(k) for k in re.findall(r"\{(\w+)\}", str(t))):  # an input it needs is empty: the run's title
        return r["title"]
    return re.sub(r"\{(\w+)\}", lambda m: ins.get(m.group(1), m.group(0)), str(t))


def ago(t: float | None) -> str:
    if not t:
        return ""
    s = max(time.time() - t, 0)
    return "just now" if s < 60 else f"{int(s // 60)} min ago" if s < 3600 else f"{int(s // 3600)} h ago" if s < 86400 else f"{int(s // 86400)} d ago"


def took(s: float) -> str:
    s = max(s, 0)
    return f"{s:.0f} s" if s < 60 else f"{int(s // 60)} min {int(s % 60)} s" if s < 3600 else f"{int(s // 3600)} h {int(s % 3600 // 60)} min"


def route(wf: dict) -> list[str]:
    """The steps along the usual route from the first step: pass, ok or done, else the first path that goes on."""
    steps, paths = list(wf.get("steps") or {}), wf.get("paths") or {}
    out, at = [], steps[0] if steps else "end"
    while at in steps and at not in out:
        out.append(at)
        p = paths.get(at) or {}
        at = next((p[k] for k in ("pass", "ok", "done") if k in p), next((v for v in p.values() if v != "end"), "end"))
    return out


def rounds(name: str, wf: dict, taken: list[dict], now: tuple[str, str] | None = None) -> list[dict]:
    """[{n, items: [{text, href}]}]: a new round each time it comes back to a step it already did. now: (the step it's
    at, what it's doing), the last line."""
    out, seen = [], set()
    for t in taken:
        if t["step"] in seen and t["step"] not in ("over-budget", "you") or not out:
            out.append({"n": len(out) + 1, "items": []})
            seen = set()
        seen.add(t["step"])
        c = get_run(t["run"]) if t.get("run") else None
        out[-1]["items"].append({"text": said(wf, t), "href": f"/d/{c['domain']}/run/{c['id']}" if c else None,
                                 "bad": t["outcome"] in ("stopped", "refused", "cut off")})
    if now:
        if not out or now[0] in seen:
            out.append({"n": len(out) + 1, "items": []})
        out[-1]["items"].append({"text": f"{label(wf, now[0])} · {now[1]}", "href": None, "now": True})
    return out


def said(wf: dict, t: dict) -> str:
    """One line of a round: *Look around · done*, *Your OK · you chose Change: keep it on hq-v1*."""
    if t["kind"] == "gate":
        comment = ""
        r = get_run(t["run"]) if t.get("run") else None
        if r and r.get("did"):
            comment = (r["did"][0] or {}).get("comment") or ""
        choice = {"ok": "OK"}.get(t["outcome"], str(t["outcome"]).capitalize())
        name = "You" if t["step"] == "you" else "Over budget" if t["step"] == "over-budget" else label(wf, t["step"])
        return f"{name} · you chose {choice}" + (f": “{comment}”" if comment else "")
    out = {"done": "done", "stopped": "stopped", "refused": "refused", "cut off": "cut off by a restart"}.get(t["outcome"], t["outcome"])
    return f"{label(wf, t['step'])} · {out}"


def progress(wf: dict, r: dict, taken: list[dict], state: str) -> dict:
    """The progress bar: each step on the usual route (and any other it took), done, now, next, to come, or wrong; Step
    N of M while it goes."""
    steps = list(wf.get("steps") or {})
    path = route(wf)
    been = [t["step"] for t in taken]
    cur = r.get("step") if state not in ("done", "stopped") else None
    if cur and cur not in steps:  # over budget: it waits before its next step, so that one is now, not every step done (owner, 2026-12-06)
        cur = (r.get("saved") or {}).get("next")
    path += [x for x in ([cur] if cur else []) + been if x in steps and x not in path]
    k = path.index(cur) if cur in path else len(path)
    dots = []
    for i, n in enumerate(path):
        if state in ("done", "stopped"):
            last = taken[-1] if taken else {}
            s = ("wrong" if state == "stopped" and last.get("step") == n and last.get("outcome") in ("stopped", "refused", "cut off")
                 else "done" if n in been else "")
        else:
            s = ("wrong" if state == "wrong" else "now") if i == k else "done" if i < k else "next" if i == k + 1 else ""
        dots.append({"label": label(wf, n), "state": s, "n": i + 1})
    of = (f"Step {min(k + 1, len(path))} of {len(path)}" if state not in ("done", "stopped") else
          f"{sum(d['state'] == 'done' for d in dots)} of {len(path)} steps")
    return {"dots": dots, "of": of}


def details(name: str, wf: dict, r: dict, taken: list[dict], tokens: int, budget, extra_rows: list, started: list[dict]) -> dict:
    """The folded Details: what it was asked, about this run, each step's own run, runs it started."""
    asked = [[k, "" if v is None else str(v)] for k, v in (r.get("input") or {}).items()]
    by = "you" if r["started_by"] == "human" else r["started_by"].split(":", 1)[-1]
    about = [["Started by", by], ["Follows", f"{name} › {r['what']}"], ["Cost", f"{tokens:,} tokens" + (f" of {budget}" if budget else "")],
             ["Run", f"#{r['id']}"]] + extra_rows
    icons = {"agent": "support_agent", "skill": "bolt", "gate": "approval", "workflow": "account_tree"}
    own = []
    for t in taken:
        if not t.get("run"):
            continue
        c = get_run(t["run"]) or {}
        spent = took(c["ended"] - c["started"]) if c.get("ended") and c.get("started") else ""
        own.append({"icon": icons.get(t["kind"], "circle"), "title": f"{label(wf, t['step'])} · {t['who']}", "note": spent,
                    "href": f"/d/{c.get('domain') or name}/run/{t['run']}"})
    return {"asked": asked, "about": about, "follows": f"/d/{name}/workflow/{r['what']}", "own": own, "started": started,
            "short": f"{tokens:,} tokens · run {r['id']}"}


def view(name: str, wf: dict, r: dict, state: str, taken: list[dict], tokens: int, budget, now: dict,
         extra_rows: list | None = None, started: list[dict] | None = None, doing: str | None = None) -> dict:
    """Everything the workflow page draws. state: working · needs · hold · wrong · done · stopped. now: the Now card
    ({title, text, blocks, sections, fields, buttons, action, does, refused, spin}). doing: what the current step is
    doing, for the last line of Rounds."""
    rs = rounds(name, wf, taken, (r["step"], doing) if doing and r.get("step") else None)
    by = "you" if r["started_by"] == "human" else r["started_by"].split(":", 1)[-1]
    if r["started_by"].startswith("schedule"):
        by = "its schedule"
    when_ = r.get("ended") if state in ("done", "stopped") else r.get("started")
    line = (f"Started by {by} · " + (f"finished {ago(when_)}" if state in ("done", "stopped") else ago(when_))
            + (f" · round {len(rs)}" if len(rs) > 1 else ""))
    return {"title": plain_title(wf, r), "line": line, "state": state, "tag": TAGS[state],
            "progress": progress(wf, r, taken, state), "now": now, "rounds": rs,
            "details": details(name, wf, r, taken, tokens, budget, extra_rows or [], started or []), "domain": name}
