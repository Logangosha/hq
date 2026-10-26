"""The kraken connector (step 23b slice 7): HQ's own small MCP server for Kraken, read only. Claude Code starts it
(`python -m hq.kraken serve`, registered as kraken); agents reach it only through a source behind it
(gauchat-finances/kraken). Kraken left Plaid (owner, 2026-10-25): Plaid's calls for it failed on Plaid's side
(INTERNAL_SERVER_ERROR), first its investments, then its balance.

Its login: the owner's read-only key as `hq-kraken` in Credential Manager (user name: the API key; password: the private
key; Query Funds is all it needs). Only this program reads it; none of it is ever written to a file. Prices are Kraken's
public ones, in US dollars; the balance is what the holdings are worth now."""
import base64
import hashlib
import hmac
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from hq import creds  # noqa: E402

API = "https://api.kraken.com"
KEY = "hq-kraken"
BANK = "Kraken"  # as update-accounts names the account: balance-kraken, holdings-kraken
VIA = "Kraken's own API"
CASH = {"ZUSD": "USD", "USD": "USD"}


class KrakenError(Exception):
    pass


def ask(path: str, data: dict | None = None) -> dict:
    """A public call (GET) or, with data, a private one signed with the key (POST)."""
    if data is None:
        req = urllib.request.Request(API + path)
    else:
        key, secret = creds.read(KEY) or (None, None)
        if key is None:
            raise KrakenError(f"No {KEY} in Credential Manager")
        data = {"nonce": str(time.time_ns() // 1000)} | data
        post = urllib.parse.urlencode(data)
        sign = hmac.new(base64.b64decode(secret), path.encode() + hashlib.sha256((data["nonce"] + post).encode()).digest(),
                        hashlib.sha512)
        req = urllib.request.Request(API + path, post.encode(),
                                     {"API-Key": key, "API-Sign": base64.b64encode(sign.digest()).decode()})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            got = json.load(r)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        raise KrakenError(f"Kraken didn't answer ({getattr(e, 'reason', e)})") from None
    if got.get("error"):
        raise KrakenError(", ".join(got["error"]))
    return got["result"]


def holdings() -> list[dict]:
    """What the Kraken account holds, in plaid.holdings()' shape, priced in dollars now; or one {bank, error}."""
    try:
        held = {a: float(q) for a, q in ask("/0/private/Balance", {}).items() if float(q) > 0}
        names = ask("/0/public/Assets")
        out, coins, cash = [], {}, 0.0
        for a, q in held.items():
            base = a.split(".")[0]  # USD.HOLD, DOT.S …: the same asset, held or staked
            if base in CASH:
                cash += q
            else:
                alt = (names.get(base) or {}).get("altname", base)
                coins[alt] = coins.get(alt, 0.0) + q
        if cash:
            out.append({"ticker": "USD", "security": "US dollars", "type": "cash", "quantity": cash, "value": round(cash, 2)})
        for c, q in coins.items():
            try:  # one pair per call: Kraken answers under its own pair name (XBTUSD comes back as XXBTZUSD)
                last = float(next(iter(ask(f"/0/public/Ticker?pair={c}USD").values()))["c"][0])
            except KrakenError:
                last = None  # no dollar pair: shown, not priced
            out.append({"ticker": "BTC" if c == "XBT" else c, "security": c, "type": "cryptocurrency", "quantity": q,
                        "value": None if last is None else round(q * last, 2)})
    except KrakenError as e:
        return [{"bank": BANK, "error": f"couldn't get its holdings from Kraken ({e})"}]
    return [h | {"bank": BANK, "name": None, "mask": None, "subtype": None, "via": VIA} for h in out]


def rows() -> dict:
    """For a skill reading the kraken source, in the bank source's shape: the account (its balance: the holdings' worth)
    and its holdings. The numbers only, never the key."""
    held = holdings()
    if any("error" in h for h in held):
        return {"accounts": held, "holdings": held}
    worth = round(sum(h.get("value") or 0 for h in held), 2)
    acct = {"bank": BANK, "account": BANK, "balance": f"${worth:,.2f}", "name": None, "mask": None, "subtype": None,
            "current": worth, "available": None, "via": VIA}
    return {"accounts": [acct], "holdings": held}


def accounts() -> str:
    """The accounts tool: the balance, then each holding, saying where the number came from and when."""
    got, now = rows(), datetime.now().strftime("%Y-%m-%d %H:%M")
    if any("error" in a for a in got["accounts"]):
        return got["accounts"][0]["error"]
    return "\n".join([f"Kraken: {got['accounts'][0]['balance']}, live from Kraken at {now}"] +
                     [f"  {h['ticker']} {h['quantity']:g}: " + ("no dollar price" if h["value"] is None else f"${h['value']:,.2f}")
                      for h in sorted(got["holdings"], key=lambda h: -(h["value"] or 0))])


# The MCP server: JSON-RPC over stdin/stdout, one message per line (as hq/plaid.py).
TOOLS = [{"name": "accounts", "description": "The Kraken account's balance and what it holds, asked of Kraken now, in "
          "dollars. Read only. Each line says where the number came from and when.",
          "inputSchema": {"type": "object", "properties": {}}}]


def serve() -> None:
    for line in sys.stdin:
        if not line.strip():
            continue
        msg = json.loads(line)
        mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
        if mid is None:
            continue  # a notification: nothing to answer
        if method == "initialize":
            out = {"result": {"protocolVersion": params.get("protocolVersion", "2025-06-18"),
                              "capabilities": {"tools": {}}, "serverInfo": {"name": "kraken", "version": "1"}}}
        elif method == "tools/list":
            out = {"result": {"tools": TOOLS}}
        elif method == "tools/call" and params.get("name") == "accounts":
            out = {"result": {"content": [{"type": "text", "text": accounts()}]}}
        elif method == "ping":
            out = {"result": {}}
        else:
            out = {"error": {"code": -32601, "message": f"no {method}"}}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid} | out) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    {"serve": serve, "rows": lambda: print(json.dumps(rows(), ensure_ascii=False))}[sys.argv[1] if len(sys.argv) > 1 else "serve"]()
