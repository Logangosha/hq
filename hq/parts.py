"""Read a domain's parts from their files. Read fresh on every call: never stored."""
import json
from pathlib import Path

from hq.domains import front_matter


def load_agents(domain: dict) -> list[dict]:
    """Every agent domain.md lists, from .claude/agents/<name>.md. A missing file is skipped (checks come in step 7).
    A shared skill in its list (`every/recall`, step 12b-1) comes back as one ref per domain it reaches; `skills_said` keeps
    the list as written."""
    listed = front_matter(domain["folder"] / "domain.md").get("agents") or []
    agents = []
    for name in listed:
        info = front_matter(domain["folder"] / ".claude" / "agents" / f"{name}.md")
        if info:
            said = list(info.get("skills") or [])
            if any(is_shared(r) for r in said):
                info["skills"] = expand_skills(domain["name"], name, said, every_skill())
            agents.append(info | {"name": name, "skills_said": said})
    return agents


# Shared skills (step 12b-1, owner 2026-11-14). `every/recall` in an agent's skills list: a toolkit skill named recall, in
# every domain that has its toolkit on and whose version lets this agent start it. The file says it once instead of per
# domain; HQ reads it as one ref per domain (recall at home, garden/recall elsewhere), so every check stays as strict.
SHARED = "every/"


def is_shared(ref) -> bool:
    return isinstance(ref, str) and ref.startswith(SHARED)


def every_skill() -> list[tuple[str, set, list[dict]]]:
    """(domain, its toolkits on, its skills) for every domain, as expand_skills reads them."""
    from hq.domains import load_domains
    return [(d["name"], set(front_matter(d["folder"] / "domain.md").get("toolkits") or []), load_skills(d))
            for d in load_domains()]


def reaches(skill: dict, toolkits_on: set, name: str, caller: str) -> bool:
    """A domain's skill is the shared `name` for this caller: a toolkit version (not renamed) of a toolkit it has on,
    whose started_by lets the caller start it."""
    tk, _, base = str(skill.get("from") or "").partition("/")
    return (skill.get("name") == name == base and tk in toolkits_on
            and caller in [s.get("agent") for s in skill.get("started_by") or [] if isinstance(s, dict)])


def expand_skills(home: str, agent: str, refs: list, every: list[tuple[str, set, list[dict]]]) -> list[str]:
    """An agent's skills list with each `every/name` written out: `name` at home, `<domain>/name` elsewhere, for every domain
    reaches() allows, in domain order. Duplicates are dropped; everything else stays as written."""
    out = []
    for ref in refs:
        if not is_shared(ref):
            out.append(ref)
            continue
        name = ref[len(SHARED):]
        for dom, on, skills in every:
            caller = agent if dom == home else f"{home}/{agent}"
            if any(reaches(k, on, name, caller) for k in skills):
                out.append(name if dom == home else f"{dom}/{name}")
    return list(dict.fromkeys(out))


def load_skills(domain: dict) -> list[dict]:
    """Every skill domain.md lists, from .claude/skills/<name>/SKILL.md; the ones you can run first."""
    listed = front_matter(domain["folder"] / "domain.md").get("skills") or []
    skills = []
    for name in listed:
        info = front_matter(domain["folder"] / ".claude" / "skills" / name / "SKILL.md")
        if info:
            skills.append(info | {"name": name})
    return sorted(skills, key=lambda k: not you_can_run(k))


def you_can_run(part: dict) -> bool:
    return "human" in (part.get("started_by") or [])


def chats_with_you(agent: dict) -> bool:
    """Only agents you can start a session with appear in Agents; workers show in their workflow's Steps."""
    return "human" in (agent.get("started_by") or [])


def starter(s, you="you, in a session") -> str:
    """One started_by entry, in plain words."""
    if s == "human":
        return you
    if isinstance(s, dict) and "agent" in s:
        return s["agent"]
    if isinstance(s, dict) and "workflow" in s:
        w = s["workflow"]
        return f"{w.get('name')} › {w.get('step')}" if isinstance(w, dict) else str(w)
    return str(s)


