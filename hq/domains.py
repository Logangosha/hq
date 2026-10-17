"""Read HQ's domain list and each domain's domain.md. Read fresh on every call: never stored."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DOMAIN_LIST = ROOT / "domains.yaml"


def front_matter(path: Path) -> dict:
    """The YAML between the --- lines at the top of a file; {} if missing or unreadable."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    if not text.startswith("---"):
        return {}
    try:
        return yaml.safe_load(text.split("---", 2)[1]) or {}
    except yaml.YAMLError:
        return {}


def load_domains() -> list[dict]:
    """HQ first, then the rest in domains.yaml order. Each: name, title, icon, folder."""
    listed = yaml.safe_load(DOMAIN_LIST.read_text(encoding="utf-8")) or {}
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
