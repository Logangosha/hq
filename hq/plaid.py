"""The plaid connector (step 23b slice 5): HQ's own small MCP server for Plaid's free Trial, read only. Claude Code
starts it (`python -m hq.plaid serve`, registered as plaid-bank); agents reach it only through a source behind it
(gauchat-finances/bank) whose levels give its tools, like any connector (hq/access.py).

Its login: the client ID and secret in Credential Manager as `hq-plaid`; each linked bank's key as `hq-plaid-item-<n>`
(user name: the bank's name). Only this program reads them; HQ's pages never do, and none is ever written to a file.
`python -m hq.plaid link` (the Link a bank button on the connector's page) serves one page on localhost with Plaid's
own window, where the owner signs in to the bank; it keeps a list of what's linked, names only, in data/plaid-links.json.
No product that moves money is ever asked for."""
import html
import json
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from hq import creds  # noqa: E402

API = "https://production.plaid.com"
LINKS = ROOT / "data" / "plaid-links.json"  # what's linked: bank names and dates only
ITEM = "hq-plaid-item-"
FREE = 10  # the Trial's connections; removing one doesn't give it back
PORT = 8766


class PlaidError(Exception):
    pass


def call(path: str, body: dict) -> dict:
    login = creds.read("hq-plaid")
    if login is None:
        raise PlaidError("No hq-plaid in Credential Manager (user name: the client ID; password: the Production secret)")
    req = urllib.request.Request(API + path, json.dumps({"client_id": login[0], "secret": login[1]} | body).encode(),
                                 {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            err = json.load(e)
        except ValueError:
            raise PlaidError(f"Plaid said {e.code}") from None
        raise PlaidError(f"{err.get('error_code')}: {err.get('display_message') or err.get('error_message')}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:  # no answer in time (e.g. just after Allow investments)
        raise PlaidError(f"Plaid didn't answer ({getattr(e, 'reason', e)}); try Update again") from None


def money(v) -> str:
    return "?" if v is None else f"-${-v:,.2f}" if v < 0 else f"${v:,.2f}"


def rows() -> list[dict]:
    """Every linked account with its balance, asked of the bank now: {bank, account, balance} or {bank, error}."""
    out = []
    for _, bank, key in sorted(creds.every(ITEM)):
        try:
            got = call("/accounts/balance/get", {"access_token": key})
        except PlaidError as e:
            out.append({"bank": bank, "error": f"couldn't ask the bank ({e}). If it needs a sign-in, use Link a bank again."})
            continue
        for a in got.get("accounts") or []:
            b = a.get("balances") or {}
            avail = f", available {money(b['available'])}" if b.get("available") not in (None, b.get("current")) else ""
            out.append({"bank": bank, "account": f"{a.get('name')} ····{a.get('mask')} ({a.get('subtype')})",
                        "balance": money(b.get("current")) + avail, "name": a.get("name"), "mask": a.get("mask"),
                        "subtype": a.get("subtype"), "current": b.get("current"), "available": b.get("available")})
    return out


DAYS = 90  # what Plaid keeps for a link made without asking for more
WAIT = 30  # seconds to wait for Plaid to fetch new rows after a refresh (it usually takes a few)


def refresh() -> list[dict]:
    """Ask Plaid to fetch each bank's new transactions now (it otherwise does so on its own, a few times a day, while
    balances are always asked of the bank live), then wait up to WAIT seconds for it: {bank, rows_as_of, behind}. Behind
    means Plaid hadn't finished, so rows since rows_as_of may be missing though the balance holds them."""
    def last(key):
        return ((call("/item/get", {"access_token": key}).get("status") or {}).get("transactions") or {}).get("last_successful_update")
    items, out = sorted(creds.every(ITEM)), []
    asked = {}
    for _, bank, key in items:
        try:
            asked[bank] = last(key)
            call("/transactions/refresh", {"access_token": key})
        except PlaidError as e:
            out.append({"bank": bank, "rows_as_of": asked.get(bank), "behind": True, "error": f"couldn't refresh ({e})"})
    waiting, until = {b for b in asked if not any(o["bank"] == b for o in out)}, time.time() + WAIT
    seen = dict(asked)
    while waiting and time.time() < until:
        time.sleep(3)
        for _, bank, key in items:
            if bank in waiting:
                try:
                    seen[bank] = last(key)
                except PlaidError:
                    continue
                if seen[bank] != asked[bank]:
                    waiting.discard(bank)
    out += [{"bank": b, "rows_as_of": seen[b], "behind": b in waiting} for b in asked if not any(o["bank"] == b for o in out)]
    return out


def transactions() -> list[dict]:
    """Every posted bank-account transaction of the last DAYS days (pending ones change their ID once posted, so they
    wait). Plaid's amount: plus is money out, minus is money in. Investment accounts have none here."""
    out, start, end = [], (date.today() - timedelta(days=DAYS)).isoformat(), date.today().isoformat()
    for _, bank, key in sorted(creds.every(ITEM)):
        got, seen = [], 0
        try:
            while True:
                page = call("/transactions/get", {"access_token": key, "start_date": start, "end_date": end,
                                                  "options": {"count": 500, "offset": seen}})
                got += page["transactions"]
                seen += len(page["transactions"])
                if not page["transactions"] or seen >= page["total_transactions"]:
                    break
        except PlaidError as e:
            out.append({"bank": bank, "error": f"couldn't get its transactions ({e})"})
            continue
        accts = {a["account_id"]: a for a in page.get("accounts") or []}
        for t in got:
            a = accts.get(t["account_id"]) or {}
            if t.get("pending") or a.get("type") != "depository":
                continue
            cat = t.get("personal_finance_category") or {}
            out.append({"bank": bank, "bank_id": t["transaction_id"], "date": t["date"], "amount": t["amount"],
                        "payee": t.get("merchant_name") or t.get("name"), "primary": cat.get("primary"),
                        "detailed": cat.get("detailed"), "name": a.get("name"), "mask": a.get("mask"),
                        "subtype": a.get("subtype")})
    return out


MOVES = ("cash", "transfer")  # money in or out of an investment account (deposits, contributions, dividends); buys
# and sells only change what it holds, so they go apart (activity's trades)


def activity() -> tuple[list[dict], list[dict]]:
    """For the links allowed investments, the last DAYS days of each investment account: (money moves, buys and sells).
    Money moves: into or out of the account, in the same shape as transactions() (amount: plus is out of the account),
    so each transfer from the bank can be traced to where it landed. Buys and sells: what the money bought, since E*TRADE
    doesn't always report the deposit (owner, 2026-10-25: the weekly $375 showed only as buys in the brokerage)."""
    allowed, out, trades = {g["bank"] for g in links() if g.get("investments")}, [], []
    start, end = (date.today() - timedelta(days=DAYS)).isoformat(), date.today().isoformat()
    for _, bank, key in sorted(creds.every(ITEM)):
        if bank not in allowed:
            continue
        got, seen = [], 0
        try:
            while True:
                page = call("/investments/transactions/get", {"access_token": key, "start_date": start, "end_date": end,
                                                              "options": {"count": 500, "offset": seen}})
                got += page["investment_transactions"]
                seen += len(page["investment_transactions"])
                if not page["investment_transactions"] or seen >= page["total_investment_transactions"]:
                    break
        except PlaidError as e:
            out.append({"bank": bank, "error": f"couldn't get its investment activity ({e})"})
            continue
        accts = {a["account_id"]: a for a in page.get("accounts") or []}
        secs = {s["security_id"]: s for s in page.get("securities") or []}
        for t in got:
            if t.get("type") in ("buy", "sell"):
                a, s = accts.get(t["account_id"]) or {}, secs.get(t.get("security_id")) or {}
                trades.append({"bank": bank, "name": a.get("name"), "mask": a.get("mask"), "subtype": a.get("subtype"),
                               "date": t["date"], "type": t["type"], "amount": abs(t["amount"]),
                               "ticker": s.get("ticker_symbol") or s.get("name")})
            if t.get("type") not in MOVES:
                continue
            a, sub = accts.get(t["account_id"]) or {}, str(t.get("subtype") or "")
            out.append({"bank": bank, "bank_id": t["investment_transaction_id"], "date": t["date"], "amount": t["amount"],
                        "payee": t.get("name"), "primary": "INCOME" if sub in ("dividend", "interest") else
                        "TRANSFER_IN" if t["amount"] < 0 else "TRANSFER_OUT", "detailed": f"INVESTMENT_{sub.upper()}",
                        "name": a.get("name"), "mask": a.get("mask"), "subtype": a.get("subtype")})
    return out, trades


def holdings() -> list[dict]:
    """What each investment account holds, for the links allowed investments (the Link a bank page); others are skipped."""
    allowed, out = {g["bank"] for g in links() if g.get("investments")}, []
    for _, bank, key in sorted(creds.every(ITEM)):
        if bank not in allowed:
            continue
        try:
            got = call("/investments/holdings/get", {"access_token": key})
        except PlaidError as e:
            out.append({"bank": bank, "error": f"couldn't get its holdings ({e})"})
            continue
        accts = {a["account_id"]: a for a in got.get("accounts") or []}
        secs = {s["security_id"]: s for s in got.get("securities") or []}
        for h in got.get("holdings") or []:
            a, s = accts.get(h["account_id"]) or {}, secs.get(h["security_id"]) or {}
            out.append({"bank": bank, "name": a.get("name"), "mask": a.get("mask"), "subtype": a.get("subtype"),
                        "security": s.get("name"), "ticker": s.get("ticker_symbol"), "type": s.get("type"),
                        "quantity": h.get("quantity"), "value": h.get("institution_value")})
    return out


def accounts() -> str:
    """The accounts tool: one line each, saying where the number came from and when."""
    got, now = rows(), datetime.now().strftime("%Y-%m-%d %H:%M")
    if not got:
        return "No bank is linked yet: use Link a bank on HQ's plaid connector page."
    return "\n".join(f"{r['bank']}: {r['error']}" if "error" in r else
                     f"{r['bank']} {r['account']}: {r['balance']}, live from {r['bank']} at {now}" for r in got)


# The MCP server: JSON-RPC over stdin/stdout, one message per line.
TOOLS = [{"name": "accounts", "description": "Every linked bank account (Capital One, E*TRADE…) with its balance, asked of the bank "
          "now. Read only. Each line says where the number came from and when.",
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
                              "capabilities": {"tools": {}}, "serverInfo": {"name": "plaid-bank", "version": "1"}}}
        elif method == "tools/list":
            out = {"result": {"tools": TOOLS}}
        elif method == "tools/call" and params.get("name") == "accounts":
            try:
                out = {"result": {"content": [{"type": "text", "text": accounts()}]}}
            except PlaidError as e:
                out = {"result": {"content": [{"type": "text", "text": str(e)}], "isError": True}}
        elif method == "ping":
            out = {"result": {}}
        else:
            out = {"error": {"code": -32601, "message": f"no {method}"}}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid} | out) + "\n")
        sys.stdout.flush()


