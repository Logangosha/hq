"""building-ready: building-setup's first step (owner, 2026-12-05). Set up already: outcome set-up, the run ends."""
import json
import site
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # HQ's folder, for hq.building
sys.path.append(site.getusersitepackages())  # HQ's own packages (yaml): a skill runs isolated (-I), without them

from hq.building import domain, is_set_up  # noqa: E402

i = json.load(sys.stdin)["inputs"]
name = " ".join(str(i.get("domain") or "").split()).lower()
d = domain(name)
if not d:
    print(json.dumps({"errors": {"domain": f"there's no domain {name}"}}))
    sys.exit()
title = d.get("title") or name
if is_set_up(name) and not str(i.get("again") or "").strip():
    summary = f"{title} is already set up for building: nothing to do."
    print(json.dumps({"actions": [], "summary": summary, "result": f"## Summary\n{summary}\n\n## Outcome\nset-up\n"}, ensure_ascii=False))
else:
    summary = f"{title} isn't set up for building yet: looking around it next."
    print(json.dumps({"actions": [], "summary": summary, "result": f"## Summary\n{summary}\n\n## Outcome\nnot-set-up\n"}, ensure_ascii=False))
