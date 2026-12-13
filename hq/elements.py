"""Every element's plain name (HQ learns piece 2, owner 2026-12-03: *every element that is interactable … everything we
have made and will get made needs to be tracked*). The page's listener (static/track.js) says what it saw as a few
candidates, most exact first; the first one named here is the element's name. Only names from here are ever kept, so a
chat's title, a person or anything typed never is. A new button, form or field goes in here: T182 fails until it does."""
import re

from hq.stats import page_name

TRACK = {"map-node": "A box on the map", "edit-cancel": "Edit your message: cancel", "edit-send": "Edit your message: send", "again": "Try again: how", "thumb-up": "Thumbs up", "thumb-down": "Thumbs down",
         "thumb-pick": "Thumbs down: what was wrong", "thumb-why": "Thumb: why", "thumb-send": "Thumb: send why", "thumb-close": "Thumb: close why", "pair-open": "Two versions", "pair-pick": "Two versions: pick one", "pair-undo": "Two versions: undo",
         "pair-why": "Two versions: why", "pair-send": "Two versions: send why",
         "big-archive": "Archive a big goal", "card-move": "Move a card", "card-drop": "Drop a card", "card-carry": "Carry a card over", "test-hq-open": "Test HQ: open your HQ"}  # data-track, for what nothing else tells apart

FN = {  # the function it calls
    "brAdd": "Add to the day's list", "brBring": "Bring over a to-do", "brDrop": "Take off the list", "brLetGo": "Let go of a to-do",
    "brTick": "Tick a to-do", "dyAdd": "Add to the board", "dyAddOpen": "Open Add", "dyDay": "Pick a day", "dyDone": "Done planning",
    "dyFocus": "Save the sprint's focus", "dyTake": "A fresh take", "dyTakeSay": "Send to advisor", "dyTodo": "Pick a step's to-do",
    "dyWx": "Pick a weather day", "hqArchivePick": "Archive: choose", "hqArchiveSubmit": "Archive: submit", "hqArchiveTo": "Archive: where to",
    "hqBack": "Back", "hqBalanceInto": "Balance: where to", "hqBalancePick": "Balance: choose", "hqBalanceSubmit": "Balance: submit",
    "hqBarFold": "Fold the button bar", "hqBringBack": "Bring a domain back", "hqChatButton": "Send or stop", "hqBucket": "Open a budget bucket", "hqChatAdd": "Add a file to the chat",
    "hqChatMic": "Microphone", "hqAddMenu": "Add work: + menu", "hqAddPick": "Add work: add a photo or file", "hqAddMic": "Add work: microphone", "hqAddWork": "Add work", "hqAddFiles": "Add work: drop a file", "hqAddPaste": "Add work: paste a screenshot", "hqAddErr": "Add work: type", "hqChatMode": "Permissions", "hqChatModel": "Model", "hqChatSay": "Send a message",
    "hqChatStop": "Stop", "hqChatTerminal": "Open in a terminal", "hqChatTune": "Chat settings", "hqDropAdd": "Add to Drop",
    "hqDropAgent": "Send a Drop to an agent", "hqDropClear": "Clear a Drop", "hqDropCopy": "Copy a Drop", "hqDropFiles": "Drag files into Drop",
    "hqDropPick": "Pick files for Drop", "hqDropTurn": "Older or newer Drops", "hqFillOpen": "How full the chat is", "hqFilter": "Open the filter",
    "hqFold": "Open or close", "hqHist": "Search history", "hqInvMonth": "Pick an investment month", "hqMore": "More inputs",
    "hqPage": "Turn the page", "hqPick": "Pick a filter", "hqReset": "Reset the filter", "hqReviewAgain": "Review: again",
    "hqReviewAll": "Review: all", "hqReviewAutoGo": "Review auto: go", "hqReviewChoose": "Review: choose", "hqReviewPick": "Review: pick",
    "hqReviewShow": "Review: show", "hqReviewSubmit": "Review: submit", "hqReviewTalk": "Review: talk", "hqReviewUndo": "Review: undo",
    "hqReviewWhy": "Review: why", "hqRunning": "Run or send the form", "hqSide": "Open or close the menu", "hqSideAll": "Show more or less",
    "hqSprint": "Another sprint's budget", "hqStat": "Pick a tab", "hqStatFind": "Search the elements", "hqStatAll": "Show more rows",
    "hqStay": "A page's button", "hqSubFold": "Open or close a group", "hqTalkGrow": "Type a message",
    "hqTalkKey": "Type a message", "hqTalkMenu": "Pick an agent: open", "hqTalkPick": "Pick an agent", "hqTalkSend": "Send a message",
    "hqTestsFilter": "Filter the tests", "hqTestsOk": "OK the tests", "plBig": "Open a big goal", "plBigClose": "Close a big goal",
    "plBigOk": "Save a big goal", "plBigT": "Pick a big goal", "plClose": "Close the card", "plFocus": "Edit the focus", "plLimit": "Edit the end date",
    "plName": "Edit the name", "plOpen": "Open a card", "plSave": "Save a card", "plSecs": "Pick a domain", "plSkip": "Skip a suggestion",
    "plSuggest": "Suggest", "plView": "Board or list", "slAdd": "Add an activity", "slDrop": "Remove an activity", "slEdit": "Edit an activity",
    "slSave": "Save an activity", "swAsk": "Ask about the week", "swDrop": "Drop a suggestion", "swKeep": "Keep a suggestion",
    "szOpen": "Open the activities", "szPick": "Pick an activity", "wkDay": "Pick a day", "wkDone": "Done with the week", "wkSprint": "Pick a sprint to-do"}

