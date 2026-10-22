"""change-part: check a draft that changes parts, then hand it to HQ as an act on hq/definitions (it waits at part-check)."""
import json
import site
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # HQ's folder, for hq.drafts
sys.path.append(site.getusersitepackages())  # HQ's own packages (yaml): a skill runs isolated (-I), without them

from hq.drafts import part_skill  # noqa: E402

print(json.dumps(part_skill("change", json.load(sys.stdin))))
