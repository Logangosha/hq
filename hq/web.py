"""The HQ web page. Every page has the top bar; the rest grows step by step."""
import os
import subprocess
from pathlib import Path



from fastapi import FastAPI, HTTPException, Request

from fastapi.responses import HTMLResponse, RedirectResponse

from fastapi.staticfiles import StaticFiles

from fastapi.templating import Jinja2Templates



from hq.about import read_about

from hq.domains import ROOT, load_domains

from hq.parts import (KINDS, agent_sections, chats_with_you, load_agents, load_skills, load_sources,
                      skill_sections, source_path, source_sections, you_can_run)



HERE = Path(__file__).parent

app = FastAPI(title="HQ")

app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")

templates = Jinja2Templates(directory=HERE / "templates")



HOME = {"id": "home", "name": "Home", "icon": "home", "href": "/",

        "line": "Everything across your domains", "about": ROOT / "home" / "about.md"}





def pages() -> list[dict]:

    """Home first, then HQ, then each domain: what the top bar lists and each header shows."""

    return [HOME] + [{"id": d["name"], "name": d["title"], "icon": d["icon"], "href": f"/d/{d['name']}",

                      "line": d["purpose"], "about": d["folder"] / "about.md", "domain": d} for d in load_domains()]





def page_for(current: str) -> tuple[dict, dict]:

    items = pages()

    cur = next((i for i in items if i["id"] == current), None)

    if cur is None:

        raise HTTPException(404, f"No domain named {current}")

    return {"items": items, "cur": cur}, cur





def show(request: Request, template: str, current: str, **ctx):

    bar, cur = page_for(current)

    ctx |= {"bar": bar, "page": cur}

    if template == "about.html":

        ctx["sections"] = read_about(cur["about"])

    if template == "domain.html" and current != "home":

        agents = [a for a in load_agents(cur["domain"]) if chats_with_you(a)]

        ctx["sections"] = [{"title": "Agents", "icon": "group", "count": len(agents), "rows": [

            {"icon": "support_agent", "title": a["name"], "href": f"{cur['href']}/agent/{a['name']}"} for a in agents]}]
        skills = load_skills(cur["domain"])
        ctx["sections"].append({"title": "Skills", "icon": "bolt", "count": len(skills), "rows": [
            {"icon": "bolt" if you_can_run(k) else "offline_bolt", "title": k["name"],
             "href": f"{cur['href']}/skill/{k['name']}"} for k in skills]})
        sources = load_sources(cur["domain"])
        ctx["sections"].append({"title": "Data", "icon": "database", "count": len(sources), "rows": [
            {"icon": KINDS.get(src.get("kind"), ("database",))[0], "title": src["name"],
             "href": f"{cur['href']}/source/{src['name']}"} for src in sources]})

    return templates.TemplateResponse(request, template, ctx)





@app.get("/", response_class=HTMLResponse)

def home(request: Request):

    return show(request, "domain.html", "home")





@app.get("/about", response_class=HTMLResponse)

def home_about(request: Request):

    return show(request, "about.html", "home")





@app.get("/d/{name}", response_class=HTMLResponse)

def domain_page(request: Request, name: str):

    return show(request, "domain.html", name)





@app.get("/d/{name}/about", response_class=HTMLResponse)

def domain_about(request: Request, name: str):

    return show(request, "about.html", name)





@app.get("/d/{name}/agent/{agent}", response_class=HTMLResponse)

def agent_page(request: Request, name: str, agent: str):

    _, cur = page_for(name)

    a = next((a for a in load_agents(cur["domain"]) if a["name"] == agent), None)

    if a is None:

        raise HTTPException(404, f"No agent named {agent} in {name}")

    return show(request, "details.html", name, title=agent, line=f"{name} · agent", sections=agent_sections(a))



@app.get("/d/{name}/skill/{skill}", response_class=HTMLResponse)
def skill_page(request: Request, name: str, skill: str):
    _, cur = page_for(name)
    k = next((k for k in load_skills(cur["domain"]) if k["name"] == skill), None)
    if k is None:
        raise HTTPException(404, f"No skill named {skill} in {name}")
    return show(request, "details.html", name, title=skill, line=f"{name} · skill", sections=skill_sections(k))


def find_source(name: str, source: str) -> tuple[dict, dict]:
    _, cur = page_for(name)
    src = next((s for s in load_sources(cur["domain"]) if s["name"] == source), None)
    if src is None:
        raise HTTPException(404, f"No source named {source} in {name}")
    return cur, src


@app.get("/d/{name}/source/{source}", response_class=HTMLResponse)
def source_page(request: Request, name: str, source: str):
    cur, src = find_source(name, source)
    buttons = [{"label": "Open", "icon": "open_in_new", "primary": True,
                "action": f"{cur['href']}/source/{source}/open"}]
    return show(request, "details.html", name, title=source, line=f"{name} · source",
                sections=source_sections(cur["domain"], src), buttons=buttons)


@app.post("/d/{name}/source/{source}/open")
def open_source(name: str, source: str):
    """Open goes to the data itself: a local source opens on this PC with its usual app."""
    cur, src = find_source(name, source)
    path = source_path(cur["domain"], src)
    if path is None or not path.exists():
        raise HTTPException(404, f"{source} can't be reached")
    try:
        os.startfile(path)
    except OSError:  # no app for this file type: show it in its folder instead
        subprocess.Popen(["explorer", "/select,", str(path)])
    return RedirectResponse(f"{cur['href']}/source/{source}", status_code=303)
