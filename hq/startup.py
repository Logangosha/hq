"""HQ starts by itself when the PC starts (step 15c). `python -m hq.startup` puts a small launcher, HQ.vbs, in your Windows
Startup folder: when you sign in, it runs `pythonw -m hq` in HQ's folder, with no window (output in data/hq.log).
`python -m hq.startup remove` takes it out again. The launcher is written on this PC, never kept in git."""
import os
import sys
from pathlib import Path

from hq.domains import ROOT

LAUNCHER = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "HQ.vbs"


def install() -> Path:
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    LAUNCHER.write_text(
        "' HQ: starts HQ with no window when you sign in. Written by `python -m hq.startup` (HQ step 15c).\r\n"
        'Set sh = CreateObject("WScript.Shell")\r\n'
        f'sh.CurrentDirectory = "{ROOT}"\r\n'
        f'sh.Run """{pythonw}"" -m hq", 0, False\r\n', encoding="utf-8")
    return LAUNCHER


if __name__ == "__main__":
    if sys.argv[1:] == ["remove"]:
        LAUNCHER.unlink(missing_ok=True)
        print(f"Removed {LAUNCHER}")
    else:
        print(f"HQ starts when you sign in: {install()}")
