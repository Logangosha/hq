"""Saving top-down (step 2d, owner 2026-11-12): what an agent thinks is worth keeping shows in the chat as a Save tray,
outside its words. Each line says where (group › domain › section) and what; you save it (✓), change it first (edit),
or don't (✕, with Undo until your next message). One line shows as a full card; several as compact rows with Save all.

The agent offers with HQ's offer_save tool; HQ checks each line (a domain whose remember it can run, a section that's
there or a new one with its card), keeps the offer in data/offers/, and the chat page draws it. Your ✓ runs that
domain's remember for you; a new section is made first (its card in domain.md, its name in the memory toolkit's
remember and recall versions). What you decided reaches the agent with your next message, once."""
import json
import re
import secrets
import threading
import time
from pathlib import Path

from hq.domains import ROOT, front_matter, load_domains, load_groups, path_title

DIR = ROOT / "data" / "offers"
TEACHING = ROOT / "data" / "teaching"  # Teach HQ (1a): the chats where you pressed Start, one small file each
START_TEACHING = "Start teaching HQ about "  # the words Start sends (hq's teach skill)
TEACH_FIRST = ("Not yet: a Reads folder comes only after the person pressed Start on Teach HQ. Run hq/teach with project and "
               "reads to draw its card, say nothing else, and wait for their Start")  # a next step, not an error (owner, 2026-11-25)
HOME_AT_SAVE = ("Not now: in Teach HQ the home is proposed at Save, after the research (owner, 2026-11-25). Run hq/teach "
                "with step know (what you found, and your questions; ask about the home when it isn't clear), then give the home "
                "as setup in offer_save, with the lines")  # a next step, not an error
LOCK = threading.Lock()
SECTION = re.compile(r"^[a-z][a-z0-9-]{1,23}$")
MAX = 3  # up to 3 things at once (owner, 2026-11-06)
MAX_TEACH = 8  # Teach HQ 2b (owner, 2026-11-25): Save is what it found and your answers, by section
NO_FROM = ("in Teach HQ each line says where it came from: from (the files it's from, your answer, or HQ's line, e.g. README, FibriNet.py · your answer · uco-research #1)")


def remember_ref(agent: dict, home: str, dom: str) -> str | None:
    """The remember skill this agent runs for a domain (remember at home, dom/remember elsewhere), if on its list."""
    ref = "remember" if dom == home else f"{dom}/remember"
    return ref if ref in (agent.get("skills") or []) else None


def places(agent: dict, home: str) -> list[dict]:
    """Every section the agent could save to, top-down: Group › domain › section, for the tray's edit list."""
    from hq.memory import is_memory, memory_path, sections
    from hq.parts import load_sources
    domains = load_domains()
    groups = load_groups(domains)
    out = []
    for g in groups:
        for d in g["domains"]:
            if not remember_ref(agent, home, d["name"]):
                continue
            for src in (s for s in load_sources(d) if is_memory(s)):
                for s in sections(d, memory_path(d, src)):
                    out.append({"domain": d["name"], "section": s["name"], "path": f"{path_title(g)} › {d['name']} › {s['name']}"})
    return out


def path_of(dom: str, section: str) -> str:
    domains = load_domains()
    d = next((x for x in domains if x["name"] == dom), None)
    g = next((g for g in load_groups(domains) if d in g["domains"]), None) if d else None
    return " › ".join(filter(None, [path_title(g), dom, section]))


def planned_place(plan: dict | None, dom: str, sec: str) -> bool | None:
    """Teach HQ's Save: True if a line goes to the new domain or section the setup will make, False if it goes to the
    new domain but none of its sections, None if the setup doesn't touch it."""
    if not plan:
        return None
    if plan["type"] == "domain" and dom == plan["name"]:
        return sec in [s[0] for s in plan.get("sections") or []]
    if plan["type"] == "section" and dom == plan.get("domain") and sec == plan["name"]:
        return True
    return None


