"""Checks (decisions › Checks): read every domain's files and list what's broken. Pages use checks_now: run again
whenever a file they read has changed, so a page always shows what's true now.

So far: C0 (a file can be read), C1–C11 (C7 also for rule gates), C13, C14–C17 (hq/toolkits.py), C18, C19, C20 (hq/triggers.py)."""
import hashlib
import os
import re
import sqlite3
import threading
import time
from pathlib import Path

import yaml

from hq.domains import ROOT, front_matter, load_domains, load_yaml

RULES = {
    "C0": "Every file can be read",
    "C1": "Every name points at something real",
    "C2": "A file is what and where it says",
    "C3": "Both sides agree on who may start what",
    "C4": "Both sides agree on who may use a source, and how",
    "C5": "Another domain's data is read-only",
    "C6": "Every act has an action gate",
    "C7": "A step gate matches its workflow step; a rule gate its rule",
    "C8": "A pre-approval matches an act the agent has",
    "C9": "Step inputs exist",
    "C10": "Every path goes somewhere",
    "C11": "No skill loops; at most 3 levels deep",
    "C12": "A trigger can't hand data to something that can't read it",
    "C13": "Inputs make sense",
    "C14": "A toolkit base is generic",
    "C15": "A version points at a real base, in a domain that has its toolkit on",
    "C16": "A version adds, never rewrites",
    "C17": "A version's built file is current",
    "C18": "No login is written down",
    "C19": "Groups form a tree",
    "C20": "A schedule or watch says when, in words HQ knows",
}
# What a login looks like when it's written down (T14). The match itself is never shown, only where it is.
LOGINS = [
    ("an Anthropic key", r"sk-ant-[A-Za-z0-9_-]{20,}"),
    ("a private key", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("a GitHub token", r"\bgh[pousr]_[A-Za-z0-9]{30,}"),
    ("a Slack token", r"\bxox[abpr]-[A-Za-z0-9-]{10,}"),
    ("an AWS key", r"\bAKIA[0-9A-Z]{16}\b"),
    ("a Google key", r"\bAIza[0-9A-Za-z_-]{35}\b"),
    ("a sign-in token", r"[\"']?(access|refresh|id)_?token[\"']?\s*[:=]\s*[\"']?[A-Za-z0-9._~+/-]{20,}"),
    ("a password or key", r"\b(password|passwd|api_?key|secret_?key|client_secret)[\"']?\s*[:=]\s*[\"']?[^\s\"',}]{8,}"),
]
LOGIN_RE = re.compile("|".join(f"(?P<g{i}>{rx})" for i, (_, rx) in enumerate(LOGINS)), re.IGNORECASE)
SKIP_DIRS = {".git", "__pycache__", "node_modules"}
SCANNED: dict[Path, tuple] = {}  # C18: each file's (modified, size) when scanned, and its first login-looking line


def first_login(text: str) -> tuple[int, str] | None:
    for n, line in enumerate(text.splitlines(), 1):
        m = LOGIN_RE.search(line)
        if m:
            return n, LOGINS[int(m.lastgroup[1:])][0]
    return None
# HQ's own rules that need a person (Gate › Types: rule), each with the choices its gate must offer.
RULE_GATES = {"over-budget": ["extend", "stop"], "first-ask": ["no", "ok"], "small-change": ["change", "no", "ok"]}
KNOWN_KINDS = {"text", "long-text", "number", "date", "pick-one", "pick-list", "yes-no", "file"}
FIRST_SEEN: dict[str, float] = {}  # when each failure was first found; forgotten on restart


def read_front(path: Path) -> tuple[dict | None, str | None, int | None]:
    """(front matter, error, line). Missing file: (None, None, None)."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None, None, None
    if not text.startswith("---"):
        return None, "it has no front matter (the --- block at the top)", 1
    try:
        return load_yaml(text.split("---", 2)[1]) or {}, None, None
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        line = mark.line + 1 if mark else 1
        problem = getattr(e, "problem", None) or "syntax error"
        hint = "; often a colon in a value: put the value in quotes" if "mapping values" in problem else ""
        return None, f"its YAML can't be read ({problem}{hint})", line


def line_of(path: Path, word: str) -> int:
    """The first line of a file that mentions a word, else 1."""
    try:
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if word in line:
                return n
    except OSError:
        pass
    return 1


def failure(d, rule, part, path, what, word=None, line=None, blocked=None) -> dict:
    """One failed check, as Ready for you and the check page show it."""
    rel = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)
    key = f"{d['name']}|{rule}|{rel}|{what}"
    fid = hashlib.sha1(key.encode()).hexdigest()[:10]
    FIRST_SEEN.setdefault(fid, time.time())
    return {"id": fid, "domain": d["name"], "rule": rule, "rule_text": RULES[rule], "part": part, "file": rel,
            "line": line or (line_of(path, word) if word else 1), "what": what,
            "blocked": blocked or f"{part} can't be used until it's fixed", "found": FIRST_SEEN[fid]}


class Catalog:
    """Every listed part of every domain, read once for one round of checks."""

    def __init__(self):
        self.domains = load_domains()
        self.parts = {}     # ("agent"|"skill"|"source", domain, name) -> info
        self.files = {}     # same key -> path
        self.failures = []
        for d in self.domains:
            self._load(d)

    def fail(self, *args, **kw):
        self.failures.append(failure(*args, **kw))

    def _load(self, d):
        dpath = d["folder"] / "domain.md"
        info, err, line = read_front(dpath)
        if err:
            self.fail(d, "C0", d["name"], dpath, f"domain.md: {err}", line=line, blocked="the whole domain")
            return
        if info is None:
            self.fail(d, "C1", d["name"], ROOT / "domains.yaml", f"domains.yaml says {d['name']} is at {d['folder'].as_posix()}, but there's no domain.md there",
                      word=d["name"], blocked="the whole domain")
            return
        where = {"agent": lambda n: d["folder"] / ".claude" / "agents" / f"{n}.md",
                 "skill": lambda n: d["folder"] / ".claude" / "skills" / n / "SKILL.md",
                 "source": lambda n: d["folder"] / "sources" / f"{n}.md",
                 "workflow": lambda n: d["folder"] / "workflows" / f"{n}.md",
                 "gate": lambda n: d["folder"] / "gates" / f"{n}.md"}
        for kind, listkey in (("agent", "agents"), ("skill", "skills"), ("source", "sources"), ("workflow", "workflows"),
                              ("gate", "gates")):
            for name in info.get(listkey) or []:
                path = where[kind](name)
                part, perr, pline = read_front(path)
                if perr:
                    self.fail(d, "C0", name, path, f"{path.name}: {perr}", line=pline)
                elif part is None:
                    rel = path.relative_to(d["folder"]).as_posix()
                    self.fail(d, "C1", name, dpath, f"domain.md lists {kind} {name}, but there's no file {rel}", word=name)
                else:
                    self.parts[(kind, d["name"], name)] = part
                    self.files[(kind, d["name"], name)] = path
                    if part.get("name") != name:
                        self.fail(d, "C2", name, path, f"{path.name} says name: {part.get('name')}, but it's listed and filed as {name}",
                                  word="name:")
                    if part.get("domain") != d["name"]:
                        self.fail(d, "C2", name, path, f"{name}’s file says domain: {part.get('domain')}, but it's listed in {d['name']}",
                                  word="domain:")
                    data = part.get("data")
                    if data is not None and not (isinstance(data, dict) and all(isinstance(v, list) for v in data.values())):
                        self.fail(d, "C0", name, path, f"{name}’s data isn't lines like `gauchat-finances/transactions: [read]`",
                                  word="data:")
                        part["data"] = {}  # so the other checks can still run
        # C2: a definition file domain.md doesn't list is invisible to HQ (step 18b: a draft once added one and passed)
        listed = {k: set(info.get(k) or []) for k in ("agents", "skills", "sources", "workflows", "gates")}
        for listkey, pattern, name_of in (("agents", ".claude/agents/*.md", lambda p: p.stem),
                                          ("skills", ".claude/skills/*/SKILL.md", lambda p: p.parent.name),
                                          ("sources", "sources/*.md", lambda p: p.stem),
                                          ("workflows", "workflows/*.md", lambda p: p.stem),
                                          ("gates", "gates/*.md", lambda p: p.stem)):
            for p in sorted(d["folder"].glob(pattern)):
                if name_of(p) not in listed[listkey]:
                    self.fail(d, "C2", name_of(p), dpath, f"{p.relative_to(d['folder']).as_posix()} is there, but domain.md's "
                                                         f"{listkey} doesn't list {name_of(p)}, so HQ can't see it", word=f"{listkey}:")

    def resolve(self, kind, home, ref):
        """A bare name is in the part's own domain; `other/name` is in another domain."""
        dom, _, name = ref.rpartition("/")
        return (kind, dom or home, name)

    @staticmethod
    def as_seen_from(home, key):
        """How a part is named from another domain: bare at home, prefixed elsewhere."""
        return key[2] if key[1] == home else f"{key[1]}/{key[2]}"


def check_workflow(c, d, name, path, wf):
    """C1 + C3 (each step's doer exists and lists this step back), C9 (step inputs exist), C10 (every path goes somewhere)."""
    home = d["name"]
    steps = wf.get("steps") or {}
    paths = wf.get("paths") or {}
    if not steps:
        c.fail(d, "C10", name, path, f"{name} has no steps", word="steps:")
        return
    for sname, spec in steps.items():
        spec = spec or {}
        kinds = [k for k in ("agent", "skill", "gate", "workflow") if k in spec]
        if len(kinds) != 1:
            c.fail(d, "C1", name, path, f"{name}’s step {sname} needs exactly one doer: an agent, a skill, a gate or a workflow", word=f"{sname}:")
            continue
        kind = kinds[0]
        target = c.resolve(kind, home, spec[kind])
        if kind == "gate":
            check_step_gate(c, d, name, path, sname, spec, paths.get(sname) or {}, target)
        elif target not in c.parts:
            c.fail(d, "C1", name, path, f"{name}’s step {sname} uses {kind} {spec[kind]}, which doesn't exist", word=f"{sname}:")
        else:
            starts = [s.get("workflow") for s in c.parts[target].get("started_by") or [] if isinstance(s, dict)]
            me = c.as_seen_from(target[1], ("workflow", home, name))
            kit = str(wf.get("from") or "").partition("/")[0]  # a toolkit's own workflow may start its own parts (2b-2)
            own_kit = bool(kit) and str(c.parts[target].get("from") or "").partition("/")[0] == kit
            if not own_kit and not any(isinstance(w, dict) and w.get("name") == me and w.get("step") == sname for w in starts):
                c.fail(d, "C3", name, path, f"{name}’s step {sname} uses {spec[kind]}, but its started_by doesn't list "
                                            f"{{ workflow: {{ name: {me}, step: {sname} }} }}", word=f"{sname}:")
            for ref in spec.get("starts") or []:  # C1 + C3: the runs a step starts (step 16b)
                if kind != "agent":
                    c.fail(d, "C1", name, path, f"{name}’s step {sname} starts {ref}, but only an agent step can start runs", word=f"{sname}:")
                elif c.resolve("workflow", target[1], ref) not in c.parts:
                    c.fail(d, "C1", name, path, f"{name}’s step {sname} starts workflow {ref}, which doesn't exist", word=f"{sname}:")
                elif ref not in (c.parts[target].get("workflows") or []):
                    c.fail(d, "C3", name, path, f"{name}’s step {sname} starts {ref}, but {spec[kind]}’s workflows list doesn't have it",
                           word=f"{sname}:")
    # C9: each input is a workflow input, or an output of a step that can come before this one
    order = list(steps)
    before = {}
    for sname in order:
        reach, todo = set(), [order[0]]
        while todo:  # every step that can run before sname on some path from the first step
            cur = todo.pop()
            if cur in reach or cur == sname or cur not in steps:
                continue
            reach.add(cur)
            todo += [t for t in (paths.get(cur) or {}).values() if t != "end"]
        back, todo = set(), [t for t in (paths.get(sname) or {}).values() if t != "end"]
        while todo:  # and every step on a loop back to it (check: fail → propose), empty on the first pass like comment
            cur = todo.pop()
            if cur in back or cur == sname or cur not in steps:
                continue
            back.add(cur)
            todo += [t for t in (paths.get(cur) or {}).values() if t != "end"]
        before[sname] = reach | {b for b in back if leads_to(paths, steps, b, sname)}
    for sname, spec in steps.items():
        have = set(wf.get("inputs") or {}) | {"comment"} | ({"copy"} if (spec or {}).get("copy") else set())  # its run's copy (2b-2)
        for b in before[sname]:
            have |= set((steps[b] or {}).get("output") or [])
        for i in (spec or {}).get("input") or []:
            if i not in have:
                c.fail(d, "C9", name, path, f"{name}’s step {sname} takes {i}, which no earlier step outputs and the workflow doesn't take",
                       word=f"{sname}:")
    # C10: each outcome leads to a step or end; every step can be reached; every step has a path
    for sname in steps:
        outs = paths.get(sname)
        if not outs:
            c.fail(d, "C10", name, path, f"{name}’s step {sname} has no paths, so the run can't go on after it", word=f"{sname}:")
            continue
        for outcome, nxt in outs.items():
            if nxt != "end" and nxt not in steps:
                c.fail(d, "C10", name, path, f"{name}’s step {sname}: {outcome} goes to {nxt}, which isn't a step", word=f"{sname}:")
    reach, todo = set(), [order[0]]
    while todo:
        cur = todo.pop()
        if cur in reach or cur not in steps:
            continue
        reach.add(cur)
        todo += [t for t in (paths.get(cur) or {}).values() if t != "end"]
    for sname in steps:
        if sname not in reach:
            c.fail(d, "C10", name, path, f"{name}’s step {sname} can never be reached", word=f"{sname}:")


def check_step_gate(c, d, name, path, sname, spec, outs, target):
    """C1: the gate exists, in this domain. C7: it's a step gate that names this step, shows what the step hands it, and
    offers exactly the step's paths (Gate › Needs)."""
    gate = c.parts.get(target)
    if target[1] != d["name"]:
        c.fail(d, "C7", name, path, f"{name}’s step {sname} uses gate {spec['gate']}, but a gate lives in the domain of what uses it",
               word=f"{sname}:")
        return
    if gate is None:
        c.fail(d, "C1", name, path, f"{name}’s step {sname} uses gate {spec['gate']}, which doesn't exist", word=f"{sname}:")
        return
    gpath, g = c.files[target], spec["gate"]
    if gate.get("type") != "step":
        c.fail(d, "C7", g, gpath, f"{g} is used by {name} › {sname}, but its type is {gate.get('type')}, not step", word="type:")
    if not any(isinstance(u, dict) and u.get("workflow") == {"name": name, "step": sname} for u in gate.get("used_by") or []):
        c.fail(d, "C7", g, gpath, f"{name} › {sname} uses {g}, but {g}’s used_by doesn't list {{ workflow: {{ name: {name}, step: {sname} }} }}",
               word="used_by:")
    if sorted(gate.get("input") or []) != sorted(spec.get("input") or []):
        c.fail(d, "C7", g, gpath, f"{g} shows [{', '.join(gate.get('input') or [])}], but {name} › {sname} hands it "
                                  f"[{', '.join(spec.get('input') or [])}]", word="input:")
    choices = gate.get("choices") or {}
    if sorted(choices) != sorted(outs):
        c.fail(d, "C7", g, gpath, f"{g} offers [{', '.join(choices)}], but {name} › {sname}’s paths are [{', '.join(outs)}]",
               word="choices:")
    else:
        for ch, to in choices.items():
            if to != outs[ch]:
                c.fail(d, "C7", g, gpath, f"{g}’s {ch} goes to {to}, but {name} › {sname}’s path {ch} goes to {outs[ch]}", word="choices:")
    for ch in gate.get("comment") or {}:
        if ch not in choices:
            c.fail(d, "C7", g, gpath, f"{g} asks for a comment on {ch}, which isn't one of its choices", word="comment:")


def leads_to(paths: dict, steps: dict, start: str, goal: str) -> bool:
    """Some path from start reaches goal."""
    seen, todo = set(), [start]
    while todo:
        cur = todo.pop()
        if cur == goal:
            return True
        if cur in seen or cur not in steps:
            continue
        seen.add(cur)
        todo += [t for t in (paths.get(cur) or {}).values() if t != "end"]
    return False


def act_pairs(items) -> list[tuple[str, str]]:
    """`covers: [careatc/outbox: send]` → [("careatc/outbox", "send")]. YAML reads each item as a one-key mapping."""
    out = []
    for it in items or []:
        if isinstance(it, dict):
            out += [(str(k), str(v)) for k, v in it.items()]
        elif isinstance(it, str) and ":" in it:
            k, _, v = it.partition(":")
            out.append((k.strip(), v.strip()))
    return out


def acts_of(src: dict) -> list[str]:
    return [str(a) for a in (src.get("levels") or {}).get("act") or []]


def check_gate(c, d, name, path, gate):
    """C7 from the gate's side: each workflow step it names exists and uses it.
    C6 for an action gate: the act it names exists, and it offers exactly ok and no. C1: each act a step gate covers exists."""
    for ref, act in act_pairs(gate.get("covers")):
        src = c.parts.get(c.resolve("source", d["name"], ref))
        if src is None or act not in acts_of(src):
            c.fail(d, "C1", name, path, f"{name} covers {ref}: {act}, but {ref} has no act {act}", word="covers:")
    if gate.get("type") == "rule":  # C7: a rule gate lives in HQ, names one of HQ's rules, and offers that rule's choices
        rules = [u.get("rule") for u in gate.get("used_by") or [] if isinstance(u, dict) and "rule" in u]
        if d["name"] != "hq":
            c.fail(d, "C7", name, path, f"{name} is a rule gate, so it lives in HQ, not {d['name']}", word="type:")
        if rules != [name] or name not in RULE_GATES:
            c.fail(d, "C7", name, path, f"{name} is a rule gate, so its used_by names its own rule (rule: {name}), one of "
                                        f"HQ's rules: {', '.join(RULE_GATES)}", word="used_by:")
        elif sorted(gate.get("choices") or {}) != RULE_GATES[name]:
            c.fail(d, "C7", name, path, f"{name}'s rule offers {', '.join(RULE_GATES[name])}; the gate offers "
                                        f"[{', '.join(gate.get('choices') or {})}]", word="choices:")
    if gate.get("type") == "action":
        if sorted(gate.get("choices") or {}) != ["no", "ok"]:
            c.fail(d, "C6", name, path, f"{name} is an action gate, so its choices are ok and no; it offers "
                                        f"[{', '.join(gate.get('choices') or {})}]", word="choices:")
        for u in gate.get("used_by") or []:
            s = u.get("source") if isinstance(u, dict) else None
            if not isinstance(s, dict):
                c.fail(d, "C6", name, path, f"{name} is an action gate, so its used_by names a source and an act", word="used_by:")
                continue
            key = c.resolve("source", d["name"], str(s.get("name")))
            if key[1] != d["name"]:
                c.fail(d, "C6", name, path, f"{name} names {s.get('name')}, but a gate lives in the domain of what uses it", word="used_by:")
            elif key not in c.parts:
                c.fail(d, "C1", name, path, f"{name}’s used_by lists source {s.get('name')}, which doesn't exist", word="used_by:")
            elif str(s.get("act")) not in acts_of(c.parts[key]):
                c.fail(d, "C6", name, path, f"{name} is for {s.get('name')}: {s.get('act')}, but {key[2]} has no act {s.get('act')}",
                       word="used_by:")
    for u in gate.get("used_by") or []:
        w = u.get("workflow") if isinstance(u, dict) else None
        if not isinstance(w, dict):
            continue
        wf = c.parts.get(("workflow", d["name"], str(w.get("name"))))
        if wf is None:
            c.fail(d, "C1", name, path, f"{name}’s used_by lists workflow {w.get('name')}, which doesn't exist", word="used_by:")
        elif ((wf.get("steps") or {}).get(w.get("step")) or {}).get("gate") != name and not (
                gate.get("from") and str(gate["from"]).partition("/")[0] == str(wf.get("from") or "").partition("/")[0]):
            # a toolkit's own gate and workflow are checked together, in the toolkit (2b-2): a base you haven't OK'd yet can lag
            c.fail(d, "C7", name, path, f"{name}’s used_by lists {w.get('name')} › {w.get('step')}, but that step doesn't use {name}",
                   word="used_by:")


def login_failure(d: dict, path: Path) -> dict | None:
    """C18 for one file: what looks like a login in it, or None. A file is read again only when it has changed."""
    try:
        st = path.stat()
        if st.st_size > 2_000_000:
            return None
        key = (st.st_mtime_ns, st.st_size)
        if SCANNED.get(path, (None,))[0] != key:
            SCANNED[path] = (key, first_login(path.read_text(encoding="utf-8")))
    except (OSError, UnicodeDecodeError):
        return None
    hit = SCANNED[path][1]
    if not hit:
        return None
    n, kind = hit
    return failure(d, "C18", path.name, path, f"{path.name}, line {n}, holds what looks like {kind}; take it out "
                                              "(Claude Code holds the logins)", line=n, blocked="nothing, but take it out now")


def data_logins(domains: list[dict]) -> list[dict]:
    """C18 for each domain's data/ (HQ's is the record: record_failures). Data changes all the time, so it's scanned on
    every call, quickly (only changed files are read), and never makes the other checks run again (speed fix, 2026-12-06)."""
    out = []
    for d in domains:
        top = d["folder"] / "data"
        if d["folder"].is_relative_to(ROOT) or not top.is_dir():  # inside HQ's folder: part_checks walks it
            continue
        for here, dirs, files in os.walk(top):
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
            out += [f for f in (login_failure(d, Path(here) / n) for n in files) if f]
    return out


def run_checks() -> list[dict]:
    from hq.domains import load_domains as _ld
    return part_checks() + data_logins(_ld())


def part_checks() -> list[dict]:
    from hq.toolkits import Found, build_versions, check_toolkits
    found = Found()
    check_toolkits(found)  # C0–C2, C13, C14 for every toolkit and its bases
    build_versions(found)  # C15, C17: each domain's versions, built into the files the catalog reads (step 20b)
    c = Catalog()
    for call in found.calls:
        c.fail(*call)
    domain = {d["name"]: d for d in c.domains}
    from hq.parts import expand_skills, is_shared
    every = [(d["name"], set(front_matter(d["folder"] / "domain.md").get("toolkits") or []),
              [p | {"name": n} for (k, h, n), p in c.parts.items() if k == "skill" and h == d["name"]]) for d in c.domains]
    for (kind, home, name), part in list(c.parts.items()):
        if kind == "agent" and any(is_shared(r) for r in part.get("skills") or []):  # `every/recall`: one ref per domain (12b-1)
            part["skills"] = expand_skills(home, name, part["skills"], every)
    for (kind, home, name), part in list(c.parts.items()):
        d, path = domain[home], c.files[(kind, home, name)]
        me = (kind, home, name)
        if kind in ("agent", "skill"):
            # C1 + C3: what it may start must exist and must list it back
            for listkey, tkind in (("skills", "skill"), ("agents", "agent")) + ((("workflows", "workflow"),) if kind == "agent" else ()):
                for ref in part.get(listkey) or []:
                    target = c.resolve(tkind, home, ref)
                    if target not in c.parts:
                        c.fail(d, "C1", name, path, f"{name} lists {tkind} {ref}, which doesn't exist", word=ref)
                        continue
                    callers = [s.get("agent") if kind == "agent" else s.get("skill")
                               for s in c.parts[target].get("started_by") or [] if isinstance(s, dict)]
                    if c.as_seen_from(target[1], me) not in callers:
                        c.fail(d, "C3", name, path, f"{name} lists {tkind} {ref}, but {ref}’s started_by doesn't list {name}", word=ref)
            # C1: whoever may start it must exist
            for s in part.get("started_by") or []:
                if isinstance(s, dict) and "agent" in s and c.resolve("agent", home, s["agent"]) not in c.parts:
                    c.fail(d, "C1", name, path, f"{name}’s started_by lists agent {s['agent']}, which doesn't exist", word=s["agent"])
                if isinstance(s, dict) and isinstance(s.get("workflow"), dict):  # C1 + C3: that workflow has that step, done by it
                    wname, wstep = s["workflow"].get("name", ""), s["workflow"].get("step")
                    wf = c.parts.get(c.resolve("workflow", home, wname))
                    doer = ((wf or {}).get("steps") or {}).get(wstep) or {}
                    if wf is None:
                        c.fail(d, "C1", name, path, f"{name}’s started_by lists workflow {wname}, which doesn't exist", word=wname)
                    elif doer.get(kind) not in (name, f"{home}/{name}"):
                        c.fail(d, "C3", name, path, f"{name}’s started_by lists {wname} › {wstep}, but that step isn't done by {name}",
                               word=wname)
            # C1, C4, C5: the data it lists
            for ref, levels in (part.get("data") or {}).items():
                src = c.resolve("source", home, ref)
                if src not in c.parts:
                    c.fail(d, "C1", name, path, f"{name} lists source {ref}, which doesn't exist", word=ref)
                    continue
                if src[1] != home and set(levels) - {"read"}:
                    c.fail(d, "C5", name, path, f"{name} lists {ref}: {levels}, but another domain's data is read-only; "
                                                f"call one of {src[1]}'s skills or agents instead", word=ref)
                for lv in levels or []:
                    if lv not in ("read", "write", "run") and lv not in acts_of(c.parts[src]):
                        c.fail(d, "C4", name, path, f"{name} lists {ref}: {lv}, but {src[2]} has no act {lv}", word=ref)
                given = (c.parts[src].get("used_by") or {}).get(c.as_seen_from(src[1], me))
                if given is None:
                    c.fail(d, "C4", name, path, f"{name} lists source {ref}, but {src[2]}’s used_by doesn't list {name}", word=ref)
                elif sorted(given) != sorted(levels):
                    c.fail(d, "C4", name, path, f"{name} lists {ref}: [{', '.join(levels)}], but {src[2]}’s used_by says "
                                                f"[{', '.join(given)}]", word=ref)
        if kind == "agent":  # C8: each pre-approval is for an act on its data line that the source has
            for ref, block in (part.get("pre_approved") or {}).items():
                src = c.resolve("source", home, ref)
                levels = (part.get("data") or {}).get(ref) or []
                for act, rule in (block or {}).items() if isinstance(block, dict) else []:
                    if src not in c.parts:
                        c.fail(d, "C8", name, path, f"{name} pre-approves {ref}: {act}, but there's no source {ref}", word="pre_approved:")
                    elif act in ("read", "write", "run") or act not in acts_of(c.parts[src]):
                        c.fail(d, "C8", name, path, f"{name} pre-approves {ref}: {act}, but {act} isn't an act {src[2]} has", word="pre_approved:")
                    elif src[2] == "definitions":
                        c.fail(d, "C8", name, path, f"{name} pre-approves a change to {ref}; definition changes are never pre-approved",
                               word="pre_approved:")
                    elif act not in levels:
                        c.fail(d, "C8", name, path, f"{name} pre-approves {ref}: {act}, but its data line gives {ref} "
                                                    f"[{', '.join(levels)}], no {act}", word="pre_approved:")
                    else:
                        shape = c.parts[src].get("shape")
                        fields = shape.get("row") if isinstance(shape, dict) else None
                        for f in (rule or {}) if isinstance(rule, dict) else []:
                            if fields is not None and f not in fields:
                                c.fail(d, "C8", name, path, f"{name} pre-approves {ref}: {act} when {f} is…, but {src[2]}’s "
                                                            f"items have no {f} ({', '.join(fields)})", word="pre_approved:")
        if kind == "workflow":
            check_workflow(c, d, name, path, part)
        if kind == "gate":
            check_gate(c, d, name, path, part)
        if kind in ("skill", "workflow"):
            for iname, i in (part.get("inputs") or {}).items():  # C13
                k = (i or {}).get("kind")
                if k not in KNOWN_KINDS:
                    c.fail(d, "C13", name, path, f"{name}’s input {iname} has kind {k}, which HQ doesn't know", word=iname)
        if kind == "source" and isinstance(part.get("where"), dict) and "connector" in part["where"]:
            # C1 + C4 for a source behind a connector: the connector exists, and each level's tools carry that label there
            from hq.connectors import load_connectors
            conn = next((k for k in load_connectors() if k["name"] == part["where"]["connector"]), None)
            if conn is None:
                c.fail(d, "C1", name, path, f"{name} lives behind connector {part['where']['connector']}, which isn't in connectors/",
                       word="connector")
            else:
                for level, tools in (part.get("levels") or {}).items():
                    for t in tools or []:
                        got = (conn.get("tools") or {}).get(t)
                        if got is None:
                            c.fail(d, "C1", name, path, f"{name}'s {level} level lists {t}, which {conn['name']} doesn't have", word=t)
                        elif got != level:
                            c.fail(d, "C4", name, path, f"{name}'s {level} level lists {t}, but {conn['name']} labels it {got}", word=t)
        if kind == "source":  # C6: every act has an action gate in this domain that names it
            gates = [g for (k, h, _), g in c.parts.items() if k == "gate" and h == home and g.get("type") == "action"]
            for act in acts_of(part):
                named = [g for g in gates for u in g.get("used_by") or [] if isinstance(u, dict) and isinstance(u.get("source"), dict)
                         and u["source"].get("name") in (name, f"{home}/{name}") and str(u["source"].get("act")) == act]
                if not named:
                    c.fail(d, "C6", name, path, f"{name} has act {act}, but no action gate in {home} names "
                                                f"{{ source: {{ name: {home}/{name}, act: {act} }} }}; until one does, {act} is refused",
                           word="act:", blocked=f"{act} on {name} is refused until it's fixed")
        if kind == "source":  # C1 + C4 from the source's side: each user exists and lists it
            for who in part.get("used_by") or {}:
                hit = [k for k in (c.resolve("agent", home, who), c.resolve("skill", home, who)) if k in c.parts]
                if not hit:
                    c.fail(d, "C1", name, path, f"{name}’s used_by lists {who}, which doesn't exist", word=who)
                elif not {name, f"{home}/{name}"} & set(c.parts[hit[0]].get("data") or {}):
                    c.fail(d, "C4", name, path, f"{name}’s used_by lists {who}, but {who}’s data doesn't list {name}", word=who)
    # C11: no skill loops; at most 3 levels deep
    def walk(key, seen):
        for ref in c.parts[key].get("skills") or []:
            nxt = c.resolve("skill", key[1], ref)
            if nxt not in c.parts:
                continue
            if nxt in seen:
                return seen + [nxt], "loop"
            if len(seen) >= 3:
                return seen + [nxt], "deep"
            found = walk(nxt, seen + [nxt])
            if found:
                return found
        return None
    for key in [k for k in c.parts if k[0] == "skill"]:
        found = walk(key, [key])
        if found:
            chain, why = found
            names = " → ".join(k[2] for k in chain)
            c.fail(domain[key[1]], "C11", key[2], c.files[key],
                   f"{names}: {'a loop' if why == 'loop' else 'more than 3 levels deep'}", word="skills:")
    # C18: no login is written down, in the record, the repo or any domain folder (data included)
    def scan(d, path):
        f = login_failure(d, path)
        if f:
            c.failures.append(f)
    hq_dom = domain.get("hq") or c.domains[0]
    check_groups(c, hq_dom)
    from hq.triggers import check as check_triggers  # C20 (step 12c-1)
    check_triggers(c)
    tops = [ROOT] + [d["folder"] for d in c.domains if not d["folder"].is_relative_to(ROOT)]
    for top in tops:
        for here, dirs, files in os.walk(top):
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not (Path(here) == top and x == "data")  # data/: data_logins
                       and not (Path(here) == ROOT / ".claude" and x == "worktrees")]  # other sessions' copies of HQ
            for f in files:
                path = Path(here) / f
                owner = next((d for d in c.domains if d["folder"] != ROOT and path.is_relative_to(d["folder"])), hq_dom)
                scan(owner, path)
    c.failures += record_failures(hq_dom)
    return c.failures


