"""set-up-building: is the domain set up for building? If not, draw Set up building on X? (owner, 2026-12-04). Writes
nothing: Set it up has advisor start hq's building-setup workflow."""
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
    print(json.dumps({"errors": {"domain": f"there's no domain {name}: a domain's name, like hq or testbed (a project HQ doesn't know: Teach HQ first)"}}))
    sys.exit()
title = d.get("title") or name
if is_set_up(name):
    print(json.dumps({"result": f"{title} is set up for building. Building itself comes with slice 2b: say so in one line.",
                      "summary": f"{title} is set up for building"}, ensure_ascii=False))
    sys.exit()
block = {"type": "setup", "domain": name, "title": title, "step": "offer"}
summary = f"Asked: set up building on {title}?"
print(json.dumps({"result": f"## Summary\n{summary}\n\n```hq-block\n{json.dumps(block, ensure_ascii=False)}\n```\n\n"
                            f"Wait for their Set it up, then start hq/building-setup with domain {name}.\n",
                  "summary": summary}, ensure_ascii=False))
