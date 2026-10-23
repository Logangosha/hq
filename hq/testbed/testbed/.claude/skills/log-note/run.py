"""log-note: one row for notes. Reads its inputs, returns the row; HQ checks and writes it."""
import json
import sys

i = json.load(sys.stdin)["inputs"]
if i["count"] is not None and i["count"] <= 0:
    print(json.dumps({"errors": {"count": "more than 0"}}))
else:
    row = {k: i.get(k) for k in ("text", "more", "count", "day", "kind")}
    print(json.dumps({"actions": [{"add_row": {"source": "notes", "row": row}}], "summary": f"Noted: {i['text']}"}))
