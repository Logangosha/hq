"""Toolkits (decisions › Toolkit): a package of agents, skills, workflows and gates that any domain can turn on and
make its own (workflows and gates too: owner, 2026-12-07). Kept in HQ's
folder, toolkits/<name>/: toolkit.md (name, purpose, its parts, listed like domain.md lists a domain's) and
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
        for kind, listkey in KINDS:
            for p in info.get(listkey) or []:
                path = f.parent / f"{p}.md"
                base = front_matter(path)
                if base:
                    parts.append({"kind": kind, "name": p, "info": base | {"name": p}, "file": path})
        out.append(info | {"name": name, "file": f, "parts": parts})
    return out


KINDS = (("agent", "agents"), ("skill", "skills"), ("workflow", "workflows"), ("gate", "gates"))  # a toolkit is a package of
# what a domain can use, workflows and gates too (owner, 2026-12-07: *workflows are naturally a part of this*)


def find_toolkit(name: str) -> dict | None:
    return next((t for t in load_toolkits() if t["name"] == name), None)


def used_by(name: str) -> list[dict]:
    """The domains that have this toolkit on (their domain.md's toolkits lists it)."""
    return [d for d in load_domains() if name in (front_matter(d["folder"] / "domain.md").get("toolkits") or [])]


def base_sections(kind: str, base: dict) -> list[dict]:
    """A base's page shows only what it is (decisions › Display › Toolkits section): What it is · Can start (agents) or
    What it takes · Output (skills) · Data, none of its own. No runs and no buttons: a toolkit is used only through a domain."""
    from hq.parts import agent_sections, skill_sections
    if kind in ("workflow", "gate"):  # used as is in each domain that turns the toolkit on
        what = base.get("purpose", "")
        return [{"title": "What it is", "icon": "badge", "blocks": [{"type": "keyvalue", "rows": [
            ["Purpose", what], ["Kind", f"{kind.capitalize()}: each domain that turns the toolkit on gets it as is"]]}]}]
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
        own = {kind: set(info.get(listkey) or []) for kind, listkey in KINDS}
        for p in sorted(f.parent.glob("*.md")):
            if p.name != "toolkit.md" and not any(p.stem in x for x in own.values()):
                c.fail(hq, "C2", p.stem, f, f"toolkits/{tk}/{p.name} is there, but toolkit.md doesn't list {p.stem}, so HQ can't see it",
                       word="agents:", blocked=f"{tk}/{p.stem}")
        for kind, _ in KINDS:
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
                if kind in ("workflow", "gate"):
                    continue  # used as is in each domain that turns the toolkit on: its steps, starters and choices are its own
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
    return split_md(path.read_text(encoding="utf-8").replace("\r\n", "\n"))[1]


def split_md(text: str) -> tuple[dict, str]:
    """(front matter, the text under it) of a part's file."""
    if not text.startswith("---") or text.count("---") < 2:
        return {}, text.strip()
    _, fm, body = text.split("---", 2)
    try:
        info = domains.load_yaml(fm) or {}
    except Exception:
        info = {}
    return (info if isinstance(info, dict) else {}), body.strip()


# Changing a base (step 20d). HQ keeps each base as you last OK'd it, in data/toolkit-bases/<toolkit>/<part>.md, and
# builds every domain's version from that copy. Editing a base doesn't reach any domain: it waits in HQ's Ready for you
# until you OK it, after HQ has re-checked and re-tested every domain's version with it (review). OK: all of them are
# rebuilt together. No: the base goes back to what you last OK'd. A base seen for the first time counts as OK'd.

def ok_dir() -> Path:
    return domains.ROOT / "data" / "toolkit-bases"


def ok_text(tk: str, part: str, path: Path) -> str:
    """The base as you last OK'd it: its .md, or a script skill's .py (23b)."""
    f = ok_dir() / tk / f"{part}{path.suffix}"
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(path.read_text(encoding="utf-8").replace("\r\n", "\n"), encoding="utf-8", newline="\n")
    return f.read_text(encoding="utf-8")


def as_ok(t: dict) -> dict:
    """A toolkit with each base as you last OK'd it (info and body), which is what domains' versions are built from."""
    parts = []
    for p in t["parts"]:
        info, body = split_md(ok_text(t["name"], p["name"], p["file"]))
        py = p["file"].with_suffix(".py")
        parts.append(p | {"info": info | {"name": p["name"]}, "body": body,
                          "script": ok_text(t["name"], p["name"], py) if py.exists() else None})
    return t | {"parts": parts}


def pending_changes() -> list[dict]:
    """Bases changed since you last OK'd them: [{toolkit, part, kind, ok, now}]."""
    out = []
    for t in load_toolkits():
        for p in t["parts"]:
            now = p["file"].read_text(encoding="utf-8").replace("\r\n", "\n")
            was = ok_text(t["name"], p["name"], p["file"])
            py = p["file"].with_suffix(".py")
            if py.exists():  # a script skill's code is part of its base
                now += "\n# run.py\n" + py.read_text(encoding="utf-8").replace("\r\n", "\n")
                was += "\n# run.py\n" + ok_text(t["name"], p["name"], py)
            if now != was:
                out.append({"toolkit": t["name"], "part": p["name"], "kind": p["kind"], "ok": was, "now": now})
    return out


def text_diff(old: str, new: str) -> list[str]:
    """The lines that change, as +/- lines with one line of context, for the change block."""
    import difflib
    return [l for l in difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=1)
            if not l.startswith(("---", "+++", "@@"))]


