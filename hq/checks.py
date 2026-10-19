"""Checks (decisions › Checks): read every domain's files and list what's broken. Run fresh on every page load.

So far: C0 (a file can be read), C1–C5, C11, C13. C6–C10 arrive with gates and workflows."""
import hashlib
import time
from pathlib import Path

import yaml

from hq.domains import ROOT, load_domains

RULES = {
    "C0": "Every file can be read",
    "C1": "Every name points at something real",
    "C2": "A file is what and where it says",
    "C3": "Both sides agree on who may start what",
    "C4": "Both sides agree on who may use a source, and how",
    "C5": "Another domain's data is read-only",
    "C11": "No skill loops; at most 3 levels deep",
    "C13": "Inputs make sense",
}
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
        return yaml.safe_load(text.split("---", 2)[1]) or {}, None, None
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


class Catalog:
    """Every listed part of every domain, read once for one round of checks."""

    def __init__(self):
        self.domains = load_domains()
        self.parts = {}     # ("agent"|"skill"|"source", domain, name) -> info
        self.files = {}     # same key -> path
        self.failures = []
        for d in self.domains:
            self._load(d)

    def fail(self, d, rule, part, path, what, word=None, line=None, blocked=None):
        rel = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)
        key = f"{d['name']}|{rule}|{rel}|{what}"
        fid = hashlib.sha1(key.encode()).hexdigest()[:10]
        FIRST_SEEN.setdefault(fid, time.time())
        self.failures.append({
            "id": fid, "domain": d["name"], "rule": rule, "rule_text": RULES[rule], "part": part, "file": rel,
            "line": line or (line_of(path, word) if word else 1), "what": what,
            "blocked": blocked or f"{part} can't be used until it's fixed", "found": FIRST_SEEN[fid]})

    def _load(self, d):
        dpath = d["folder"] / "domain.md"
        info, err, line = read_front(dpath)
        if err:
            self.fail(d, "C0", d["name"], dpath, f"domain.md: {err}", line=line, blocked="the whole domain")
            return
        if info is None:
            self.fail(d, "C1", d["name"], ROOT / "domains.yaml", f"domains.yaml lists {d['name']}, but its folder has no domain.md",
                      word=d["name"], blocked="the whole domain")
            return
        where = {"agent": lambda n: d["folder"] / ".claude" / "agents" / f"{n}.md",
                 "skill": lambda n: d["folder"] / ".claude" / "skills" / n / "SKILL.md",
                 "source": lambda n: d["folder"] / "sources" / f"{n}.md"}
        for kind, listkey in (("agent", "agents"), ("skill", "skills"), ("source", "sources")):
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

    def resolve(self, kind, home, ref):
        """A bare name is in the part's own domain; `other/name` is in another domain."""
        dom, _, name = ref.rpartition("/")
        return (kind, dom or home, name)

    @staticmethod
    def as_seen_from(home, key):
        """How a part is named from another domain: bare at home, prefixed elsewhere."""
        return key[2] if key[1] == home else f"{key[1]}/{key[2]}"


def run_checks() -> list[dict]:
    c = Catalog()
    domain = {d["name"]: d for d in c.domains}
    for (kind, home, name), part in list(c.parts.items()):
        d, path = domain[home], c.files[(kind, home, name)]
        me = (kind, home, name)
        if kind in ("agent", "skill"):
            # C1 + C3: what it may start must exist and must list it back
            for listkey, tkind in (("skills", "skill"), ("agents", "agent")):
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
            # C1, C4, C5: the data it lists
            for ref, levels in (part.get("data") or {}).items():
                src = c.resolve("source", home, ref)
                if src not in c.parts:
                    c.fail(d, "C1", name, path, f"{name} lists source {ref}, which doesn't exist", word=ref)
                    continue
                if src[1] != home and set(levels) - {"read"}:
                    c.fail(d, "C5", name, path, f"{name} lists {ref}: {levels}, but another domain's data is read-only; "
                                                f"call one of {src[1]}'s skills or agents instead", word=ref)
                given = (c.parts[src].get("used_by") or {}).get(c.as_seen_from(src[1], me))
                if given is None:
                    c.fail(d, "C4", name, path, f"{name} lists source {ref}, but {src[2]}’s used_by doesn't list {name}", word=ref)
                elif sorted(given) != sorted(levels):
                    c.fail(d, "C4", name, path, f"{name} lists {ref}: [{', '.join(levels)}], but {src[2]}’s used_by says "
                                                f"[{', '.join(given)}]", word=ref)
        if kind == "skill":
            for iname, i in (part.get("inputs") or {}).items():  # C13
                k = (i or {}).get("kind")
                if k not in KNOWN_KINDS:
                    c.fail(d, "C13", name, path, f"{name}’s input {iname} has kind {k}, which HQ doesn't know", word=iname)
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
    return c.failures
