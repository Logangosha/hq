"""Read HQ's domain list and each domain's domain.md. Read fresh on every call: never stored."""
import copy
import os
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DOMAIN_LIST = ROOT / "domains.yaml"
PORT = int(os.environ.get("HQ_PORT") or 8765)  # 8765; the test suite's scratch copy runs on its own (hq/tests.py)


class Loader(getattr(yaml, "CSafeLoader", yaml.SafeLoader)):
    """Safe YAML where only true and false are yes/no values: a gate's `no` and `ok` stay words (YAML 1.1 reads no as false).
    The C reader when PyYAML has it: about 9x faster, same results (speed fix, 2026-11-12)."""


Loader.yaml_implicit_resolvers = {k: [(tag, rx) for tag, rx in v if tag != "tag:yaml.org,2002:bool"]
                                  for k, v in yaml.SafeLoader.yaml_implicit_resolvers.items()}
Loader.add_implicit_resolver("tag:yaml.org,2002:bool", re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"),
                             list("tTfF"))


def load_yaml(text: str):
    return yaml.load(text, Loader=Loader)


FRONT: dict = {}  # path → ((modified, size), its front matter): read again only when the file changed (speed fix, 2026-12-06)


def front_matter(path: Path) -> dict:
    """The YAML between the --- lines at the top of a file; {} if missing or unreadable. Each call gets its own copy."""
    try:
        st = os.stat(path)
    except OSError:
        return {}
    key = (st.st_mtime_ns, st.st_size)
    hit = FRONT.get(path)
    if hit is None or hit[0] != key:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            return {}
        got = {}
        if text.startswith("---"):
            try:
                got = load_yaml(text.split("---", 2)[1]) or {}
            except yaml.YAMLError:
                got = {}
        FRONT[path] = hit = (key, got)
    return copy.deepcopy(hit[1])


def load_domains() -> list[dict]:
    """HQ first, then the rest in domains.yaml order. Each: name, title, icon, folder."""
    listed = load_yaml(DOMAIN_LIST.read_text(encoding="utf-8")) or {}
    out = []
    for name, location in listed.items():
        folder = (ROOT / str(location)).resolve()
        info = front_matter(folder / "domain.md")
        out.append({
            "name": name,
            "title": info.get("title") or name,
            "icon": info.get("icon") or "folder",
            "purpose": info.get("purpose") or "",
            "folder": folder,
            "archived": str(info.get("archived") or ""),  # step 2j: the day it was archived, or ""
        })
    out.sort(key=lambda d: d["name"] != "hq")
    return out


GROUP_LIST = ROOT / "groups.yaml"


def load_groups(domains: list[dict] | None = None) -> list[dict]:
    """HQ's groups in groups.yaml order (step 2a). Each: name, title, summary, icon (its first domain's, else its first
    group's), domains (the loaded ones, in the group's order), groups (the names of the groups inside it, step 2f),
    parent (the group it's inside, or None at the top, on Home) and path (titles from the top down to it: Work, Jobs).
    A group listed inside two, inside itself or in a loop keeps only its first place (checks show the rest, C19). A
    listed domain in no group goes under Other; HQ is in none. Read fresh."""
    domains = load_domains() if domains is None else domains
    by_name = {d["name"]: d for d in domains if d["name"] != "hq" and not d.get("archived")}
    gone = {d["name"]: d for d in domains if d["name"] != "hq" and d.get("archived")}  # step 2j: listed apart, in their group
    listed = (load_yaml(GROUP_LIST.read_text(encoding="utf-8")) if GROUP_LIST.exists() else None) or {}
    out, placed = [], set()
    for name, g in listed.items():
        g = g if isinstance(g, dict) else {}
        mine = [by_name[n] for n in g.get("domains") or [] if n in by_name and n not in placed]
        placed |= {d["name"] for d in mine}
        old = [gone[n] for n in g.get("domains") or [] if n in gone and n not in placed]
        placed |= {d["name"] for d in old}
        out.append({"name": str(name), "title": g.get("title") or str(name), "summary": g.get("summary") or "",
                    "icon": mine[0]["icon"] if mine else "folder", "domains": mine, "archived": old,
                    "kids": [str(k) for k in g.get("groups") or []]})
    by = {g["name"]: g for g in out}
    parent: dict[str, str] = {}

    def above(name: str):
        while name in parent:
            name = parent[name]
            yield name

    for g in out:
        g["groups"] = []
        for k in g.pop("kids"):
            if k in by and k != g["name"] and k not in parent and k not in above(g["name"]) and k not in g["groups"]:
                parent[k] = g["name"]
                g["groups"].append(k)
    for g in out:
        g["parent"] = parent.get(g["name"])
        g["path"] = [by[n]["title"] for n in reversed(list(above(g["name"])))] + [g["title"]]
    for g in out:  # a group of groups takes its first group's icon
        k = g
        while not k["domains"] and k["groups"]:
            k = by[k["groups"][0]]
        g["icon"] = k["domains"][0]["icon"] if k["domains"] else g["icon"]
    rest = [d for d in by_name.values() if d["name"] not in placed]
    old = [d for d in gone.values() if d["name"] not in placed]
    if rest or old:
        out.append({"name": "other", "title": "Other", "summary": "Domains in no group yet", "icon": "folder", "domains": rest, "archived": old,
                    "groups": [], "parent": None, "path": ["Other"]})
    return out


def within(group: dict, groups: list[dict]) -> list[dict]:
    """Every domain in a group, also in the groups inside it (step 2f)."""
    by = {g["name"]: g for g in groups}
    out = list(group["domains"])
    for k in group.get("groups") or []:
        out += within(by[k], groups)
    return out


def path_title(group: dict | None) -> str:
    """Work › Jobs: a group's place from the top (step 2f)."""
    return " › ".join(group["path"]) if group else ""


def group_of(domain: str, groups: list[dict] | None = None) -> dict | None:
    return next((g for g in groups or load_groups() if any(d["name"] == domain for d in g["domains"])), None)
