"""Toolkits (decisions › Toolkit): general agents and skills that any domain can turn on and make its own. Kept in HQ's
folder, toolkits/<name>/: toolkit.md (name, purpose, its agents and skills, listed like domain.md lists a domain's) and
one file per base, toolkits/<name>/<part>.md. A toolkit belongs to no domain and never runs by itself. Read fresh on
every call: never stored."""
from pathlib import Path

from hq.domains import ROOT, front_matter, load_domains


def folder() -> Path:
    return ROOT / "toolkits"


def load_toolkits() -> list[dict]:
    """Every toolkit, by name. Each: name, purpose, file, parts ([{kind, name, info, file}] agents first)."""
    out = []
    for f in sorted(folder().glob("*/toolkit.md")):
        info = front_matter(f)
        if not info:
            continue
        name = f.parent.name
        parts = []
        for kind, listkey in (("agent", "agents"), ("skill", "skills")):
            for p in info.get(listkey) or []:
                path = f.parent / f"{p}.md"
                base = front_matter(path)
                if base:
                    parts.append({"kind": kind, "name": p, "info": base | {"name": p}, "file": path})
        out.append(info | {"name": name, "file": f, "parts": parts})
    return out


def find_toolkit(name: str) -> dict | None:
    return next((t for t in load_toolkits() if t["name"] == name), None)


def used_by(name: str) -> list[dict]:
    """The domains that have this toolkit on (their domain.md's toolkits lists it)."""
    return [d for d in load_domains() if name in (front_matter(d["folder"] / "domain.md").get("toolkits") or [])]


def base_sections(kind: str, base: dict) -> list[dict]:
    """A base's page shows only what it is (decisions › Display › Toolkits section): What it is · Can start (agents) or
    What it takes · Output (skills) · Data, none of its own. No runs and no buttons: a toolkit is used only through a domain."""
    from hq.parts import agent_sections, skill_sections
    secs = agent_sections(base) if kind == "agent" else skill_sections(base)
    keep = ["What it is", "Can start"] if kind == "agent" else ["What it is", "What it takes", "Output"]
    secs = [s for s in secs if s["title"] in keep]
    if kind == "agent":  # a base can start only its own toolkit's skills and agents; no workflows (C14)
        secs[1]["blocks"][0]["rows"] = [r for r in secs[1]["blocks"][0]["rows"] if r[0] != "Workflows"]
    handed = "what you tell it or hand it, and asks when it needs more" if kind == "agent" else "what it's handed and hands back what it makes"
    secs.append({"title": "Data", "icon": "database", "blocks": [{"type": "text", "text":
        f"None of its own. It works from {handed}. A domain can add its own sources to its version."}]})
    return secs


def check_toolkits(c) -> None:
    """C0, C1, C2 and C14 for every toolkit and its bases; a failure shows in HQ's Ready for you (toolkits are kept in
    HQ's files). C14: a base is generic: no data, no started_by, pre_approved, gates or workflows, and the skills and
    agents it lists are its own toolkit's."""
    from hq.checks import read_front
    hq = next((d for d in c.domains if d["name"] == "hq"), c.domains[0])
    for f in sorted(folder().glob("*/toolkit.md")):
        tk = f.parent.name
        info, err, line = read_front(f)
        if err:
            c.fail(hq, "C0", tk, f, f"toolkits/{tk}/toolkit.md: {err}", line=line, blocked=f"the {tk} toolkit")
            continue
        info = info or {}
        if info.get("name") != tk:
            c.fail(hq, "C2", tk, f, f"toolkit.md says name: {info.get('name')}, but it's kept in toolkits/{tk}", word="name:",
                   blocked=f"the {tk} toolkit")
        own = {"agent": set(info.get("agents") or []), "skill": set(info.get("skills") or [])}
        for p in sorted(f.parent.glob("*.md")):
            if p.name != "toolkit.md" and p.stem not in own["agent"] | own["skill"]:
                c.fail(hq, "C2", p.stem, f, f"toolkits/{tk}/{p.name} is there, but toolkit.md doesn't list {p.stem}, so HQ can't see it",
                       word="agents:", blocked=f"{tk}/{p.stem}")
        for kind in ("agent", "skill"):
            for name in sorted(own[kind]):
                path = f.parent / f"{name}.md"
                part = f"{tk}/{name}"
                blocked = f"{part} can't be used until it's fixed"
                base, err, line = read_front(path)
                if err:
                    c.fail(hq, "C0", part, path, f"{path.name}: {err}", line=line, blocked=blocked)
                    continue
                if base is None:
                    c.fail(hq, "C1", part, f, f"toolkit.md lists {kind} {name}, but there's no file toolkits/{tk}/{name}.md", word=name,
                           blocked=blocked)
                    continue
                if base.get("name") != name:
                    c.fail(hq, "C2", part, path, f"{path.name} says name: {base.get('name')}, but it's listed and filed as {name}",
                           word="name:", blocked=blocked)
                if base.get("toolkit") != tk:
                    c.fail(hq, "C2", part, path, f"{name}’s file says toolkit: {base.get('toolkit')}, but it's kept in the {tk} toolkit",
                           word="toolkit:", blocked=blocked)
                if base.get("data"):
                    first = next(iter(base["data"])) if isinstance(base["data"], dict) else "data"
                    c.fail(hq, "C14", part, path, f"{part} lists source {first}, but a base has no data of its own; "
                                                  "a domain adds its sources to its version", word="data:", blocked=blocked)
                for key, said in (("started_by", "a started_by"), ("pre_approved", "pre-approvals"), ("gates", "gates"),
                                  ("workflows", "workflows")):
                    if base.get(key):
                        c.fail(hq, "C14", part, path, f"{part} has {said}, but a base can't: a domain sets those on its version",
                               word=f"{key}:", blocked=blocked)
                for listkey, tkind in (("skills", "skill"), ("agents", "agent")):
                    for ref in base.get(listkey) or []:
                        if ref not in own[tkind]:
                            c.fail(hq, "C14", part, path, f"{part} lists {tkind} {ref}, but a base can only start its own "
                                                          f"toolkit's {tkind}s ({', '.join(sorted(own[tkind])) or 'none'})",
                                   word=str(ref), blocked=blocked)
                if kind == "skill":
                    from hq.checks import KNOWN_KINDS
                    for iname, i in (base.get("inputs") or {}).items():  # C13, as for any skill
                        if (i or {}).get("kind") not in KNOWN_KINDS:
                            c.fail(hq, "C13", part, path, f"{part}’s input {iname} has kind {(i or {}).get('kind')}, which HQ "
                                                          "doesn't know", word=iname, blocked=blocked)
