"""The map (step 12b-2, owner 2026-11-14): how everything is connected, drawn from the files every time, never stored.
Slice 1 is the information map: groups, domains, sources, memory's sections. The page draws it as cards, left to right,
2 open at most at each level, with zoom (static/map.js)."""
from hq.domains import load_domains, load_groups
from hq.memory import is_memory, memory_path, sections as memory_sections
from hq.parts import load_sources
from hq.rows import has_rows

# one colour per top group, in groups.yaml order; HQ grey (owner: colour = which group)
COLOURS = ["#7F77DD", "#1D9E75", "#378ADD", "#D85A30", "#D4537E", "#639922", "#BA7517", "#993556", "#0F6E56", "#185FA5"]
HQ_COLOUR = "#888780"
OUTSIDE = {"gmail": "Gmail", "plaid": "Plaid (banks)", "kraken": "Kraken"}


def outside_of(src: dict) -> str | None:
    """The service outside HQ a source comes from, by its connector's name (gmail → Gmail); None for a local one."""
    where = src.get("where") or {}
    c = where.get("connector") if isinstance(where, dict) else None
    return OUTSIDE.get(c, c) if c else None


def domain_node(d: dict) -> dict:
    """A domain and its sources, memory first with its sections (each with its live count)."""
    kids = []
    for s in load_sources(d):
        if is_memory(s):
            secs = memory_sections(d, memory_path(d, s))
            rows = f"/d/{d['name']}/source/{s['name']}/rows"
            kids.insert(0, {"id": f"{d['name']}/{s['name']}", "name": s["name"], "kind": "memory",
                            "lines": sum(x["count"] for x in secs), "rows": rows,
                            "children": [{"id": f"{d['name']}/{s['name']}/{x['name']}", "name": x["name"], "kind": "section",
                                          "lines": x["count"], "card": x["card"], "rows": f"{rows}?section={x['name']}"} for x in secs]})
        else:
            kids.append({"id": f"{d['name']}/{s['name']}", "name": s["name"], "kind": "source",
                         "purpose": str(s.get("purpose") or ""), "outside": outside_of(s),
                         "rows": f"/d/{d['name']}/source/{s['name']}/rows" if has_rows(d, s) else None})
    return {"id": d["name"], "name": d["name"], "title": d.get("title") or d["name"], "kind": "domain", "children": kids}


def access() -> dict:
    """Slice 2: every agent, in its domain, with what it can ask and what it reaches: each source it can change or read,
    itself (its own data line) or through a skill on its list (that skill's data line), and the service outside HQ
    behind a source it reaches (and the web, for an agent with web). Write or an act is *change*; read alone is *read*."""
    from hq.parts import load_agents, load_skills
    every = load_domains()  # an archived domain's skills still count: HQ lets an agent reach them (step 2j keeps them)
    domains = sorted((d for d in every if not d.get("archived")), key=lambda d: d["name"] == "hq")  # HQ's agents last
    skills = {(d["name"], k["name"]): k for d in every for k in load_skills(d)}
    srcs = {(d["name"], s["name"]): s for d in every for s in load_sources(d)}
    out = []
    for d in domains:
        for a in load_agents(d):
            reach: dict[tuple, dict] = {}

            def add(target: str, levels: list, via: str):
                how = "w" if any(l != "read" for l in levels or []) else "r" if levels else None
                if not how:
                    return
                r = reach.setdefault(target, {"target": target, "how": how, "via": []})
                if how == "w":
                    r["how"] = "w"
                if via not in r["via"]:
                    r["via"].append(via)

            def lines(home: str, data: dict, via: str):
                for ref, levels in (data or {}).items():
                    dom, _, name = str(ref).rpartition("/")
                    dom = dom or home
                    add(f"{dom}/{name}", levels, via)
                    s = srcs.get((dom, name))
                    if s and outside_of(s):
                        add("out:" + outside_of(s), ["read"] if levels == ["read"] else levels, via)

            lines(d["name"], a.get("data"), "itself")
            runs = []  # slice 3: each skill it can really run, as domain/skill
            for ref in a.get("skills") or []:  # only what it can really start: on its list, and the skill names it
                dom, _, name = ref.rpartition("/")
                k = skills.get((dom or d["name"], name))
                caller = a["name"] if (dom or d["name"]) == d["name"] else f"{d['name']}/{a['name']}"
                if k and caller in [s.get("agent") for s in k.get("started_by") or [] if isinstance(s, dict)]:
                    lines(dom or d["name"], k.get("data"), ref)
                    runs.append(f"{dom or d['name']}/{name}")
            if a.get("web"):
                add("out:the web", ["read"], "itself")
            asks = [r if "/" in r else f"{d['name']}/{r}" for r in a.get("agents") or []]
            out.append({"id": f"{d['name']}/{a['name']}", "name": a["name"], "domain": d["name"],
                        "about": str(a.get("description") or ""), "asks": asks, "runs": runs,
                        "reach": sorted(reach.values(), key=lambda r: r["target"])})
    services = sorted({outside_of(s) for s in srcs.values() if outside_of(s)} | ({"the web"} if any(
        any(r["target"] == "out:the web" for r in a["reach"]) for a in out) else set()))
    return {"agents": out, "outside": services}


def info_tree() -> dict:
    """Every top group, the groups and domains inside it, then HQ (in no group: it manages the others)."""
    domains = load_domains()
    groups = load_groups(domains)
    by = {g["name"]: g for g in groups}

    def group_node(g: dict, colour: str) -> dict:
        kids = [domain_node(d) for d in g["domains"]] + [group_node(by[k], colour) for k in g["groups"]]
        return {"id": f"g:{g['name']}", "name": g["title"], "kind": "group", "colour": colour, "children": kids}

    tops = [group_node(g, COLOURS[i % len(COLOURS)]) for i, g in enumerate(x for x in groups if not x["parent"])]
    hq = next((d for d in domains if d["name"] == "hq"), None)
    if hq:
        tops.append({"id": "g:hq", "name": "HQ", "kind": "group", "colour": HQ_COLOUR, "children": [domain_node(hq)]})
    return {"groups": tops}
