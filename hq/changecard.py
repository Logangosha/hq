"""A part change, decided in the chat (owner, 2026-11-15, picked from mockups): when part-manager sends a small change
(change-part, waiting at small-change) or starts part-rollout, its chat shows a card with what changes, so you OK it
without going to Ready for you. The same decision as in Ready for you: deciding in either place clears both.

change_card(run) is what the card shows; decide_change(run, choice, comment) is OK, Change or No."""
import re

from hq.record import get_current, get_run, runs_started_by

WORKING = {"check": "Checking the draft against every rule", "write-tests": "The tester is writing tests for it",
           "run-tests": "HQ is running the tester's tests", "propose": "part-manager is reworking the draft",
           "apply": "Writing it", "small-change": "Writing it", "revising": "part-manager is making your change"}
BIG_FIELDS = {"data": "reads and writes", "started_by": "started by", "skills": "skills it can run", "agents": "agents it can ask",
              "workflows": "workflows it can start", "pre_approved": "pre-approvals", "used_by": "used by", "inputs": "asks for"}


def kind_of(x: dict) -> str | None:
    """small (change-part) or big (part-rollout); None: not a part change, so no card."""
    if x["kind"] == "skill" and x["what"] == "change-part":
        return "small"
    if x["kind"] == "workflow" and x["what"] == "part-rollout":
        return "big"
    return None


def changes_in_ask(domain: str, agent: str, since: float) -> list[int]:
    """The part changes an asked agent sent while it answered (12c-7, owner 2026-11-17: advisor sends it, part-manager
    makes it): change-part and part-rollout runs it started since the ask began. Their cards show in the chat that
    asked, so you OK them there and never open part-manager's chat."""
    from hq.record import started_since
    return [r["id"] for r in started_since(domain, f"agent:{agent}", since) if kind_of(r)]


def files_of(draft) -> list[dict]:
    """Each file the draft writes: its name, what it is (new · changed · removed, and which fields), and its lines."""
    from hq.drafts import change_blocks
    out = []
    for b in change_blocks(str(draft or "")):
        if b["type"] == "callout":
            out.append({"file": "", "note": b["text"], "lines": [], "warn": True})
            continue
        lines = [l for l in b["lines"] if not l.startswith("@@")] if any(l.startswith("@@") for l in b["lines"]) else b["lines"]
        out.append({"file": b["file"], "note": b["note"], "lines": b["lines"],
                    "count": sum(1 for l in lines if l[:1] in "+-")})
    return out


def short(v) -> str:
    if isinstance(v, dict):
        return ", ".join(f"{k}: {short(x)}" for k, x in v.items()) or "none"
    if isinstance(v, list):
        return ", ".join(short(x) for x in v) or "none"
    return str(v)


def starter_text(s) -> str:
    from hq.parts import starter
    if isinstance(s, dict) and "schedule" in s:
        return f"schedule ({short(s['schedule'])})"
    return starter(s, "you")


def reach_rows(draft) -> list[list[str]]:
    """What a big change changes about reach and who starts what, in plain rows: a new part's data line, who starts
    it and what it asks for; a changed part's big fields, as what's added and taken away."""
    from hq.drafts import DraftError, is_new, parse, split_front, target
    try:
        files = parse(str(draft or ""))
    except DraftError:
        return []
    rows = []
    for f in files:
        if f["remove"]:
            rows.append([f"{f['domain']}/{f['path'] or ''}".rstrip("/"), "removed"])
            continue
        new, _ = split_front(f["text"])
        old = {} if is_new(f) else (split_front(target(f).read_text(encoding="utf-8").replace("\r\n", "\n"))[0] or {})
        if not isinstance(new, dict):
            continue
        name = new.get("name") or f["domain"]
        tag = f"{name} (new)" if is_new(f) else name
        for k, label in BIG_FIELDS.items():
            a, b = old.get(k), new.get(k)
            if a == b:
                continue
            if k == "started_by":
                a, b = [starter_text(s) for s in a or []], [starter_text(s) for s in b or []]
            if is_new(f):  # a new part: what it has, as is
                said = [short(b)]
            elif isinstance(b, dict) and isinstance(a or {}, dict):
                a = a or {}
                said = [f"+ {x}: {short(b[x])}" for x in b if x not in a] + [f"- {x}" for x in a if x not in b] + \
                       [f"{x}: {short(a[x])} → {short(b[x])}" for x in b if x in a and a[x] != b[x]]
            elif isinstance(b, list) and isinstance(a or [], list):
                a = a or []
                said = [f"+ {short(x)}" for x in b if x not in a] + [f"- {short(x)}" for x in a if x not in b]
            else:
                said = [f"{short(a)} → {short(b)}" if a is not None else short(b)]
            rows.append([f"{tag} · {label}", " · ".join(said)])
    return rows


