"""Read a domain's parts from their files. Read fresh on every call: never stored."""
from pathlib import Path

from hq.domains import front_matter


def load_agents(domain: dict) -> list[dict]:
    """Every agent domain.md lists, from .claude/agents/<name>.md. A missing file is skipped (checks come in step 7)."""
    listed = front_matter(domain["folder"] / "domain.md").get("agents") or []
    agents = []
    for name in listed:
        info = front_matter(domain["folder"] / ".claude" / "agents" / f"{name}.md")
        if info:
            agents.append(info | {"name": name})
    return agents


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
        {"title": "What it is", "icon": "badge", "blocks": [kv([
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
        {"title": "What it is", "icon": "badge", "blocks": [kv([["Purpose", k.get("description", "")], ["How", how]])]},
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
