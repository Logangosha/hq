"""Talk to an agent (Home, step 23b 3b): the terminal HQ opens runs this, which starts claude with your first message
handed over as is. Windows Terminal never reads the message: it would split it at each ; and fill in %NAME%.
python say.py <message file> claude <its arguments…>; the file is removed once read."""
import signal
import subprocess
import sys
from pathlib import Path

f = Path(sys.argv[1])
message = f.read_text(encoding="utf-8")
f.unlink()
if message.startswith("-"):
    message = " " + message  # not taken for one of claude's options
signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl+C is claude's, not a reason to end it
sys.exit(subprocess.call([*sys.argv[2:], message]))