def check_item(agent: dict, home: str, raw: dict, plan: dict | None = None) -> tuple[dict | None, str | None]:
    """One line of an offer, checked: (the line, None) or (None, what's wrong). plan: Teach HQ's setup, not made yet."""
    from hq.memory import KINDS, is_memory, memory_path, sections
    from hq.parts import load_sources
    dom, sec = str(raw.get("domain") or "").strip(), str(raw.get("section") or "").strip().lower()
    what, title = " ".join(str(raw.get("text") or "").split()), " ".join(str(raw.get("title") or "").split())
    kind = str(raw.get("kind") or "fact").strip()
    if not title or not dom or not sec:
        return None, "each line needs domain, section, title (a few words) and text (the line itself)"
    there = planned_place(plan, dom, sec)
    if there is False:
        return None, f"{dom} will have the sections {', '.join(s[0] for s in plan.get('sections') or [])}: put the line in one of them"
    if there:  # checked again when it's saved, once Set it up has made the place
        if kind not in __import__("hq.memory", fromlist=["KINDS"]).KINDS:
            return None, "kind is one of fact, event, idea, note, record"
        return {"domain": dom, "section": sec, "kind": kind, "title": title, "text": what, "new_card": "",
                "key": " ".join(str(raw.get("key") or "").split()), "frame": str(raw.get("frame") or "").strip(), "gist": "",
                "home_hint": "", "state": "ask", "planned": True}, None
    if not remember_ref(agent, home, dom):
        return None, f"{agent['name']} can't save to {dom}: its remember isn't on its skills list"
    if kind not in KINDS:
        return None, f"kind is one of {', '.join(KINDS)}"
    from hq.memory import FRAMES
    if raw.get("frame") and str(raw["frame"]).strip() not in FRAMES:
        return None, f"frame is one of {', '.join(FRAMES)}"
    done = " ".join(str(raw.get("done") or "").split())  # a big goal's done looks like (12d-5b-4), kept as its gist
    if done and str(raw.get("frame") or "").strip() != "goals":
        return None, "done is only for a big goal (frame goals)"
    d = next(x for x in load_domains() if x["name"] == dom)
    if d.get("archived"):
        return None, f"{dom} is archived: nothing is saved there (bring it back on its page first)"
    mem = next((s for s in load_sources(d) if is_memory(s)), None)
    if mem is None:
        return None, f"{dom} has no memory"
    have = [s["name"] for s in sections(d, memory_path(d, mem))]
    card = " ".join(str(raw.get("new_section_card") or "").split())
    if sec not in have:
        if not card:
            return None, (f"{dom} has no section {sec} (it has {', '.join(have)}); pick one, or offer it as a new section "
                          "with new_section_card (one line saying what it holds)")
        if not SECTION.match(sec):
            return None, "a new section's name is one short lowercase word (hens, sauna-build)"
    if dom == home and not raw.get("keep_here"):  # the front door keeps only what has no other home (owner, 2026-11-13)
        there = lives_elsewhere(agent, home, title, what)
        if there:
            return None, (f"{there} already holds this: offer it there instead (what's about someone or something goes "
                          f"where it lives). Only if it's about us as a whole and belongs in {home}, offer it again with keep_here: true")
    item = {"domain": dom, "section": sec, "kind": kind, "title": title, "text": what, "new_card": card if sec not in have else "",
            "key": " ".join(str(raw.get("key") or "").split()), "frame": str(raw.get("frame") or "").strip(), "gist": done, "home_hint": " ".join(str(raw.get("new_home") or "").split()),
            "state": "ask"}
    return item, None


NOT_NAMES = {"the", "a", "an", "i", "we", "my", "our", "his", "her", "he", "she", "they", "it", "this", "that", "and", "but",
             "logan", "hq", "ok", "okay", "yes", "no", "today", "monday", "tuesday", "wednesday", "thursday", "friday",
             "saturday", "sunday", "january", "february", "march", "april", "may", "june", "july", "august", "september",
             "october", "november", "december", "goal", "idea", "note", "plan", "mom", "dad", "grandma", "grandpa", "uncle",
             "aunt", "wife", "husband", "son", "daughter", "baby", "brother", "sister", "cousin", "friend", "friends"}


def lives_elsewhere(agent: dict, home: str, title: str, text: str) -> str:
    """Where a line about someone or something already lives, outside the home domain (step 2h fix, owner 2026-11-13:
    Brody's tractor was offered to general › people though Brody is in dads-side): each name in the line (a word with a
    capital, not a common one) is searched in every memory the agent can save to; a domain whose line has it in its
    title holds it. "dads-side › people (#6 Dad's side: Brody)", or ""."""
    from hq.memory import is_memory, memory_path, search
    from hq.parts import load_sources
    words = re.findall(r"\b[A-Z][a-zA-Z]{2,}", f"{title} {text}")
    names = list(dict.fromkeys(w.lower() for w in words if w.lower().removesuffix("s") not in NOT_NAMES and w.lower() not in NOT_NAMES))
    if not names:
        return ""
    best = None
    for d in load_domains():
        if d["name"] in (home, "hq") or d.get("archived") or not remember_ref(agent, home, d["name"]):
            continue
        for src in (s for s in load_sources(d) if is_memory(s)):  # the domain with the most lines named after it wins
            score, top = 0, None  # (Alison: us's five lines, not finances' two)
            for r in search(memory_path(d, src), {"words": " ".join(names), "limit": 10}):
                t = r["title"]  # past its domain's own prefix ("Alison's mom's side: Rita" is Rita, not Alison)
                t = t[len(d["title"]) + 1:] if t.lower().startswith(d["title"].lower() + ":") else t
                # a name is capitalized in a title too: "Dad's two dogs" isn't "Two-week sprints"
                hits = sum(1 for n in names if re.search(rf"\b{re.escape(n.capitalize())}", t))
                score += hits
                if hits and (top is None or hits > top[0]):
                    top = (hits, r)
            if top and (best is None or score > best[0]):
                best = (score, d["name"], top[1])
    if best is None:
        return ""
    _, dom, r = best
    return f"{dom} › {r.get('subject') or 'its section'} (#{r['id']} {r['title']})"


