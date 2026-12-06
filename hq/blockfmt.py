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
    env.globals.update(chart_body=chart_body, chart_right=chart_right, chart_icon=lambda b: CHART_ICON[chart_kind(b)],
                       proscons_block=proscons_block, matrix_block=matrix_block,
                       ideas_block=ideas_block, scenarios_block=scenarios_block, whatif_block=whatif_block, edgecases_block=edgecases_block,
                       finding_block=finding_block, assumptions_block=assumptions_block, bottomline_block=bottomline_block,
                       steps_block=steps_block, choice_block=choice_block, actions_block=actions_block, nextsteps_block=nextsteps_block,
                       plan_block=plan_block, recap_block=recap_block, form_block=form_block,
                       teach_block=teach_block, setup_block=setup_block, council_block=council_block, lesson_block=lesson_block, points_block=points_block)


# ---- 12e-4c: proscons and matrix (owner, 2026-11-21, drawn in chat) ---------------------------------------------------
# {"type": "proscons", "title", "pros": [..], "cons": [..], "verdict"}: purple (you decide), For green, Against red.
# {"type": "matrix", "title", "options": [..], "criteria": [{"name", "weight", "scores": [..]}], "scale", "note"}: blue
# (numbers); HQ adds up weight × score per option and marks the top one best (tied when two share the top). The chat
# draws both the same way, to the character (hqProsCons and hqMatrix in chat.html).

def _ico(name: str) -> str:
    return f'<span class="hq-i" aria-hidden="true">{name}</span>'


def _card(tone: str, icon: str, label, body: str, right="") -> Markup:
    return Markup(f'<div class="hq-bk hq-bk-{tone}"><div class="hq-bk-h">{_ico(icon)}{escape(label)}'
                  + (f'<span class="hq-bk-r">{escape(right)}</span>' if right else "") + f'</div><div class="hq-bk-b">{body}</div></div>')


def _strs(xs) -> list[str]:
    return [str(x) for x in xs if x is not None and str(x) != ""] if isinstance(xs, list) else []


def _score(v):
    """A number, or None (a score left out or not a number)."""
    if v is None or isinstance(v, bool) or v == "":
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def proscons_block(b) -> Markup:
    pros, cons = _strs(b.get("pros")), _strs(b.get("cons"))

    def side(cls, icon, label, mark, xs):
        rows = "".join(f'<div class="hq-bk-row">{_ico(mark)}<span>{escape(x)}</span></div>' for x in xs) or '<div class="hq-bk-l">None given</div>'
        return f'<div class="hq-bk-sd hq-bk-{cls}"><div class="hq-bk-sdh">{_ico(icon)}{label}</div>{rows}</div>'

    body = ('<div class="hq-bk-pc">' + side("for", "thumb_up", "For", "check", pros) + side("against", "thumb_down", "Against", "close", cons) + "</div>"
            + (f'<div class="hq-bk-vd">{escape(b["verdict"])}</div>' if b.get("verdict") else ""))
    return _card("pick", "balance", b.get("title") or "Pros and cons", body, f"{len(pros)} for · {len(cons)} against")


