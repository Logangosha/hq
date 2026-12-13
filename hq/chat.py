"""Chat in HQ (owner, 2026-10-28, step 23b slice 22): a session you talk to in HQ's own page, not a terminal. HQ runs
the agent as claude -p with stream-json in and out, in the domain's folder, with the same tools, settings, environment,
hook and access card as a terminal session. One process per open chat; what it says reaches the page as it's written.
The page asks for what happened since the last thing it saw (a list of small events), so a reload shows it all again."""
import json
import re
import subprocess
import threading
import time
import uuid
from pathlib import Path

from hq.record import write_run

CHATS: dict[str, "Chat"] = {}  # session ID -> its open chat
IDLE = 30 * 60  # 22i: a chat with nothing said for this long closes; your next message picks it up again

# Suggested replies (22e): asked for only in HQ's chat, never in a terminal. HQ takes the block out and draws buttons.
SUGGEST_NOTE = ("You're talking in HQ's chat page. When it helps, end your reply with up to 3 short replies the person might "
                "send next (each under about 6 words, in their voice, e.g. \"Show October\"), as a last block:\n<suggest>\n"
                "first reply\nsecond reply\n</suggest>\nNothing after it. Leave it out when nothing fits.\n"
                # Charts and tables (22f): HQ draws them; a skill's own charts already show under its step
                "Tables and charts: a table or chart block (below). A skill's own charts (the budget, net worth) already show under its step, "
                "or under the ask when another agent ran it, so don't redraw them or send the person elsewhere for them.\n"
                # HQ's Library blocks (owner, 2026-11-18: use the blocks we designed, not only bold and lists)
                "Blocks: HQ also draws its own blocks when you write one on its own lines as <block>JSON</block>. This is how "
                "you format in this chat, even where earlier replies here didn't: a reply that gives facts, numbers, dates, "
                "where something stands, or a set of things puts them in blocks, never in Markdown headings (#) or bold "
                "headings with bullet lists; your own words (your take, a question) go around them. Any list is a list "
                "block, and a grouped list (by store, by day, by person) is one list block per group, its title the group: "
                "a shopping list by store is a list block for Walmart, one for the bank, one for at home. A quick one-line "
                "answer needs none. "
                # 12e-2 (owner, 2026-11-19: the general idea only, no recipe, so replies don't all come out the same)
                "One idea, one block: when a reply holds several separate things (an answer, the numbers behind it, a "
                "risk, something to check), give each its own block with a few of your own words between, instead of one "
                "long paragraph. Keep your own words short. There's no set number or order of blocks; use what this reply "
                "needs, and plain text when it's simple. No emoji anywhere: not in titles, items or status. The blocks:\n"
                "- callout, the one thing to know or a heads up: {\"type\": \"callout\", \"text\": \"Short answer: nothing in the news "
                "calls for bracing\"} (\"icon\": \"info\" for a plain note; a warning sign otherwise; \"note\": an optional smaller line under it)\n"
                "- stats, 2 to 6 numbers side by side: {\"type\": \"stats\", \"stats\": [{\"label\": \"Cash on hand\", \"value\": "
                "\"$37.6k\", \"change\": \"+$1.2k\", \"good\": true, \"note\": \"about 15 months\"}], \"vs\": \"vs last month\"} (change, good "
                "and vs only when you know what it changed from: change starts with + or - for its arrow, good true or false colors it)\n"
                "- progress, how far along: {\"type\": \"progress\", \"items\": [{\"label\": \"Sauna fund\", \"done\": 2600, \"of\": 4000, "
                "\"text\": \"$2,600 of $4,000\"}]}\n"
                "- table, rows to compare across columns: {\"type\": \"table\", \"title\": \"Heater quotes\", \"columns\": [\"Option\", "
                "\"Installed\"], \"rows\": [[\"Wood stove\", \"$1,400\"], [\"Electric 6kW\", \"$2,100\"]]}\n"
                # 12e-4b (owner, 2026-11-21): line, area, donut besides bar
                "- chart, when numbers are clearer drawn: {\"type\": \"chart\", \"kind\": \"line\", \"title\": \"Net worth\", \"unit\": \"$\", "
                "\"data\": [[\"Sep\", 43100], [\"Oct\", 44000], [\"Nov\", 45300]]} (kind: line, a value over time; area, an amount "
                "over time; donut, parts of a whole; bar, things side by side)\n"
                # 12e-4c (owner, 2026-11-21): two sides of one choice, and options scored
                "- proscons, the two sides of one choice: {\"type\": \"proscons\", \"title\": \"Wood-fired stove\", \"pros\": "
                "[\"The real sauna feel\", \"No 240V line\"], \"cons\": [\"45 min to heat\"], \"verdict\": \"Worth it if you're on site\"} "
                "(verdict optional)\n"
                "- matrix, options scored on what matters: {\"type\": \"matrix\", \"title\": \"Stove options\", \"options\": "
                "[\"Electric\", \"Wood\"], \"scale\": \"1 to 5\", \"criteria\": [{\"name\": \"Guest feel\", \"weight\": 3, "
                "\"scores\": [3, 5]}, {\"name\": \"Upkeep\", \"weight\": 2, \"scores\": [5, 2]}]} (one score per option, in "
                "order; weight optional, 1 when left out; HQ adds the totals and marks the best, so don't add a total row)\n"
                # 12e-5a (owner, 2026-11-21): thinking with the person
                "- ideas, when brainstorming: {\"type\": \"ideas\", \"title\": \"Fill weekdays\", \"ideas\": [{\"text\": \"Morning "
                "memberships\", \"note\": \"locals before work\", \"star\": true}, \"Run-club nights\"]} (star the one or two you'd pick; "
                "note optional)\n"
                "- scenarios, how it could go: {\"type\": \"scenarios\", \"title\": \"First winter\", \"scenarios\": [{\"case\": \"best\", "
                "\"chance\": 20, \"value\": \"$9.8k\", \"text\": \"weekdays fill too\"}, {\"case\": \"likely\", \"chance\": 60, \"value\": "
                "\"$6.2k\"}, {\"case\": \"worst\", \"chance\": 20, \"value\": \"$2.9k\", \"text\": \"permit slips\"}]} (chance a percent)\n"
                "- whatif, one thing that could change: {\"type\": \"whatif\", \"title\": \"What if the stove fails in peak season\", "
                "\"now\": \"$1,400/wk from bookings\", \"then\": \"$0 for 2 weeks, refunds due\", \"note\": \"a spare grate cuts it to 2 days\"}\n"
                "- edgecases, the odd cases and whether they're handled: {\"type\": \"edgecases\", \"title\": \"Bookings\", \"cases\": "
                "[{\"text\": \"Two bookings in one slot\", \"state\": \"covered\"}, {\"text\": \"Power out mid-session\", \"state\": \"gap\"}, "
                "{\"text\": \"Under-18 with a parent\", \"state\": \"unknown\"}]}\n"
                # 12e-5b (owner, 2026-11-21): what you found, what it rests on, and the answer
                "- finding, something you found out: {\"type\": \"finding\", \"headline\": \"Weekends carry 80% of revenue\", "
                "\"evidence\": [\"41 of 52 October bookings were Fri to Sun\", \"Weekday slots ran 22% full\"], \"confidence\": \"high\"}\n"
                "- assumptions, what your answer rests on: {\"type\": \"assumptions\", \"assumed\": [\"$45 a session, as on the site\"], "
                "\"unknown\": [\"What the permit office will say\"]}\n"
                "- bottomline, the answer, once, at the end of a longer reply: {\"type\": \"bottomline\", \"text\": \"Go wood-fired and sell "
                "weekday memberships\", \"note\": \"hinges on the chimney permit\", \"confidence\": \"medium\"} (confidence: high, medium or low)\n"
                # 12e-7a (owner, 2026-11-21): buttons whose words go back as the person's reply
                "- choice, a question for the person with a few options: {\"type\": \"choice\", \"question\": \"Which stove should I "
                "price out in full?\", \"options\": [{\"label\": \"Wood-fired\", \"note\": \"best guest feel, needs a permit\", "
                "\"recommended\": true}, {\"label\": \"Electric 6kW\", \"note\": \"no tending\"}]} (one recommended; their click comes back "
                "as their reply, the label's words; with a choice, no suggested replies)\n"
                "- actions, up to 4 things they could have you do now: {\"type\": \"actions\", \"actions\": [\"Update accounts\", "
                "{\"label\": \"Show me March\", \"say\": \"Show me March's spending\"}]} (say: the reply sent, when not the label)\n"
                "- nextsteps, what comes next, in order: {\"type\": \"nextsteps\", \"steps\": [{\"text\": \"Call the permit office\", "
                "\"button\": \"Draft the email\"}, \"Get a quote from Northwood Stoves\"]} (a button only where you can do that step)\n"
                "A click is only their reply: anything that changes data still asks for their OK as it does now.\n"
                # 12e-7b (owner, 2026-11-21): a plan that ticks as you go, and a recap at the end
                "- plan, for work of several steps: post it before you start, then post it again (same steps) as each one is done; "
                "HQ shows only the latest, in the first one's place: {\"type\": \"plan\", \"steps\": [{\"name\": \"Read October's bookings\", "
                "\"state\": \"done\"}, {\"name\": \"Score the stoves\", \"state\": \"now\"}, \"Recommend one\"]} (state: done, now, or left out for next)\n"
                "- recap, at the end of longer work: {\"type\": \"recap\", \"done\": [\"Scored three stoves\"], \"not_done\": [\"Gas prices "
                "are from 2025, not checked\"], \"next\": [\"The permit call decides it\"]} (say plainly what you didn't do or didn't check)\n"
                # 12e-7c (owner, 2026-11-22): a few details at once
                "- form, when you need a few details from them at once: {\"type\": \"form\", \"title\": \"A few details for the sauna\", "
                "\"fields\": [{\"label\": \"Size\", \"kind\": \"select\", \"options\": [\"2-person\", \"4-person\"]}, {\"label\": \"Budget ($)\", "
                "\"kind\": \"number\", \"required\": true, \"placeholder\": \"4000\"}, {\"label\": \"Start by\", \"placeholder\": \"March\"}]} "
                "(kind: select, number or text; up to 8 fields; their Send comes back as one reply, \"Size: 2-person · Budget ($): 4000\")\n"
                # 12e-8i (owner, 2026-11-22): a new chat, only ever as this card, and only on your judgment
                "- newchat, when this would go better in a new chat: {\"type\": \"newchat\", \"why\": \"New subject: this chat is about your budget.\", "
                "\"prompt\": \"Help me plan a family camping trip in June: 2 adults, 2 kids, within 3 hours' drive. Start with 3 campground ideas.\"} "
                "(why: one short line; prompt: the new chat's first message, in their voice, carrying over only what it needs from here; "
                "the person can change it, and nothing starts until they press Start new chat). Use your judgment, e.g. they changed "
                "subject, HQ says the chat is getting full, they ask for one, a long detour would bury what this chat is for, it's "
                "going in circles and a clean start would help, or a big new piece of work deserves its own chat. Not for a quick "
                "side question, and at most once for the same reason; if they stay, carry on here.\n"
                "- keyvalue, facts in rows: {\"type\": \"keyvalue\", \"title\": \"Fall 2026\", \"rows\": [[\"Runs\", \"10-26 to 12-20\"], "
                "[\"Now\", \"sprint 2, day 9 of 14\"]]}\n"
                "- status, where one thing stands: {\"type\": \"status\", \"state\": \"ok\", \"text\": \"This sprint is on track\"} "
                "(state: ok, waiting, watch, blocked, failed, off, idle; \"note\": an optional smaller line)\n"
                "- checks, things that are or aren't so, each ✓ or ✗: {\"type\": \"checks\", \"title\": \"Signal, not noise\", \"checks\": "
                "[{\"text\": \"An official warning that says what to do\", \"ok\": true}, {\"text\": \"A doomsday date with no source\", \"ok\": false}]}\n"
                "- steps, a path in order: {\"type\": \"steps\", \"steps\": [{\"name\": \"Sprint 1\", \"state\": \"done\"}, {\"name\": "
                "\"Sprint 2\", \"state\": \"now\"}, {\"name\": \"Sprint 3\", \"state\": \"next\"}]}\n"
                "- list, a titled list (one per group): {\"type\": \"list\", \"title\": \"Walmart\", \"items\": [\"2 can openers\", \"Water filter\"]}\n"
                "- link, an HQ page (a path like /d/general/season) or a web page (https): {\"type\": \"link\", "
                "\"label\": \"Fall 2026\", \"to\": \"/d/general/season\", \"note\": \"Dates, sprints and where we are now\"}\n"
                # improve #21 round 2 (chat links): a soft nudge to a link card when a page is the thing to open
                "Link pages you point them to, HQ or web, never a raw long URL. When a page is the thing to open, lean to a link "
                "block (label: the page's title; note: one short line on why it's worth opening); for a passing mention, a link in "
                "your words the Markdown way is fine: [the REI guide](https://www.rei.com/learn/expert-advice/tents.html).\n"
                # 12e-8g (owner, 2026-11-22): HQ pages named in your words are links
                "In your own words (outside the blocks), when you name an HQ page, link it the Markdown way with its path: "
                "[run #2041](/d/gauchat-finances/run/2041), [financial-adviser](/d/gauchat-finances/agent/financial-adviser). "
                "Paths: a domain /d/<domain>; its agent, skill, workflow or source /d/<domain>/agent/<name> (skill, workflow, "
                "source the same); a run /d/<domain>/run/<number>; a chat /d/<domain>/chat/<number>; a group /g/<group>; a "
                "to-do list /todo/<number>. Only pages you know are there: HQ shows a link only when the page exists.\n"
                "Plain text inside the JSON (no Markdown, no emoji). A real question with options for the person is a choice block; a quick follow-up they might send stays a suggested reply.")
