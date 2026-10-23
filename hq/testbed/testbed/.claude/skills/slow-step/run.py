"""slow-step: wait, then say so."""
import json
import sys
import time

i = json.load(sys.stdin)["inputs"]
s = min(max(float(i["seconds"] or 1), 1), 20)
time.sleep(s)
print(json.dumps({"summary": f"Waited {s:g} s"}))