def from_toolkit(part: dict, kind: str) -> list[dict]:
    """A toolkit part's version (step 20b): the first row of What it is says where it came from and links to the base."""
    tk, _, base = str(part.get("from") or "").partition("/")
    if not base:
        return []
    return [{"type": "link", "icon": "extension", "label": f"From the {tk} toolkit: {base}", "href": f"/toolkit/{tk}/{base}",
             "note": f"this domain's version; HQ builds it from the base and what this domain adds"}]


def agent_sections(a: dict) -> list[dict]:
    """The Agent page's fixed sections that can be real today (decisions › Display › Agents section)."""
    kv = lambda rows: {"type": "keyvalue", "rows": rows}
    join = lambda xs: " · ".join(xs) if xs else "none"
    starters = a.get("started_by") or []
    others = [s for s in starters if s != "human"]
    limits = []
    b = a.get("budget")
    if b:
        note = "" if others else " (nothing else can start it yet)"
        limits.append(["When others start it", f"{b.get('asks', '?')} asks · {b.get('tokens', '?')} tokens per session{note}"])
    if "human" in starters:
        limits.append(["Sessions with you", "No HQ limit (only your Claude plan)"])
    data = a.get("data") or {}
    return [
        {"title": "What it is", "icon": "badge", "blocks": from_toolkit(a, "agent") + [kv([
            ["Purpose", a.get("description", "")], ["Personality", a.get("personality", "")], ["Model", a.get("model", "")]])]},
        {"title": "Can start", "icon": "play_circle", "blocks": [kv([
            ["Skills", join(a.get("skills"))], ["Workflows", join(a.get("workflows"))], ["Agents", join(a.get("agents"))]])]},
        {"title": "Data", "icon": "database", "blocks": [kv([[src, ", ".join(levels)] for src, levels in data.items()])
                                                         if data else {"type": "text", "text": "No data"}]},
        {"title": "Started by", "icon": "start", "blocks": [{"type": "list", "items": [starter(s) for s in starters]}]},
        {"title": "Limits when others start it", "icon": "data_usage", "blocks": [kv(limits)]},
    ]


KIND_WORDS = {"text": "text", "long-text": "long text", "number": "number", "date": "date or time",
              "pick-one": "one of", "pick-list": "some of", "yes-no": "yes or no", "file": "a file"}


def input_rule(i: dict) -> str:
    """One input in plain words: its kind, then its rule, e.g. 'number in $; more than 0'."""
    kind = i.get("kind", "text")
    words = KIND_WORDS.get(kind, kind)
    if kind == "number" and i.get("unit"):
        words += f" in {i['unit']}"
    if kind in ("pick-one", "pick-list") and i.get("options"):
        words += ": " + ", ".join(map(str, i["options"]))
    parts = [words]
    if i.get("default"):
        parts.append(f"starts as {i['default']}")
    if i.get("check"):
        parts.append(i["check"])
    if i.get("optional"):
        parts.append("optional")
    return "; ".join(parts)


def skill_sections(k: dict) -> list[dict]:
    """The Skill page's fixed sections that can be real today (decisions › Display › Skills section)."""
    kv = lambda rows: {"type": "keyvalue", "rows": rows}
    model = k.get("steps") == "model"
    how = f"Model: {k.get('model', '?')}" if model else "Script: no AI, the same every time"
    inputs = k.get("inputs") or {}
    data = k.get("data") or {}
    secs = [
        {"title": "What it is", "icon": "badge", "blocks": from_toolkit(k, "skill") + [kv([["Purpose", k.get("description", "")], ["How", how]])]},
        {"title": "What it takes", "icon": "input", "blocks": [kv([[n, input_rule(i or {})] for n, i in inputs.items()])
                                                               if inputs else {"type": "text", "text": "Nothing"}]},
        {"title": "Output", "icon": "output", "blocks": [{"type": "text", "text": k.get("outputs") or "Nothing listed"}]},
        {"title": "Data", "icon": "database", "blocks": [kv([[src, ", ".join(levels)] for src, levels in data.items()])
                                                         if data else {"type": "text", "text": "No data"}]},
        {"title": "Started by", "icon": "start", "blocks": [{"type": "list", "items": [
            starter(s, "you, with Run") for s in k.get("started_by") or []]}]},
    ]
    if model:
        tokens = (k.get("budget") or {}).get("tokens", "?")
        secs.append({"title": "Limits", "icon": "data_usage", "blocks": [kv([["Per run", f"{tokens} tokens"]])]})
    return secs


