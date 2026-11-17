"""stock-watch: a share's price today and the rules it matches now (step 12c-6, no tokens). The quote is Yahoo's
public chart data (`chart.result[0].meta`): regularMarketPrice, chartPreviousClose, regularMarketTime, gmtoffset."""
import json
import sys
from datetime import datetime, timedelta, timezone

got = json.load(sys.stdin)
i = got["inputs"]
sym = str(i.get("symbol") or "").strip().upper()
quote, why = None, ""
for v in got["sources"].values():
    if isinstance(v, dict) and v.get("error"):
        why = v["error"]
        continue
    try:
        m = v["chart"]["result"][0]["meta"]
    except (TypeError, KeyError, IndexError):
        continue
    if str(m.get("symbol") or "").upper() == sym:
        quote = m
if quote is None or not quote.get("regularMarketPrice") or not quote.get("chartPreviousClose"):
    print(json.dumps({"errors": {"symbol": f"no quote for {sym}" + (f": {why}" if why else "")}}))
    sys.exit()
price, prev = float(quote["regularMarketPrice"]), float(quote["chartPreviousClose"])
pct = (price / prev - 1) * 100
day = datetime.fromtimestamp(int(quote.get("regularMarketTime") or 0), timezone(timedelta(seconds=int(quote.get("gmtoffset") or 0)))).date()
name = str(i.get("name") or "").strip() or sym
money = lambda x: f"${x:,.2f}"
num = lambda k: float(i[k]) if str(i.get(k) or "").strip() else None
matches = []
if num("move") is not None and abs(pct) >= num("move"):
    matches.append({"key": f"move:{day}", "title": f"{name} {'down' if pct < 0 else 'up'} {abs(pct):.1f}% today, {money(price)}"})
if num("below") is not None and price < num("below"):
    matches.append({"key": f"below:{num('below'):g}", "title": f"{name} under ${num('below'):g}: {money(price)}"})
if num("above") is not None and price > num("above"):
    matches.append({"key": f"above:{num('above'):g}", "title": f"{name} over ${num('above'):g}: {money(price)}"})
summary = f"{sym} {money(price)}, {pct:+.1f}% today"
result = f"## Summary\n{summary}" + (" (" + "; ".join(m["title"] for m in matches) + ")" if matches else "") + \
    f".\n\n## Quote\n- Price: {money(price)} ({day:%a %m-%d})\n- Previous close: {money(prev)}\n- Today: {pct:+.2f}%\n"
print(json.dumps({"actions": [], "summary": summary, "result": result, "matches": matches}, ensure_ascii=False))
