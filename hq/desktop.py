"""Open things on the HQ PC's desktop, in front of the browser."""
import ctypes
import os
import subprocess
import threading
import time
from ctypes import wintypes
from pathlib import Path

user32 = ctypes.windll.user32
SW_RESTORE = 9
VK_MENU = 0x12
KEYEVENTF_KEYUP = 0x2


def open_on_desktop(path: Path) -> None:
    """Open a file or folder with its usual app (or show it in its folder), then bring that window to the front."""
    try:
        os.startfile(path)
    except OSError:  # no app for this file type: show it in its folder instead
        subprocess.Popen(["explorer", "/select,", str(path)])
    threading.Thread(target=_bring_to_front, args=(path.name,), daemon=True).start()


def _windows_titled(text: str) -> list[int]:
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            if text.lower() in buf.value.lower():
                found.append(hwnd)
        return True

    user32.EnumWindows(each, 0)
    return found


def _front(hwnd: int) -> None:
    """Windows won't let a background program take focus; a tap of Alt first lifts that lock."""
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    user32.keybd_event(VK_MENU, 0, 0, 0)
    user32.keybd_event(VK_MENU, 0, KEYEVENTF_KEYUP, 0)
    user32.SetForegroundWindow(hwnd)


def _bring_to_front(name: str, wait: float = 5.0) -> None:
    end = time.monotonic() + wait
    while time.monotonic() < end:
        hits = _windows_titled(name)
        if hits:
            _front(hits[0])
            return
        time.sleep(0.2)


TERMINAL = "CASCADIA_HOSTING_WINDOW_CLASS"  # every Windows Terminal window


def _terminals() -> set[int]:
    found = set()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        buf = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, buf, 64)
        if buf.value == TERMINAL and user32.IsWindowVisible(hwnd):
            found.add(hwnd)
        return True

    user32.EnumWindows(each, 0)
    return found


def open_terminal_in_front(cmd: list[str], env: dict | None = None, wait: float = 10.0) -> None:
    """Start a new Windows Terminal window (wt -w new …) and bring it to the front, over the browser (owner,
    2026-10-25: Send on Home opened it behind)."""
    before = _terminals()
    subprocess.Popen(cmd, env=env)

    def find():
        end = time.monotonic() + wait
        while time.monotonic() < end:
            new = _terminals() - before
            if new:
                time.sleep(0.3)  # let it finish drawing, then take focus
                _front(next(iter(new)))
                return
            time.sleep(0.2)

    threading.Thread(target=find, daemon=True).start()
