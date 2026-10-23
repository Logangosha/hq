"""pin-up: one row for board."""
import json
import sys

i = json.load(sys.stdin)["inputs"]
print(json.dumps({"actions": [{"add_row": {"source": "board", "row": {"text": i["text"]}}}], "summary": f"Pinned: {i['text']}"}))
