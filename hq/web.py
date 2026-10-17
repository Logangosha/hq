"""The HQ web page. Every page has the top bar; the rest grows step by step."""
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from hq.domains import load_domains

HERE = Path(__file__).parent
app = FastAPI(title="HQ")
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
templates = Jinja2Templates(directory=HERE / "templates")


def top_bar(current: str) -> dict:
    """The domain list, defined once: Home first, then HQ, then each domain."""
    items = [{"id": "home", "name": "Home", "icon": "home", "href": "/"}]
    items += [{"id": d["name"], "name": d["title"], "icon": d["icon"], "href": f"/d/{d['name']}"}
              for d in load_domains()]
    cur = next((i for i in items if i["id"] == current), None)
    if cur is None:
        raise HTTPException(404, f"No domain named {current}")
    return {"items": items, "cur": cur}


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(request, "page.html", {"bar": top_bar("home")})


@app.get("/d/{name}", response_class=HTMLResponse)
def domain_page(request: Request, name: str):
    return templates.TemplateResponse(request, "page.html", {"bar": top_bar(name)})
