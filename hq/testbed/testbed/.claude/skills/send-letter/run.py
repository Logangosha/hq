"""send-letter: put the letter in letters (sample: nothing real goes out)."""
import json
import sys

i = json.load(sys.stdin)["inputs"]
print(json.dumps({"actions": [{"act": {"source": "letters", "act": "send", "row": {"to": i["to"], "letter": i["letter"]}}}],
                  "summary": f"Sent to {i['to']} (sample: into letters)"}))
