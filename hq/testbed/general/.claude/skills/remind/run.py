"""remind: a reminder's words, as they are (step 12c-5, no tokens)."""
import json
import sys

text = str(json.load(sys.stdin)["inputs"].get("text") or "").strip()
if not text:
    print(json.dumps({"errors": {"text": "needed"}}))
    sys.exit()
print(json.dumps({"actions": [], "summary": text, "result": f"## Summary\n{text}\n"}, ensure_ascii=False))