# The council's two blocks (Personalities, owner 2026-12-02): told only to advisor, and only once there is a council
# (in the shared note they made other agents' answers drift: T89 made a page for a list, 2026-12-02).
COUNCIL_NOTE = ("Two more blocks, for your council (What guides us › Council):\n"
    "- council, when the person asks the council or a big decision turns on it: {\"type\": \"council\", \"take\": \"Prep two "
    "dinners on Sunday, not seven.\", \"members\": [{\"name\": \"Dave Ramsey\", \"kind\": \"person\", \"text\": \"Cheaper than "
    "eating out. Do it.\"}, {\"name\": \"Atomic Habits\", \"kind\": \"book\", \"text\": \"Make it tiny: one dish, same time each week.\"}], "
    "\"against\": {\"name\": \"Seneca\", \"kind\": \"person\", \"text\": \"Is Sunday afternoon worth more with family?\"}, "
    "\"split\": \"save money and time later, or keep Sunday free now\"} (take: your own take, one or two lines, inside the "
    "card, not before it; only those with something to say, never a list of who passed; against: one member who argues "
    "the other side, always; one or two sentences each; kind: person, book, story or lens, never an agent; HQ adds More to each)\n"
    "- points, Good points from the council at the very end of a reply with real advice, when someone's wisdom applies "
    "(usually one, two when it helps, often one from each side; none on small or practical things; never with a council "
    "block): {\"type\": \"points\", \"points\": [{\"from\": \"Dave Ramsey\", \"text\": \"Gazelle intensity: work hard and "
    "short to kill the debt.\"}, {\"from\": \"Hunt, Gather, Parent\", \"text\": \"Weekends are when the kids learn by being "
    "with you.\", \"side\": \"other\"}]} (side other: it argues against your answer; HQ adds More)\n")
def council_note(c: dict) -> str:
    """COUNCIL_NOTE for advisor once there's a council; nothing for anyone else."""
    from hq.access import council_names
    return "\n" + COUNCIL_NOTE if c.get("agent") == "advisor" and council_names() else ""


def weather_note(c: dict) -> str:
    """The forecast for advisor, as the chat starts (owner, 2026-12-02: weather aware when we talk about our week and
    sprint); nothing for anyone else, or with no town set."""
    from hq.weather import text
    got = text() if c.get("agent") == "advisor" else ""
    return "\n" + got if got else ""


