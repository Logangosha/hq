"""python -m hq: start HQ on http://localhost:8765. Started with no window (pythonw, by the Startup launcher: hq/startup.py),
its output goes to data/hq.log. If HQ is already running, a second start does nothing."""
import socket
import sys

from hq.domains import ROOT

PORT = 8765


def running() -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


if __name__ == "__main__":
    if running():
        print(f"HQ is already running on http://localhost:{PORT}")
        sys.exit(0)
    if sys.stdout is None:  # no window: write what HQ says to its log
        (ROOT / "data").mkdir(exist_ok=True)
        sys.stdout = sys.stderr = open(ROOT / "data" / "hq.log", "a", encoding="utf-8", buffering=1)
    import uvicorn

    from hq.web import app
    uvicorn.run(app, host="127.0.0.1", port=PORT)