def lines_of(text) -> list[str]:
    from hq.workflows import sections_of
    secs = sections_of(str(text or ""))
    body = "\n\n".join(x for x in (secs.get("summary"), secs.get("fails")) if x) or str(text or "")
    return [l.strip() for l in body.splitlines() if l.strip() and not l.startswith("#")]


def tests_of(text) -> list[dict]:
    """Each test HQ ran: passed or not, and its line (an agent's answer joins its test's line)."""
    out = []
    for line in str(text or "").splitlines():
        line = line.strip()
        if line.startswith(("✓", "✗")):
            out.append({"ok": line.startswith("✓"), "text": line[1:].strip()})
        elif line and out:
            out[-1]["text"] += " " + line
    return out


def ended(r: dict, size: str) -> str:
    """How a finished one ended, in a few words."""
    if size == "small":
        if "chose No" in (r["outcome"] or ""):
            return "No · nothing changed"
        if r["state"] == "stopped" or "stopped by you" in (r["outcome"] or ""):
            return "Stopped · nothing changed"
        if not (r["outcome"] or "").startswith("denied"):
            return "OK · it's live"
        return "It didn't go through: " + r["outcome"].removeprefix("denied: ")
    said = [c for c in runs_started_by(r["id"]) if c["kind"] == "gate" and c["what"] == "rollout-review"]
    last = said[-1]["outcome"] if said else None
    if r["state"] == "stopped":
        return "Stopped · nothing changed"
    return {"ok": "OK · it's written", "no": "No · nothing changed"}.get(last, "Ended · " + (r["outcome"] or "done"))


def change_card(run: int) -> dict:
    """What the chat's card shows for this run: waiting (with everything to decide on), working (what's going on now),
    stopped (it needs you in Ready for you) or done (how it ended). {"card": False}: not a part change."""
    from hq.drafts import DraftError, parse, speed
    live = get_current(run)
    x = live or get_run(run)
    size = kind_of(x) if x else None
    if size is None:
        return {"card": False}
    out = {"card": True, "size": size, "run": run, "href": f"/d/{x['domain']}/run/{run}"}
    if live is None:
        return out | {"state": "done", "title": x["title"], "said": ended(x, size)}
    saved = live.get("saved") or {}
    if saved.get("stopped"):
        return out | {"state": "stopped", "title": live["title"], "said": "It stopped and needs you: open it in Ready for you"}
    if size == "small" and live["state"] == "waiting" and saved.get("gate") == "small-change":
        show = saved.get("show") or {}
        try:
            why = speed(parse(str(show.get("files") or "")))[1]
        except DraftError:
            why = live["title"]
        return out | {"state": "waiting", "title": f"Change {why}", "what": show.get("change") or live["title"],
                      "files": files_of(show.get("files")), "checks": lines_of(show.get("checks")) or ["Every check passes"],
                      "need": "Change needs a comment: say what to change"}
    if size == "big" and live["state"] == "waiting" and live["step"] == "review":
        o = saved.get("outputs") or {}
        return out | {"state": "waiting", "title": o.get("change") or live["title"],
                      "what": (live.get("input") or {}).get("request") or o.get("change") or "",
                      "reach": reach_rows(o.get("draft")), "files": files_of(o.get("draft")),
                      "tests": tests_of(o.get("test-results")), "checks": lines_of(o.get("check-results")) or ["Every check passes"],
                      "need": "Change needs a comment: say what to change"}
    step = "revising" if live.get("step") == "revising" else live.get("step")
    return out | {"state": "working", "title": live["title"], "said": WORKING.get(step, f"Working: {step}") + "…"}


def decide_change(run: int, choice: str, comment: str = "") -> str | None:
    """OK, Change or No from the card: the same as deciding it in Ready for you. None, or why it can't."""
    live = get_current(run)
    if live is None or live["state"] != "waiting" or (live.get("saved") or {}).get("stopped") or kind_of(live) is None:
        return "It's already decided"
    if choice not in ("ok", "change", "no"):
        return "Pick OK, Change or No"
    if choice == "change" and not comment.strip():
        return "Change needs a comment: say what to change"
    if kind_of(live) == "small":
        if (live.get("saved") or {}).get("gate") != "small-change":
            return "It isn't waiting at small-change"
        from hq.runner import decide_act
        decide_act(run, choice, comment.strip())
    else:
        if live["step"] != "review":
            return "It isn't waiting for your review"
        from hq.workflows import decide
        decide(run, choice, comment.strip())
    return None