def matrix_block(b) -> Markup:
    opts = _strs(b.get("options"))
    crit = []
    for c in b.get("criteria") if isinstance(b.get("criteria"), list) else []:
        if isinstance(c, dict):
            w = _score(c.get("weight"))
            sc = c.get("scores") if isinstance(c.get("scores"), list) else []
            crit.append((str(c.get("name") or ""), 1.0 if w is None else w, [_score(sc[j]) if j < len(sc) else None for j in range(len(opts))]))
    weighted = any(w != 1 for _, w, _ in crit)
    right = ("scored " + str(b["scale"]) if b.get("scale") else "scored") + (" · weighted" if weighted else "")
    title = b.get("title") or "Options"
    if not opts or not crit:
        return _card("info", "table_chart", title, '<div class="hq-bk-l">Nothing to compare</div>', right)
    totals = [math.floor(sum(w * s[j] for _, w, s in crit if s[j] is not None) * 100 + 0.5) / 100 for j in range(len(opts))]
    top = max(totals)
    wins = {j for j, t in enumerate(totals) if t == top} if len(opts) > 1 else set()
    mark = "best" if len(wins) == 1 else "tied"
    win = lambda j: " hq-bk-win" if j in wins else ""
    head = "<th>Criteria</th>" + "".join(f'<th class="hq-bk-n{win(j)}">{escape(o)}' + (f'<span class="hq-bk-best">{_ico("trophy")}{mark}</span>' if j in wins else "") + "</th>"
                                         for j, o in enumerate(opts))
    rows = "".join(f'<tr><td>{escape(n)}' + (f'<span class="hq-bk-w">×{_num(w, 2)}</span>' if weighted else "") + "</td>"
                   + "".join(f'<td class="hq-bk-n{win(j)}">' + ("–" if s[j] is None else _num(s[j], 2)) + "</td>" for j in range(len(opts))) + "</tr>"
                   for n, w, s in crit)
    tot = '<tr class="hq-bk-tot"><td>Total</td>' + "".join(f'<td class="hq-bk-n{win(j)}">{_num(t, 2)}</td>' for j, t in enumerate(totals)) + "</tr>"
    body = (f'<div class="hq-bk-tw"><table class="hq-bk-tbl hq-bk-mx"><thead><tr>{head}</tr></thead><tbody>{rows}{tot}</tbody></table></div>'
            + (f'<div class="hq-bk-note">{escape(b["note"])}</div>' if b.get("note") else ""))
    return _card("info", "table_chart", title, body, right)


# ---- 12e-5a: ideas, scenarios, whatif, edgecases (owner, 2026-11-21, drawn in chat) -------------------------------------
# ideas teal; scenarios, whatif and edgecases amber (risks and what-ifs). The chat draws each the same way, to the
# character (hqIdeas, hqScenarios, hqWhatIf, hqEdgeCases in chat.html).

def _items(xs) -> list[dict]:
    """A list of things, each a dict or just its text."""
    return [x if isinstance(x, dict) else {"text": x} for x in xs if x is not None and x != ""] if isinstance(xs, list) else []


def _txt(x) -> str:
    return "" if x is None else str(x)


def _sub(x) -> str:
    return f'<span class="hq-bk-sub">{escape(x)}</span>' if x else ""


def ideas_block(b) -> Markup:
    xs = [x for x in _items(b.get("ideas")) if _txt(x.get("text"))]
    xs = [x for x in xs if x.get("star") is True] + [x for x in xs if x.get("star") is not True]
    stars = sum(1 for x in xs if x.get("star") is True)
    rows = "".join((f'<div class="hq-bk-row hq-bk-star">{_ico("star")}<span><b>{escape(_txt(x["text"]))}</b>' if x.get("star") is True
                    else f'<div class="hq-bk-row"><span class="hq-bk-dot"></span><span>{escape(_txt(x["text"]))}') + _sub(x.get("note")) + "</span></div>" for x in xs)
    right = f"{len(xs)} idea{'' if len(xs) == 1 else 's'}" + (f" · {stars} starred" if stars else "")
    return _card("idea", "lightbulb", b.get("title") or "Ideas", rows or '<div class="hq-bk-l">No ideas</div>', right)


CASES = {"best": ("ok", "Best"), "likely": ("info", "Likely"), "worst": ("bad", "Worst")}


def scenarios_block(b) -> Markup:
    xs = [x for x in b.get("scenarios") or [] if isinstance(x, dict)] if isinstance(b.get("scenarios"), list) else []
    tiles = ""
    for x in xs:
        case = _txt(x.get("case"))
        tone, label = CASES.get(case.lower(), ("", case or "Scenario"))
        ch = x.get("chance")
        ch = _num(ch) + "%" if isinstance(ch, (int, float)) and not isinstance(ch, bool) and math.isfinite(ch) else _txt(ch)
        tiles += (f'<div class="hq-bk-tile{" hq-bk-sc-" + tone if tone else ""}"><div class="hq-bk-sct">{escape(label + (" · " + ch if ch else ""))}</div>'
                  + (f'<div class="hq-bk-scv">{escape(_txt(x.get("value")))}</div>' if x.get("value") else "")
                  + (f'<div class="hq-bk-l">{escape(_txt(x.get("text")))}</div>' if x.get("text") else "") + "</div>")
    body = f'<div class="hq-bk-tiles">{tiles}</div>' if tiles else '<div class="hq-bk-l">No scenarios</div>'
    return _card("warn", "call_split", b.get("title") or "Scenarios", body, f"{len(xs)} scenario{'' if len(xs) == 1 else 's'}")