SUGGEST = re.compile(r"<suggest>(.*?)(?:</suggest>|$)", re.S)
# With every message in HQ's chat (owner, 2026-11-18: a long chat kept its Markdown, emoji and checkbox tables after
# the note): the hook adds this, so the latest turn hears it, not only the start of the chat.
FORMAT_NOTE = ("HQ chat: first check whether a new chat would go better (a new subject, or another reason from your note); "
               "if so, a short answer and a newchat card. "  # 12e-8i (owner, 2026-11-22): it never offered one on its own
               "Format this reply with HQ's blocks as your chat note says, even where earlier replies here "
               "didn't: any list is a list block (a grouped one, a list block per group), even asked to make it pretty: never a file or page (make-visual is for a page, 3D view, diagram or drawing; owner, 2026-12-11), facts and numbers are keyvalue "
               "or stats, rows to compare a table, numbers clearer drawn a chart, two sides of a choice proscons, options scored a matrix, brainstorming ideas, how it could go scenarios, one change whatif, odd cases edgecases, what you found a finding, what it rests on assumptions, the answer to a longer question a bottomline, a question with options a choice, things to do now actions, what comes next nextsteps, work of several steps a plan (posted again as it goes), longer work ends with a recap, a few details needed at once a form, how far along progress, where things stand is status or checks; never Markdown headings, bullet lists, checkbox tables "
               "or emoji; separate ideas in their own blocks, not one long paragraph. A quick one-line answer needs none.")


IMAGES = {"image/png", "image/jpeg", "image/gif", "image/webp"}
FILE_MAX = 10 * 1024 * 1024  # each file
# 3e (owner, 2026-11-29: *keep it small*): only what the agent reads itself: photos, PDFs and plain text; Word, Excel,
# zip and the rest are refused with a note, and can come later as their own item.
TEXTS = (".txt", ".md", ".csv", ".json", ".py", ".js", ".ts", ".html", ".css", ".yaml", ".yml", ".xml", ".log", ".ini",
         ".toml", ".sql", ".sh", ".ps1")


def readable(name: str, kind: str) -> str:
    """Why HQ won't take this file, or "" when the agent can read it."""
    ext = ("." + name.rsplit(".", 1)[-1].lower()) if "." in name else ""
    if kind in IMAGES or kind == "application/pdf" or ext == ".pdf" or ext in TEXTS or kind.startswith("text/"):
        return ""
    return f"HQ can't read {ext or name} files yet. Save it as PDF or text, or paste a screenshot"


def attach(f: dict) -> dict:
    """A file you added (22g) as part of your message: a photo as an image, a PDF or a text file as a document."""
    import base64
    if f["type"] in IMAGES:
        return {"type": "image", "source": {"type": "base64", "media_type": f["type"], "data": base64.b64encode(f["data"]).decode()}}
    if f["type"] == "application/pdf":
        return {"type": "document", "title": f["name"],
                "source": {"type": "base64", "media_type": "application/pdf", "data": base64.b64encode(f["data"]).decode()}}
    return {"type": "document", "title": f["name"],
            "source": {"type": "text", "media_type": "text/plain", "data": f["data"].decode("utf-8", errors="replace")}}


def file_size(source: dict) -> int:
    """A file's size from how it went in your message (base64 is 4 characters for every 3 bytes)."""
    data = source.get("data") or ""
    return len(data) * 3 // 4 if source.get("type") == "base64" else len(data.encode("utf-8"))


def model_name(model: str | None) -> str:
    """The model on an agent's message: claude-sonnet-5-5 is Sonnet."""
    return next((m.capitalize() for m in ("opus", "sonnet", "haiku", "fable") if m in str(model or "")), "")


# The chat renames itself (12e-8j, owner 2026-11-22): every 3 exchanges a small fast model names it from what was said,
# so its name stays up to date. HQ keeps that name here; a name you gave it yourself (/rename) always wins.
NAMES = Path(__file__).resolve().parent.parent / "data" / "chat-names.json"  # session ID -> {"name", "at": exchanges}
EVERY = 3


