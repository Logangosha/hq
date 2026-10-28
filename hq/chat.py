"""Chat in HQ (owner, 2026-10-28, step 23b slice 22): a session you talk to in HQ's own page, not a terminal. HQ runs
the agent as claude -p with stream-json in and out, in the domain's folder, with the same tools, settings, environment,
hook and access card as a terminal session. One process per open chat; what it says reaches the page as it's written.
The page asks for what happened since the last thing it saw (a list of small events), so a reload shows it all again."""
import json
import subprocess
import threading
import time
import uuid

from hq.record import write_run

CHATS: dict[str, "Chat"] = {}  # session ID -> its open chat


class Chat:
    def __init__(self, domain: dict, agent: str, sid: str, resume: bool = False):
        from hq.access import agent_env, agent_flags, card, session_tools
        from hq.parts import load_agents
        from hq.runner import NO_WINDOW
        a = next(a for a in load_agents(domain) if a["name"] == agent)
        c = card(domain, a)
        self.domain, self.agent, self.sid = domain, agent, sid
        self.events: list[dict] = past(domain, agent, sid) if resume else []  # you · agent (its block starts) · text · done
        self.cond = threading.Condition()
        self.replying = False  # between your message and the end of its reply
        cmd = ["claude", "-p", *(["--resume", sid] if resume else ["--agent", agent, "--session-id", sid]),
               "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--include-partial-messages",
               *agent_flags(), *session_tools(c)]
        self.proc = subprocess.Popen(cmd, cwd=domain["folder"], env=agent_env(c), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, encoding="utf-8", creationflags=NO_WINDOW)
        threading.Thread(target=self.read, daemon=True).start()

    def add(self, **event) -> None:
        with self.cond:
            self.events.append(event)
            self.cond.notify_all()

    def send(self, text: str) -> None:
        self.add(t="you", text=text, when=time.time())
        self.replying = True
        self.proc.stdin.write(json.dumps({"type": "user", "message": {"role": "user", "content": text}}) + "\n")
        self.proc.stdin.flush()

    def read(self) -> None:
        """Claude Code's stream, turned into the page's events: one block per reply, its words as they come."""
        started = False
        for line in self.proc.stdout:
            try:
                o = json.loads(line)
            except ValueError:
                continue
            if o.get("type") == "stream_event":
                e = o.get("event") or {}
                delta = e.get("delta") or {}
                if e.get("type") == "content_block_delta" and delta.get("type") == "text_delta":
                    if not started:
                        self.add(t="agent", who=self.agent, when=time.time())
                        started = True
                    self.add(t="text", text=delta.get("text", ""))
                elif e.get("type") == "content_block_start" and started and (e.get("content_block") or {}).get("type") == "text":
                    self.add(t="text", text="\n\n")  # a new paragraph after a tool call
            elif o.get("type") == "result":
                if not started:
                    self.add(t="agent", who=self.agent, when=time.time())
                    self.add(t="text", text=o.get("result") or ("Something went wrong: " + str(o.get("subtype") or "no reply")))
                started, self.replying = False, False
                self.add(t="done")
        self.replying = False
        self.add(t="ended")

    def since(self, n: int, wait: float) -> list[dict]:
        """The events after the first n; waits up to `wait` seconds for one if there are none yet."""
        with self.cond:
            if len(self.events) <= n:
                self.cond.wait(wait)
            return self.events[n:]


def past(domain: dict, agent: str, sid: str) -> list[dict]:
    """What was said in the session so far (22c), read from Claude Code's file: your messages and the agent's words,
    as the page's events. Tool calls, tool results and Claude Code's own notes are left out."""
    from datetime import datetime
    from hq.sessions import find_session
    f = find_session(domain["folder"], sid)
    if f is None:
        return []
    events, in_reply = [], False
    try:
        lines = f.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    for line in lines:
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") not in ("user", "assistant") or d.get("isMeta") or d.get("isSidechain"):
            continue
        try:
            when = datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).timestamp()
        except (KeyError, ValueError):
            when = 0
        content = (d.get("message") or {}).get("content")
        texts = [content] if isinstance(content, str) else [c.get("text") or "" for c in content or [] if c.get("type") == "text"]
        texts = [t for t in texts if t.strip() and not t.lstrip().startswith("<")]  # <command-name>, <system-reminder>…
        if not texts:
            continue
        if d["type"] == "user":
            if in_reply:
                events.append({"t": "done"})
            events.append({"t": "you", "text": "\n\n".join(texts), "when": when})
            in_reply = False
        else:
            if not in_reply:
                events.append({"t": "agent", "who": agent, "when": when})
            else:
                events.append({"t": "text", "text": "\n\n"})
            events.append({"t": "text", "text": "\n\n".join(texts)})
            in_reply = True
    if in_reply:
        events.append({"t": "done"})
    return events


def close_chat(sid: str) -> None:
    """Its process ends (e.g. before the session opens in a terminal, so only one of them writes it)."""
    chat = CHATS.pop(sid, None)
    if chat is not None and chat.proc.poll() is None:
        chat.proc.stdin.close()
        try:
            chat.proc.wait(10)
        except subprocess.TimeoutExpired:
            chat.proc.kill()


def open_chat(domain: dict, agent: str, sid: str) -> Chat:
    """The session's open chat; one that isn't open (HQ restarted) resumes it, or, if nothing was said yet, starts it
    again under the same ID."""
    from hq.sessions import session_here
    chat = CHATS.get(sid)
    if chat is None or chat.proc.poll() is not None:
        chat = CHATS[sid] = Chat(domain, agent, sid, resume=session_here(domain["folder"], sid))
    return chat


def start_chat(domain: dict, agent: str, first: str | None = None) -> int:
    """New session in HQ's chat page, recorded like a terminal one; your first message sent at once. Its record's ID."""
    sid = str(uuid.uuid4())
    now = time.time()
    rid = write_run(domain=domain["name"], kind="session", what=agent, title=f"Session with {agent}", started_by="human",
                    input={"session": sid}, did=[], outcome="started", state="done", started=now, ended=now)
    chat = CHATS[sid] = Chat(domain, agent, sid)
    if first:
        chat.send(first)
    return rid
