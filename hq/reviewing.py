"""HQ review's progress (owner, 2026-10-31, option A): worked out from the review runs; nothing else is kept."""
import json
import time

from hq import memory
from hq.domains import load_domains
from hq.parts import load_sources
from hq.record import runs_for


def _input(x: dict) -> dict:
    return x["input"] if isinstance(x["input"], dict) else json.loads(x["input"] or "{}")


def _count(field: str | None) -> int | None:
    try:
        return len(json.loads(field or "[]"))
    except (json.JSONDecodeError, TypeError):
        return None


def _close(c: dict):
    c["done"] += min(c["shown"], c["left"])
    c["left"] = c["shown"] = 0


def _given(v) -> bool:
    """An input the agent passed: a `done` of 0 is passed (only Keep picked), left out is not."""
    return v not in (None, "")


def review_progress(upto: dict) -> dict:
    """Every domain with a memory, in order, as of this review run. Done is what your Submits answered: when a run counts
    fewer left than the one before, the batch shown then counts as done (at most the drop; a chat's first run, with no
    `done`, or a count that isn't lower, is a fresh start, not answers). Total is done plus what's left; a recount that
    finds more than were left, as a domain's first run in a chat, starts it from 0. A run with no lines and 0 left marks
    a domain done, and so does naming it in `closed` on the next domain's first run (one with nothing to look at is
    named there too, never run on its own), or the talk-through starting on the domain last shown. A chat's first run on a domain already done starts that domain again, and every domain when all
    were done: a new pass. Under the domains, the saved Talk lines' talk-through, counted against the most saved, so it
    holds whether the agent keeps an answered line in `later` or drops it; and how many lines this run's Submit saved
    for later (the block's "2 later")."""
    names = [d["name"] for d in load_domains() if not d.get("archived") and any(memory.is_memory(src) for src in load_sources(d))]
    st, saved, most, talked, last = {}, [0], 0, False, None  # st: domain: {"done", "left", "shown"}
    for x in sorted((x for x in runs_for("hq") if x["what"] == "review" and x["kind"] == "skill" and x["state"] == "done"
                     and x["started"] <= upto["started"] and _input(x).get("domain")
                     and _input(x).get("balance") is None and _input(x).get("archive") is None), key=lambda x: x["started"]):  # a balance run isn't a domain's lines (step 2i)
        inp = _input(x)
        d, talk, n = str(inp["domain"]), int(inp.get("talk") or 0), _count(inp.get("lines")) or 0
        k = _count(inp.get("later"))
        saved.append(saved[-1] if k is None else k)
        fresh = not _given(inp.get("done")) and not inp.get("closed") and not talk
        if n and d in st and st[d]["left"] == 0 and fresh:
            if all(st.get(m, {"left": 1})["left"] == 0 for m in names):
                st, most, talked = {}, 0, False
            else:
                del st[d]
        if talked and n:  # the talk-through before this one is over: a new pile from here
            most, talked = 0, False
        most = max(most, saved[-1])
        for m in str(inp.get("closed") or "").split(","):
            if m.strip():
                _close(st.setdefault(m.strip(), {"done": 0, "left": 0, "shown": 0}))
        if talk:
            if last in st:
                _close(st[last])
            talked = True
            continue
        last = d
        left = max(int(inp.get("left") or 0), n)
        c = st.get(d)
        if c is None:
            st[d] = {"done": 0, "left": left, "shown": n}
            continue
        if left > c["left"] and (fresh or inp.get("closed")):
            c["done"] = 0
        elif left < c["left"] and _given(inp.get("done")):
            c["done"] += min(c["shown"], c["left"] - left)
        c["left"], c["shown"] = left, n
    inp = _input(upto)
    now, talk = inp.get("domain"), int(inp.get("talk") or 0)
    out = []
    for n in names:
        c = st.get(n)
        on = n == now and not talk
        if c is None:
            out.append({"name": n, "state": "todo", "pct": 0, "text": "not looked at yet"})
        elif c["left"] == 0:
            out.append({"name": n, "state": "done", "pct": 100, "text": f"{c['done']} of {c['done']} · done" if c["done"] else "nothing to look at · done"})
        else:
            t = c["done"] + c["left"]
            out.append({"name": n, "state": "now" if on else "todo", "pct": round(100 * c["done"] / t),
                        "text": f"{c['done']} of {t}" + (" · now" if on else "")})
    all_done = all(d["state"] == "done" for d in out)
    pos, row = min(talk - 1 + max(most - saved[-1], 0), most - 1), None
    if most and talk:
        row = {"state": "now", "pct": round(100 * pos / most), "text": f"{pos} of {most} · now"}
    elif most and (all_done or talked):
        row = {"state": "done", "pct": 100, "text": f"{most} of {most} · done"}
    elif most:
        row = {"state": "todo", "pct": 0, "text": f"{most} saved for the end"}
    return {"progress": out, "talkrow": row, "all_done": all_done and not talk, "new_later": max(saved[-1] - saved[-2], 0) if len(saved) > 1 else 0,
            "talk_n": pos + 1, "talk_of": most}


def where_it_stands() -> str:
    """For the agent, before a plain *review*: which domain is next, and the Talk lines still saved from the last chat."""
    p = review_progress({"started": time.time(), "input": {}})
    lines = [f"{d['name']}: {d['text']}" for d in p["progress"]]
    runs = sorted((x for x in runs_for("hq") if x["what"] == "review" and x["kind"] == "skill" and x["state"] == "done" and _input(x).get("domain")
                   and _input(x).get("balance") is None and _input(x).get("archive") is None),
                  key=lambda x: x["started"])
    later = _input(runs[-1]).get("later") if runs else None
    next_up = next((d["name"] for d in p["progress"] if d["state"] != "done"), None)
    row = p["talkrow"]
    if row and row["state"] != "done":
        lines.append(f"talk through: {row['text']}")
    if next_up:
        lines.append(f"Next: {next_up}")
    elif row and row["state"] != "done":
        lines.append("Next: the talk-through")
    else:
        lines.append(f"Every domain is done: a new review starts again at {p['progress'][0]['name']}, with nothing saved")
    if later and row and row["state"] != "done":
        lines.append(f"Saved Talk lines, pass them on as `later`: {later}")
    return "\n".join(lines)
