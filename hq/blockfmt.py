"""Small helpers the Library's block template uses (block.html), kept apart from hq.web so a test can draw blocks
without starting HQ."""
import math
import re

from markupsafe import Markup, escape

NUMBER = re.compile(r"[-+−]?[$€£]?[\d,.]+[%kKmM]?")


def is_number(s) -> bool:
    """12e-4a: a table block's number cells line up on the right, as in the chat (hqBlock's num)."""
    return bool(NUMBER.fullmatch(str(s).strip()))


# ---- 12e-4b: the chart block (owner, 2026-11-21, drawn in chat; the line chart has a y axis) ---------------------------
# {"type": "chart", "kind": "line" | "area" | "donut" | "bar", "title", "unit", "data": [[label, number], …]}. The chat
# draws it the same way (hqChartBody in chat.html), to the character, so each number is rounded as JavaScript rounds.

def _round(x: float) -> int:
    return math.floor(x + 0.5)  # half up, as Math.round


def _num(x: float, places: int = 1) -> str:
    """A number as JavaScript's String() writes it, after rounding to a few places."""
    f = 10 ** places
    v = math.floor(x * f + 0.5) / f
    return str(int(v)) if v == int(v) else repr(v)


def chart_data(b) -> list[tuple[str, float]]:
    rows = b.get("data") or b.get("bars") or []
    out = []
    for r in rows if isinstance(rows, list) else []:
        if isinstance(r, (list, tuple)) and len(r) >= 2 and not isinstance(r[1], bool):
            try:
                v = float(r[1])
            except (TypeError, ValueError):
                continue
            if math.isfinite(v):
                out.append((str(r[0]), v))
    return out


def chart_kind(b) -> str:
    return b.get("kind") if b.get("kind") in ("line", "area", "donut", "bar") else "bar"


def _money(v: float, unit: str) -> str:
    s = f"{abs(v):,.2f}".rstrip("0").rstrip(".")
    return ("-" if v < 0 else "") + unit + s


def _short(v: float, unit: str) -> str:
    a = abs(v)
    s = _num(a / 1e6) + "M" if a >= 1e6 else _num(a / 1e3) + "k" if a >= 1e3 else _num(a, 2)
    return ("-" if v < 0 else "") + unit + s


def _ticks(lo: float, hi: float) -> list[float]:
    if hi == lo:
        pad = abs(lo) * 0.1 or 1
        lo, hi = lo - pad, hi + pad
    raw = (hi - lo) / 3
    mag = math.pow(10, math.floor(math.log10(raw)))
    step = next(m * mag for m in (1, 2, 5, 10) if m * mag >= raw)
    first, last = math.floor(lo / step) * step, math.ceil(hi / step) * step
    return [first + i * step for i in range(_round((last - first) / step) + 1)]


def _xlabels(data, xs, y) -> str:
    n = len(data)
    k = max(1, math.ceil(n / 6))
    show = [i for i in range(n) if i == n - 1 or (i % k == 0 and n - 1 - i >= k)]
    return "".join(f'<text class="hq-bk-ax" x="{_num(xs[i])}" y="{y}" text-anchor="middle">{escape(data[i][0])}</text>' for i in show)


def _xs(n: int, left: float, right: float) -> list[float]:
    return [(left + right) / 2] if n == 1 else [left + (right - left) * i / (n - 1) for i in range(n)]


def chart_right(b) -> str:
    data, unit, kind = chart_data(b), str(b.get("unit") or ""), chart_kind(b)
    if not data:
        return ""
    if kind == "line":
        last, diff = data[-1][1], data[-1][1] - data[0][1]
        return _money(last, unit) + ("" if len(data) < 2 else ", " + ("+" if diff >= 0 else "") + _money(diff, unit) + " since " + data[0][0])
    if kind in ("area", "donut"):
        total = sum(v for _, v in data if kind == "area" or v > 0)
        return _money(total, unit) + (" total" if kind == "area" else "")
    return f"{len(data)} " + ("group" if len(data) == 1 else "groups")