def review(tk: str, part: str) -> dict:
    """What the change to this base would do, in a scratch copy of every domain's definition files with the new base
    OK'd: for each domain that has the toolkit on, the checks that newly fail, HQ's reach tests on each of its versions
    of the toolkit's agents (no AI), and what changes in its built files. Nothing real is touched.
    Returns {"base": [failures of the base itself], "domains": [{domain, title, fails, tests, changes}], "ok": bool}."""
    import shutil
    import tempfile
    import hq.checks as checks
    from hq.drafts import definition_files, key
    before = {key(f) for f in checks.run_checks()}
    users = used_by(tk)
    real_built = {}
    for d in users:
        for v in versions_in(d):
            if v["toolkit"] == tk:
                p = built_path(d, v["kind"], v["name"])
                real_built[(d["name"], v["name"])] = p.read_text(encoding="utf-8") if p.exists() else ""
    where = lambda dom, fol: fol.relative_to(domains.ROOT).as_posix() if fol.is_relative_to(domains.ROOT) else f"elsewhere/{dom}"
    out = {"base": [], "domains": []}
    with tempfile.TemporaryDirectory() as tmp:
        top = Path(tmp)
        lines = []
        for d in load_domains():
            rel = where(d["name"], d["folder"])
            for f in definition_files(d["folder"]):
                (top / rel / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(d["folder"] / f, top / rel / f)
            lines.append(f"{d['name']}: {rel}")
        (top / "domains.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")
        for f in ok_dir().glob("*/*.*"):  # every other base as you last OK'd it; this one as it is now
            if (f.parent.name, f.stem) != (tk, part):
                (top / "data" / "toolkit-bases" / f.parent.name).mkdir(parents=True, exist_ok=True)
                shutil.copyfile(f, top / "data" / "toolkit-bases" / f.parent.name / f.name)
        saved = domains.ROOT, domains.DOMAIN_LIST, checks.ROOT
        domains.ROOT, domains.DOMAIN_LIST, checks.ROOT = top, top / "domains.yaml", top
        try:
            # in the copy, this base counts as OK'd as it is now (it has no OK'd copy there)
            after = [f for f in checks.run_checks() if key(f) not in before]
            from hq.trial import test_reach
            for d in [x for x in load_domains() if x["name"] in {u["name"] for u in users}]:
                mine = [v for v in versions_in(d) if v["toolkit"] == tk]
                names = {v["name"] for v in mine}
                fails = [f for f in after if f["domain"] == d["name"]]
                tests = []
                from hq.parts import load_agents
                for a in load_agents(d):
                    if a["name"] not in names:
                        continue
                    for k in a.get("skills") or []:
                        tests.append(f"{d['name']}/{a['name']} · skill {k} · allowed")
                    for ref, levels in (a.get("data") or {}).items():
                        for lv in levels:
                            if lv in ("read", "write"):
                                tests.append(f"{d['name']}/{a['name']} · {ref}: {lv} · allowed")
                    other = next((f"{x['name']}/{s}" for x in load_domains() if x["name"] not in (d["name"], "hq")
                                  for s in (front_matter(x["folder"] / "domain.md").get("sources") or [])
                                  if f"{x['name']}/{s}" not in (a.get("data") or {})), None)
                    if other:
                        tests.append(f"{d['name']}/{a['name']} · {other}: read · refused")
                results = []
                for t in tests:
                    passed, got, *_ = test_reach(t.split(" · "))
                    results.append({"test": t, "passed": passed, "got": got})
                changes = []
                for v in mine:
                    p = built_path(d, v["kind"], v["name"])
                    new = p.read_text(encoding="utf-8") if p.exists() else ""
                    diff = text_diff(real_built.get((d["name"], v["name"]), ""), new)
                    if diff:
                        changes.append({"file": p.relative_to(d["folder"]).as_posix(), "lines": diff})
                out["domains"].append({"domain": d["name"], "title": d["title"], "fails": fails, "tests": results,
                                       "changes": changes})
            out["base"] = [f for f in after if f["domain"] == "hq" and str(f["part"]).startswith(f"{tk}/")]
        finally:
            domains.ROOT, domains.DOMAIN_LIST, checks.ROOT = saved
    out["ok"] = not out["base"] and all(not x["fails"] and all(t["passed"] for t in x["tests"]) for x in out["domains"])
    return out


def decide(tk: str, part: str, choice: str) -> None:
    """OK: the base as it is now becomes the OK'd one, and every domain's version is rebuilt with it, together (the next
    round of checks). No: the base file goes back to what you last OK'd."""
    t = find_toolkit(tk)
    p = next(p for p in t["parts"] if p["name"] == part)
    for src in [p["file"]] + [x for x in [p["file"].with_suffix(".py")] if x.exists()]:
        f = ok_dir() / tk / f"{part}{src.suffix}"
        if choice == "ok":
            f.write_text(src.read_text(encoding="utf-8").replace("\r\n", "\n"), encoding="utf-8", newline="\n")
        elif f.exists():
            src.write_text(f.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    import hq.checks as checks
    checks.run_checks()  # rebuilds every version from the OK'd base


def versions_dir(d: dict) -> Path:
    """Where a domain keeps its toolkit versions: its toolkits/ folder. HQ's own folder holds the toolkits themselves, so
    HQ keeps its versions in toolkit-versions/ (owner, 2026-12-04: hq is set up for building like any domain)."""
    return d["folder"] / ("toolkit-versions" if d["folder"] == domains.ROOT else "toolkits")


def version_files(d: dict) -> list[Path]:
    """A domain's version files."""
    return sorted(versions_dir(d).glob("*/*.md"))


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
    if kind in ("workflow", "gate"):  # used as is: the base, in this domain
        fm = {"name": built_name(version, base["name"]), "domain": version["domain"], "from": f"{tk['name']}/{base['name']}"}
        fm |= {k: v for k, v in base.items() if k not in ("name", "toolkit", "domain")}
        text = yaml.safe_dump(fm, sort_keys=False, allow_unicode=True, width=1000, default_flow_style=None)
        return "---\n" + BUILT.format(tk=tk["name"], base=base["name"]) + "\n" + text + "---\n" + base_body + "\n"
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
ADDS_BY_KIND = {"agent": {"workflows"}, "skill": {"inputs"}, "workflow": set(), "gate": set()}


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
    if kind in ("workflow", "gate"):
        return d["folder"] / f"{kind}s" / f"{name}.md"
    if kind == "agent":
        return d["folder"] / ".claude" / "agents" / f"{name}.md"
    return d["folder"] / ".claude" / "skills" / name / "SKILL.md"


def build_versions(c: Found) -> None:
    """Check each domain's versions (C15, C2) and build every one that passes into the file Claude Code runs (C17: the
    built file always equals base + version). A version whose base or itself fails a check isn't built: its old built
    file, if any, stays as it was until it's fixed. A file there that HQ didn't build is never overwritten."""
    from hq.checks import read_front
    kits = {t["name"]: as_ok(t) for t in load_toolkits()}  # built from each base as you last OK'd it (20d)
    for d in c.domains:
        dpath = d["folder"] / "domain.md"
        info = front_matter(dpath)
        on = info.get("toolkits") or []
        listed = {kind: set(info.get(listkey) or []) for kind, listkey in KINDS}
        for tk in on:
            if tk not in kits:
                c.fail(d, "C15", tk, dpath, f"domain.md turns on toolkit {tk}, but there's no toolkits/{tk}", word=tk,
                       blocked=f"{tk} in {d['name']}")
                continue
            for p in kits[tk]["parts"]:
                if not (versions_dir(d) / tk / f"{p['name']}.md").exists():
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
            text = build(base["kind"], kit, base["info"], v, names, base["body"], body_of(path))
            code = base.get("script")  # a script skill's base: toolkits/<tk>/<base>.py, as OK'd, built as its run.py (23b)
            try:
                if not out.exists() or out.read_text(encoding="utf-8") != text:
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_text(text, encoding="utf-8", newline="\n")
                if base["kind"] == "skill" and code is not None:
                    run = out.parent / "run.py"
                    if not run.exists() or run.read_text(encoding="utf-8") != code:
                        run.write_text(code, encoding="utf-8", newline="\n")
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


# Turning a toolkit off in a domain, and removing a toolkit (step 20e). Both start from a button and wait on a review
# page; nothing changes until you OK it. A plan says what goes (files removed whole), what HQ changes to take out the
# other side of each link (a source's used_by, a skill's started_by: no judgment needed), and what still uses the parts
# and must change first (a workflow step, an agent that lists one): while any of those is left, there's no OK.

import re


def drop_item(text: str, key: str, item: str) -> str:
    """Take one bare name out of a one-line list, e.g. agents: [financial-adviser, lawyer]."""
    def fix(m):
        items = [x.strip() for x in m.group(2).split(",") if x.strip() and x.strip() != item]
        return f"{m.group(1)}[{', '.join(items)}]"
    return re.sub(rf"(?m)^({key}:[ \t]*)\[([^\]\n]*)\]", fix, text, count=1)


def drop_starter(text: str, refs: set) -> str:
    """Take { agent: <ref> } out of started_by, written on one line or as - lines."""
    for ref in refs:
        r = re.escape(ref)
        text = re.sub(rf",[ \t]*\{{[ \t]*agent:[ \t]*{r}[ \t]*\}}", "", text)
        text = re.sub(rf"\[[ \t]*\{{[ \t]*agent:[ \t]*{r}[ \t]*\}}[ \t]*,?[ \t]*", "[", text)
        text = re.sub(rf"(?m)^[ \t]*-[ \t]*\{{[ \t]*agent:[ \t]*{r}[ \t]*\}}[ \t]*\n", "", text)
    return text


def drop_user(text: str, refs: set) -> str:
    """Take <ref>: [levels] out of a source's used_by."""
    for ref in refs:
        text = re.sub(rf"(?m)^[ \t]+{re.escape(ref)}:[ \t]*\[[^\]\n]*\][ \t]*(#.*)?\n", "", text)
    return text


def turn_off_plan(d: dict, tk: str) -> dict:
    """What turning tk off in domain d does: {"goes": [paths], "edits": {path: new text}, "blockers": [lines],
    "links": [lines]}."""
    from hq.parts import load_agents, load_skills, load_sources
    from hq.workflows import load_workflows
    mine = [v for v in versions_in(d) if v["toolkit"] == tk]
    names = {v["name"] for v in mine}
    goes = [p for p in version_files(d) if p.parent.name == tk]
    for v in mine:
        p = built_path(d, v["kind"], v["name"])
        if p.exists() and front_matter(p).get("from") == f"{tk}/{v['base']}":
            goes.append(p)
            if (p.parent / "run.py").exists() and v["kind"] == "skill":  # built with it (23b)
                goes.append(p.parent / "run.py")
    edits, blockers, links = {}, [], []
    dmd = d["folder"] / "domain.md"
    text = drop_item(dmd.read_text(encoding="utf-8").replace("\r\n", "\n"), "toolkits", tk)
    for v in mine:
        text = drop_item(text, v["kind"] + "s", v["name"])
    edits[dmd] = text
    for x in load_domains():
        refs = names if x["name"] == d["name"] else set()
        refs = refs | {f"{d['name']}/{n}" for n in names}
        seen = lambda ref: ref in refs
        for w in load_workflows(x):
            for step, spec in (w.get("steps") or {}).items():
                who = (spec or {}).get("agent") or (spec or {}).get("skill")
                if who and seen(str(who)):
                    blockers.append(f"{x['title']} › workflow {w['name']}: its step {step} is done by {who}")
        for a in load_agents(x):
            if x["name"] == d["name"] and a["name"] in names:
                continue
            for k in ("agents", "skills"):  # as written: `every/recall` lets go of a domain by itself (12b-1)
                for ref in a.get("skills_said" if k == "skills" else k) or []:
                    if seen(str(ref)):
                        blockers.append(f"{x['title']} › agent {a['name']} lists {ref} in its {k}")
        for k in load_skills(x):
            path = x["folder"] / ".claude" / "skills" / k["name"] / "SKILL.md"
            if x["name"] == d["name"] and k["name"] in names:
                continue
            for ref in k.get("skills") or []:
                if seen(str(ref)):
                    blockers.append(f"{x['title']} › skill {k['name']} lists {ref} in its skills")
            starters = {s["agent"] for s in k.get("started_by") or [] if isinstance(s, dict) and seen(str(s.get("agent")))}
            if starters:
                edits[path] = drop_starter(edits.get(path) or path.read_text(encoding="utf-8").replace("\r\n", "\n"), starters)
                links.append(f"{x['title']} › skill {k['name']}: started_by loses {', '.join(sorted(starters))}")
        for s in load_sources(x):
            path = x["folder"] / "sources" / f"{s['name']}.md"
            users = {u for u in (s.get("used_by") or {}) if seen(str(u))}
            if users:
                edits[path] = drop_user(edits.get(path) or path.read_text(encoding="utf-8").replace("\r\n", "\n"), users)
                links.append(f"{x['title']} › source {s['name']}: used_by loses {', '.join(sorted(users))}")
    return {"goes": goes, "edits": edits, "blockers": blockers, "links": links}


def remove_plan(tk: str) -> dict:
    """What removing the toolkit does: its folder in HQ's, and HQ's OK'd copies of its bases. Only once no domain has
    it on (blockers: who does)."""
    t = find_toolkit(tk)
    goes = sorted(p for p in (folder() / tk).glob("*") if p.is_file()) + sorted((ok_dir() / tk).glob("*.*"))
    blockers = [f"{d['title']} has it on (turn it off from {d['title']} › Toolkits)" for d in used_by(tk)]
    return {"goes": goes, "edits": {}, "blockers": blockers, "links": [], "toolkit": t}


def checks_after(plan: dict) -> list[dict]:
    """The checks that would newly fail with the plan done, in a scratch copy of every domain's definition files."""
    import shutil
    import tempfile
    import hq.checks as checks
    from hq.drafts import definition_files, key
    before = {key(f) for f in checks.run_checks()}
    where = lambda dom, fol: fol.relative_to(domains.ROOT).as_posix() if fol.is_relative_to(domains.ROOT) else f"elsewhere/{dom}"
    with tempfile.TemporaryDirectory() as tmp:
        top = Path(tmp)
        lines, moved = [], {}
        for d in load_domains():
            rel = where(d["name"], d["folder"])
            for f in definition_files(d["folder"]):
                (top / rel / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(d["folder"] / f, top / rel / f)
                moved[(d["folder"] / f).resolve()] = top / rel / f
            lines.append(f"{d['name']}: {rel}")
        (top / "domains.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")
        if ok_dir().exists():
            shutil.copytree(ok_dir(), top / "data" / "toolkit-bases")
        for p in plan["goes"]:
            q = moved.get(p.resolve()) or (top / p.relative_to(domains.ROOT) if p.is_relative_to(domains.ROOT) else None)
            if q and q.exists():
                q.unlink()
        for p, text in plan["edits"].items():
            moved[p.resolve()].write_text(text, encoding="utf-8", newline="\n")
        saved = domains.ROOT, domains.DOMAIN_LIST, checks.ROOT
        domains.ROOT, domains.DOMAIN_LIST, checks.ROOT = top, top / "domains.yaml", top
        try:
            return [f for f in checks.run_checks() if key(f) not in before]
        finally:
            domains.ROOT, domains.DOMAIN_LIST, checks.ROOT = saved


def carry_out(plan: dict) -> None:
    """Do a plan you OK'd: every file at once, then the folders it empties."""
    for p, text in plan["edits"].items():
        p.write_text(text, encoding="utf-8", newline="\n")
    for p in plan["goes"]:
        p.unlink(missing_ok=True)
        parent = p.parent
        while parent.name not in ("agents", "skills", "toolkits", "toolkit-versions", "toolkit-bases") and parent.is_dir() and not any(parent.iterdir()):
            parent.rmdir()
            parent = parent.parent
        if parent.name in ("toolkits", "toolkit-versions", "toolkit-bases") and parent.is_dir() and not any(parent.iterdir()) \
                and parent != folder():  # a domain's toolkits/ folder, now empty
            parent.rmdir()
    import hq.checks as checks
    checks.run_checks()
