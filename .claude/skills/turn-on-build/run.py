"""turn-on-build: building-setup's last step (owner, 2026-12-04). Turns on build in the domain with the setup you OK'd."""
import json
import site
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # HQ's folder, for hq.building
sys.path.append(site.getusersitepackages())  # HQ's own packages (yaml): a skill runs isolated (-I), without them

from hq.building import ASKS, turn_on  # noqa: E402

i = json.load(sys.stdin)["inputs"]
name = " ".join(str(i.get("domain") or "").split()).lower()
setup = str(i.get("setup") or "").strip()
heads = [ln.split(":", 1)[0].strip() for ln in setup.splitlines() if ln.strip()]
if heads[:6] != list(ASKS):
    print(json.dumps({"errors": {"setup": "one line per answer, the six in order: " + " · ".join(ASKS)}}))
    sys.exit()
try:
    turn_on(name, setup)
except ValueError as e:
    print(json.dumps({"errors": {"domain": str(e)}}))
    sys.exit()
from hq.building import domain  # noqa: E402
title = (domain(name) or {}).get("title") or name
summary = f"Building is on in {title}: from now on its ideas can be built."
print(json.dumps({"actions": [], "summary": f"build is on in {name}", "result": "## Summary" + chr(10) + summary + chr(10)}, ensure_ascii=False))