ATTR = {  # a data- attribute, with its value where HQ wrote it
    "data-act=all": "Save all", "data-act=undo": "Undo a save", "data-act=undoall": "Undo all", "data-act=noall": "No to all",
    "data-act=tog": "Open an offer", "data-act=save": "Save one", "data-act=no": "No to one", "data-act=later": "Later",
    "data-act": "An offer's button", "data-c=ok": "Yes", "data-c=no": "No", "data-c=keep": "Keep going", "data-c=stop": "Stop it",
    "data-c": "A card's button", "data-v=week": "Calendar: week", "data-v=days": "Calendar: days", "data-v=year": "Calendar: year",
    "data-v": "Calendar: view", "data-go=-1": "Calendar: back", "data-go=0": "Calendar: today", "data-go=1": "Calendar: ahead",
    "data-go": "Calendar: step", "data-m": "Calendar: pick a month", "data-view": "Map: view", "data-zoom": "Map: zoom", "data-one": "Map: just this one",
    "data-newchat=go": "New chat card: start", "data-newchat=no": "New chat card: no", "data-newchat": "New chat card",
    "data-say": "A button or answer in a reply", "data-form": "Send a form in a reply", "data-n": "Add a suggestion"}

LABEL = {  # a button's own words, where HQ wrote them
    "Copy": "Copy a reply", "Speak": "Read a reply aloud", "Stop speaking": "Stop reading aloud", "Try again": "Try again", "Fork": "Fork",
    "Edit": "Edit your message", "Earlier answer": "Earlier answer", "Later answer": "Later answer", "Earlier version": "Earlier version",
    "Later version": "Later version", "New chat with advisor": "New chat", "Stop": "Stop a step", "Send": "Send", "Add files": "Add a file", "Read aloud": "Read a reply aloud", "Remember this": "Remember a reply", "Show more": "Show more"}

CLS = {  # a class only one kind of thing has
    "v-step-x": "Stop a step", "v-suggest-b": "A suggested reply", "v-again": "Try again", "v-chip-x": "Remove a file", "v-edit": "Edit your message",
    "v-reply-b": "A button under a reply", "v-find-h": "Open what was found", "v-made-fold": "Open a made file", "v-term-sum": "Open a card's Details", "v-job-stop": "Stop a job",
    "v-chat-pick": "Add a file", "v-rows-row": "Open a row", "hq-rows-row": "Open a row", "v-save-undo": "Undo a save", "v-plus": "Add a file",
    "v-pl-card": "A card", "v-pl-chip": "Add a suggestion", "v-stat-all": "Show more rows", "v-pl-x": "Drop or archive",
    "hq-map-btn": "Map button", "hq-bk-fsend": "Send a form in a reply", "v-talk-send": "Send a message"}

FIELD = {  # a field's own name; never what's in it
    "big": "Big goal", "day": "Day", "domain": "Domain", "done": "Done", "done_when": "Done when", "focus": "Focus", "goal": "Goal", "message": "Message",
    "needs_yes": "Needs a yes", "note": "Note", "paid": "Paid", "pick": "Files", "files": "Files", "q": "Search", "status": "Status", "subject": "Section", "tag": "Tag",
    "text": "Text", "title": "Title", "until": "Until", "went": "How it went", "where": "Where", "words": "Words", "kind": "Kind", "why": "Why", "choice": "Choice", "comment": "Comment", "s": "Filter: status", "pl": "Filter: place", "k": "Filter: kind", "d": "Filter: domain", "w": "Filter: when"}

