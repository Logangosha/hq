"""Read HQ's domain list and each domain's domain.md. Read fresh on every call: never stored."""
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


def front_matter(path: Path) -> dict:
    """The YAML between the --- lines at the top of a file; {} if missing or unreadable."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    if not text.startswith("---"):
        return {}
    try:
        return load_yaml(text.split("---", 2)[1]) or {}
    except yaml.YAMLError:
        return {}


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
        })
    out.sort(key=lambda d: d["name"] != "hq")
    return out


GROUP_LIST = ROOT / "groups.yaml"


def load_groups(domains: list[dict] | None = None) -> list[dict]:
    """HQ's groups in groups.yaml order (step 2a). Each: name, title, summary, icon (its first domain's), domains (the
    loaded ones, in the group's order). A listed domain in no group goes under Other; HQ is in none. Read fresh."""
    domains = load_domains() if domains is None else domains
    by_name = {d["name"]: d for d in domains if d["name"] != "hq"}
    listed = (load_yaml(GROUP_LIST.read_text(encoding="utf-8")) if GROUP_LIST.exists() else None) or {}
    out, placed = [], set()
    for name, g in listed.items():
        g = g or {}
        mine = [by_name[n] for n in g.get("domains") or [] if n in by_name and n not in placed]
        placed |= {d["name"] for d in mine}
        out.append({"name": str(name), "title": g.get("title") or str(name), "summary": g.get("summary") or "",
                    "icon": mine[0]["icon"] if mine else "folder", "domains": mine})
    rest = [d for d in by_name.values() if d["name"] not in placed]
    if rest:
        out.append({"name": "other", "title": "Other", "summary": "Domains in no group yet", "icon": "folder", "domains": rest})
    return out


def group_of(domain: str, groups: list[dict] | None = None) -> dict | None:
    return next((g for g in groups or load_groups() if any(d["name"] == domain for d in g["domains"])), None)