def make(agent: dict, home: str, session: str, raw_items: list, not_reached: str = "", setup: dict | None = None) -> tuple[str | None, str]:
    """A new offer from the agent's lines: (its id, None) or (None, why not). In a chat teaching HQ (2b) it's Save:
    first the setup (the home: a new domain or section, or a folder for a domain we have), made only when you press
    Set it up; then up to 8 lines, each saying where it came from, and what it couldn't reach."""
    taught = (teaching(session) or {}).get("project") or ""
    most = MAX_TEACH if taught else MAX
    plan = None
    if setup:
        if not taught:
            return None, "setup is for Teach HQ's Save only; elsewhere offer a new place with offer_new"
        from hq.making import check_item as check_new
        plan, err = check_new(agent, home, setup if isinstance(setup, dict) else {})
        if err:
            return None, f"setup: {err}"
        if plan["type"] == "group":
            return None, "setup: a domain, a section or a folder (reads), not a group"
    if not isinstance(raw_items, list) or not raw_items:
        return None, f"items: 1 to {most} lines to offer"
    if len(raw_items) > most:
        return None, f"up to {most} lines at once: offer the ones that matter most"
    items = [plan] if plan else []
    for i, raw in enumerate(raw_items, 1):
        raw = raw if isinstance(raw, dict) else {}
        item, err = check_item(agent, home, raw, plan)
        if err:
            return None, f"line {i}: {err}"
        item["from"] = " ".join(str(raw.get("from") or "").split())[:160]
        if taught and not item["from"]:
            return None, f"line {i}: {NO_FROM}"
        items.append(item)
    oid = secrets.token_hex(4)
    if taught:
        replace_older(session, oid)
    save(oid, {"id": oid, "agent": agent["name"], "home": home, "session": session, "when": time.time(), "items": items}
         | ({"teach": taught, "not_reached": " ".join(str(not_reached or "").split())[:200]} if taught else {}))
    return oid, ""


def replace_older(session: str, oid: str, needs: bool = False) -> None:
    """Teach HQ's Save is one button (owner, 2026-11-25): what's not right you say in the chat and the agent sends a
    new Save, which takes the place of the one before; that one's open lines and setup are dropped, nothing made."""
    with LOCK:
        for f in sorted(DIR.glob("*.json")) if DIR.exists() else []:
            try:
                offer = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if offer.get("session") != session or not offer.get("teach") or offer.get("replaced_by") or bool(offer.get("needs")) != needs:
                continue
            if not any(x["state"] == "ask" for x in offer["items"]):
                continue
            for x in offer["items"]:
                if x["state"] == "ask":
                    x["state"], x["final"], x["told"] = "no", True, True
            offer["replaced_by"] = oid
            save(offer["id"], offer)


def where_of(plan: dict) -> str:
    return plan["name"] if plan["type"] == "domain" else f"{plan['domain']} › {plan['name']}"


def made_here(session: str) -> list[dict]:
    """What the cards of this chat made (2e, 1b): its saved domain, section and reads items."""
    out = []
    for f in DIR.glob("*.json") if DIR.exists() else []:
        try:
            o = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if o.get("session") == session:
            out += [x for x in o.get("items") or [] if x.get("type") and x.get("state") == "saved"]
    return out


def setup_of(offer: dict) -> list[dict]:
    """What HQ set up (Teach HQ 2b, owner 2026-11-25: all the details), read from the files, one block per domain the
    lines go to: its group, the domain, the folder it reads, who can read and change it, what's never read, its memory
    sections, and what advisor couldn't reach. Each row: label, text, the file it lives in, new or already there."""
    from hq.memory import is_memory, memory_path, sections
    from hq.parts import load_sources
    plan = next((x for x in offer["items"] if x.get("type")), None)
    pending = plan is not None and plan["state"] != "saved"
    made = made_here(offer.get("session") or "")
    new_dom = {x["name"] for x in made if x["type"] == "domain"}
    new_reads = {x.get("domain") or "" for x in made if x["type"] == "reads"} | {x["name"] for x in made if x["type"] == "domain" and x.get("reads")}
    new_group = {x["name"] for x in made if x["type"] == "domain" and x.get("new_group")}
    domains = load_domains()
    groups = load_groups(domains)
    out = []
    names = [x["domain"] for x in offer["items"] if not x.get("type")]
    if plan:
        names.insert(0, plan["name"] if plan["type"] == "domain" else plan["domain"])
    for name in dict.fromkeys(names):
        d = next((x for x in domains if x["name"] == name), None)
        if d is None and pending and plan["type"] == "domain" and plan["name"] == name:
            out.append({"domain": name, "rows": planned_rows(offer, plan)})
            continue
        if d is None:
            continue
        g = next((g for g in groups if d in g["domains"]), None)
        here = d["folder"].name
        rows = [{"label": "Group", "text": path_title(g) or "none", "tag": "new" if name in new_group else "already there"},
                {"label": "Domain", "text": d.get("title") or name, "file": f"{here}/domain.md",
                 "tag": "new" if name in new_dom else "already there"}]
        srcs = load_sources(d)
        proj = next((s for s in srcs if s["name"] == "project"), None)
        if proj:
            used = proj.get("used_by") or {}
            readers = [k for k, v in used.items() if "read" in (v or [])]
            writers = [k for k, v in used.items() if "write" in (v or [])]
            rows += [{"label": "Folder", "text": str((proj.get("where") or {}).get("folder") or ""), "file": f"{here}/sources/project.md",
                      "tag": "new · read only" if name in new_reads else "read only"},
                     {"label": "Who can read it", "text": ", ".join(r.split("/")[-1] for r in readers) + ", in every chat" if readers else "nobody",
                      "file": " · ".join(f"{r.split('/')[0]}/.claude/agents/{r.split('/')[-1]}.md › data: {name}/project" for r in readers),
                      "tag": "new" if name in new_reads else ""},
                     {"label": "Who can change it", "text": ", ".join(w.split("/")[-1] for w in writers) or "nobody yet (What it needs, next)"},
                     {"label": "Never read", "text": "login files in it (.env, keys and the like)"}]
        mem = next((s for s in srcs if is_memory(s)), None)
        if mem:
            path = memory_path(d, mem)
            rows.append({"label": "Memory", "text": " · ".join(s["name"] for s in sections(d, path)) or "no sections yet",
                         "file": f"{here}/{path.relative_to(d['folder']).as_posix()}" if path.is_relative_to(d["folder"]) else path.as_posix()})
        if pending and plan["type"] == "reads" and plan["domain"] == name:
            rows = rows[:2] + planned_rows(offer, plan)[2:] + rows[2:]
        if pending and plan["type"] == "section" and plan["domain"] == name and rows[-1]["label"] == "Memory":
            rows[-1] = rows[-1] | {"text": rows[-1]["text"] + " · " + plan["name"] + " (new)", "tag": "new"}
        if offer.get("not_reached") and not any(r["label"] == "Not reached" for r in rows):
            rows.append({"label": "Not reached", "text": offer["not_reached"]})
        out.append({"domain": name, "rows": rows})
    return out