def whatif_block(b) -> Markup:
    side = lambda cls, label, x: f'<div class="hq-bk-tile{cls}"><div class="hq-bk-sct">{label}</div><div class="hq-bk-wit">{escape(_txt(x))}</div></div>'
    body = (f'<div class="hq-bk-wi">{side("", "Now", b.get("now"))}{_ico("arrow_forward")}{side(" hq-bk-sc-bad", "If it happens", b.get("then"))}</div>'
            + (f'<div class="hq-bk-note">{escape(_txt(b["note"]))}</div>' if b.get("note") else ""))
    return _card("warn", "alt_route", b.get("title") or "What if", body)


EDGE = {"covered": "check_circle", "gap": "cancel", "unknown": "help"}


def edgecases_block(b) -> Markup:
    xs = [x for x in _items(b.get("cases")) if _txt(x.get("text"))]
    st = [_txt(x.get("state")).lower() if _txt(x.get("state")).lower() in EDGE else "unknown" for x in xs]
    rows = "".join(f'<div class="hq-bk-row hq-bk-ec-{s}">{_ico(EDGE[s])}<span>{escape(_txt(x["text"]))}{_sub(x.get("note"))}</span><span class="hq-bk-tag">{s}</span></div>'
                   for x, s in zip(xs, st))
    right = " · ".join(f"{st.count(k)} {k}" for k in EDGE if st.count(k))
    return _card("warn", "rule", b.get("title") or "Edge cases", rows or '<div class="hq-bk-l">No cases</div>', right)


# ---- 12e-5b: finding, assumptions, bottomline (owner, 2026-11-21, drawn in chat with 12e-5a) ----------------------------
# finding blue (analysis), assumptions gray (reference), bottomline purple (you decide) with a stronger edge; a
# confidence shows as a pill on the header's right. The chat draws each the same way (hqFinding, hqAssumptions, hqBottomLine).

def _conf(c) -> str:
    c = _num(c * 100 if 0 <= c <= 1 else c) + "%" if isinstance(c, (int, float)) and not isinstance(c, bool) and math.isfinite(c) else _txt(c).strip()
    return "" if not c else c if "confiden" in c.lower() else c + " confidence"


def _dots(xs, icon=None) -> str:
    mark = _ico(icon) if icon else '<span class="hq-bk-dot"></span>'
    return "".join(f'<div class="hq-bk-row">{mark}<span>{escape(x)}</span></div>' for x in xs)


def finding_block(b) -> Markup:
    ev = _strs(b.get("evidence"))
    c = _conf(b.get("confidence"))
    body = (f'<div class="hq-bk-big">{escape(_txt(b.get("headline") or b.get("text")))}</div>'
            + (f'<div class="hq-bk-lbl">Evidence</div>{_dots(ev)}' if ev else ""))
    return _card("info" + (" hq-bk-cf" if c else ""), "search", b.get("title") or "Finding", body, c)


def assumptions_block(b) -> Markup:
    did, dont = _strs(b.get("assumed")), _strs(b.get("unknown"))
    body = ((f'<div class="hq-bk-lbl">I assumed</div>{_dots(did)}' if did else "")
            + (f'<div class="hq-bk-lbl">I don&#39;t know</div><div class="hq-bk-unk">{_dots(dont, "help")}</div>' if dont else ""))
    return _card("ref", "fact_check", b.get("title") or "What this rests on", body or '<div class="hq-bk-l">Nothing assumed</div>')


def bottomline_block(b) -> Markup:
    c = _conf(b.get("confidence"))
    body = f'<div class="hq-bk-big">{escape(_txt(b.get("text")))}</div>' + (f'<div class="hq-bk-note">{escape(_txt(b["note"]))}</div>' if b.get("note") else "")
    return _card("pick hq-bk-bl" + (" hq-bk-cf" if c else ""), "flag", b.get("title") or "Bottom line", body, c)


# ---- Steps, stacked (owner, 2026-11-21, drawn in chat during 12e-5b) ---------------------------------------------------
# A path in order, top to bottom, joined by a line (green between done steps): done a green check, now a solid blue dot
# with a ring and *now* beside its name, next a hollow circle; an optional note under a step; *1 of 3 done* in the
# header. The chat draws it the same way, to the character (hqSteps in chat.html).