def hq_names() -> dict:
    try:
        return json.loads(NAMES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def keep_name(sid: str, name: str, at: int) -> None:
    got = hq_names()
    got[sid] = {"name": name, "at": at}
    try:
        NAMES.write_text(json.dumps(got, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def own_name(lines: list[str]) -> bool:
    """You gave it a name yourself (/rename): HQ never renames it."""
    return any('"custom-title"' in l and json.loads(l).get("customTitle") for l in lines if l.strip())


def exchanges(lines: list[str]) -> tuple[int, str]:
    """How many messages you sent that it answered, and what was said (your words and its, blocks left out), for naming."""
    said, n, asked = [], 0, False
    for line in lines:
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") not in ("user", "assistant") or d.get("isMeta") or d.get("isSidechain"):
            continue
        content = (d.get("message") or {}).get("content")
        texts = [content] if isinstance(content, str) else [c.get("text") or "" for c in content or [] if isinstance(c, dict) and c.get("type") == "text"]
        text = "\n".join(t for t in texts if t.strip() and not t.lstrip().startswith("<"))
        text = re.sub(r"<block>[\s\S]*?</block>|<suggest>[\s\S]*", "", text).strip()
        if not text:
            continue
        if d["type"] == "user":
            asked = True
            said.append("You: " + text[:600])
        else:
            n, asked = n + (1 if asked else 0), False  # its words after yours: one exchange
            said.append("Agent: " + text[:600])
    return n, "\n".join(said)[-12000:]


def rename_due(lines: list[str], sid: str) -> tuple[int, str] | None:
    """(exchanges, what was said) when it's time for a new name: 3 more exchanges since the last one, and no name of yours."""
    n, said = exchanges(lines)
    if n < EVERY or own_name(lines) or n - (hq_names().get(sid) or {}).get("at", 0) < EVERY:
        return None
    return n, said


def clean_name(text: str) -> str | None:
    """The model's answer as a name: its first line, no quotes, Markdown or end period, at most 60 characters."""
    line = next((l for l in str(text or "").splitlines() if l.strip()), "")
    line = re.sub(r"^(name|title)\s*:\s*", "", re.sub(r"[*#`]", "", line).strip(), flags=re.I).strip().strip("\"'“”‘’").rstrip(".").strip()
    if not line or len(line) > 60:
        return None
    return line


NAMING = ("Name this chat in at most 6 words, covering what it has been about, the main subjects first. Plain words, "
          "sentence case, no quotes and no ending period. Answer with the name only.")


def name_chat(said: str) -> str | None:
    """A small fast model (Haiku) names it; no tools, nothing kept. None when it can't."""
    from hq.access import agent_env
    from hq.runner import NO_WINDOW
    workdir = NAMES.parent / "runs"  # outside every domain: no CLAUDE.md, no agent, no hook
    workdir.mkdir(parents=True, exist_ok=True)
    cmd = ["claude", "-p", "--model", "haiku", "--tools", "", "--strict-mcp-config", "--disable-slash-commands",
           "--no-session-persistence", "--output-format", "json", "--system-prompt", NAMING]
    try:
        out = subprocess.run(cmd, input=said, capture_output=True, text=True, encoding="utf-8", timeout=120, cwd=workdir,
                             env=agent_env(None), creationflags=NO_WINDOW)
        res = json.loads(out.stdout)
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    return None if res.get("is_error") else clean_name(res.get("result"))


WINDOW = 200_000  # a chat's room, in tokens: Claude Code's usual; a [1m] model has 1M
MEMORY = ("__look", "__read_chat")  # what it read from HQ's memory (and a recall: run_skill …/recall)


WINDOWS = Path(__file__).resolve().parent.parent / "data" / "context-windows.json"  # model -> its room, as Claude Code reported


def windows() -> dict:
    try:
        return json.loads(WINDOWS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def keep_window(model: str, window: int) -> None:
    got = windows()
    if got.get(model) != window:
        try:
            WINDOWS.write_text(json.dumps(got | {model: window}), encoding="utf-8")
        except OSError:
            pass


def fill(lines: list[str], window: int | None = None) -> dict | None:
    """Context use (12e-8h, owner 2026-11-22): how full the chat is and what fills it, from Claude Code's file. The
    total is exact: the size the agent's last message reported. Its parts are estimates from how long each piece is
    (about 4 characters a token): memory it read, files you added, messages; agent notes are the rest (its notes,
    Claude Code's own and HQ's). None before its first reply. After a compact, only what came after it counts."""
    used, model, parts, memory_ids = None, "", {"memory": 0, "files": 0, "messages": 0}, set()
    for line in lines:
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("isSidechain"):
            continue
        if d.get("type") == "system" and d.get("subtype") == "compact_boundary":
            parts, memory_ids = {"memory": 0, "files": 0, "messages": 0}, set()
            continue
        if d.get("type") not in ("user", "assistant") or d.get("isMeta"):
            continue
        m = d.get("message") or {}
        if d["type"] == "assistant" and m.get("usage"):
            u = m["usage"]
            used = sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"))
            model = str(m.get("model") or model)
        content = m.get("content")
        if isinstance(content, str):
            parts["messages"] += len(content) // 4
            continue
        for c in content or []:
            if not isinstance(c, dict):
                continue
            k = c.get("type")
            if k == "text":
                parts["messages"] += len(c.get("text") or "") // 4
            elif k == "tool_use":
                name = str(c.get("name") or "")
                if name.endswith(MEMORY) or (name.endswith("__run_skill") and str((c.get("input") or {}).get("skill") or "").endswith("recall")):
                    memory_ids.add(c.get("id"))
                parts["messages"] += len(json.dumps(c.get("input") or {})) // 4
            elif k == "tool_result":
                r = c.get("content")
                n = len(r if isinstance(r, str) else json.dumps(r or "")) // 4
                parts["memory" if c.get("tool_use_id") in memory_ids else "messages"] += n
            elif k == "image":
                parts["files"] += 1600  # a photo: about 1.6k tokens, whatever its size
            elif k == "document":
                s = c.get("source") or {}
                parts["files"] += file_size(s) // 4 if s.get("type") == "text" else file_size(s) // 50  # a PDF: about 1.5k a page
    if used is None:
        return None
    total = window or windows().get(model.replace("[1m]", "")) or (1_000_000 if "[1m]" in model else WINDOW)
    if window and model:  # what Claude Code reported, kept for a chat opened again (its file doesn't say)
        keep_window(model.replace("[1m]", ""), window)
    shown = sum(parts.values())
    if shown > used:  # the estimates ran over: scaled down, so the parts never add up to more than it holds
        parts = {k: v * used // shown for k, v in parts.items()}
    parts["notes"] = used - sum(parts.values())
    return {"used": used, "window": total, "pct": min(100, round(used * 100 / total)), **parts}


FULL = 80  # 12e-8i: from here the agent hears how full the chat is, and may offer a new chat


def full_note(path: str | None) -> str:
    """What the hook tells the agent with your message once the chat is about 80% full: it may offer a new chat card
    (owner, 2026-11-22: only ever in the chat, never at the bottom). "" below that, or when the file can't be read."""
    from pathlib import Path
    try:
        got = fill(Path(path).read_text(encoding="utf-8").splitlines()) if path else None
    except OSError:
        return ""
    if not got or got["pct"] < FULL:
        return ""
    return (f"HQ: this chat is {got['pct']}% full. If a new chat would go better from here, end this reply with a newchat "
            "card carrying over what matters; if you offered one already and they stayed, carry on.")


def suggestions(text: str) -> tuple[str, list[str]]:
    """Its words without the suggestion block, and up to 3 suggestions from it."""
    m = SUGGEST.search(text)
    if not m:
        return text, []
    items = [l.strip().lstrip("-*• ").strip() for l in m.group(1).splitlines()]
    return text[:m.start()].rstrip(), [i for i in items if i][:3]


def work_turn(sid: str, who: str, said: str = "", hq: bool = False) -> str:
    """Tell the Work list whose turn it is in this chat (hq/helping.py turn); a chat that isn't an item's: nothing. When
    you write, its copy's HQ starts again if the sweep stopped it (slice 4b): a line for its agent if its port changed."""
    try:
        from hq import helping
        back = helping.catch_back(sid) if who == "you" and not hq else ""  # behind HQ: caught up first (slice 5b); never on HQ's own words (its clash note would come twice)
        helping.turn(sid, who, said)
        return "\n\n".join(x for x in (back, helping.wake(sid) if who == "you" else "") if x)
    except Exception as x:  # only the item's status: the chat goes on
        print(f"work turn: {x}")
        return ""


class Chat:
    def __init__(self, domain: dict, agent: str, sid: str, resume: bool = False, picked: bool = True):
        from hq.access import agent_env, agent_flags, card, card_note, session_tools
        from hq.asks import chat_model
        from hq.parts import load_agents
        from hq.runner import NO_WINDOW
        a = next(a for a in load_agents(domain) if a["name"] == agent)
        c = card(domain, a)
        self.domain, self.agent, self.sid = domain, agent, sid
        self.events: list[dict] = past(domain, agent, sid) if resume else []  # you · agent (its block starts) · text · done
        if self.events and picked:  # 22i: picked up after an idle close or an HQ restart (not after a rewind)
            self.events.append({"t": "picked", "when": time.time()})
        self.finding: dict = {}  # finding steps by id: what they found comes back with their result
        self.calls: dict = {}  # steps still going that Stop can end, by id: (tool, its input, its words) (owner, 2026-11-22)
        self.stopped: set = set()  # steps you stopped: their late result doesn't redraw them
        self.model = ""  # the model writing now, from its stream
        self.gen = uuid.uuid4().hex[:8]  # this opening of it: the page starts over when it changes
        self.cond = threading.Condition()
        self.replying = False  # between your message and the end of its reply
        self.waiting: list[str] = []  # send anytime: your messages it hasn't taken in yet (it may take them mid-reply)
        self.stopping = False  # 22i: you pressed Stop during this reply
        self.last = time.time()  # when something was last said, for the idle close
        cmd = ["claude", "-p", *(["--resume", sid] if resume else ["--agent", agent, "--session-id", sid]),
               "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--include-partial-messages",
               "--replay-user-messages",
               "--append-system-prompt", card_note(c) + "\n\n" + SUGGEST_NOTE + council_note(c) + weather_note(c), *agent_flags(), *session_tools(c)]  # the card here, not the hook: past 10,000 a hook's note is cut to a preview (owner, 2026-11-25)
        model = chat_model(sid) or a.get("model")  # 22i: the model you picked for this chat, else the agent's
        if model:
            cmd += ["--model", str(model)]
        self.proc = subprocess.Popen(cmd, cwd=domain["folder"], env=agent_env(c) | {"HQ_CHAT": "1", "HQ_CARD_IN_PROMPT": "1"}, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, encoding="utf-8", creationflags=NO_WINDOW)
        threading.Thread(target=self.read, daemon=True).start()
        idle_watch()

    def add(self, **event) -> None:
        with self.cond:
            self.events.append(event)
            self.cond.notify_all()

    def send(self, text: str, files: list[dict] | None = None, pair: bool = False, follows: int | None = None) -> None:
        """Your message; files (22g: name, type, data) go inside it, so the agent sees them directly. Sent anytime
        (owner, 2026-10-31): while it's replying, Claude Code takes it in at its next step, or right after its words,
        together with any others, like a terminal session does; one answer, not one per message."""
        files = files or []
        try:  # pick one of two (HQ learns piece 5): what was open is settled, and this reply may get a second version
            from hq import pairs
            marked = text.lstrip().startswith("[")  # HQ's own marked messages (Try again, Teach HQ…)
            pairs.sending(self.sid, sum(e["t"] == "you" for e in self.events) + 1, self.domain["name"], self.agent, follows,
                          draw=pair and not files and not marked and not self.replying)
        except Exception as x:  # it's only for learning: your message always goes
            print(f"pick one of two: {x}")
        self.add(t="you", text=text, when=time.time(), files=[{"name": f["name"], "size": len(f["data"])} for f in files])
        self.waiting.append(text)
        self.replying, self.last = True, time.time()
        note = work_turn(self.sid, "you", hq=text.lstrip().startswith("[HQ]"))  # a Work item's chat: Working again (step 8); its copy woken (slice 4b)
        sent = f"{text}\n\n{note}" if note else text  # the note goes to its agent only, not into what you see
        content = [attach(f) for f in files] + [{"type": "text", "text": sent}] if files else sent
        self.proc.stdin.write(json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n")
        self.proc.stdin.flush()

    def set_model(self, model: str) -> None:
        """The Model dropdown (22i): from your next message on; what was said stays."""
        if self.proc.poll() is None:
            self.proc.stdin.write(json.dumps({"type": "control_request", "request_id": uuid.uuid4().hex,
                                              "request": {"subtype": "set_model", "model": model}}) + "\n")
            self.proc.stdin.flush()

    def stop(self) -> None:
        """Stop (22i): Claude Code stops this reply and keeps what it did so far; if it doesn't within 5 s, its process
        ends and your next message picks the chat up again."""
        if not self.replying or self.stopping:
            return
        self.stopping = True
        self.add(t="stopped", when=time.time())
        try:
            self.proc.stdin.write(json.dumps({"type": "control_request", "request_id": uuid.uuid4().hex,
                                              "request": {"subtype": "interrupt"}}) + "\n")
            self.proc.stdin.flush()
        except OSError:
            pass
        for _ in range(50):
            if not self.replying:
                return
            time.sleep(0.1)
        self.proc.kill()

    def stop_step(self, sid: str, text: str = "") -> None:
        """Stop on a step that's still going (owner, 2026-11-22): what it started (an ask, a skill run) ends now, and the
        step says Stopped by you. A step whose work already ended (an HQ restart cut it off) just stops spinning."""
        name, inp, said = self.calls.pop(sid, (None, {}, text))
        if name:
            stop_call(name, inp, self.domain["name"], self.sid)
        self.stopped.add(sid)
        self.add(t="stepend", id=sid, how="stopped", icon="cancel", text="Stopped by you · " + said if said else "Stopped by you")

    def stop_steps(self) -> None:
        """Stop at the bottom: every step still going ends too, not only the agent's own reply."""
        for sid in list(self.calls):
            self.stop_step(sid)

    def close(self) -> None:
        """Its process ends; what was said stays in Claude Code's file."""
        if self.proc.poll() is None:
            self.proc.stdin.close()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()

    def read(self) -> None:
        """Claude Code's stream, turned into the page's events: its words as they come, each in a block; each thing it
        does (22d) its own block, spinning until its result comes back (step, then stepend)."""
        writing, said, last = False, False, ""  # in a block of its words · said anything this reply · its last words
        for line in self.proc.stdout:
            try:
                o = json.loads(line)
            except ValueError:
                continue
            content = (o.get("message") or {}).get("content")
            if o.get("type") == "stream_event":
                e = o.get("event") or {}
                delta = e.get("delta") or {}
                if e.get("type") == "message_start":
                    self.model = model_name((e.get("message") or {}).get("model")) or self.model
                if e.get("type") == "content_block_delta" and delta.get("type") == "text_delta":
                    if not writing:
                        self.add(t="agent", who=self.agent, model=self.model, when=time.time())
                        writing = said = True
                        last = ""
                    last += delta.get("text", "")
                    self.add(t="text", text=delta.get("text", ""))
                elif e.get("type") == "content_block_start" and writing and (e.get("content_block") or {}).get("type") == "text":
                    self.add(t="text", text="\n\n")
            elif o.get("type") == "assistant" and isinstance(content, list):
                for c in content:
                    s = c.get("type") == "tool_use" and step(c, self.domain["folder"])
                    if s:
                        writing = False  # its words after this start a new block
                        if s.get("find"):
                            self.finding[c.get("id")] = s
                        if stoppable(c.get("name")):
                            self.calls[c.get("id")] = (c.get("name"), c.get("input") or {}, s.get("text", ""))
                            s = s | {"stop": True}
                        self.add(t="step", id=c.get("id"), when=time.time(), **s)
            elif o.get("type") == "user":  # a step's result, or your message as Claude Code takes it in (send anytime)
                heard = content if isinstance(content, str) else "\n".join(c.get("text") or "" for c in content or [] if c.get("type") == "text")
                self.waiting = [w for w in self.waiting if w not in heard]
                for c in content if isinstance(content, list) else []:
                    if c.get("type") == "tool_result":
                        self.calls.pop(c.get("tool_use_id"), None)
                        if c.get("tool_use_id") in self.stopped:
                            continue  # you stopped it: it stays Stopped by you
                        found = found_tree(self.finding.get(c.get("tool_use_id")) or {}, c, self.domain["folder"])
                        self.add(t="stepend", id=c.get("tool_use_id"), **outcome(c), **found)
            elif o.get("type") == "result":
                if self.waiting and not self.stopping:  # a message came after its words: it answers that next, still replying
                    if not said and not o.get("is_error") and o.get("result"):
                        self.add(t="agent", who=self.agent, model=self.model, when=time.time())
                        self.add(t="text", text=o["result"])
                    writing, said, last = False, False, ""
                    continue
                if self.stopping:  # you stopped it: no error, no suggestions
                    writing = said = False
                elif o.get("is_error") or (not said and o.get("subtype") != "success"):
                    self.add(t="step", id=None, when=time.time(), icon="error", how="wrong",
                             text="Something went wrong: " + str(o.get("result") or o.get("subtype") or "no reply"))
                elif not said and o.get("result"):
                    self.add(t="agent", who=self.agent, model=self.model, when=time.time())
                    self.add(t="text", text=o["result"])
                    last = o["result"]
                items = suggestions(last)[1] if writing or not said else []  # only when its words came last
                if items:
                    self.add(t="suggest", items=items)
                writing, said, last, self.replying, self.stopping, self.last = False, False, "", False, False, time.time()
                self.waiting = []
                self.add(t="done", when=time.time())  # the chat page's "Worked 42s"
                work_turn(self.sid, "agent", str(o.get("result") or ""))  # a Work item's chat: it Needs you now, with its try steps (step 8)
                if not o.get("is_error"):
                    threading.Thread(target=self.second, daemon=True).start()
                self.add_fill(next((m.get("contextWindow") for m in (o.get("modelUsage") or {}).values() if isinstance(m, dict)), None))
        self.replying = self.stopping = False
        self.waiting = []
        self.add(t="ended")

    def add_fill(self, window: int | None = None) -> None:
        """Context use (12e-8h) after each reply, read from Claude Code's file; nothing if it can't be read."""
        from hq.sessions import find_session
        f = find_session(self.domain["folder"], self.sid)
        try:
            got = fill(f.read_text(encoding="utf-8").splitlines(), window) if f else None
        except OSError:
            got = None
        if got:
            self.add(t="fill", **got)
        if f:
            threading.Thread(target=self.rename, args=(f,), daemon=True).start()

    def second(self) -> None:
        """Pick one of two (HQ learns piece 5): the reply's second version, when it was drawn and qualifies."""
        from hq import pairs
        from hq.asks import chat_model
        from hq.parts import load_agents
        with self.cond:
            events = list(self.events)
        turn = sum(e["t"] == "you" for e in events)
        if not pairs.drawn(self.sid, turn):
            return
        model = chat_model(self.sid) or next((a.get("model") or "" for a in load_agents(self.domain) if a["name"] == self.agent), "")
        if pairs.second(self.sid, turn, events, str(model)):
            self.add(t="pair", turn=turn, **pairs.of_chat(self.sid).get(turn, {}))

    def rename(self, f) -> None:
        """12e-8j: every 3 exchanges, a new name from what was said, unless you named it yourself."""
        try:
            lines = f.read_text(encoding="utf-8").splitlines()
        except OSError:
            return
        got = rename_due(lines, self.sid)
        if not got:
            return
        n, said = got
        name = name_chat(said)
        if name:
            keep_name(self.sid, name, n)
            self.add(t="title", name=name, at=n)

    def since(self, n: int, wait: float) -> list[dict]:
        """The events after the first n; waits up to `wait` seconds for one if there are none yet."""
        with self.cond:
            if len(self.events) <= n:
                self.cond.wait(wait)
            return self.events[n:]


def past(domain: dict, agent: str, sid: str) -> list[dict]:
    """What was said in the session so far (22c), read from Claude Code's file: your messages, the agent's words and
    what it did (22d), as the page's events. Claude Code's own notes are left out."""
    from hq.sessions import find_session
    f = find_session(domain["folder"], sid)
    if f is None:
        return []
    try:
        lines = f.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    return past_events(lines, domain, agent)


def past_events(lines: list[str], domain: dict, agent: str) -> list[dict]:
    """past(), from the file's lines."""
    from datetime import datetime
    events, in_reply, writing, steps, last, sug = [], False, False, {}, 0, []
    for line in lines:
        try:
            d = json.loads(line)
        except ValueError:
            continue
        try:
            when = datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).timestamp()
        except (KeyError, ValueError):
            when = 0
        if d.get("type") == "assistant" and when:
            last = when  # 12e-3: the reply's time sits on its Worked line, so a chat opened again needs it too
        if d.get("type") == "system" and isinstance(d.get("hqRewind"), dict):  # 12e-8k: what came before is version 1
            if in_reply:
                events.append({"t": "done", "when": last})
            events.append({"t": "rewind", **{k: v for k, v in d["hqRewind"].items() if k in ("before", "after")}, "when": when})
            in_reply = writing = False
            continue
        a = d.get("attachment") or {}
        if d.get("type") == "attachment" and a.get("type") == "queued_command" and not d.get("isSidechain"):
            # send anytime: a message it took in mid-reply is kept as a note, not a user line
            prompt = a.get("prompt")
            text = prompt if isinstance(prompt, str) else "\n\n".join(c.get("text") or "" for c in prompt or [] if c.get("type") == "text")
            if text.strip():
                events.append({"t": "you", "text": text, "when": when, "files": []})
                writing = False
            continue
        if d.get("type") not in ("user", "assistant") or d.get("isMeta") or d.get("isSidechain"):
            continue
        content = (d.get("message") or {}).get("content")
        for c in content if isinstance(content, list) else []:  # what it did: a block, its result filled in (no spin)
            s = c.get("type") == "tool_use" and d["type"] == "assistant" and step(c, domain["folder"])
            if s:
                steps[c.get("id")] = {"t": "step", "id": c.get("id"), "when": when, **s, "how": "ok"}
                events.append(steps[c["id"]])
                in_reply, writing = True, False
            elif c.get("type") == "tool_result" and c.get("tool_use_id") in steps:
                st = steps[c["tool_use_id"]]
                st.update(outcome(c) | found_tree(st, c, domain["folder"]))
        texts = [content] if isinstance(content, str) else [c.get("text") or "" for c in content or [] if c.get("type") == "text"]
        texts = [t for t in texts  # not <command-name>, <system-reminder>…; its <chart> stays (22f)
                 if not t.lstrip().startswith("<") or t.lstrip().startswith(("<chart>", "<suggest>"))]
        if d["type"] == "assistant" and texts:  # its suggested replies, kept for the last reply (owner, 2026-12-01)
            sug = [i for t in texts for i in suggestions(t)[1]][:3]
        texts = [suggestions(t)[0] for t in texts]
        texts = [t for t in texts if t.strip()]
        if not texts:
            continue
        if d["type"] == "user":
            sug = []
            if in_reply:
                events.append({"t": "done", "when": last})
            if texts[0].startswith("[Request interrupted by user"):  # Claude Code's note for Stop (22i)
                events.append({"t": "stopped", "when": when})
                in_reply = writing = False
                continue
            files = [{"name": c.get("title") or ("photo" if c["type"] == "image" else "file"), "size": file_size(c.get("source") or {})}
                     for c in content if isinstance(c, dict) and c.get("type") in ("image", "document")] if isinstance(content, list) else []
            events.append({"t": "you", "text": "\n\n".join(texts), "when": when, "files": files})
            in_reply = writing = False
        else:
            if not writing:
                events.append({"t": "agent", "who": agent, "model": model_name((d.get("message") or {}).get("model")), "when": when})
            else:
                events.append({"t": "text", "text": "\n\n"})
            events.append({"t": "text", "text": "\n\n".join(texts)})
            in_reply = writing = True
    if in_reply:
        if sug:  # the last reply's suggested replies, as a live chat shows them (owner, 2026-12-01: *I do not see the
            events.append({"t": "suggest", "items": sug})  # suggested next messages on the desktop but I do on the phone*)
        events.append({"t": "done", "when": last})
    got = fill(lines)  # 12e-8h: how full it is, also in a chat opened again
    if got:
        events.append({"t": "fill", **got})
    return events


# Rewind (12e-8k, owner 2026-11-22, drawn in chat): ✎ on an earlier message of yours goes back to it. Claude Code's file
# is a chain (each line names the one before it, parentUuid), and a resumed chat goes on from the line its last
# "last-prompt" names. So HQ adds a line of its own that follows the line before your message, and names it there:
# the agent then knows only what came before your message, and the rest stays in the file, drawn as version 1. A
# message you send while an older version shows goes on from the end of that version the same way.
def user_text(d: dict) -> str | None:
    """A file line as one of your messages, the words as past() draws them; None for anything else."""
    if d.get("isSidechain") or d.get("isMeta"):
        return None
    a = d.get("attachment") or {}
    if d.get("type") == "attachment" and a.get("type") == "queued_command":
        p = a.get("prompt")
        text = p if isinstance(p, str) else "\n\n".join(c.get("text") or "" for c in p or [] if c.get("type") == "text")
        return text if text.strip() else None
    if d.get("type") != "user":
        return None
    content = (d.get("message") or {}).get("content")
    texts = [content] if isinstance(content, str) else [c.get("text") or "" for c in content or [] if c.get("type") == "text"]
    texts = [suggestions(t)[0] for t in texts if not t.lstrip().startswith("<") or t.lstrip().startswith(("<chart>", "<suggest>"))]
    texts = [t for t in texts if t.strip()]
    if not texts or texts[0].startswith("[Request interrupted by user"):
        return None
    return "\n\n".join(texts)


def rewind_file(path, before: int | None = None, after: int | None = None) -> bool:
    """Your messages are counted as the chat page draws them (1, 2, 3…). before=N: the agent goes back to before your
    message N (✎); after=N: it goes on from the end of message N's answer (your message while an older version shows).
    False, and the file as it was, when there's no such message."""
    from datetime import datetime, timezone
    from pathlib import Path
    path = Path(path)
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    mine = [d for d in rows if user_text(d) is not None and d.get("uuid")]
    n = before if before is not None else after
    if n is None or not 1 <= n <= len(mine):
        return False
    at = mine[n - 1]
    if before is not None:
        parent = at.get("parentUuid")
    else:  # its answer's end: the last line that came from it, not going past your next message or a rewind
        kids: dict = {}
        for i, d in enumerate(rows):
            if d.get("uuid") and d.get("parentUuid") and not d.get("isSidechain"):
                kids.setdefault(d["parentUuid"], []).append((i, d))
        last, todo = (rows.index(at), at), [at["uuid"]]
        while todo:
            for i, d in kids.get(todo.pop(), []):
                if user_text(d) is not None or "hqRewind" in d:
                    continue
                todo.append(d["uuid"])
                if d.get("type") in ("user", "assistant", "attachment", "system") and i > last[0]:
                    last = (i, d)
        parent = last[1]["uuid"]
    mark = {k: at[k] for k in ("userType", "cwd", "sessionId", "version", "gitBranch") if k in at}
    mark |= {"parentUuid": parent, "isSidechain": False, "type": "system", "subtype": "informational",
             "content": "HQ rewound the chat here", "level": "info", "isMeta": True, "uuid": str(uuid.uuid4()),
             "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
             "hqRewind": {"before": before} if before is not None else {"after": after}}
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(mark) + "\n")
        f.write(json.dumps({"type": "last-prompt", "lastPrompt": "", "leafUuid": mark["uuid"], "sessionId": mark.get("sessionId")}) + "\n")
    return True


def rewind_chat(domain: dict, agent: str, sid: str, message: str, files: list[dict] | None = None,
                before: int | None = None, after: int | None = None) -> str:
    """Rewind and send your words: "ok", "busy" while it replies, "gone" when that message isn't there."""
    from hq.sessions import session_file, session_here
    chat = CHATS.get(sid)
    if chat is not None and chat.replying:
        return "busy"
    close_chat(sid)  # only one writer: its process ends first
    if not session_here(domain["folder"], sid) or not rewind_file(session_file(domain["folder"], sid), before, after):
        return "gone"
    chat = CHATS[sid] = Chat(domain, agent, sid, resume=True, picked=False)
    chat.send(message, files, follows=before - 1 if before is not None else after)
    return "ok"


HIDDEN = {"ToolSearch"}  # Claude Code's own housekeeping: nothing you'd want to see


def where_is(folder: str) -> tuple[list[dict], list[dict], dict | None]:
    """The groups, the domains, and the domain whose folder this is."""
    from pathlib import Path
    from hq.domains import load_domains, load_groups
    domains = load_domains()
    here = next((d for d in domains if Path(d["folder"]).resolve() == Path(folder).resolve()), None)
    return load_groups(domains), domains, here


def finding_step(inp: dict, folder: str) -> dict:
    """A look call (step 2c), in plain words: the groups, a group, a domain's sections, or a search everywhere (look
    with words, owner 2026-11-13: it says where lines are, never the lines)."""
    groups, domains, _ = where_is(folder)
    g, d, w = str(inp.get("group") or ""), str(inp.get("domain") or ""), " ".join(str(inp.get("words") or "").split())
    if w:
        return {"icon": "search", "text": f"Searched everywhere for “{w}”", "find": True, "locate": True}
    if d:
        title = next((x["title"] for x in domains if x["name"] == d), d)
        return {"icon": "category", "text": f"Looked at {title}'s sections", "find": True}
    if g:
        from hq.domains import path_title
        title = next((path_title(x) for x in groups if x["name"] == g.lower() or x["title"].lower() == g.lower()), g)
        return {"icon": "category", "text": f"Looked in {title}", "find": True}
    return {"icon": "category", "text": "Looked at the groups", "find": True}


def node(name: str, groups: list, domains: list, section: str, n: int) -> dict:
    """One place in a finding step's list: its groups from the top, the domain, the section, how many lines."""
    d = next((x for x in domains if x["name"] == name), None)
    g = next((x for x in groups if d and d in x["domains"]), None)
    return {"path": list(g["path"]) if g else [], "domain": d["title"] if d else name, "section": section, "n": n}


def found_tree(st: dict, result: dict, folder: str) -> dict:
    """Where a finding step found its lines (owner, 2026-11-13), as a list the chat draws group › domain › section:
    a search everywhere from the places it gave; a recall from the lines it read. {} for a look at the cards."""
    if not (st.get("locate") or st.get("recall")):
        return {}
    content = result.get("content")
    said = content if isinstance(content, str) else "\n".join(c.get("text") or "" for c in content or [] if isinstance(c, dict))
    if result.get("is_error"):
        return {}
    groups, domains, here = where_is(folder)
    if st.get("locate"):
        return {"tree": [node(m.group(1), groups, domains, "" if m.group(2) == "(no section)" else m.group(2), int(m.group(3)))
                         for m in re.finditer(r"^- .*? \(([\w-]+)\) › (.+?) · (\d+) lines?", said, re.M)]}
    if not said.startswith("Done ("):
        return {}
    own = st.get("recall") or (here or {}).get("name") or ""
    counts: dict = {}
    for m in re.finditer(r"^- (?:([\w-]+) )?#\d+ ", said.split("## Found", 1)[-1] if "## Found" in said else "", re.M):
        counts[m.group(1) or own] = counts.get(m.group(1) or own, 0) + 1
    if not counts:
        return {"tree": [node(own, groups, domains, st.get("section") or "", 0)]}
    tree = [node(k, groups, domains, (st.get("section") or "") if k == own else "", n) for k, n in sorted(counts.items(), key=lambda x: -x[1])]
    if set(counts) - {own}:  # before 2026-11-13 a plain recall also read every domain: say so
        return {"tree": tree, "text": f"Searched everywhere for “{st.get('words') or '…'}”", "icon": "search"}
    return {"tree": tree}


def recall_step(ref: str, inp: dict, folder: str) -> dict:
    """A recall: it read one domain (one section, or all of them): Read Work › Jobs › Tinker › pay."""
    from hq.domains import path_title
    groups, domains, here = where_is(folder)
    dom_name = ref.rpartition("/")[0] or (here or {}).get("name") or ""
    d = next((x for x in domains if x["name"] == dom_name), None)
    g = next((x for x in groups if d and d in x["domains"]), None)
    subject = str((inp.get("inputs") or {}).get("subject") or "")
    names = [*(g["path"] if g else []), d["title"] if d else dom_name]
    if len(names) > 1 and names[-1] == names[-2]:  # General › General: the group and its one domain share a name
        names.pop()
    where = " › ".join([*names, subject or "every section"])
    return {"icon": "menu_book", "text": f"Read {where}", "find": True, "recall": dom_name, "section": subject,
            "words": " ".join(str((inp.get("inputs") or {}).get("words") or "").split())}


def stoppable(name) -> bool:
    """Steps that start work of their own, which Stop can end: an ask to another agent, a skill run."""
    return str(name or "").endswith(("__ask_agent", "__run_skill"))


def stop_call(name: str, inp: dict, home: str, session: str) -> bool:
    """End what a step started: the asked agent, or the skill run. False if it isn't going any more."""
    if name.endswith("__ask_agent"):
        from hq.asks import stop_ask
        dom, _, agent = str(inp.get("agent") or "").rpartition("/")
        return stop_ask(session, dom or home, agent, str(inp.get("question") or "").strip())
    if name.endswith("__run_skill"):
        from hq.live import stop_from_chat
        dom, _, skill = str(inp.get("skill") or "").rpartition("/")
        return stop_from_chat(session, dom or home, skill)
    return False


def step(call: dict, folder: str) -> dict | None:
    """A tool call in plain words (22d), with its icon; never a raw tool name. None: not shown."""
    from pathlib import Path
    name, inp = call.get("name") or "", call.get("input") or {}

    def where(p) -> str:  # a path as you'd say it: from the domain's folder, else its last two parts
        if not p:
            return "its folder"
        p = Path(str(p))
        try:
            return p.resolve().relative_to(Path(folder).resolve()).as_posix() or "its folder"
        except (ValueError, OSError):
            return "/".join(p.parts[-2:])

    short = lambda t, n=80: (t := " ".join(str(t).split()))[:n] + ("…" if len(t) > n else "")
    if name in HIDDEN:
        return None
    if name == "Read":
        return {"icon": "description", "text": f"Read {where(inp.get('file_path'))}"}
    if name == "Grep":
        return {"icon": "search", "text": f"Searched {where(inp.get('path'))} for “{short(inp.get('pattern', ''), 40)}”"}
    if name == "Glob":
        return {"icon": "search", "text": f"Looked for {short(inp.get('pattern', ''), 40)} in {where(inp.get('path'))}"}
    if name in ("Write", "Edit", "MultiEdit", "NotebookEdit"):  # 22g: in the domain's folder, the step opens the file
        p = inp.get("file_path") or inp.get("notebook_path")
        made = {"icon": "edit_document", "text": f"Wrote {where(p)}"} if name == "Write" else {"icon": "edit", "text": f"Changed {where(p)}"}
        try:
            return made | {"file": Path(str(p)).resolve().relative_to(Path(folder).resolve()).as_posix()}
        except (ValueError, OSError, TypeError):
            return made
    if name.endswith("__look"):  # step 2c: finding top-down; it joins the turn's one Found in chip
        return finding_step(inp, folder)
    if name.endswith("__offer_save"):  # step 2d: the Save tray, drawn once HQ has kept the offer
        n = len(inp.get("items") or [])
        return {"icon": "bookmark", "text": f"Offered to save {n} thing" + ("" if n == 1 else "s")}
    if name.endswith("__offer_new"):  # step 2e: a card to make a new group, domain or section
        return {"icon": "create_new_folder", "text": f"Proposed a new {inp.get('type') or 'place'}: {inp.get('name') or ''}"}
    if name.endswith("__run_skill"):
        ref = str(inp.get("skill") or "")
        if ref.rpartition("/")[2] == "recall":  # a recall reads a place: group › domain › section, and what it found there
            return recall_step(ref, inp, folder)
        return {"icon": "play_arrow", "text": f"Ran {ref or 'a skill'}"}
    if name.endswith("__ask_agent"):
        return {"icon": "forward_to_inbox", "text": f"Asked {inp.get('agent', 'an agent')}: {short(inp.get('question', ''))}"}
    if name.endswith("__read_chat"):  # owner, 2026-11-18: another chat, after your Yes on its card
        return {"icon": "forum", "text": f"Searched your chats for {short(inp.get('find', ''), 60)}" if inp.get("find")
                else f"Read the chat {short(inp.get('chat', ''), 60)}" if inp.get("chat") else "Looked at your chats' names"}
    if name.endswith("__start_workflow"):
        return {"icon": "account_tree", "text": f"Started {inp.get('workflow', 'a workflow')}"}
    if name == "WebSearch":
        return {"icon": "travel_explore", "text": f"Searched the web for “{short(inp.get('query', ''), 60)}”"}
    if name == "WebFetch":
        from urllib.parse import urlparse
        return {"icon": "public", "text": f"Read a page on {urlparse(str(inp.get('url', ''))).netloc or 'the web'}"}
    if name in ("Bash", "PowerShell"):
        return {"icon": "terminal", "text": f"Ran a command: {short(inp.get('description') or inp.get('command', ''), 60)}"}
    if name == "AskUserQuestion":
        q = next(iter(inp.get("questions") or []), {})
        return {"icon": "help", "text": f"Asked you: {short(q.get('question', ''))}"}
    if name == "TodoWrite":
        return {"icon": "checklist", "text": "Made a list of its steps"}
    if name in ("Skill", "Agent", "Task"):
        return {"icon": "build", "text": f"Tried Claude Code's own {name} tool"}
    if name.startswith("mcp__"):
        _, server, tool = name.split("__", 2) if name.count("__") >= 2 else ("", name, "")
        return {"icon": "extension", "text": f"Used {server}: {tool.replace('_', ' ')}"}
    return {"icon": "build", "text": f"Used {name}"}


def outcome(result: dict) -> dict:
    """How a step ended (22d): ok, refused (red, HQ's reason), wrong (red, what Claude Code said) or warn (amber: held
    back, or waiting for your OK in Ready for you)."""
    content = result.get("content")
    said = content if isinstance(content, str) else "\n".join(c.get("text") or "" for c in content or [] if isinstance(c, dict))
    said = said.strip()
    first = " ".join(said.split("\n\n")[0].split())
    gate = re.search(r"OK at first-ask \(run #(\d+)|waits at first-ask \(run #(\d+)", first)
    if gate:  # 22h: the chat shows its Yes/No card
        return {"how": "warn", "icon": "help", "text": "Needs your OK", "gate": int(gate.group(1) or gate.group(2))}
    made = re.search(r"file block in this chat \(made #(\d+)\)", first)
    if made:  # 3d: the file it made, as a block with Preview and Download
        return {"how": "ok", "icon": "draft", "text": "Made a file", "made": int(made.group(1))}
    term = re.findall(r"(?i)(?:terminal|job) card #(\d+)", said)
    if term:  # terminal (3c, owner 2026-11-26): a command or a write waits for your Run it on its card (3c-2: each one); a job, your Yes (2026-12-07)
        ids = list(dict.fromkeys(int(t) for t in term))
        job = bool(re.search(r"(?i)job card #", said))
        return {"how": "warn", "icon": "task_alt" if job else "terminal", "text": "Needs your yes" if job else "Needs your Run it", "terminal": ids[0], "terminals": ids}
    paused = re.search(r"paused at its limit \(run #(\d+)\)", first)
    if paused:  # owner, 2026-11-13: an ask at its token limit is a Keep going / Stop card
        return {"how": "warn", "icon": "pause", "text": "Paused at its limit", "budget": int(paused.group(1))}
    small = re.search(r"Waiting for the person's OK at small-change \(run #(\d+)", first)
    if small:  # owner, 2026-11-15: builder's small change is a card in the chat, OK'd there
        return {"how": "warn", "icon": "approval", "text": "Waiting for your OK below", "change": int(small.group(1))}
    started = re.match(r"Started run #(\d+) \(", first)
    if started and not result.get("is_error"):  # a part-rollout run gets the same card when it's ready for review
        return {"how": "ok", "change": int(started.group(1))}
    sent = re.search(r"its changes? (?:is a card|are cards) in this chat \(runs? (#\d+(?:, #\d+)*)\)", first)
    if sent and not result.get("is_error"):  # 12c-7: advisor sent it to builder; its change cards show here, one each (owner, 2026-11-24)
        run = re.search(r"\(run #(\d+), in ([\w-]+)'s History\)", first)
        each = [int(x) for x in re.findall(r"#(\d+)", sent.group(1))]
        return {"how": "ok", "change": each[-1], "changes": each, **({"run": int(run.group(1)), "domain": run.group(2)} if run else {})}
    offer = re.search(r"(?:Save tray|card to make it|the strip and the card) \(offer ([0-9a-f]{8})\)", first)  # the last: 1a's first words, 11-25
    if offer and not result.get("is_error"):  # step 2d/2e: the chat draws its Save tray (or a card to make it) here
        return {"how": "ok", "offer": offer.group(1)}
    if "Ready for you" in first and ("Waiting for the person's OK" in first or "needs the person's OK" in first):
        return {"how": "warn", "icon": "warning", "text": "Waiting for your OK in Ready for you"}
    if "HQ: first ask this session" in first:  # the hook's note to the agent: it asks you first (the Yes/No card is 22h)
        return {"how": "warn", "icon": "warning", "text": "Asking another agent needs your OK first"}
    if re.match(r"(?:HQ: )?[^.:]{0,60}\bheld back\b", first):  # HQ's own note at the start only (owner, 2026-11-26: a file advisor
        return {"how": "warn", "icon": "warning", "text": "Answer held back: " + first.split(": ", 1)[-1][:200]}  # read said "held back" mid-text: a 7,000px yellow block)
    if first.startswith("Not yet: a Reads folder"):  # Teach HQ: the domain card waits for your Start (owner, 2026-11-25)
        return {"how": "ok", "text": "Teach HQ asks you first"}
    if first.startswith("Not now: in Teach HQ the home"):  # 2b: the home is proposed at Save, after the research
        return {"how": "ok", "text": "The home comes at Save"}
    if not result.get("is_error"):
        run = re.search(r"\(run #(\d+), in ([\w-]+)'s History\)", first)  # a skill's run or an ask's: its step opens it (22f)
        return {"how": "ok", **({"run": int(run.group(1)), "domain": run.group(2)} if run else {})}
    for mark in ("HQ refused the run: ", "HQ refused the ask: ", "HQ refused: ", "HQ: "):
        if mark in first:
            return {"how": "refused", "icon": "block", "text": first.split(mark, 1)[1]}
    return {"how": "wrong", "icon": "error", "text": "Something went wrong: " + (first[:200] or "no answer")}


def close_chat(sid: str) -> None:
    """Its process ends (e.g. before the session opens in a terminal, so only one of them writes it)."""
    chat = CHATS.pop(sid, None)
    if chat is not None:
        chat.close()


_watching = threading.Lock()


def idle_watch() -> None:
    """22i: once a minute, a chat with nothing said for IDLE closes; its page stays, and your next message opens it again."""
    if not _watching.acquire(blocking=False):
        return  # already watching

    def watch():
        while True:
            time.sleep(60)
            for chat in list(CHATS.values()):
                if not chat.replying and chat.proc.poll() is None and time.time() - chat.last > IDLE:
                    chat.close()
    threading.Thread(target=watch, daemon=True).start()


def open_chat(domain: dict, agent: str, sid: str) -> Chat:
    """The session's open chat; one that isn't open (HQ restarted) resumes it, or, if nothing was said yet, starts it
    again under the same ID."""
    from hq.sessions import session_here
    from hq.asks import chat_mode, set_chat_mode
    if chat_mode(sid) is None:  # a terminal session (or one from before 22h) now talked to in HQ: its card from here on
        set_chat_mode(sid, "once")
    chat = CHATS.get(sid)
    if chat is None or chat.proc.poll() is not None:
        chat = CHATS[sid] = Chat(domain, agent, sid, resume=session_here(domain["folder"], sid))
    return chat


def start_chat(domain: dict, agent: str, first: str | None = None, started_by: str = "human", title: str | None = None, pair: bool = False, files: list[dict] | None = None) -> int:
    """New session in HQ's chat page, recorded like a terminal one; your first message sent at once. Its record's ID.
    A schedule starts one too (12c-5): Started by schedule, its `ask` the first message, its `name` the title."""
    from hq.asks import set_chat_mode
    sid = str(uuid.uuid4())
    set_chat_mode(sid, "once")  # 22h: asking other agents, Ask me once until you pick another
    now = time.time()
    rid = write_run(domain=domain["name"], kind="session", what=agent, title=title or f"Session with {agent}", started_by=started_by,
                    input={"session": sid}, did=[], outcome="started", state="done", started=now, ended=now)
    chat = CHATS[sid] = Chat(domain, agent, sid)
    if first:
        chat.send(first, files, pair=pair)  # files: e.g. what came with a Work item (owner, 2026-12-11)
    return rid