def planned_rows(offer: dict, plan: dict) -> list[dict]:
    """What HQ will set up, before you press Set it up: a new domain's rows (or a folder's), from the setup itself."""
    me, home = offer["agent"], offer["home"]
    if plan["type"] == "domain":
        name = plan["name"]
        groups = load_groups()
        g = next((g for g in groups if g["name"] == plan.get("group")), None)
        group = (path_title(g) if g else "") or ((plan.get("new_group") or {}).get("title") or plan.get("group") or "none")
        rows = [{"label": "Group", "text": group, "tag": "new" if plan.get("new_group") else "already there"},
                {"label": "Domain", "text": plan.get("title") or name, "file": f"{name}/domain.md", "tag": "new"}]
    else:
        name = plan["domain"]
        rows = [{}, {}]
    if plan.get("reads"):
        rows += [{"label": "Folder", "text": plan["reads"], "file": f"{name}/sources/project.md", "tag": "new · read only"},
                 {"label": "Who can read it", "text": f"{me}, in every chat", "file": f"{home}/.claude/agents/{me}.md › data: {name}/project", "tag": "new"},
                 {"label": "Who can change it", "text": "nobody yet (What it needs, next)"},
                 {"label": "Never read", "text": "login files in it (.env, keys and the like)"}]
    if plan["type"] == "domain":
        rows.append({"label": "Memory", "text": " · ".join(s[0] for s in plan.get("sections") or []) or "no sections yet",
                     "file": f"{name}/data/memory.sqlite", "tag": "new"})
        if offer.get("not_reached"):
            rows.append({"label": "Not reached", "text": offer["not_reached"]})
    return rows


def make_new(agent: dict, home: str, session: str, raw: dict) -> tuple[str | None, str]:
    """Step 2e: a new group, domain or section the agent proposes, kept as a one-line offer the chat draws as a card."""
    from hq.making import check_item as check_new
    item, err = check_new(agent, home, raw if isinstance(raw, dict) else {})
    if err:
        return None, err
    if item.get("reads") and not teaching(session):  # the same steps every time (owner, 2026-11-25, after advisor skipped them)
        return None, TEACH_FIRST
    oid = secrets.token_hex(4)
    save(oid, {"id": oid, "agent": agent["name"], "home": home, "session": session, "when": time.time(), "items": [item]})
    return oid, ""


NEED_GROUPS = ("needs", "could")  # Teach HQ 3 (owner, 2026-11-25): Needs (missing) · Could use (nice to have)
HQ_KINDS = ("agent", "skill", "workflow", "source")  # what part-manager makes
MAX_NEEDS = 10


def can_hq(kind: str, connector: str) -> bool:
    """Whether HQ can do it (owner, 2026-11-25: if it can it takes it on, if it can't it pushes it back on us): a part
    part-manager makes, or a connector HQ already has (connectors/); anything else is yours to do."""
    from hq.connectors import load_connectors
    if connector and not any(c["name"] == connector for c in load_connectors()):
        return False  # a source on Drive needs the Drive connector first (owner's FibriNet try, 2026-11-26)
    return kind in HQ_KINDS or kind == "connector"


def said_no(domain: str) -> set[str]:
    """What you said No to in What it needs for this project: not offered again."""
    out = set()
    for f in DIR.glob("*.json") if DIR.exists() else []:
        try:
            o = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if o.get("needs") and o.get("domain") == domain:
            out |= {x["title"].lower() for x in o["items"] if x["state"] == "no"}
    return out