def steps_block(b) -> Markup:
    xs = [x for x in b.get("steps") or [] if isinstance(x, dict)] if isinstance(b.get("steps"), list) else []
    st = [x.get("state") if x.get("state") in ("done", "now") else "next" for x in xs]
    mark = {"done": _ico("check"), "now": '<span class="hq-bk-mkd"></span>', "next": ""}
    rows = "".join(f'<div class="hq-bk-st hq-bk-st-{s}"><span class="hq-bk-mk">{mark[s]}</span><span class="hq-bk-stt">{escape(_txt(x.get("name")))}'
                   + ('<span class="hq-bk-now">now</span>' if s == "now" else "") + _sub(x.get("note")) + "</span></div>" for x, s in zip(xs, st))
    return _card("info", "route", b.get("title") or "Steps", f'<div class="hq-bk-steps">{rows}</div>', f"{st.count('done')} of {len(xs)} done" if xs else "")


# ---- 12e-7a: choice, actions, nextsteps (owner, 2026-11-21, drawn in chat) ---------------------------------------------
# Buttons whose words go back as your reply (data-say): the chat sends them (only on its latest reply; older ones grey
# out, your pick marked); a click is only a reply, so anything that changes data still waits on its own OK card. The
# chat draws each the same way, to the character (hqChoice, hqActions, hqNextSteps in chat.html).

def _say(say, inner: str, cls: str) -> str:
    return f'<button type="button" class="{cls}" data-say="{escape(say)}">{inner}</button>'


def choice_block(b) -> Markup:
    xs = [x for x in _items(b.get("options")) if _txt(x.get("label") or x.get("text"))]
    rec = next((j for j, x in enumerate(xs) if x.get("recommended") is True), -1)
    opts = "".join(_say(_txt(x.get("label") or x.get("text")), f'<span><b>{escape(_txt(x.get("label") or x.get("text")))}</b>{_sub(x.get("note"))}</span>'
                        + ('<span class="hq-bk-recb">recommended</span>' if j == rec else ""), "hq-bk-opt" + (" hq-bk-rec" if j == rec else ""))
                   for j, x in enumerate(xs))
    body = (f'<div class="hq-bk-q">{escape(_txt(b.get("question")))}</div>' if b.get("question") else "") + (opts or '<div class="hq-bk-l">No options</div>')
    return _card("pick", "touch_app", b.get("title") or "Your call", body)


# ---- Personalities: the council (owner, 2026-12-02) ---------------------------------------------------------------------
# {"type": "council", "members": [{"name", "kind", "text"}], "passed": [{"name", "text"}], "split"}: purple (you decide);
# each one who spoke has More, which sends "More from <name>" (dive deeper into one); who passed in one small line; where
# they split under it. The chat draws it the same way (hqCouncil in chat.html).

def _member(x, cls="hq-bk-row hq-bk-cm", tag="") -> str:
    return (f'<div class="{cls}"><span class="hq-bk-cmt">{tag}<b>{escape(_txt(x["name"]))}</b>'
            + (f'<span class="hq-bk-cmk">{escape(_txt(x["kind"]))}</span>' if x.get("kind") else "")
            + f'<span class="hq-bk-sub">{escape(_txt(x["text"]))}</span></span>'
            + _say("More from " + _txt(x["name"]), "More", "hq-btn hq-bk-more") + "</div>")


def council_block(b) -> Markup:
    """owner, 2026-12-02 (second mock): advisor's own take is the card's first row (*My take*), no Passed line (who has
    nothing to add isn't shown), and one member always argues the other side (Alexander's generals), in amber."""
    ms = [x for x in _items(b.get("members")) if _txt(x.get("name")) and _txt(x.get("text"))]
    ag = b.get("against") if isinstance(b.get("against"), dict) and _txt(b["against"].get("name")) and _txt(b["against"].get("text")) else None
    take = _txt(b.get("take")).strip()
    body = ((f'<div class="hq-bk-row hq-bk-cm hq-bk-take"><span class="hq-bk-cmt"><b>My take</b><span class="hq-bk-cmk">advisor</span>'
             f'<span class="hq-bk-sub">{escape(take)}</span></span></div>' if take else "")
            + ("".join(_member(x) for x in ms) or ('' if take or ag else '<div class="hq-bk-l">No one spoke</div>'))
            + (_member(ag, "hq-bk-row hq-bk-cm hq-bk-ag", '<span class="hq-bk-agl">The other side</span>') if ag else "")
            + (f'<div class="hq-bk-vd">Where they split: {escape(_txt(b["split"]))}</div>' if b.get("split") else ""))
    return _card("pick", "groups", b.get("title") or "The council", body, f"{len(ms) + (1 if ag else 0)} spoke")