def check_groups(c, hq_dom: dict) -> None:
    """C19 (step 2f): groups.yaml is a tree. Each group it lists inside another is a real group, in one group only,
    never inside itself or a group inside it; a domain is in one group only."""
    from hq.domains import GROUP_LIST
    if not GROUP_LIST.exists():
        return
    try:
        listed = load_yaml(GROUP_LIST.read_text(encoding="utf-8")) or {}
    except Exception as e:
        c.fail(hq_dom, "C0", "groups.yaml", GROUP_LIST, f"groups.yaml can't be read: {e}")
        return
    if not isinstance(listed, dict):
        c.fail(hq_dom, "C0", "groups.yaml", GROUP_LIST, "groups.yaml isn't a list of groups")
        return
    names = {d["name"] for d in c.domains}
    parent, home = {}, {}
    for name, g in listed.items():
        g = g if isinstance(g, dict) else {}
        for k in g.get("groups") or []:
            k = str(k)
            if k not in listed:
                c.fail(hq_dom, "C1", "groups.yaml", GROUP_LIST, f"group {name} lists group {k}, which doesn't exist", word=k)
            elif k == name:
                c.fail(hq_dom, "C19", "groups.yaml", GROUP_LIST, f"group {name} lists itself inside itself", word=f"{name}:")
            elif k in parent:
                c.fail(hq_dom, "C19", "groups.yaml", GROUP_LIST, f"group {k} is inside both {parent[k]} and {name}; a group "
                       "is in one place only", word=k)
            else:
                up, loop = name, False
                while up in parent:
                    up = parent[up]
                    loop = loop or up == k
                if loop:
                    c.fail(hq_dom, "C19", "groups.yaml", GROUP_LIST, f"group {k} is inside {name}, which is inside {k}: a loop", word=k)
                else:
                    parent[k] = name
        for d in g.get("domains") or []:
            d = str(d)
            if d not in names:  # a group may name a domain that isn't listed here (yet, or in a test copy): it's left out
                continue
            if d in home:
                c.fail(hq_dom, "C19", "groups.yaml", GROUP_LIST, f"domain {d} is in both {home[d]} and {name}; a domain "
                       "is in one group only", word=d)
            else:
                home[d] = name


