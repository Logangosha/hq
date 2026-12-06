"""Set up building (owner, 2026-12-04, build plan › HQ learns › One build workflow, any domain): before anything is built
in a domain, the domain is set up for it, once, by hq's `building-setup` workflow (owner: *make it a workflow*):
part-manager reads the domain (look), you OK its setup at setup-review, and turn-on-build turns on the `build` toolkit
there with that setup as the domain's version of `builder`. Advisor draws *Set up building on X?* with hq's
set-up-building skill and starts the workflow on Set it up; a line's page and a domain's page start it too. HQ is set up
the same way (its versions live in toolkit-versions/, hq/toolkits.py)."""
import json
import re
import time
from pathlib import Path

from hq.domains import ROOT, front_matter, load_domains

FLOW = "building-setup"
ASKS = ("Where the work is", "A safe copy", "Off in the copy", "Tests", "How you try it", "How it ships")  # what HQ relies on


def domain(name: str) -> dict | None:
    return next((d for d in load_domains() if d["name"] == name), None)


def is_set_up(name: str) -> bool:
    """The `build` toolkit is on in it."""
    d = domain(name)
    return bool(d) and "build" in (front_matter(d["folder"] / "domain.md").get("toolkits") or [])


def setup_of(name: str) -> str:
    """The domain's setup as it was saved: its version of builder, after the heading."""
    from hq.toolkits import split_md, versions_dir
    d = domain(name)
    p = versions_dir(d) / "build" / "builder.md" if d else None
    if not p or not p.exists():
        return ""
    return split_md(p.read_text(encoding="utf-8"))[1].strip()


def summary(name: str) -> str:
    """One line for the domain's page: each answer, cut short."""
    lines = [ln.split(":", 1)[1].strip() for ln in setup_of(name).splitlines() if ":" in ln and ln.split(":", 1)[0].strip() in ASKS]
    return " · ".join(x[:40] for x in lines if x)


def folders(name: str) -> list[Path]:
    """What Look may read: the domain's own folder, and its project folder if Teach HQ gave it one."""
    d = domain(name)
    if not d:
        return []
    out = [d["folder"]]
    src = d["folder"] / "sources" / "project.md"
    if src.exists():
        where = (front_matter(src).get("where") or {}).get("folder")
        if where:
            out.append(Path(where))
    return out


def may_read(session: str, path: str) -> bool:
    """building-setup's look step reads the domain's folders, read only, never a login place: its agent's session is the
    one a live building-setup run is working in."""
    from hq.access import inside, login_place, norm
    from hq.record import current_runs
    if not session or login_place(path):
        return False
    for r in current_runs("hq"):
        if r["kind"] == "workflow" and r["what"] == FLOW and ((r.get("saved") or {}).get("working") or {}).get("session") == session:
            return any(inside(path, norm(f)) for f in folders((r.get("input") or {}).get("domain") or ""))
    return False


def start(name: str, by: str = "human", again: bool = False) -> int:
    """Start building-setup for the domain (or the one already going for it). Its run. again: set it up again even though
    it's set up (the domain page's Set it up again); else a domain set up already ends it at once."""
    from hq.record import current_runs
    from hq.workflows import load_workflows, start_workflow
    going = next((r["id"] for r in current_runs("hq") if r["kind"] == "workflow" and r["what"] == FLOW
                  and (r.get("input") or {}).get("domain") == name), None)
    if going:
        return going
    hq = domain("hq")
    wf = next(w for w in load_workflows(hq) if w["name"] == FLOW)
    return start_workflow(hq, wf, {"domain": name} | ({"again": "yes"} if again else {}), started_by=by)


def version_text(name: str, setup: str) -> str:
    return "---\n" + f"from: build/builder\ndomain: {name}\n---\n" + setup.strip() + "\n"


def turn_on(name: str, setup: str) -> None:
    """Turn on `build` in the domain with this setup as its version of builder (or change the setup, if it's on); put
    back if HQ's checks don't pass. Then the lines that waited for it go on."""
    from hq.checks import run_checks
    from hq.making import add_to_list
    from hq.toolkits import versions_dir
    d = domain(name)
    if not d:
        raise ValueError(f"there's no domain {name}")
    if not setup.strip():
        raise ValueError("the setup is empty")
    dm = d["folder"] / "domain.md"
    ver = versions_dir(d) / "build" / "builder.md"
    keep = {p: p.read_text(encoding="utf-8") for p in (dm, ver) if p.exists()}
    try:
        ver.parent.mkdir(parents=True, exist_ok=True)
        ver.write_text(version_text(name, setup), encoding="utf-8", newline="\n")
        add_to_list(dm, "toolkits", ["build"])
        add_to_list(dm, "agents", ["builder"])
        broken = [f for f in run_checks() if f["domain"] == name]
        if broken:
            raise ValueError("HQ's checks didn't pass: " + "; ".join(f"{f['rule']} {f['part']}: {f['what']}" for f in broken[:3]))
    except Exception:
        for p, text in keep.items():
            p.write_text(text, encoding="utf-8", newline="\n")
        if ver not in keep:
            ver.unlink(missing_ok=True)
            for f in (ver.parent, ver.parent.parent):
                if f.is_dir() and not any(f.iterdir()):
                    f.rmdir()
        run_checks()
        raise
    if name == "hq":  # Improve HQ's lines are hq's ideas
        from hq.improve import waiting_for_setup
        waiting_for_setup()