# {"type": "points", "points": [{"from", "text", "side": "other"}]}: Good points from the council at the end of a reply
# (owner, 2026-12-02: *when I am talking about something I am getting the wisdom from what guides me if it applies*):
# usually one, two when it helps (often one from each side); each with More. The chat draws it the same way (hqPoints).

def points_block(b) -> Markup:
    xs = [x for x in _items(b.get("points")) if _txt(x.get("from")).strip() and _txt(x.get("text")).strip()]
    if not xs:
        return Markup("")
    rows = "".join(f'<div class="hq-bk-lsn hq-bk-pt">{_ico("menu_book")}<span class="hq-bk-lsnt"><b>{escape(_txt(x["from"]).strip())}</b>'
                   + ('<span class="hq-bk-agl">other side</span>' if x.get("side") == "other" else "")
                   + f' · {escape(_txt(x["text"]).strip())}</span>'
                   + _say(f"More on {_txt(x['from']).strip()}'s point", "More", "hq-btn hq-bk-more") + "</div>" for x in xs)
    return Markup(f'<div class="hq-bk-pts"><div class="hq-bk-lbl">Good points</div>{rows}</div>')


# {"type": "lesson", "from": "The Goal", "text"}: one quiet line at the end of a reply (owner, 2026-12-02: *a wise person
# saying ahh remember what x wrote*), a book icon, the lesson, More (*More on The Goal's lesson*). Also Today's lesson of
# the day. The chat draws it the same way (hqLesson).

def lesson_block(b) -> Markup:
    who, text = _txt(b.get("from")).strip(), _txt(b.get("text")).strip()
    if not text:
        return Markup("")
    more = _say(f"More on {who}'s lesson", "More", "hq-btn hq-bk-more") if who else ""
    return Markup(f'<div class="hq-bk-lsn">{_ico("menu_book")}<span class="hq-bk-lsnt">'
                  + (f'<b>{escape(who)}</b> · ' if who else "") + f'{escape(text)}</span>{more}</div>')


def actions_block(b) -> Markup:
    xs = [x for x in _items(b.get("actions")) if _txt(x.get("label") or x.get("text"))][:4]
    btns = "".join(_say(_txt(x.get("say") or x.get("label") or x.get("text")), escape(_txt(x.get("label") or x.get("text"))), "hq-btn hq-bk-act") for x in xs)
    return _card("pick", "play_circle", b.get("title") or "Do one now", f'<div class="hq-bk-acts">{btns}</div>' if btns else '<div class="hq-bk-l">Nothing to do</div>')


def nextsteps_block(b) -> Markup:
    xs = [x for x in _items(b.get("steps")) if _txt(x.get("text"))]
    rows = "".join(f'<div class="hq-bk-ns"><span class="hq-bk-num">{j + 1}</span><span class="hq-bk-nst">{escape(_txt(x["text"]))}{_sub(x.get("note"))}</span>'
                   + (_say(_txt(x.get("say")) or _txt(x["button"]) + ": " + _txt(x["text"]), escape(_txt(x["button"])), "hq-btn hq-bk-act") if x.get("button") else "")
                   + "</div>" for j, x in enumerate(xs))
    return _card("info", "east", b.get("title") or "Next steps", rows or '<div class="hq-bk-l">No steps</div>', f"{len(xs)} step{'' if len(xs) == 1 else 's'}" if xs else "")


# ---- 12e-7b: plan and recap (owner, 2026-11-21, drawn in chat) ---------------------------------------------------------
# plan: blue, the steps block's marks; the agent posts it first and again as it goes, and the chat shows only a turn's
# latest plan, in the first one's place (hqPlanLatest). recap: gray, done green, not done or not checked amber, next
# blue, an empty part left out. The chat draws each the same way, to the character (hqPlan, hqRecap in chat.html).

