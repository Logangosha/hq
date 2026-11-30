"""Reach HQ from your phone (phone 1, owner 2026-11-30): HQ still listens only on 127.0.0.1; Tailscale Serve passes it
on to your own devices at https://<this PC>.<your tailnet>.ts.net. Nothing here opens a port or touches the network.

Two rules: a press (POST) is taken only from HQ's own pages, here or at that private address; and a request that came
through Tailscale Funnel (the public-internet share, which must stay off) is refused outright, whatever it asks."""
import json
import shutil
import subprocess
import time
from pathlib import Path

TAILSCALE = Path(r"C:\Program Files\Tailscale\tailscale.exe")


_known: dict = {"name": None, "at": 0.0}


def private_name() -> str | None:
    """This PC's name on your tailnet, asked of Tailscale at most once a minute (so signing in later needs no restart)."""
    if _known["name"] is None and time.monotonic() - _known["at"] > 60:
        _known["at"] = time.monotonic()
        _known["name"] = _ask_tailscale()
    return _known["name"]


def _ask_tailscale() -> str | None:
    """This PC's name on your tailnet (e.g. desk.tail1234.ts.net), from Tailscale itself; None without Tailscale."""
    exe = shutil.which("tailscale") or (str(TAILSCALE) if TAILSCALE.exists() else None)
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "status", "--json"], capture_output=True, text=True, timeout=10,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        name = (json.loads(out).get("Self") or {}).get("DNSName") or ""
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    name = name.rstrip(".").lower()
    return name if name.endswith(".ts.net") else None


def own_origins(port: str | int, name: str | None) -> set[str]:
    """The pages a press may come from: HQ on this PC, and HQ at its private address (Serve's https, port 443)."""
    own = {f"http://localhost:{port}", f"http://127.0.0.1:{port}", f"http://[::1]:{port}"}
    return own | ({f"https://{name}"} if name else set())


def from_funnel(headers) -> bool:
    """Tailscale marks every request that came in from the public internet through Funnel."""
    return headers.get("tailscale-funnel-request") is not None