RECORD_SEEN: dict[tuple[str, int], tuple[int, str | None]] = {}  # C18: each run's text (hashed) when scanned, and what it holds


def record_failures(hq_dom: dict) -> list[dict]:
    """C18 for the record: the first run that holds what looks like a login. A run is searched again only when its text
    changed, so this stays quick as the record grows (it was 2.4 s a page at 1,500 runs)."""
    db = ROOT / "data" / "record.sqlite"
    if not db.exists():
        return []
    con = sqlite3.connect(db)
    try:
        for rid, *cols in con.execute("SELECT id, title, input, did, outcome, result FROM runs ORDER BY id"):
            text = " ".join(str(x) for x in cols if x)
            k, h = (str(db), rid), hash(text)
            seen = RECORD_SEEN.get(k)
            if seen is None or seen[0] != h:
                m = LOGIN_RE.search(text)
                seen = RECORD_SEEN[k] = (h, LOGINS[int(m.lastgroup[1:])][0] if m else None)
            if seen[1]:
                return [failure(hq_dom, "C18", "the record", db, f"The record's run #{rid} holds what looks like {seen[1]}; "
                                "tell Claude to take it out", line=1, blocked="nothing, but take it out now")]
    finally:
        con.close()
    return []


def files_key(domains: list[dict]) -> tuple:
    """Every file the checks read or scan (HQ's folder, its OK'd toolkit bases, each domain folder outside it), each with
    when it changed and its size, and each folder's own change time (adding, renaming or deleting a file changes it).
    The record is left out: record_failures keeps up with it on its own."""
    out = [str(ROOT)]

    def walk(path: str, top: bool):
        try:
            with os.scandir(path) as it:
                entries = sorted(it, key=lambda e: e.name)
        except OSError:
            return
        for e in entries:
            if top and e.name == "data":  # data/ changes all the time and only data_logins reads it (speed fix, 2026-12-06)
                continue
            if path == str(ROOT / ".claude") and e.name == "worktrees":  # other sessions' copies of HQ
                continue
            try:
                st = e.stat(follow_symlinks=False)
            except OSError:
                continue
            out.append((e.path, st.st_mtime_ns, st.st_size))
            if e.is_dir(follow_symlinks=False) and e.name not in SKIP_DIRS:
                walk(e.path, False)

    walk(str(ROOT), True)
    walk(str(ROOT / "data" / "toolkit-bases"), False)
    for d in domains:
        if not d["folder"].is_relative_to(ROOT):
            walk(str(d["folder"]), True)
    return tuple(out)


PAGE_CHECKS: dict = {"key": None, "found": []}
PAGE_LOCK = threading.Lock()


def checks_now() -> list[dict]:
    """What run_checks would find, for pages and anything that only reads the answer (speed fix, owner 2026-11-12: every
    click ran every check, 5–6 s, up to 4 times). The checks run again only when a file they read changed; the record
    is checked on every call, quickly. Anything that needs the built files rebuilt still calls run_checks."""
    with PAGE_LOCK:
        doms = load_domains()
        before = files_key(doms)
        if before != PAGE_CHECKS["key"]:
            found = part_checks()
            after = files_key(load_domains())  # building versions may have just written files: then check once more next time
            PAGE_CHECKS.update(key=after if after == before else None,
                               found=[f for f in found if not (f["rule"] == "C18" and f["part"] == "the record")])
        hq_dom = next((d for d in doms if d["name"] == "hq"), doms[0] if doms else {"name": "hq"})
        return [dict(f) for f in PAGE_CHECKS["found"]] + data_logins(doms) + record_failures(hq_dom)