def make_needs(agent: dict, home: str, session: str, raw: list, domain: str, section: str = "status") -> tuple[str | None, str]:
    """Teach HQ 3a, What it needs: everything the project needs or could use, each HQ's or yours; you pick Yes, Later
    or No on each, and Go."""
    from hq.memory import is_memory, memory_path, sections
    from hq.parts import load_sources
    taught = (teaching(session) or {}).get("project") or ""
    if not taught:
        return None, "needs is Teach HQ's last step only, after Save"
    d = next((x for x in load_domains() if x["name"] == domain), None)
    if d is None:
        return None, f"domain: there's no domain {domain or '(none given)'}; give the project's domain"
    if not remember_ref(agent, home, domain):
        return None, f"{agent['name']} can't save to {domain}: its remember isn't on its skills list"
    mem = next((s for s in load_sources(d) if is_memory(s)), None)
    if mem is None:
        return None, f"{domain} has no memory"
    if section != "status" and section not in [s["name"] for s in sections(d, memory_path(d, mem))]:
        return None, f"{domain} has no section {section}: open items are kept in status (HQ adds it when it's missing)"
    if not isinstance(raw, list) or not raw:
        return None, f"needs: 1 to {MAX_NEEDS} items"
    if len(raw) > MAX_NEEDS:
        return None, f"up to {MAX_NEEDS} items: the ones that matter most"
    no = said_no(domain)
    items, titles = [], []
    for n, r in enumerate(raw, 1):
        r = r if isinstance(r, dict) else {}
        g, kind = str(r.get("group") or "").strip().lower(), str(r.get("kind") or "").strip().lower()
        title, what = " ".join(str(r.get("title") or "").split()), " ".join(str(r.get("what") or "").split())
        if g not in NEED_GROUPS:
            return None, f"item {n}: group is needs (it's missing) or could (nice to have, not required)"
        if not title or not what:
            return None, f"item {n}: each item needs a title (a few words) and what (one line: what it does for the project)"
        if title.lower() in no:
            return None, f"item {n}: they said No to {title} for {domain}: don't offer it again"
        conn = " ".join(str(r.get("connector") or "").split()).lower()
        if kind == "connector" and not conn:
            return None, f"item {n}: a connector item names it in connector (gdrive); a source on one names it too"
        waits = " ".join(str(r.get("waits") or "").split())
        touches = [" ".join(str(t).split()) for t in r.get("touches") or [] if str(t).strip()][:8]
        titles.append(title.lower())
        items.append({"group": g, "kind": kind or "other", "title": title, "what": what, "connector": conn,
                      "by": "hq" if can_hq(kind, conn) else "you", "how": " ".join(str(r.get("how") or "").split())[:200],
                      "waits": waits, "touches": touches, "state": "ask"})
    for x in items:
        if x["waits"] and x["waits"].lower() not in titles:
            return None, f"{x['title']}: waits names another item's title ({x['waits']} isn't one)"
    oid = secrets.token_hex(4)
    replace_older(session, oid, needs=True)
    save(oid, {"id": oid, "agent": agent["name"], "home": home, "session": session, "when": time.time(), "teach": taught,
               "needs": True, "domain": domain, "section": section, "items": items})
    return oid, ""


def decide_needs(oid: str, picks: dict, mode: str) -> dict:
    """Your Go on What it needs (3a): each item yes, later or no. Later and a yes that's yours to do are kept as open
    lines in the project's section (status); no isn't offered again; a yes HQ makes waits for part-manager (3b)."""
    from hq.live import start_skill, wait
    from hq.parts import load_agents, load_skills
    from hq.record import get_run
    from hq.runner import check_inputs
    with LOCK:
        offer = load(oid)
        if not offer.get("needs"):
            raise KeyError(oid)
        if offer.get("replaced_by"):
            raise ValueError("Replaced by the newer card below")
        if any(x["state"] != "ask" for x in offer["items"]):
            raise ValueError("Already decided")
        got = {int(k): str(v) for k, v in (picks or {}).items()}
        if set(got) != set(range(len(offer["items"]))) or not set(got.values()) <= {"yes", "later", "no"}:
            raise ValueError("Pick Yes, Later or No on each item")
        domains = {d["name"]: d for d in load_domains()}
        d = domains[offer["domain"]]
        if any(got[k] != "no" and not (got[k] == "yes" and x["by"] == "hq") for k, x in enumerate(offer["items"])):
            from hq.memory import is_memory, memory_path, sections
            from hq.parts import load_sources
            mem = next(s for s in load_sources(d) if is_memory(s))
            if offer["section"] not in [s["name"] for s in sections(d, memory_path(d, mem))]:  # FibriNet had none (2026-11-26)
                err = add_section(d, offer["section"], "Open items: what's yours to do, and what you put off, for this project")
                if err:
                    raise ValueError("The status section couldn't be made: " + err)
        skill = next(k for k in load_skills(d) if k["name"] == "remember")
        me = offer["agent"] if d["name"] == offer["home"] else f"{offer['home']}/{offer['agent']}"
        for k, x in enumerate(offer["items"]):
            c = got[k]
            if c == "no":
                x["state"] = "no"
                continue
            if c == "yes" and x["by"] == "hq":
                x["state"] = "queued"  # 3b sends it to part-manager
                continue
            title = (f"Yours to do: {x['title']}" if c == "yes" else f"Later: {x['title']}")
            text = (x["what"] + (f" How: {x['how']}" if x.get("how") else "") if c == "yes" else
                    f"{x['what']} Put off in What it needs on {time.strftime('%Y-%m-%d')}; offered again the next time you teach HQ about {offer['teach']}.")
            values, errors = check_inputs(skill, {"kind": "note", "subject": offer["section"], "title": title, "text": text})
            if errors:
                raise ValueError("; ".join(f"{a}: {b}" for a, b in errors.items()))
            rid = start_skill(d, skill, values, started_by=f"agent:{me}", session=offer["session"])
            wait(rid, 60)
            r = get_run(rid)
            if r is None or str(r["outcome"]).startswith("denied"):
                save(oid, offer)
                raise ValueError(f"{x['title']} wasn't kept: " + (str(r["outcome"])[8:] if r else "the run didn't finish"))
            x.update(state="yours" if c == "yes" else "later", run=rid, saved_to=path_of(offer["domain"], offer["section"]))
        offer["mode"] = "one" if mode == "one" else "all"
        save(oid, offer)
        return view(offer)


