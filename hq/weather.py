"""The weather (owner, 2026-12-02: *the AI to be weather aware when talking about our week and sprint*, and a Weather section
on Today). The National Weather Service's forecast (free, no key) for the town in General's weather.json ({"name", "lat",
"lon"}, outside git; none, no weather). Only the town's rough spot is sent. Kept in data/weather.json, fetched again every
hour in the background; a page or a chat never waits for it. Nothing here changes a plan."""
import json
import threading
import time
import urllib.request
from collections import Counter
from datetime import date, datetime

from hq.domains import ROOT

KEPT = ROOT / "data" / "weather.json"
EVERY = 3600  # seconds between fetches
OLD = 24 * 3600  # older than this it isn't shown or told
PARTS = (("Morning", 6, 12), ("Afternoon", 12, 18), ("Night", 18, 24))
WET = ("rain", "shower", "thunder", "snow", "sleet", "ice", "drizzle", "flurr")


def place() -> dict | None:
    from hq.plan import home
    d = home()
    try:
        p = json.loads((d["folder"] / "weather.json").read_text(encoding="utf-8")) if d else None
        return {"name": str(p["name"]), "lat": round(float(p["lat"]), 2), "lon": round(float(p["lon"]), 2)} if p else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def icon(short: str) -> str:
    s = short.lower()
    for words, name in ((("thunder",), "thunderstorm"), (("snow", "flurr", "sleet", "wintry", "freezing"), "weather_snowy"),
                        (("rain", "shower", "drizzle"), "rainy"), (("fog", "haze", "smoke"), "foggy"), (("wind", "breezy", "blustery"), "air"),
                        (("partly", "mostly sunny", "mostly clear"), "partly_cloudy_day"), (("cloud", "overcast"), "cloud")):
        if any(w in s for w in words):
            return name
    return "clear_day"


def _mph(s) -> int:
    return max([int(x) for x in str(s or "").split() if x.isdigit()], default=0)


def _pop(p: dict) -> int:
    return int((p.get("probabilityOfPrecipitation") or {}).get("value") or 0)


def read_forecast(periods: list[dict], hours: list[dict]) -> list[dict]:
    """The Weather Service's periods (day, night) and hours as days: high, low, words, rain, wind, and morning, afternoon
    and night (from the hours; the day and the night whole where the hours run out)."""
    days: dict[str, dict] = {}
    for p in periods:
        at = datetime.fromisoformat(p["startTime"])
        if not p.get("isDaytime") and at.hour < 6:  # overnight: the end of the night before
            continue
        d = days.setdefault(at.date().isoformat(), {"hi": None, "lo": None, "short": "", "rain": 0, "wind": 0, "parts": []})
        d["hi" if p.get("isDaytime") else "lo"] = p["temperature"]
        if p.get("isDaytime") or not d["short"]:
            d["short"] = p["shortForecast"]
        d["rain"], d["wind"] = max(d["rain"], _pop(p)), max(d["wind"], _mph(p.get("windSpeed")))
        d["parts"].append({"name": "Day" if p.get("isDaytime") else "Night", "short": p["shortForecast"], "temp": p["temperature"],
                           "rain": _pop(p), "wind": _mph(p.get("windSpeed"))})
    hs = [(datetime.fromisoformat(h["startTime"]), h) for h in hours]
    for iso, d in days.items():
        parts = []
        for name, a, b in PARTS:
            got = [h for at, h in hs if at.date().isoformat() == iso and a <= at.hour < b]
            if got:
                temps_ = [h["temperature"] for h in got]
                wet_ = [h["shortForecast"] for h in got if any(w in h["shortForecast"].lower() for w in WET) and _pop(h) >= 50]
                parts.append({"name": name, "short": Counter(wet_ or [h["shortForecast"] for h in got]).most_common(1)[0][0],
                              "temp": max(temps_) if name == "Afternoon" else min(temps_) if name == "Night" else round(sum(temps_) / len(temps_)),
                              "rain": max(_pop(h) for h in got), "wind": max(_mph(h.get("windSpeed")) for h in got)})
        if any(x["name"] == "Night" for x in parts):  # hours that stop before the night: the periods say more
            d["parts"] = parts
    return [{"date": k, "icon": icon(v["short"]), **v} for k, v in sorted(days.items())][:7]


def _get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "weather-page", "Accept": "application/geo+json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


