"""Read an about.md (decisions › Display › Structure): each `## Heading {icon: x}` is a section;
plain text under it is a text block, an ```hq-block fence is any other block."""
import json
import re
from pathlib import Path

HEADING = re.compile(r"^##\s+(.+?)\s*(?:\{\s*icon:\s*([\w-]+)\s*\})?\s*$")
SECTION_ICONS = {"README": "article"}


def read_about(path: Path) -> list[dict]:
    try:
        return parse_about(path.read_text(encoding="utf-8"))
    except OSError:
        return []


def parse_about(text: str) -> list[dict]:
    """The about.md format from text: also what an agent hands you on a run page."""
    lines = text.splitlines()
    sections, text, fence = [], [], None

    def flush_text():
        if sections and "\n".join(text).strip():
            for para in re.split(r"\n\s*\n", "\n".join(text).strip()):
                sections[-1]["blocks"].append({"type": "text", "text": para.strip()})
        text.clear()

    for line in lines:
        if fence is not None:
            if line.strip() == "```":
                try:
                    block = json.loads("\n".join(fence))
                except json.JSONDecodeError:
                    block = {"type": "text", "text": "[unreadable block] " + " ".join(fence)}
                if sections:
                    sections[-1]["blocks"].append(block)
                fence = None
            else:
                fence.append(line)
            continue
        m = HEADING.match(line)
        if m:
            flush_text()
            title = m.group(1)
            sections.append({"title": title, "icon": m.group(2) or SECTION_ICONS.get(title, "article"), "blocks": []})
        elif line.strip() == "```hq-block":
            flush_text()
            fence = []
        else:
            text.append(line)
    flush_text()
    return sections