def links() -> list[dict]:
    return json.loads(LINKS.read_text(encoding="utf-8")) if LINKS.exists() else []


PAGE = """<!doctype html><meta charset="utf-8"><title>Link a bank · HQ</title>
<style>body{font:16px system-ui;background:#f4f4f2;margin:0;display:grid;place-items:center;min-height:100vh}
main{background:#fff;padding:32px;border-radius:12px;max-width:420px}button{font:inherit;padding:10px 18px;border-radius:8px;
border:0;background:#1a1a1a;color:#fff;cursor:pointer}p{color:#555}</style>
<main><h2>Link a bank</h2><p>Plaid's own window opens. Sign in to your bank there: HQ never sees your login.
Read only: balances and transactions. Uses 1 of your 10 free connections.</p>
<button id=go>Open Plaid</button><p id=said></p>
<h3>Already linked</h3><p>Allow investments: what each account holds (read only). Same connection, nothing new used.</p>
<div id=linked>__LINKED__</div></main>
<script src="https://cdn.plaid.com/link/v2/stable/link-initialize.js"></script>
<script>
const said = t => document.getElementById('said').textContent = t;
async function open(item) {
  const r = await fetch('/token', {method: 'POST', body: JSON.stringify({item})}); const j = await r.json();
  if (!j.link_token) return said(j.error);
  Plaid.create({token: j.link_token,
    onSuccess: async (pub, meta) => {
      said('Saving…');
      const s = await fetch('/done', {method: 'POST', body: JSON.stringify({pub, item, bank: meta.institution && meta.institution.name})});
      said((await s.json()).said);
    },
    onExit: (err) => said(err ? (err.display_message || err.error_message) : 'Closed: nothing changed.')}).open();
}
document.getElementById('go').onclick = () => open(null);
document.querySelectorAll('[data-item]').forEach(b => b.onclick = () => open(b.dataset.item));
</script>"""


