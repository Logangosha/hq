"""Toolkits (decisions › Toolkit): general agents and skills that any domain can turn on and make its own. Kept in HQ's
folder, toolkits/<name>/: toolkit.md (name, purpose, its agents and skills, listed like domain.md lists a domain's) and
one file per base, toolkits/<name>/<part>.md. A toolkit belongs to no domain and never runs by itself. Read fresh on
every call: never stored.

A domain turns a toolkit on in its domain.md (toolkits: [legal]) and keeps a version of each part,
<domain>/toolkits/<toolkit>/<part>.md, holding only what it adds (just `from: legal/lawyer` and its domain, if it's used
as is). HQ builds base + version into the domain's .claude/agents/<name>.md or .claude/skills/<name>/SKILL.md, which
Claude Code runs and every other part of HQ reads like any agent or skill (build_versions, on every round of checks, so
before anything runs)."""
from pathlib import Path

import yaml

import hq.domains as domains
from hq.domains import front_matter, load_domains

BUILT = "# Built by HQ from the {tk} toolkit's {base} and this domain's toolkits/{tk}/{base}.md. Don't edit it: change those."


def folder() -> Path:
    return domains.ROOT / "toolkits"  # read at call time: check-parts swaps HQ's root for a copy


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


class Found:
    """Failures found before HQ's catalog is read (toolkits are checked and versions built first, so the catalog reads
    the built files); run_checks hands them on to the catalog."""

    def __init__(self):
        self.domains = load_domains()
        self.calls = []
        self.broken = set()  # (domain, part) that failed: not built

    def fail(self, d, rule, part, path, what, word=None, line=None, blocked=None):
        self.calls.append((d, rule, part, path, what, word, line, blocked))
        self.broken.add((d["name"], part))


def body_of(path: Path) -> str:
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    return text.split("---", 2)[2].strip() if text.startswith("---") and text.count("---") >= 2 else ""


def version_files(d: dict) -> list[Path]:
    """A domain's version files. HQ's own folder holds the toolkits themselves, so in v1 HQ has no versions there."""
    return [] if d["folder"] == domains.ROOT else sorted((d["folder"] / "toolkits").glob("*/*.md"))


def built_name(version: dict, base: str) -> str:
    return version.get("name") or base


def merge_inputs(base: dict, mine: dict) -> dict:
    """A version adds input choices and defaults (C16 keeps the rest): options are the base's plus its own."""
    out = {}
    for name, i in (base or {}).items():
        i, add = dict(i or {}), (mine or {}).get(name) or {}
        if add.get("options"):
            i["options"] = list(i.get("options") or []) + [o for o in add["options"] if o not in (i.get("options") or [])]
        for k, v in add.items():
            if k != "options" and (k == "default" or k not in i):
                i[k] = v
        out[name] = i
    for name, i in (mine or {}).items():
        out.setdefault(name, i)
    return out


def build(kind: str, tk: dict, base: dict, version: dict, names: dict, base_body: str, body: str) -> str:
    """Base + version as the file Claude Code runs. Everything the base says is kept; the version's personality and
    instructions come after the base's, its sources, skills and agents on top of the base's; model and budget replace."""
    own = lambda refs: [names.get(r, r) for r in refs or []]  # the base's own toolkit parts, by their names here
    plus = lambda a, b: a + [x for x in b or [] if x not in a]
    fm = {"name": built_name(version, base["name"]), "description": base.get("description", ""),
          "domain": version["domain"], "from": f"{tk['name']}/{base['name']}"}
    if kind == "agent":
        fm["personality"] = "; ".join(x for x in (base.get("personality"), version.get("personality")) if x)
    fm["model"] = version.get("model") or base.get("model")
    if kind == "skill":
        fm["inputs"] = merge_inputs(base.get("inputs"), version.get("inputs"))
        fm["steps"] = base.get("steps")
        fm["outputs"] = base.get("outputs", "")
    fm["skills"] = plus(own(base.get("skills")), version.get("skills"))
    if kind == "agent":
        fm["agents"] = plus(own(base.get("agents")), version.get("agents"))
        fm["workflows"] = list(version.get("workflows") or [])
    if version.get("data"):
        fm["data"] = version["data"]
    starters = list(version.get("started_by") or ["human"])
    if kind == "skill":  # the toolkit's own agents that list this skill may start it (C3)
        for p in tk["parts"]:
            who = {"agent": names.get(p["name"], p["name"])}
            if p["kind"] == "agent" and base["name"] in (p["info"].get("skills") or []) and who not in starters:
                starters.append(who)
    fm["started_by"] = starters
    if version.get("pre_approved"):
        fm["pre_approved"] = version["pre_approved"]
    if version.get("budget") or base.get("budget"):
        fm["budget"] = version.get("budget") or base.get("budget")
    text = yaml.safe_dump(fm, sort_keys=False, allow_unicode=True, width=1000, default_flow_style=None)
    return ("---\n" + BUILT.format(tk=tk["name"], base=base["name"]) + "\n" + text + "---\n"
            + "\n\n".join(x for x in (base_body, body) if x) + "\n")


