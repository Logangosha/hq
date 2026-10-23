"""make-note: the note, and the comment it was sent back with (T5: the step sees your comment)."""
import json
import sys

i = json.load(sys.stdin)["inputs"]
note = i["text"] + (f" (changed: {i['comment']})" if i.get("comment") else "")
print(json.dumps({"result": f"## Summary\nNote: {note}\n\n## Note\n{note}", "summary": f"Note: {note}"}))