FORM = [(r"/d/[^/]+/agent/[^/]+/session", "New chat"), (r"/talk", "Send a message"), (r"/today/say", "Send to advisor"),
        (r"/today/lesson/say", "Answer the lesson"), (r"/d/[^/]+/plan", "Change the plan"), (r".*/say", "Send a message"),
        (r".*/money", "Run the money part"), (r".*/lesson", "Save a lesson"), (r".*/planned", "Sprint planned"), (r".*/era/goal", "Save a big goal"),
        (r".*/run/\d+/\w+", "A run page's button"), (r".*/skill/[^/]+/run", "Run a skill"), (r".*/workflow/[^/]+/start", "Start a workflow"), (r"/drop", "Add to Drop"),
        (r"/help", "Add work"), (r"/help/[^/]+", "Close or reopen a help line"),
        (r"/work/[^/]+/session", "Start an item"), (r"/work", "Search or filter Work"),
        (r"/improve/line/[^/]+/session", "Start an item"), (r"/improve", "Search or filter Work"),
        (r"/chats", "Search or filter chats")]
DO = {"carry": "Carry over a to-do", "era": "Save the era", "goal": "Save a goal", "move": "Move a card", "season": "Save the season",
      "sprint": "Save the sprint", "todo": "Save a to-do"}

AREA = {  # where on the page
    "id:side": "Side menu", "id:topbar": "Top bar", "id:stats": "", "sec:sprint-plan": "Sprint plan", "sec:your-day": "Your day", "sec:weather": "Weather",
    "sec:board": "Board", "sec:days": "Days", "sec:suzy-week": "Suzy's week", "sec:calendar": "Calendar", "k:advisor": "Advisor's take",
    "k:lesson": "Lesson of the day", "k:today": "The day's list", "k:yourlist": "Your day", "k:sprint": "Sprint", "k:suzy": "Suzy's day",
    "k:week": "Calendar", "k:suzyweek": "Suzy's week", "k:step-day": "Your day", "k:step-sprint": "Sprint plan", "k:money": "Money", "k:done": "To-dos",
    "k:went": "How did it go", "k:focus": "Focus", "k:goals": "Season goals", "k:todos": "To-dos", "k:sprints": "Sprints", "k:big": "Big goals",
    "k:lessons": "Lessons", "k:next": "Next season", "keep:our-plan": "Our plan"}
TITLES = {"Accounts", "Agents", "Archived", "Can start", "Change", "Checks after", "Comment", "Connectors", "Context", "Council", "Data", "Domains",
          "Drop", "Groups", "HQ also changes", "History", "Input", "Limits", "Logins", "Map", "Old versions", "Output", "Parts", "Ready for you",
          "Running", "Runs it started", "Schedules", "Sessions", "Skills", "Started by", "Statistics", "Status", "Steps", "Summary", "Talk to an agent",
          "Tests", "The list", "Today's lesson", "Toolkits", "Tools", "Used by", "What can be done", "What goes", "What guides us", "What it is",
          "What it takes", "What it tried", "What went wrong", "What's in it", "Where it lives", "Workflows", "Your changes", "What we stand for",
          "Lessons", "Someday", "Add work", "Work list"}  # a section's own title, when HQ wrote it


def form_name(action: str, do: str = "") -> str:
    path = action.split("?")[0]
    if do in DO and re.fullmatch(r"/d/[^/]+/plan", path):
        return DO[do]
    return next((n for pat, n in FORM if re.fullmatch(pat, path)), "")


def name_of(saw: list[str]) -> str:
    """The element's name from its candidates (`fn:hqFold`, `to:/today`, `cls:v-plus`); none: ''."""
    for c in saw[:24]:
        kind, _, v = str(c).partition(":")
        if kind == "to":
            return "Open " + page_name(v) if v.startswith("/") else "Open a link outside HQ"
        if kind == "form":
            action, _, do = v.partition("|")
            got = form_name(action, do)
        else:
            got = {"track": TRACK, "fn": FN, "attr": ATTR, "label": LABEL, "cls": CLS, "field": FIELD}.get(kind, {}).get(v, "")
            if kind == "field":
                got = "Field: " + got if got else "A form's field"
            if kind == "tag" and v == "summary":
                got = "Open or close"
        if got:
            return got
    return ""


def area_of(saw: list[str]) -> str:
    for c in saw[:12]:
        kind, _, v = str(c).partition(":")
        if c in AREA:
            return AREA[c]
        if kind == "title" and v in TITLES:
            return v
    return ""


def unnamed(saw: list[str]) -> str:
    """One with no name yet: its function or class, which HQ's own code wrote, so it can be found and named."""
    for c in saw[:24]:
        m = re.fullmatch(r"(fn|cls|tag):([A-Za-z][\w-]{0,40})", str(c))
        if m:
            return f"No name yet ({m.group(2)})"
    return "No name yet"


