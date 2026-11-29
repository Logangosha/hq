"""make-visual (visuals toolkit, 3d): the file the agent wrote, as a made action; HQ checks it and writes it to the
domain's made/<run>/, and the chat shows it as a file block (hq/made.py). No tokens."""
import json
import re
import sys
from pathlib import Path

got = json.load(sys.stdin)
i = got["inputs"]
name = " ".join(str(i.get("name") or "").split())
kind = str(i.get("kind") or "other").strip().lower()
content = str(i.get("content") or "")
errors = {}
if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,80}$", name) or ".." in name:
    errors["name"] = "a plain name with its ending: sauna-shell.html"
elif Path(name).suffix.lower() not in (".html", ".htm", ".svg", ".md", ".txt", ".json", ".csv", ".js", ".css"):
    errors["name"] = "end it with .html, .svg, .md, .txt, .json, .csv, .js or .css"
if not content.strip():
    errors["content"] = "the whole file, ready to open"
if errors:
    print(json.dumps({"errors": errors}))
    sys.exit()
note = " ".join(str(i.get("note") or "").split())
print(json.dumps({"actions": [{"made": {"name": name, "kind": kind, "note": note, "content": content}}],
                  "summary": f"Made {name}" + (f": {note}" if note else "")}, ensure_ascii=False))