KINDS = {"trusted": ("verified", "Trusted: every change needs your OK"),
         "working": ("database", "Working: agents and skills add to it"),
         "drafts": ("edit_note", "Drafts: agents' scratch space"),
         "web": ("public", "Web: a page HQ reads, never writes")}


def web_url(src: dict) -> str | None:
    """A web source's page (step 12c-6): `where: { web: <url> }`, read only, no login."""
    where = src.get("where") if isinstance(src.get("where"), dict) else {}
    return str(where["web"]) if where.get("web") else None


def read_web(url: str, limit: int = 15):
    """Read a web source's page now, as HQ (a plain GET, no login, no cookies): JSON as data, anything else as text.
    Raises RuntimeError with the short reason when it can't."""
    import json as _json
    import urllib.error
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (HQ personal dashboard)", "Accept": "application/json, text/*"})
    try:
        with urllib.request.urlopen(req, timeout=limit) as r:
            body = r.read(2_000_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"the page answered {e.code}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise RuntimeError(f"the page can't be reached ({getattr(e, 'reason', e)})") from None
    try:
        return _json.loads(body)
    except ValueError:
        return body


def load_sources(domain: dict) -> list[dict]:
    """Every source domain.md lists, from sources/<name>.md; trusted first."""
    listed = front_matter(domain["folder"] / "domain.md").get("sources") or []
    sources = []
    for name in listed:
        info = front_matter(domain["folder"] / "sources" / f"{name}.md")
        if info:
            sources.append(info | {"name": name})
    order = list(KINDS)
    return sorted(sources, key=lambda s: order.index(s.get("kind")) if s.get("kind") in order else len(order))


def source_path(domain: dict, src: dict) -> Path | None:
    """A local source's file or folder; None if it lives behind a connector or a link."""
    where = src.get("where") or {}
    return domain["folder"] / where["folder"] if isinstance(where, dict) and "folder" in where else None


def is_definitions(src: dict) -> bool:
    """HQ's definitions (step 17): every domain's definition files, changed only by HQ's part skills after your OK."""
    return isinstance(src.get("where"), dict) and "definitions" in src["where"]


def count_items(path: Path) -> str:
    """How much is in a local source, never what: rows in a JSON list, else files."""
    if path.is_dir():
        return f"{sum(1 for _ in path.iterdir())} files"
    if path.suffix == ".json":
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return f"{len(data)} rows" if isinstance(data, list) else "1 item"
        except (OSError, json.JSONDecodeError):
            return "can't be read"
    return "1 file"


def act_line(domain: dict, sname: str, acts: list) -> str:
    """Each act and the gate it waits at: "send (waits at send-check)", or that it has none and is refused (C6)."""
    from hq.runner import action_gate
    out = []
    for a in acts:
        g = action_gate(domain, sname, str(a))
        out.append(f"{a} (waits at {g['name']})" if g else f"{a} (no action gate, so it's refused)")
    return ", ".join(out)


def source_sections(domain: dict, src: dict) -> list[dict]:
    """The Source page's fixed sections (decisions › Display › Data section)."""
    kv = lambda rows: {"type": "keyvalue", "rows": rows}
    path = source_path(domain, src)
    reachable = path is not None and path.exists()
    place = src["where"]["folder"] if path else str(src.get("where", ""))
    where = src.get("where") if isinstance(src.get("where"), dict) else {}
    levels = src.get("levels") or {}
    lives = None
    if is_definitions(src):
        from hq.domains import load_domains
        doms = load_domains()
        lives = [{"type": "status", "state": "ok", "text": f"Reachable: {len(doms)} domain folders"},
                 kv([["Place", "every domain in domains.yaml: " + ", ".join(d["name"] for d in doms)]])]
        can = [["Read", "yes, outside each domain's data/"], ["Write", "never directly, only through HQ's part skills"],
               ["Act", act_line(domain, src["name"], levels["act"]) if levels.get("act") else "nothing"]]
    elif "web" in where:  # a web page (12c-6): read when a run needs it, never written
        lives = [{"type": "status", "state": "ok", "text": "Read from the web when a run needs it, as HQ, no login"},
                 kv([["Place", str(where["web"])]])]
        tools = lambda lv: ", ".join(levels.get(lv) or [])
        can = [["Read", ", ".join(k for k, lv in (src.get("used_by") or {}).items() if "read" in (lv or [])) or "no one"],
               ["Write", "never: a web page is read only"], ["Act", "nothing"]]
    elif "memory" in where:  # a domain's memory (step 23b): HQ creates it on the first write
        from hq.memory import count, memory_path
        mpath = memory_path(domain, src)
        lives = [{"type": "status", "state": "ok",
                  "text": "Reachable: the file is there" if mpath.exists() else "Reachable: HQ makes it on the first save"},
                 kv([["Place", where["memory"]], ["Now", count(mpath)]])]
        can = [["Read", "only what HQ's search finds for each run, never the whole memory"],
               ["Write", "memory actions (add, close, status, pin, archive), checked by HQ; nothing is ever deleted"],
               ["Act", "nothing, so no gate is needed"]]
    elif "connector" in where:  # behind a connector: reachable when Claude Code says it's on
        from hq.connectors import HEALTH_WORDS, health, load_connectors
        conn = next((k for k in load_connectors() if k["name"] == where["connector"]), None)
        h = health(conn) if conn else "off"
        lives = [{"type": "status", "state": "ok" if h == "ok" else "waiting" if h == "checking" else "failed",
                  "text": (f"Reachable: {where['connector']} is on" if h == "ok" else
                           f"Can't be reached: {where['connector']}: {HEALTH_WORDS[h].lower()}" if conn else
                           f"Can't be reached: there's no connector {where['connector']}")},
                 kv([["Through", f"{where['connector']} ({conn.get('service', '')} connector)" if conn else where["connector"]],
                     ["Login", f"{conn.get('account', '')} ({conn.get('login', '')})" if conn else ""], ["Place", str(where.get("place", ""))]])]
        tools = lambda lv: ", ".join(levels.get(lv) or [])
        can = [["Read", tools("read") or "no"], ["Write", tools("write") or "no one writes it"],
               ["Act", act_line(domain, src["name"], levels["act"]) if levels.get("act") else
                "nothing; the connector's other tools are acts, so no one can use them yet"]]
    shape = src.get("shape", "")
    one = "a row: " + " · ".join(shape["row"]) if isinstance(shape, dict) and "row" in shape else str(shape)
    used_by = src.get("used_by") or {}
    writes = any("write" in lv for lv in used_by.values())
    trusted = src.get("kind") == "trusted"
    acts = (src.get("levels") or {}).get("act")
    history = src.get("history", "none")
    return [
        {"title": "What it is", "icon": "badge", "blocks": [kv([
            ["Purpose", src.get("purpose", "")], ["Kind", KINDS.get(src.get("kind"), ("", src.get("kind", "")))[1]]])]},
        {"title": "Where it lives", "icon": "place", "blocks": lives or [
            {"type": "status", "state": "ok" if reachable else "failed",
             "text": "Reachable: the file is there" if reachable else "Can't be reached: the file is missing"},
            kv([["Place", place]])]},
        {"title": "What's in it", "icon": "table_rows", "blocks": [kv(
            [["One item", "an email" if one == "message" else one]] + ([["Now", count_items(path)]] if reachable else []))]},
        {"title": "What can be done", "icon": "rule", "blocks": [kv(can) if lives else kv([
            ["Read", "yes"],
            ["Write", ("yes, with your OK each time" if trusted else "yes") if writes else "no one writes it"],
            ["Act", act_line(domain, src["name"], acts) if acts else "nothing, so no gate is needed"]])]},
        {"title": "Used by", "icon": "database", "blocks": [kv([[who, ", ".join(lv)] for who, lv in used_by.items()])
                                                            if used_by else {"type": "text", "text": "Nothing uses it"}]},
        {"title": "Old versions", "icon": "history", "blocks": [{"type": "text", "text":
            "Not kept" if history == "none" else ("Kept in git" if history == "git" else f"Kept by {history}")}]},
    ]
