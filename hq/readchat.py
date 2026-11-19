"""One chat reads another (owner, 2026-11-18: "it can't do it automatically, it has to ask permission"). An agent in a
session may read another chat of its own domain as a reference, only after your Yes on a card, every time: a Yes covers
one read, a No is final for that chat in this session. It only reads: nothing in that chat changes. HQ's read_chat tool
(hq/mcp.py) calls these; the card is the first-ask gate's, with read set (hq/asks.py)."""
import json
import time

from hq.record import add_current, current_runs, reserve_id, runs_for

LIMIT = 40000  # characters of the other chat handed over: its latest part when it's longer


def _input(r: dict) -> dict:
    return (json.loads(r["input"]) if isinstance(r["input"], str) else r["input"]) or {}


def chats(domain: dict, session: str) -> list[dict]:
    """This domain's chats, newest first, each once, with the name it shows; not the one asking."""
    from hq.sessions import session_name
    out, seen = [], {session}
    for r in runs_for(domain["name"]):  # newest first
        sid = _input(r).get("session") if r["kind"] == "session" else None
        if not sid or sid in seen:
            continue
        seen.add(sid)
        out.append({"id": r["id"], "sid": sid, "agent": r["what"], "title": session_name(domain["folder"], sid) or r["title"]})
    return out


def match(found: list[dict], words: str) -> list[dict]:
    """The chats its words name: #id, the exact name, else every chat whose name holds all the words."""
    w = " ".join(words.lower().split())
    if w.lstrip("#").isdigit():
        return [c for c in found if c["id"] == int(w.lstrip("#"))]
    exact = [c for c in found if c["title"].lower() == w]
    return exact or [c for c in found if all(x in c["title"].lower() for x in w.split())]


def read_state(home: str, session: str, chat: int) -> tuple[str | None, int | None]:
    """(None: needs a card | "waiting" | "ok" | "no", the run that says so). A No for that chat stays; a Yes covers one read."""
    from hq.asks import _chat_asks
    for r in current_runs(home):
        s = r.get("saved") or {}
        if r["kind"] == "ask" and r["state"] == "waiting" and s.get("session") == session and s.get("read") == chat:
            return "waiting", r["id"]
    used = set((_chat_asks().get(session) or {}).get("sent") or [])
    gates = [r for r in runs_for(home) if r["kind"] == "gate" and r["what"] == "first-ask"
             and _input(r).get("session") == session and _input(r).get("read") == chat]  # newest first
    no = next((r for r in gates if r["outcome"] == "no"), None)
    if no:
        return "no", no["id"]
    ok = next((r for r in gates if r["outcome"] == "ok" and r["id"] not in used), None)
    return ("ok", ok["id"]) if ok else (None, None)


def open_read(home: str, asker: str, chat: dict, why: str, session: str) -> int:
    """The card: it waits (in this chat, or Ready for you) until you pick Yes, read it or No."""
    rid, now = reserve_id(), time.time()
    show = {"who asks": f"{asker} ({home}), in one of your sessions", "the chat it reads": chat["title"], "why": why}
    add_current(id=rid, domain=home, kind="ask", what=asker, title=f"{asker} wants to read the chat {chat['title']}"[:90],
                started_by=f"agent:{asker}", input={"question": why}, state="waiting", started=now, step="first-ask",
                saved={"since": now, "rule": "first-ask", "session": session, "target": chat["title"], "show": show,
                       "read": chat["id"]})
    return rid


def chat_text(domain: dict, chat: dict) -> str:
    """What was said in it, you and the agent by turns; its latest part when it's long."""
    from hq.chat import past
    turns = []
    for e in past(domain, chat["agent"], chat["sid"]):
        if e["t"] == "you":
            turns.append(["You", e["text"]])
        elif e["t"] == "agent":
            turns.append([chat["agent"], ""])
        elif e["t"] == "text" and turns and turns[-1][0] != "You":
            turns[-1][1] += e["text"]
    said = "\n\n".join(f"{who}: {t.strip()}" for who, t in turns if t.strip())
    if len(said) > LIMIT:
        said = "(its start is left out: it's long)\n\n…" + said[-LIMIT:]
    return said or "(nothing was said in it yet)"
