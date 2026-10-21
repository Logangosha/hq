"""send-email: put the OK'd email in the outbox (sample: no real email goes out)."""
import json
import sys

job = json.load(sys.stdin)
to, draft = job["inputs"]["to"], job["inputs"]["draft"]
print(json.dumps({"actions": [{"act": {"source": "outbox", "act": "send", "row": {"to": to, "email": draft}}}],
                  "summary": f"Sent to {to} (sample: into the outbox)"}))