ADDS = {"from", "domain", "name", "personality", "model", "budget", "data", "skills", "agents", "started_by", "pre_approved"}
ADDS_BY_KIND = {"agent": {"workflows"}, "skill": {"inputs"}}


def check_adds(c, d: dict, name: str, path: Path, base: dict, v: dict) -> None:
    """C16: a version adds, never rewrites. It may add personality, instructions, sources, skills, agents and input
    choices, and replace the model and budget; whatever else the base says (its description, steps, outputs, each
    input's kind and check) it keeps. Its skills and agents lists only add, so it can't drop the base's."""
    part = base["name"]
    for k in sorted(set(v) - ADDS - ADDS_BY_KIND[base["kind"]]):
        if k in base["info"]:
            c.fail(d, "C16", name, path, f"{name} sets {k}, but a version may replace only the model and budget; "
                                         f"it keeps the base's {k}", word=f"{k}:")
    mine = v.get("inputs") or {}
    for iname, i in mine.items() if isinstance(mine, dict) and base["kind"] == "skill" else []:
        was = (base["info"].get("inputs") or {}).get(iname)
        if was is None:
            continue  # a new input of its own
        was = was or {}
        if not i:
            c.fail(d, "C16", name, path, f"{name} drops the base's input {iname}; a version can only add to "
                                         f"{part}'s inputs", word=f"{iname}:")
            continue
        for k, said in (("kind", "kind"), ("check", "check"), ("unit", "unit")):
            if k in i and k in was and i[k] != was[k]:
                c.fail(d, "C16", name, path, f"{name} changes the {said} of the base's input {iname} ({was[k]} → "
                                             f"{i[k]}); a version keeps the base's {said}s", word=f"{iname}:")
        if i.get("optional") and not was.get("optional"):
            c.fail(d, "C16", name, path, f"{name} makes the base's input {iname} optional; a version can't loosen "
                                         f"{part}'s checks", word=f"{iname}:")


def built_path(d: dict, kind: str, name: str) -> Path:
    if kind == "agent":
        return d["folder"] / ".claude" / "agents" / f"{name}.md"
    return d["folder"] / ".claude" / "skills" / name / "SKILL.md"