def offered_teaching(session: str, project: str, reads: str, who: str) -> None:
    """hq/teach drew its card with a folder in this chat (2a): kept until Start, so Start can open that folder."""
    if re.fullmatch(r"[0-9a-zA-Z-]{1,64}", session or ""):
        TEACHING.mkdir(parents=True, exist_ok=True)
        (TEACHING / f"{session}.offer.json").write_text(json.dumps({"project": project, "reads": reads, "who": who}), encoding="utf-8")


def teach_guide(step: str) -> str:
    """A step's guide from hq's teach skill (its ## heading), handed to the agent when the step starts, not on its card
    (owner, 2026-11-25: a card over 10,000 characters is cut to a preview)."""
    try:
        body = (ROOT / ".claude" / "skills" / "teach" / "SKILL.md").read_text(encoding="utf-8").split("\n---\n", 1)[1]
    except (OSError, IndexError):
        return ""
    m = re.search(r"^## " + re.escape(step) + r"\n(.*?)(?=^## |\Z)", body, re.S | re.M)
    return " ".join(m.group(1).split()) if m else ""


def heard(session: str, prompt) -> str:
    """Your message, from the hook: Start on a Teach HQ card marks this chat as teaching HQ (what about, when, and the
    card's folder, which advisor may now read in this chat: research first, owner 2026-11-25). Returns what HQ tells
    the agent with it: step 1's guide, on Start."""
    said = " ".join(str(prompt or "").split())
    if not said.startswith(START_TEACHING) or not re.fullmatch(r"[0-9a-zA-Z-]{1,64}", session or ""):
        return ""
    project = said[len(START_TEACHING):]
    mark = {"project": project, "when": time.time()}
    try:
        offer = json.loads((TEACHING / f"{session}.offer.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        offer = {}
    if offer.get("project") == project and offer.get("reads"):
        from hq.making import check_reads
        reads, err = check_reads(offer["reads"])
        if reads and not err:
            mark |= {"reads": reads, "who": offer.get("who") or ""}
    TEACHING.mkdir(parents=True, exist_ok=True)
    (TEACHING / f"{session}.json").write_text(json.dumps(mark), encoding="utf-8")
    return (f"Teach HQ about {project}: Start pressed" + (f"; its folder {mark['reads']} is open to you in this chat, read only"
            if mark.get("reads") else "; no folder") + ". " + teach_guide("Get to know it"))


def teach_may_read(session: str, who: str, path: str) -> bool:
    """Inside the folder of this chat's Teach HQ, for the agent that drew its card (read only): it researches before it
    proposes (2a)."""
    from hq.access import inside, login_place, norm
    mark = teaching(session) or {}
    return bool(mark.get("reads")) and mark.get("who") == who and inside(path, norm(Path(mark["reads"]))) and not login_place(path)


def teaching(session: str) -> dict | None:
    """What this chat is teaching HQ about, once you pressed Start; else None."""
    if not re.fullmatch(r"[0-9a-zA-Z-]{1,64}", session or ""):
        return None
    try:
        return json.loads((TEACHING / f"{session}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def file(oid: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{8}", oid or ""):
        raise KeyError(oid)
    return DIR / f"{oid}.json"


def load(oid: str) -> dict:
    return json.loads(file(oid).read_text(encoding="utf-8"))


def save(oid: str, offer: dict) -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    tmp = file(oid).with_suffix(".tmp")
    tmp.write_text(json.dumps(offer, indent=1), encoding="utf-8")
    tmp.replace(file(oid))


def view(offer: dict) -> dict:
    """The tray as the page draws it: each line's where, what, a new section's card, a domain it might deserve."""
    from hq.making import where
    if offer.get("needs"):  # Teach HQ 3a: What it needs
        return {"id": offer["id"], "needs": {"project": offer["teach"], "domain": offer["domain"], "section": offer["section"],
                                              "mode": offer.get("mode") or "", "replaced": offer.get("replaced_by") or "",
                                              "where": path_of(offer["domain"], offer["section"])},
                "items": [{k: x.get(k) for k in ("group", "kind", "title", "what", "by", "how", "waits", "touches", "connector", "state", "run")}
                          for x in offer["items"]]}
    taught = (teaching(offer.get("session") or "") or {}).get("project") or ""  # Teach HQ: the strip above a Reads card
    plan = next((k for k, x in enumerate(offer["items"]) if x.get("type")), None) if offer.get("teach") else None
    if offer.get("teach"):
        taught = ""  # the tray draws Save's strip itself
    return {"id": offer["id"], **({"teach": {"project": offer["teach"], "setup": setup_of(offer), "plan": plan,
                                              "made": plan is None or offer["items"][plan]["state"] == "saved", "replaced": offer.get("replaced_by") or ""}} if offer.get("teach") else {}), "items": [{
        "type": x["type"], "where": where(x), "name": x["name"], "title": x["title"], "card": x["card"], "group": x.get("group") or "",
        "parent": x.get("parent") or "", "new_group": x.get("new_group"), "sections": x.get("sections") or [], "reads": x.get("reads") or "", "teach": taught if x["type"] in ("domain", "section", "reads") else "", "domain": x.get("domain") or "", "agent": offer["agent"],
        "state": x["state"], "saved": x.get("saved_to") or "", "final": bool(x.get("final"))} if x.get("type") else {
        "where": path_of(x["domain"], x["section"]), "domain": x["domain"], "section": x["section"], "what": x["text"] or x["title"], "frame": x.get("frame") or "", "done": x.get("gist") or "",
        "new": x.get("new_card") or "", "hint": x.get("home_hint") or "", "state": x["state"],
        "saved": x.get("saved_to") or "", "run": x.get("run"), "final": bool(x.get("final")), "from": x.get("from") or "", "planned": bool(x.get("planned"))} for x in offer["items"]]}


def add_section(d: dict, name: str, card: str) -> str | None:
    """A new section (step 2d): its card in domain.md's sections, its name in the memory toolkit's remember and recall
    versions, so both take it; HQ's next checks rebuild them. None, or why it couldn't."""
    files = [d["folder"] / "toolkits" / "memory" / f"{p}.md" for p in ("remember", "recall")]
    opts = re.compile(r"^(\s*subject:\s*\{\s*options:\s*\[)([^\]]*)(\]\s*\}\s*)$", re.M)
    texts = []
    for f in files:
        try:
            t = f.read_text(encoding="utf-8")
        except OSError:
            return f"{d['name']} has no {f.parent.parent.name}/{f.parent.name}/{f.name}"
        m = opts.search(t)
        if not m:
            return f"{f.name} in {d['name']} doesn't list its subjects as one line (subject: {{ options: [...] }})"
        names = [x.strip() for x in m.group(2).split(",") if x.strip()]
        texts.append(t if name in names else t[:m.start(2)] + ", ".join(names + [name]) + t[m.end(2):])
    dpath = d["folder"] / "domain.md"
    dm = dpath.read_text(encoding="utf-8")
    cards = front_matter(dpath).get("sections") or {}
    if name not in cards:
        line = f'  {name}: "{card.replace(chr(34), chr(39))}"\n'
        m = re.search(r"^sections:.*\n((?:[ \t]+.*\n)*)", dm, re.M)
        if m:
            dm = dm[:m.end()] + line + dm[m.end():]
        else:  # no sections yet: they go at the end of its front matter
            end = dm.index("\n---", 3)
            dm = dm[:end + 1] + "sections:  # each section's one-line card (step 2b); the count is read live\n" + line + dm[end + 1:]
    for f, t in zip(files, texts):
        f.write_text(t, encoding="utf-8", newline="\n")
    dpath.write_text(dm, encoding="utf-8", newline="\n")
    from hq.checks import run_checks
    run_checks()  # rebuilds remember and recall from their versions
    return None


def decide(oid: str, i: int, choice: str, domain: str = "", section: str = "", what: str = "", edits: dict | None = None) -> dict:
    """Your button on one line: ok (save it, with your edits), no (not saved), undo (back to asking). The tray after it."""
    from hq.live import start_skill, wait
    from hq.parts import load_agents, load_skills
    from hq.record import get_run
    from hq.runner import check_inputs
    with LOCK:
        offer = load(oid)
        if not 0 <= i < len(offer["items"]):
            raise KeyError(i)
        x = offer["items"][i]
        if choice == "undo":
            if x["state"] != "no" or x.get("final"):
                raise ValueError("Only a line you just skipped can come back")
            x["state"] = "ask"
        elif x["state"] != "ask":
            raise ValueError("Already decided")
        elif choice == "no":
            x["state"] = "no"
        elif choice == "ok" and x.get("type"):  # step 2e: make the new group, domain or section
            from hq.making import make as make_it, parse_sections
            domains = {d["name"]: d for d in load_domains()}
            home = domains[offer["home"]]
            agent = next(a for a in load_agents(home) if a["name"] == offer["agent"])
            e = {k: " ".join(str(v).split()) for k, v in (edits or {}).items() if k not in ("sections", "reads") and str(v or "").strip()}
            if e.get("name") and e["name"].lower() != x["name"]:
                if x["title"].lower() == x["name"].replace("-", " "):  # a title that was its name follows the new name
                    x["title"] = e["name"].replace("-", " ").title()
                x["name"] = e["name"].lower()
            for k in ("title", "card"):
                if e.get(k):
                    x[k] = e[k]
            if x["type"] == "group" and e.get("group"):  # step 2f: where the group goes (- is the top, on Home)
                x["parent"] = None if e["group"] == "-" else e["group"].lower()
            if x["type"] == "domain":
                if e.get("group") and e["group"] != x.get("group"):
                    x["group"] = e["group"].lower()
                    x.pop("new_group", None)
                if x.get("new_group"):
                    x["new_group"]["name"] = x["group"]
                if (edits or {}).get("sections"):
                    secs, err = parse_sections([ln for ln in str(edits["sections"]).splitlines() if ln.strip()])
                    if err:
                        raise ValueError(err)
                    x["sections"] = secs
            if x["type"] in ("domain", "reads") and (edits or {}).get("reads") is not None:  # Teach HQ: your edit of Reads
                from hq.making import check_reads
                reads, err = check_reads(str(edits["reads"]))
                if err:
                    raise ValueError(err)
                if reads:
                    x["reads"] = reads
                elif x["type"] == "reads":
                    raise ValueError("Read this folder needs a folder; ✕ it if it shouldn't read one")
                else:
                    x.pop("reads", None)  # a new domain with an empty Reads reads nothing
            x.update(state="saved", saved_to=make_it(agent, home, x))
        elif choice == "ok":
            domains = {d["name"]: d for d in load_domains()}
            home = domains[offer["home"]]
            agent = next(a for a in load_agents(home) if a["name"] == offer["agent"])
            if domain or section:  # you picked another place in edit
                pick = next((p for p in places(agent, offer["home"]) if p["domain"] == domain and p["section"] == section), None)
                new_here = domain == x["domain"] and section == x["section"] and x.get("new_card")
                if pick is None and not new_here:
                    raise ValueError(f"{agent['name']} can't save to {domain} › {section}")
                if (domain, section) != (x["domain"], x["section"]):
                    x.update(domain=domain, section=section, new_card="")
            if what.strip():
                x["text"] = " ".join(what.split())
            plan = next((y for y in offer["items"] if y.get("type")), None)
            if x.get("planned") and planned_place(plan, x["domain"], x["section"]) and (plan or {}).get("state") != "saved":
                raise ValueError(f"Set it up first: this line goes to {where_of(plan)}, which HQ makes when you press Set it up"
                                 if (plan or {}).get("state") == "ask" else "Not set up, so this line has nowhere to go: ✕ it, or Undo the setup")
            d = domains[x["domain"]]
            if x.get("new_card"):
                err = add_section(d, x["section"], x["new_card"])
                if err:
                    raise ValueError("The section couldn't be made: " + err)
                x["made_section"], x["new_card"] = True, ""
            skill = next(k for k in load_skills(d) if k["name"] == "remember")
            raw = {"kind": x["kind"], "subject": x["section"], "title": x["title"], "text": x["text"]}
            if x.get("key"):
                raw["key"] = x["key"]
            if x["kind"] != "fact":
                raw.pop("key", None)
            if x.get("frame"):
                raw["frame"] = x["frame"]
            if (edits or {}).get("done", "").strip() and x.get("frame") == "goals":
                x["gist"] = " ".join(edits["done"].split())
            if x.get("gist"):
                raw["gist"] = x["gist"]
            values, errors = check_inputs(skill, raw)
            if errors:
                raise ValueError("; ".join(f"{k}: {v}" for k, v in errors.items()))
            home_name = offer["home"]
            me = offer["agent"] if d["name"] == home_name else f"{home_name}/{offer['agent']}"
            rid = start_skill(d, skill, values, started_by=f"agent:{me}", session=offer["session"])
            wait(rid, 60)
            r = get_run(rid)
            if r is None or str(r["outcome"]).startswith("denied"):
                raise ValueError("It wasn't saved: " + (str(r["outcome"])[8:] if r else "the run didn't finish"))
            x.update(state="saved", run=rid, saved_to=path_of(x["domain"], x["section"]))
        else:
            raise ValueError("ok, no or undo")
        save(oid, offer)
        return view(offer)


def news(session: str) -> str:
    """What you decided in this session's trays since the agent last heard (with your next message, once each); a
    skip becomes final then (no more Undo). Once Teach HQ's Save is answered, What it needs' guide comes with it."""
    lines, guide = [], ""
    with LOCK:
        for f in sorted(DIR.glob("*.json")) if DIR.exists() else []:
            try:
                offer = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if offer.get("session") != session:
                continue
            if offer.get("needs"):  # Teach HQ 3a
                if not offer.get("told") and not offer.get("replaced_by") and all(x["state"] != "ask" for x in offer["items"]):
                    word = {"queued": "Yes (HQ makes it: HQ sends it to part-manager itself, its own item; don't send it or ask part-manager for it yourself)", "yours": "Yes, theirs to do (kept in "
                            + path_of(offer["domain"], offer["section"]) + ")", "later": "Later (kept in " + path_of(offer["domain"], offer["section"])
                            + ", offer it again the next time they teach HQ about it)", "no": "No (don't offer it again)"}
                    lines.append("in What it needs, " + "; ".join(f"{x['title']}: {word[x['state']]}" for x in offer["items"]))
                    offer["told"] = True
                    save(offer["id"], offer)
                continue
            changed = False
            for x in offer["items"]:
                if x["state"] == "ask" or x.get("told"):
                    continue
                if x.get("type"):  # step 2e
                    from hq.making import where
                    kind = "section" if x["type"] == "section" else x["type"]
                    if x["type"] == "reads":  # Teach HQ 1b
                        lines.append(f"{x['domain']} reads {x['reads']} now (source {x['domain']}/project, read on your data line)"
                                     if x["state"] == "saved" else f"{x['domain']} doesn't read {x['reads']}, don't offer it again in this chat")
                        if x["state"] != "saved":
                            x["final"] = True
                    elif x["state"] == "saved":
                        more = (f" ({x['name']}/remember and {x['name']}/recall are on your skills list now; "
                                f"sections: {', '.join(n for n, _ in x['sections'])})") if x["type"] == "domain" else ""
                        lines.append(f"made the new {kind} {x['saved_to']}{more}")
                    else:
                        lines.append(f"didn't make the new {kind} {where(x)}, don't offer it again in this chat")
                        x["final"] = True
                    x["told"], changed = True, True
                    continue
                what = x["text"] or x["title"]
                if x["state"] == "saved":
                    made = f" (a new section, {x['section']})" if x.get("made_section") else ""
                    lines.append(f"saved to {x['domain']} › {x['section']}{made}, run #{x['run']}: “{what}”")
                else:
                    lines.append(f"not saved, don't offer it again in this chat: “{what}”")
                    x["final"] = True
                x["told"], changed = True, True
            if changed:
                save(offer["id"], offer)
                if offer.get("teach") and not offer.get("replaced_by") and all(x["state"] != "ask" for x in offer["items"]):
                    guide = teach_guide("What it needs")  # Teach HQ 3: its guide comes once Save is answered
    return " ".join(filter(None, [("From the Save tray, the person " + "; ".join(lines) + ".") if lines else "", guide]))