def fetch() -> bool:
    """Get the forecast and keep it; False (and what's kept stays) when there's no town or the service doesn't answer."""
    p = place()
    if not p:
        return False
    try:
        at = _get(f"https://api.weather.gov/points/{p['lat']},{p['lon']}")["properties"]
        days = read_forecast(_get(at["forecast"])["properties"]["periods"], _get(at["forecastHourly"])["properties"]["periods"])
        if not days:
            return False
        KEPT.parent.mkdir(exist_ok=True)
        tmp = KEPT.with_suffix(".tmp")
        tmp.write_text(json.dumps({"place": p, "at": time.time(), "days": days}), encoding="utf-8")
        tmp.replace(KEPT)
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"HQ: weather: {type(e).__name__}: {e}", flush=True)
        return False
    return True


def watch() -> None:
    """While HQ runs: the forecast when it's an hour old (tried again in 5 minutes if the service didn't answer)."""
    def loop():
        while True:
            try:
                p, k = place(), _kept()
                if p and (not k or k["place"] != p or time.time() - k["at"] > EVERY):
                    fetch()
            except Exception as e:  # one bad pass never stops it
                print(f"HQ: weather: {type(e).__name__}: {e}", flush=True)
            time.sleep(300)
    threading.Thread(target=loop, daemon=True).start()


def _kept() -> dict | None:
    try:
        k = json.loads(KEPT.read_text(encoding="utf-8"))
        return k if k["days"] and k["at"] and k["place"] else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def temps(d: dict) -> str:
    return " / ".join(f"{t}°" for t in (d["hi"], d["lo"]) if t is not None)


def says(p: dict) -> str:
    """A part of a day in words: *Rain Showers, 64°, rain 83%, wind 16 mph* (rain from 20%, wind from 15 mph)."""
    wet_ = [f"{'snow' if 'snow' in p['short'].lower() else 'rain'} {p['rain']}%"] if p["rain"] >= 20 else []
    return ", ".join([p["short"], f"{p['temp']}°"] + wet_ + ([f"wind {p['wind']} mph"] if p["wind"] >= 15 else []))


def view(today: date | None = None) -> dict | None:
    """Today's Weather section: the town, when it's from, the days from today; None without a town."""
    p = place()
    if not p:
        return None
    today = today or date.today()
    k = _kept()
    none = {"name": p["name"], "days": [], "line": "no forecast right now", "at": ""}
    if not k or k["place"] != p or time.time() - k["at"] > OLD:
        return none
    days = []
    for d in k["days"]:
        on = date.fromisoformat(d["date"])
        if on >= today:
            days.append({**d, "dow": "Today" if on == today else f"{on:%a}", "md": f"{on:%m-%d}", "temps": temps(d),
                         "parts": [{**x, "says": says(x)} for x in d["parts"]]})
    if not days:
        return none
    first = days[0]
    wet_ = [d["dow"] for d in days[1:] if d["rain"] >= 50]
    line = f"{first['dow'].replace('Today', 'today')} {first['temps']}, {first['short'].lower()}" + (f" · wet {', '.join(wet_)}" if wet_ else "")
    return {"name": p["name"], "days": days, "line": line, "at": f"{datetime.fromtimestamp(k['at']):%m-%d %H:%M}"}


def by_day(today: date | None = None) -> dict[str, dict]:
    """Today's Days section (owner, 2026-12-13, work item #50: one weather line per day, no Weather section): each day
    the forecast has, its icon and one line, *Mostly Sunny · 54° / 33° · rain 40%* (rain from 20%, wind from 15 mph)."""
    v = view(today)
    out = {}
    for d in (v or {}).get("days") or []:
        bits = [d["short"], d["temps"]] + ([f"{'snow' if 'snow' in d['short'].lower() else 'rain'} {d['rain']}%"] if d["rain"] >= 20 else []) + (
            [f"wind {d['wind']} mph"] if d["wind"] >= 15 else [])
        out[d["date"]] = {"icon": d["icon"], "line": " · ".join(b for b in bits if b), "temps": d["temps"]}
    return out


def text(today: date | None = None) -> str:
    """The forecast as plain lines, for advisor and Suggest; empty without one."""
    v = view(today)
    if not v or not v["days"]:
        return ""
    out = [f"Weather forecast for {v['name']} (National Weather Service, {v['at']}; use it where it changes a plan, such as an "
           "outdoor to-do or outing, and don't recite it; move nothing without our yes):"]
    out += [f"- {d['dow']} {d['md']}: {d['temps']}; " + "; ".join(f"{p['name'].lower()} {p['says']}" for p in d["parts"]) for d in v["days"]]
    out.append(f"No forecast after {v['days'][-1]['md']}: don't guess the weather past it.")
    return "\n".join(out)
