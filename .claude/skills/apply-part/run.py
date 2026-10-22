"""apply-part: part-rollout's last step. Check the reviewed draft once more, then hand it to HQ as the act on hq/definitions
(add, change or remove, picked from the draft); your OK at rollout-review covers it."""
import json
import site
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # HQ's folder, for hq.drafts
sys.path.append(site.getusersitepackages())  # HQ's own packages (yaml): a skill runs isolated (-I), without them

from hq.drafts import part_skill  # noqa: E402

print(json.dumps(part_skill(None, json.load(sys.stdin))))
