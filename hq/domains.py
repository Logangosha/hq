"""Read HQ's domain list and each domain's domain.md. Read fresh on every call: never stored."""
import os
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DOMAIN_LIST = ROOT / "domains.yaml"
PORT = int(os.environ.get("HQ_PORT") or 8765)  # 8765; the test suite's scratch copy runs on its own (hq/tests.py)


class Loader(yaml.SafeLoader):
    """Safe YAML where only true and false are yes/no values: a gate's `no` and `ok` stay words (YAML 1.1 reads no as false)."""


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
