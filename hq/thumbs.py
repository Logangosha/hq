"""Thumbs (HQ learns piece 4, owner 2026-12-03): 👍 or 👎 on a reply, with why in your words if you like. Kept in
data/thumbs.sqlite (this PC only, outside git) by the chat and the reply's number, with a copy of your message and the
reply, so the sprint's end can read them also when Claude Code has removed the chat (owner, 2026-12-03). Nothing else happens on a thumb: it's collected, and judged at the sprint's end.

    python -m hq.thumbs                    the thumbs of the last 14 days, each with what was said
    python -m hq.thumbs 2026-12-06         those since that day"""
import json
import sqlite3
import sys
import time
from datetime import datetime

from hq.domains import ROOT, load_domains

DB = ROOT / "data" / "thumbs.sqlite"
PICKS = ("Wrong facts", "Too long", "Not what I asked", "Missed something")  # for 👎; the page draws these
WHY_MAX = 2000


def connect() -> sqlite3.Connection:
    DB.parent.mkdir(exist_ok=True)
    db = sqlite3.connect(DB, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("create table if not exists thumbs (session text not null, turn integer not null, run integer not null, domain text not null, "
               "agent text not null, thumb text not null, picks text not null default '[]', why text not null default '', at real not null, "
               "you text, reply text, primary key (session, turn))")
    if "you" not in {r["name"] for r in db.execute("pragma table_info(thumbs)")}:  # made before the copy was kept
        for c in ("you", "reply"):
            db.execute(f"alter table thumbs add column {c} text")
    return db


def keep(session: str, turn: int, run: int, domain: str, agent: str, thumb: str, picks: list[str] = (), why: str = "") -> bool:
    """Your thumb on one reply; "" takes it back. False, and nothing kept, when it isn't one."""
    if thumb not in ("up", "down", "") or not 1 <= turn <= 100_000:
        return False
    with connect() as db:
        if not thumb:
            db.execute("delete from thumbs where session = ? and turn = ?", (session, turn))
            return True
        chosen = [p for p in PICKS if p in picks] if thumb == "down" else []
        db.execute("insert into thumbs (session, turn, run, domain, agent, thumb, picks, why, at) values (?, ?, ?, ?, ?, ?, ?, ?, ?) on conflict (session, turn) "
                   "do update set thumb = excluded.thumb, picks = excluded.picks, why = excluded.why, at = excluded.at",
                   (session, turn, run, domain, agent, thumb, json.dumps(chosen), why.strip()[:WHY_MAX], time.time()))
    return True


def of_chat(session: str) -> dict[int, dict]:
    """The chat's thumbs by reply, for its page."""
    with connect() as db:
        return {r["turn"]: {"thumb": r["thumb"], "picks": json.loads(r["picks"]), "why": r["why"]}
                for r in db.execute("select * from thumbs where session = ?", (session,))}


def for_statistics() -> list[dict]:
    """Each thumb, its picks and agent, and when: never your words."""
    with connect() as db:
        return [{"domain": r["domain"], "agent": r["agent"], "thumb": r["thumb"], "picks": json.loads(r["picks"]), "at": r["at"]}
                for r in db.execute("select domain, agent, thumb, picks, at from thumbs")]


def said(domain: str, session: str, turn: int) -> dict | None:
    """The reply a thumb was on and your message before it, from the chat itself; None when the chat is gone. The
    replies are numbered as the chat page numbers them: by your messages."""
    from hq.chat import past
    d = next((d for d in load_domains() if d["name"] == domain), None)
    events = past(d, "", session) if d else []
    n, you, reply = 0, "", ""
    for e in events:
        if e["t"] == "you":
            n += 1
            if n == turn:
                you = e["text"]
        elif e["t"] == "text" and n == turn:
            reply += e["text"]
    from hq.pairs import preferred
    return {"you": you, "reply": preferred(session, turn) or reply.strip()} if n >= turn else None


def copy(session: str, turn: int) -> None:
    """Keeps what was said with the thumb, once; nothing when the thumb was taken back or the chat is gone."""
    with connect() as db:
        r = db.execute("select domain from thumbs where session = ? and turn = ? and you is null", (session, turn)).fetchone()
    got = said(r["domain"], session, turn) if r else None
    if got and got["reply"]:
        with connect() as db:
            db.execute("update thumbs set you = ?, reply = ? where session = ? and turn = ?", (got["you"], got["reply"], session, turn))


def since(t: float) -> list[dict]:
    """The thumbs since then, oldest first, each with what was said: for the sprint's end."""
    with connect() as db:
        for r in db.execute("select session, turn from thumbs where you is null").fetchall():
            copy(r["session"], r["turn"])
        rows = db.execute("select * from thumbs where at >= ? order by at", (t,)).fetchall()
    return [dict(r) | {"picks": json.loads(r["picks"]), "said": {"you": r["you"], "reply": r["reply"]} if r["you"] is not None else None} for r in rows]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    start = datetime.fromisoformat(sys.argv[1]).timestamp() if len(sys.argv) > 1 else time.time() - 14 * 86400
    for r in since(start):
        why = " · ".join(x for x in (*r["picks"], r["why"]) if x)
        print(f"{r['thumb']} · {r['domain']}/{r['agent']} · chat #{r['run']}, reply {r['turn']} · {datetime.fromtimestamp(r['at']):%m-%d %H:%M}" + (f"\n  why: {why}" if why else ""))
        print(f"  you: {r['said']['you']}\n  reply: {r['said']['reply']}\n" if r["said"] else "  (that chat is gone)\n")