def chart_body(b) -> Markup:
    data, unit, kind = chart_data(b), str(b.get("unit") or ""), chart_kind(b)
    if not data:
        return Markup('<div class="hq-bk-note">No numbers to draw</div>')
    label = escape(b.get("title") or "Chart")
    if kind == "line":
        ts = _ticks(min(v for _, v in data), max(v for _, v in data))
        lo, hi, left, right, top, bottom = ts[0], ts[-1], 56, 588, 10, 130
        xs = _xs(len(data), left, right)
        y = lambda v: bottom - (v - lo) / (hi - lo) * (bottom - top)
        grid = "".join(f'<line class="hq-bk-grid" x1="{left}" y1="{_num(y(t))}" x2="{right}" y2="{_num(y(t))}"/>'
                       f'<text class="hq-bk-ax" x="{left - 8}" y="{_num(y(t) + 4)}" text-anchor="end">{escape(_short(t, unit))}</text>' for t in ts)
        pts = " ".join(f"{_num(x)},{_num(y(v))}" for x, (_, v) in zip(xs, data))
        return Markup(f'<svg class="hq-bk-svg" viewBox="0 0 600 160" role="img" aria-label="{label}">{grid}'
                      f'<polyline class="hq-bk-line hq-bk-c1" points="{pts}"/>'
                      f'<circle class="hq-bk-end hq-bk-c1" cx="{_num(xs[-1])}" cy="{_num(y(data[-1][1]))}" r="5"/>'
                      f'{_xlabels(data, xs, 152)}</svg>')
    if kind == "area":
        base, peak = min(0.0, min(v for _, v in data)), max(v for _, v in data)
        left, right, top, bottom = 30, 570, 24, 130
        xs = _xs(len(data), left, right)
        y = lambda v: bottom - (v - base) / ((peak - base) or 1) * (bottom - top)
        line = " ".join(f"{_num(x)},{_num(y(v))}" for x, (_, v) in zip(xs, data))
        at = max(range(len(data)), key=lambda i: data[i][1])
        return Markup(f'<svg class="hq-bk-svg" viewBox="0 0 600 160" role="img" aria-label="{label}">'
                      f'<polygon class="hq-bk-fill hq-bk-c1" points="{_num(xs[0])},{bottom} {line} {_num(xs[-1])},{bottom}"/>'
                      f'<polyline class="hq-bk-line hq-bk-c1" points="{line}"/>'
                      f'<line class="hq-bk-base" x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}"/>'
                      f'<text class="hq-bk-ax" x="{_num(xs[at])}" y="{_num(y(data[at][1]) - 8)}" text-anchor="middle">{escape(_money(data[at][1], unit))}</text>'
                      f'{_xlabels(data, xs, 150)}</svg>')
    if kind == "donut":
        parts = [(k, v) for k, v in data if v > 0]
        if len(parts) > 8:  # 8 colors at most: the rest fold into Other
            parts = sorted(parts, key=lambda p: -p[1])
            parts = parts[:7] + [("Other", sum(v for _, v in parts[7:]))]
        total, ring, done, rings, legend = sum(v for _, v in parts) or 1, 2 * math.pi * 40, 0.0, "", ""
        for i, (k, v) in enumerate(parts):
            seg = v / total * ring
            rings += (f'<circle class="hq-bk-c{i + 1}" cx="50" cy="50" r="40" stroke-dasharray="{_num(max(seg - 1, 0))} {_num(ring)}"'
                      f' stroke-dashoffset="{_num(-done)}"/>')
            legend += f'<span><span class="hq-bk-sq hq-bk-c{i + 1}"></span>{escape(k)} {escape(_money(v, unit))} · {_round(v / total * 100)}%</span>'
            done += seg
        return Markup(f'<div class="hq-bk-dn"><svg class="hq-bk-ring" viewBox="0 0 100 100" role="img" aria-label="{label}">'
                      f'<g transform="rotate(-90 50 50)">{rings}</g></svg><div class="hq-bk-lg">{legend}</div></div>')
    top = max(abs(v) for _, v in data) or 1
    return Markup("".join(f'<div class="hq-bk-cr"><span>{escape(k)}</span><span class="hq-bk-cb"><span class="hq-bk-c1" style="width:{_round(abs(v) / top * 100)}%"></span></span>'
                          f'<span class="hq-bk-n">{escape(_money(v, unit))}</span></div>' for k, v in data))


CHART_ICON = {"line": "show_chart", "area": "area_chart", "donut": "donut_small", "bar": "bar_chart"}


def add_to(env) -> None:
    """Give a Jinja environment what block.html needs."""
    env.tests["match_number"] = is_number
    env.globals.update(chart_body=chart_body, chart_right=chart_right, chart_icon=lambda b: CHART_ICON[chart_kind(b)])