def plan_block(b) -> Markup:
    xs = [x for x in _items(b.get("steps")) if _txt(x.get("name") or x.get("text"))]
    st = [x.get("state") if x.get("state") in ("done", "now") else "next" for x in xs]
    mark = {"done": _ico("check"), "now": '<span class="hq-bk-mkd"></span>', "next": ""}
    rows = "".join(f'<div class="hq-bk-st hq-bk-st-{s}"><span class="hq-bk-mk">{mark[s]}</span><span class="hq-bk-stt">{escape(_txt(x.get("name") or x.get("text")))}'
                   + ('<span class="hq-bk-now">now</span>' if s == "now" else "") + _sub(x.get("note")) + "</span></div>" for x, s in zip(xs, st))
    return _card("info hq-bk-plan", "checklist", b.get("title") or "Plan", f'<div class="hq-bk-steps">{rows}</div>' if rows else '<div class="hq-bk-l">No steps</div>',
                 f"{st.count('done')} of {len(xs)} done" if xs else "")


RECAP = (("done", "Done", "check_circle"), ("not_done", "Not done or not checked", "error"), ("next", "Next", "arrow_forward"))


def recap_block(b) -> Markup:
    body = ""
    for key, label, icon in RECAP:
        xs = _strs(b.get(key))
        if xs:
            body += f'<div class="hq-bk-lbl">{label}</div><div class="hq-bk-rc-{key}">{_dots(xs, icon)}</div>'
    return _card("ref", "summarize", b.get("title") or "Recap", body or '<div class="hq-bk-l">Nothing to recap</div>')


# ---- 12e-7c: form (owner, 2026-11-22, drawn in chat) -------------------------------------------------------------------
# {"type": "form", "title", "question", "fields": [{"label", "kind": select|number|text, "options", "required",
# "placeholder", "value"}], "button"}: purple (you decide). In chat, Send won't go while a required field is empty (it
# says so under that field); it sends the filled fields as one reply, "Label: value · Label: value", and the form locks.
# The chat draws it the same way, to the character (hqForm in chat.html).

FORM_KINDS = ("select", "number", "text")


def form_block(b) -> Markup:
    rows = ""
    for x in [x for x in _items(b.get("fields")) if _txt(x.get("label") or x.get("text"))][:8]:
        lab, val, ph = _txt(x.get("label") or x.get("text")), _txt(x.get("value")), _txt(x.get("placeholder"))
        kind, req = x.get("kind") if x.get("kind") in FORM_KINDS else "text", x.get("required") is True
        attrs = f' data-label="{escape(lab)}"' + (" required" if req else "")
        if kind == "select":
            ctl = (f"<select{attrs}>" + (f'<option value="">{escape(ph)}</option>' if ph else "")
                   + "".join(f'<option{" selected" if o == val else ""}>{escape(o)}</option>' for o in _strs(x.get("options"))) + "</select>")
        else:
            ctl = f'<input type="{kind}"{attrs}' + (f' placeholder="{escape(ph)}"' if ph else "") + (f' value="{escape(val)}"' if val else "") + ">"
        rows += (f'<label class="hq-bk-fl"><span class="hq-bk-fn">{escape(lab)}' + ('<b class="hq-bk-req">*</b>' if req else "") + f"</span>{ctl}</label>"
                 + ('<span class="hq-bk-ferr" hidden>Fill this in first</span>' if req else ""))
    body = ((f'<div class="hq-bk-q">{escape(_txt(b.get("question")))}</div>' if b.get("question") else "")
            + (f'<div class="hq-bk-form">{rows}</div><button type="button" class="hq-btn hq-bk-fsend" data-form>{escape(_txt(b.get("button")) or "Send")}</button>'
               if rows else '<div class="hq-bk-l">No fields</div>'))
    return _card("pick", "edit_note", b.get("title") or "A few details", body)


# ---- Teach HQ 1a (owner, 2026-11-25, drawn in chat): hq's teach skill -------------------------------------------------
# {"type": "teach", "project", "step": "offer", "reads", "start"}: the card that asks first, Not now · Just save it · Start (each sends
# its words as your reply). {"type": "teach", "project", "step", "n", "of", "steps": [{"key", "name", "state", "text"}]}:
# the strip above each step's block; state is done, now, next, skipped or "".