def link() -> None:
    """One page on localhost; it stops by itself after a link, or after 15 minutes."""
    class Page(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self, body: str, kind: str = "application/json"):
            data = body.encode()
            self.send_response(200)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            allowed = {g["bank"] for g in links() if g.get("investments")}
            rows = "".join(f"<p>{html.escape(bank)}: " + ("investments allowed" if bank in allowed else
                           f"<button data-item='{html.escape(t)}'>Allow investments</button>") + "</p>"
                           for t, bank, _ in sorted(creds.every(ITEM)) if bank != "Capital One")
            self.reply(PAGE.replace("__LINKED__", rows or "<p>None yet.</p>"), "text/html")

        def do_POST(self):
            got = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            item = got.get("item")
            try:
                if self.path == "/token" and item:  # update mode: the same link, now also allowed investments
                    key = next(k for t, _, k in creds.every(ITEM) if t == item)
                    t = call("/link/token/create", {"client_name": "HQ", "language": "en", "country_codes": ["US"],
                                                    "user": {"client_user_id": "owner"}, "access_token": key,
                                                    "additional_consented_products": ["investments"]})
                    return self.reply(json.dumps({"link_token": t["link_token"]}))
                if self.path == "/done" and item:
                    bank = next(b for t, b, _ in creds.every(ITEM) if t == item)
                    LINKS.write_text(json.dumps([g | ({"investments": True} if g["bank"] == bank else {}) for g in links()],
                                                indent=2), encoding="utf-8")
                    return self.reply(json.dumps({"said": f"Investments allowed for {bank}. You can close this page."}))
                if self.path == "/token":
                    if len(links()) >= FREE:
                        raise PlaidError(f"All {FREE} free connections are used")
                    t = call("/link/token/create", {"client_name": "HQ", "language": "en", "country_codes": ["US"],
                                                    "user": {"client_user_id": "owner"}, "products": ["transactions"]})
                    return self.reply(json.dumps({"link_token": t["link_token"]}))
                if self.path == "/done":
                    got_key = call("/item/public_token/exchange", {"public_token": got["pub"]})
                    bank = got.get("bank") or "Bank"
                    n = max([int(t[len(ITEM):]) for t, _, _ in creds.every(ITEM) if t[len(ITEM):].isdigit()] or [0]) + 1
                    creds.write(f"{ITEM}{n}", bank, got_key["access_token"])
                    LINKS.parent.mkdir(exist_ok=True)
                    LINKS.write_text(json.dumps(links() + [{"bank": bank, "linked": date.today().isoformat()}], indent=2),
                                     encoding="utf-8")
                    threading.Thread(target=lambda: (time.sleep(1), server.shutdown()), daemon=True).start()
                    return self.reply(json.dumps({"said": f"Linked {bank}. You can close this page."}))
            except (PlaidError, KeyError, StopIteration) as e:
                return self.reply(json.dumps({"error": str(e), "said": f"Not linked: {e}"}))
            self.send_error(404)

    server = ThreadingHTTPServer(("127.0.0.1", PORT), Page)
    timer = threading.Timer(15 * 60, server.shutdown)
    timer.daemon = True
    timer.start()
    webbrowser.open(f"http://localhost:{PORT}/")
    server.serve_forever()
    sys.exit(0)


if __name__ == "__main__":
    {"serve": serve, "link": link,  # rows: for a skill reading the bank source, which gets the numbers, never the keys
     "rows": lambda: print(json.dumps((lambda fresh, moves, trades: {"refreshed": fresh,
         "accounts": rows(), "transactions": transactions() + moves, "holdings": holdings(), "trades": trades})(
         refresh(), *activity()), ensure_ascii=False))
     }[sys.argv[1] if len(sys.argv) > 1 else "serve"]()