def element(area_saw: list[str], saw: list[str]) -> tuple[str, str]:
    area, name = area_of(area_saw), name_of(saw) or unnamed(saw)
    if area == "Side menu" and name == "Open Chat":
        name = "Recent chats"
    elif area == "Side menu" and any(c.startswith("cls:v-si-x") for c in saw):
        name = "More › " + name.removeprefix("Open ")
    return area, name


def all_names() -> list[str]:
    return sorted(set(TRACK.values()) | set(FN.values()) | set(ATTR.values()) | set(LABEL.values()) | {n for _, n in FORM} | set(DO.values()))


# ---- every element in HQ's own files, for the test that keeps this complete ------------------------------------------

TAG = re.compile(r"<(button|a|input|select|textarea|summary|form)\b((?:\{\{.*?\}\}|\{%.*?%\}|[^>])*)>", re.S)


def _attr(tag: str, name: str) -> str | None:
    m = re.search(rf'(?<![\w-]){name}=\\?"([^"]*)"', tag)
    return m.group(1) if m else None


def candidates(tag: str, attrs: str) -> list[str]:
    """The candidates static/track.js would send, from a tag as HQ's files have it."""
    out = []
    if _attr(attrs, "data-track"):
        out.append("track:" + _attr(attrs, "data-track"))
    for ev in ("onclick", "onsubmit", "onchange", "oninput", "onkeydown", "ondrop"):
        out += ["fn:" + f for f in re.findall(r"(?:^|[^.\w])([A-Za-z_]\w*)\s*\(", _attr(attrs, ev) or "") if f not in ("if", "return")]
    for k in ATTR:
        key, _, v = k.partition("=")
        got = _attr(attrs, key)
        if got is not None and (not v or got == v):
            out.append("attr:" + k)
        elif not v and re.search(rf"(?<![\w-]){key}(?![\w=-])", attrs):
            out.append("attr:" + k)
    if tag == "a":
        href = _attr(attrs, "href")
        if href is not None:
            out.append("to:" + re.sub(r"\{\{.*?\}\}", "x", href))
    if tag == "form":
        out.append("form:" + re.sub(r"\{\{.*?\}\}", "x", _attr(attrs, "action") or "") + "|")
    for k in ("aria-label", "title"):
        if _attr(attrs, k):
            out.append("label:" + _attr(attrs, k))
    if tag in ("input", "select", "textarea"):
        out.append("field:" + (_attr(attrs, "name") or ""))
    out += ["cls:" + c for c in re.findall(r"[A-Za-z][\w-]*", re.sub(r"\{%.*?%\}", " ", _attr(attrs, "class") or ""))]
    out.append("tag:" + tag)
    return out


def missing() -> list[str]:
    """What HQ's pages have that isn't named here: a function something calls, a form's address, a field's own name, or a
    button with nothing to tell it by."""
    from hq.domains import ROOT
    files = sorted((ROOT / "hq" / "templates").glob("*.html")) + sorted((ROOT / "hq" / "static").glob("*.js")) + [ROOT / "hq" / "blockfmt.py"]
    out = set()
    for f in files:
        if f.name == "track.js":
            continue
        text = re.sub(r"\{#.*?#\}", " ", f.read_text(encoding="utf-8"), flags=re.S)
        for ev, code in re.findall(r'\bon(click|submit|change|input|keydown|drop)=\\?"([^"]*)"', text):
            out |= {f"{f.name}: function {fn}" for fn in re.findall(r"(?:^|[^.\w])([A-Za-z_]\w*)\s*\(", code)
                    if fn not in FN and fn not in ("if", "return", "setTimeout")}
        for tag, attrs in TAG.findall(text):
            if tag == "input" and _attr(attrs, "type") in ("hidden", "submit"):
                continue
            c = candidates(tag, attrs)
            if tag == "form":
                act = _attr(attrs, "action")
                if act and "{{" not in act.rsplit("/", 1)[-1] and not name_of(c):
                    out.add(f"{f.name}: form {act}")
            elif tag in ("input", "select", "textarea"):
                name = _attr(attrs, "name")
                if name and re.fullmatch(r"[a-z_]+", name) and name not in FIELD:
                    out.add(f"{f.name}: field {name}")
            elif tag == "button" and _attr(attrs, "type") != "button" and _attr(attrs, "onclick") is None:
                continue  # it sends its form, and the form has the name
            elif not name_of(c):
                out.add(f"{f.name}: <{tag}{' ' + ' '.join(attrs.split())[:70]}>")
    return sorted(out)