def teach_block(b) -> Markup:
    project = _txt(b.get("project"))
    if b.get("step") == "offer":
        what = ("HQ doesn't know it yet. It reads the folder, asks how you see it, and remembers what you OK."
                if b.get("reads") else "This sounds like it could grow. HQ asks how you see it, and remembers what you OK.")
        body = (f'<div class="hq-bk-q">Teach HQ about {escape(project)}?</div><div class="hq-tc-what">{escape(what)}</div>'
                + (f'<div class="hq-tc-reads">{_ico("folder")}{escape(_txt(b["reads"]))} <span>· read only</span></div>' if b.get("reads") else "")
                + '<div class="hq-bk-acts hq-tc-acts">' + _say("Not now", "Not now", "hq-btn hq-bk-act")
                + _say("Just save it", "Just save it", "hq-btn hq-bk-act")  # a guess too big costs one tap (owner, 2026-11-25)
                + _say(_txt(b.get("start")) or f"Start teaching HQ about {project}", "Start", "hq-btn hq-btn-primary hq-bk-act") + "</div>")
        return _card("pick", "school", "Teach HQ", body)
    cells = ""
    for s in b.get("steps") or []:
        st = s.get("state") or ""
        sub = ("✓ " + _txt(s.get("text")) if s.get("text") else "✓") if st == "done" else {"now": "now", "next": "next", "skipped": "skipped"}.get(st, "")
        cells += (f'<div class="hq-tc-s hq-tc-{st or "later"}"><b>{escape(_txt(s.get("name")))}</b>'
                  + (f"<span>{escape(sub)}</span>" if sub else "") + "</div>")
    body = f'<div class="hq-tc-strip">{cells}</div>'
    if b.get("step") == "know" and b.get("questions"):  # Get to know it (2a): what it found, then its questions; one reply
        field = lambda lab, ph: (f'<label class="hq-bk-fl"><span class="hq-bk-fn">{escape(lab)}</span>'
                                 f'<input type="text" data-label="{escape(lab)}" placeholder="{escape(ph)}"></label>')
        if b.get("found"):
            body += ('<div class="hq-tc-sub">What I found' + (f' <span>· {escape(_txt(b.get("read")))}</span>' if b.get("read") else "") + "</div>"
                     + "".join(f'<div class="hq-tc-row"><span>{escape(_txt(f.get("label")))}</span><span>{escape(_txt(f.get("text")))}</span></div>'
                               for f in b["found"])
                     + '<div class="hq-bk-form">' + field("Anything wrong or missing", "Optional") + "</div>")
        body += ('<div class="hq-tc-sub">How you see it</div><div class="hq-bk-form">'
                 + "".join(field(_txt(q), "Your answer") for q in b["questions"]) + "</div>"
                 + '<div class="hq-bk-acts hq-tc-acts">' + _say("Skip the questions", "Skip", "hq-btn hq-bk-act")
                 + '<button type="button" class="hq-btn hq-btn-primary hq-bk-fsend" data-form>Send</button></div>')
    return _card("pick", "school", f"Teaching HQ · {project}", body, f"{b.get('n')} of {b.get('of')}")


# ---- Set up building (owner, 2026-12-04, drawn in chat): hq's set-up-building skill ----------------------------------
# {"type": "setup", "domain", "title", "step": "offer"}: Set up building on X? (Not now · Set it up, each sends its words;
# on Set it up advisor starts hq's building-setup workflow, whose review is a gate like any other).

def setup_block(b) -> Markup:
    title, name = _txt(b.get("title")), _txt(b.get("domain"))
    body = (f'<div class="hq-bk-q">Set up building on {escape(title)}?</div><div class="hq-tc-what">HQ reads its folder, asks '
            "what it can't find, and writes down how to change it safely. Your change waits until then.</div>"
            '<div class="hq-bk-acts hq-tc-acts">' + _say("Not now", "Not now", "hq-btn hq-bk-act")
            + _say(f"Set up building on {name}", "Set it up", "hq-btn hq-btn-primary hq-bk-act") + "</div>")
    return _card("pick", "construction", "Set up building", body)