def build_versions(c: Found) -> None:
    """Check each domain's versions (C15, C2) and build every one that passes into the file Claude Code runs (C17: the
    built file always equals base + version). A version whose base or itself fails a check isn't built: its old built
    file, if any, stays as it was until it's fixed. A file there that HQ didn't build is never overwritten."""
    from hq.checks import read_front
    kits = {t["name"]: t for t in load_toolkits()}
    for d in c.domains:
        dpath = d["folder"] / "domain.md"
        info = front_matter(dpath)
        on = info.get("toolkits") or []
        listed = {"agent": set(info.get("agents") or []), "skill": set(info.get("skills") or [])}
        for tk in on:
            if tk not in kits:
                c.fail(d, "C15", tk, dpath, f"domain.md turns on toolkit {tk}, but there's no toolkits/{tk}", word=tk,
                       blocked=f"{tk} in {d['name']}")
                continue
            for p in kits[tk]["parts"]:
                if not (d["folder"] / "toolkits" / tk / f"{p['name']}.md").exists():
                    c.fail(d, "C15", p["name"], dpath, f"{tk} is on in {d['name']}, but {d['name']} has no version of "
                                                       f"{p['name']} (toolkits/{tk}/{p['name']}.md)", word=tk)
        versions = []
        for path in version_files(d):
            tk, base_name = path.parent.name, path.stem
            v, err, line = read_front(path)
            if err:
                c.fail(d, "C0", base_name, path, f"toolkits/{tk}/{path.name}: {err}", line=line)
                continue
            v = v or {}
            name = built_name(v, base_name)
            blocked = f"{name} can't be used until it's fixed"
            kit = kits.get(tk)
            base = next((p for p in kit["parts"] if p["name"] == base_name), None) if kit else None
            if v.get("from") != f"{tk}/{base_name}":
                c.fail(d, "C15", name, path, f"toolkits/{tk}/{path.name} says from: {v.get('from')}, but it's kept as the "
                                             f"version of {tk}/{base_name}", word="from:", blocked=blocked)
            elif tk not in on:
                c.fail(d, "C15", name, path, f"{name} says from: {tk}/{base_name}, but {d['name']}'s domain.md doesn't turn on "
                                             f"{tk} (toolkits)", word="from:", blocked=blocked)
            elif base is None:
                c.fail(d, "C15", name, path, f"{name} says from: {tk}/{base_name}, but {tk} has no {base_name}", word="from:",
                       blocked=blocked)
            elif v.get("domain") != d["name"]:
                c.fail(d, "C2", name, path, f"{name}’s version says domain: {v.get('domain')}, but it's kept in {d['name']}",
                       word="domain:", blocked=blocked)
            elif name not in listed[base["kind"]]:
                c.fail(d, "C2", name, path, f"toolkits/{tk}/{path.name} is there, but domain.md's {base['kind']}s doesn't list "
                                            f"{name}, so HQ can't see it", word="from:", blocked=blocked)
            else:
                check_adds(c, d, name, path, base, v)  # C16; a version that fails it isn't built
                versions.append((kit, base, v, path))
        for kit, base, v, path in versions:
            name = built_name(v, base["name"])
            out = built_path(d, base["kind"], name)
            if out.exists() and front_matter(out).get("from") != f"{kit['name']}/{base['name']}":
                c.fail(d, "C2", name, path, f"{name} would be built from {kit['name']}/{base['name']}, but "
                                            f"{out.relative_to(d['folder']).as_posix()} is already there and HQ didn't build it",
                       word="from:", blocked=f"{name} from {kit['name']} isn't built")
                continue
            if ("hq", f"{kit['name']}/{base['name']}") in c.broken or (d["name"], name) in c.broken:
                continue  # its base or itself fails a check: nothing is built
            names = {b["name"]: built_name(x, b["name"]) for k, b, x, _ in versions if k["name"] == kit["name"]}
            text = build(base["kind"], kit, base["info"], v, names, body_of(base["file"]), body_of(path))
            try:
                if not out.exists() or out.read_text(encoding="utf-8") != text:
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_text(text, encoding="utf-8", newline="\n")
            except OSError as e:
                c.fail(d, "C17", name, path, f"{name}’s built file can't be written ({e.strerror}), so it may still be the old one",
                       blocked=blocked)


def versions_in(d: dict) -> list[dict]:
    """A domain's versions, each: toolkit, base, name (its name here), kind, specific (it adds anything to the base)."""
    kits = {t["name"]: t for t in load_toolkits()}
    out = []
    for path in version_files(d):
        v = front_matter(path)
        kit = kits.get(path.parent.name)
        base = next((p for p in kit["parts"] if p["name"] == path.stem), None) if kit else None
        if base:
            out.append({"toolkit": kit["name"], "base": path.stem, "name": built_name(v, path.stem), "kind": base["kind"],
                        "specific": bool(set(v) - {"from", "domain"} or body_of(path))})
    return out
