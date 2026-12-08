"""status: HQ's uncommitted files, what's working, whether a restart is safe (step 6b-2, owner 2026-12-08). No tokens."""
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

HQ = Path(__file__).resolve().parents[3]  # HQ's folder
port = os.environ.get("HQ_PORT") or "8765"
got = json.load(sys.stdin)
me = str(got.get("session") or "")

out = subprocess.run(["git", "status", "--porcelain"], cwd=HQ, capture_output=True, text=True, encoding="utf-8")
files = [line[3:].strip().strip('"') for line in out.stdout.splitlines() if line.strip()] if out.returncode == 0 else []
try:
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/busy", timeout=10) as r:
        busy = json.loads(r.read())
except OSError as e:
    print(json.dumps({"summary": "HQ didn't answer", "result": f"HQ didn't answer on port {port} ({e}): can't tell what's working"}))
    sys.exit()
chats = [c for c in busy["chats"] if c["session"] != me]
runs = [r for r in busy["runs"] if not (r["kind"] == "skill" and r["what"] == "status")]
safe = not chats and not runs

lines = [f"Uncommitted in HQ's folder ({len(files)}): " + (", ".join(files) if files else "nothing"),
         f"Working now ({len(chats) + len(runs)}): " + (", ".join([f"a chat with {c['domain']}/{c['agent']} replying" for c in chats]
                                                             + [f"#{r['id']} {r['title']}" for r in runs]) or "nothing but this chat"),
         "Safe to restart HQ now: " + ("yes" if safe else "no, wait until that's done")]
print(json.dumps({"summary": f"{len(files)} uncommitted · {len(chats) + len(runs)} working · restart {'safe' if safe else 'not safe'}",
                  "result": "\n".join(lines)}))
