"""A new group, domain or section, easily (step 2e, owner 2026-11-12). The agent proposes it with HQ's offer_new tool;
the chat shows a card (where, its card, a domain's sections) with edit, ✕ (Undo until your next message) and ✓; on ✓
HQ makes it here.

- A group: a name, title and one-line card in groups.yaml, no domains yet; at the top (it shows on Home) or inside a
  group (step 2f: on that group's page).
- A domain: its folder beside the agent's home domain (Life/tinker), its domain.md with its card and sections, its
  memory (the memory toolkit's remember and recall, its own memory.sqlite), its line in domains.yaml, its place in a
  group (made first if it's new), and the agent gets its remember and recall; the home domain's recall reads it too.
  No agents, skills or workflows of its own: those come later, by asking.
  With a Reads folder (Teach HQ, slice 1a, owner 2026-11-25): a folder on this PC where the project lives becomes the
  domain's read-only source `project`, and the agent gets read on it; nothing gets write.
- A section: its card in domain.md and its name in the memory toolkit's remember and recall (offers.add_section).

Each is checked before it's offered and again on ✓; a domain HQ's checks don't pass is taken back out."""
import re
import shutil
from pathlib import Path

from hq.domains import DOMAIN_LIST, GROUP_LIST, ROOT, load_domains, load_groups, load_yaml, path_title

NAME = re.compile(r"^[a-z][a-z0-9-]{1,23}$")  # tinker, sauna-build
ICON = re.compile(r"^[a-z][a-z0-9_]{1,40}$")  # a Material Symbols name: work, hot_tub
MAX_SECTIONS = 12  # split above 12 (groups-and-domains › Limits)


def one_line(s) -> str:
    return " ".join(str(s or "").split())


def group_names() -> dict:
    return (load_yaml(GROUP_LIST.read_text(encoding="utf-8")) if GROUP_LIST.exists() else None) or {}


def check_group(name: str, title: str, card: str, parent: str | None = None) -> str | None:
    if not NAME.match(name):
        return "a group's name is one short lowercase word (homestead)"
    have = group_names() or {}
    if name in have or name == "other":
        return f"there's already a group {name}"
    if not title or not card:
        return "a new group needs a title (Homestead) and a one-line card (our land, animals and builds)"
    if parent and parent not in have:
        return f"there's no group {parent} to put it in (there are {', '.join(have)}); leave parent out for the top"
    return None


def parse_sections(raw) -> tuple[list[list[str]], str | None]:
    """[{name, card}] or ["name: card"] lines → [[name, card]], or why not."""
    from hq.offers import SECTION
    out = []
    for s in raw or []:
        if isinstance(s, dict):
            n, c = one_line(s.get("name")).lower(), one_line(s.get("card"))
        else:
            n, _, c = str(s).partition(":")
            n, c = one_line(n).lower(), one_line(c).strip('"')
        if not n and not c:
            continue
        if not SECTION.match(n):
            return [], f"a section's name is one short lowercase word ({n or 'empty'})"
        if not c:
            return [], f"section {n} needs its card: one line saying what it holds"
        if n in [x[0] for x in out]:
            return [], f"section {n} is there twice"
        out.append([n, c])
    if not out:
        return [], "a new domain needs its sections (at least one: name and a one-line card)"
    if len(out) > MAX_SECTIONS:
        return [], f"up to {MAX_SECTIONS} sections; group the rest"
    return out, None


def check_domain(item: dict) -> str | None:
    name = item["name"]
    if not NAME.match(name):
        return "a domain's name is one short lowercase word (tinker, sauna)"
    if any(d["name"] == name for d in load_domains()):
        return f"there's already a domain {name}"
    if name == "every":  # every/recall means recall in every domain (12b-1)
        return "every is kept for HQ (every/recall: recall in every domain); pick another name"
    if not item.get("title") or not item.get("card"):
        return "a new domain needs a title (Tinker) and a one-line card saying what it holds"
    if item.get("icon") and not ICON.match(item["icon"]):
        return "icon is a Material Symbols name, e.g. work or hot_tub"
    g = item.get("group") or ""
    groups = group_names() or {}
    if item.get("new_group"):
        ng = item["new_group"]
        err = check_group(ng["name"], ng["title"], ng["card"], ng.get("parent"))
        if err:
            return err
    elif g not in groups:
        return (f"there's no group {g} (there are {', '.join(groups)}); pick one, or give a new one with group_title "
                "and group_card")
    return None


def check_reads(raw: str) -> tuple[str, str | None]:
    """A Reads folder (Teach HQ 1a): (the folder as C:/…/Sauna, None) or ("", why not). Read only, so it may be any folder
    of yours, but not a drive, your whole home folder, HQ's or a domain's own folder, or a place logins are kept."""
    from hq.access import HOME_DIR, LOGIN_PLACES, inside, login_place, norm
    s = one_line(raw).strip('"').strip("'")
    if not s:
        return "", None
    p = Path(s).expanduser()
    if not p.is_absolute():
        return "", f"Reads is a full path to a folder on this PC (C:/Users/you/Documents/Sauna), not {s}"
    if not p.is_dir():
        return "", f"there's no folder {p.as_posix()} on this PC"
    here = norm(p)
    if p.resolve() == p.resolve().parent or here == norm(HOME_DIR):
        return "", f"{p.as_posix()} is too big to read: pick the project's own folder"
    if login_place(here) or any(inside(norm(x), here) for x in LOGIN_PLACES):
        return "", f"{p.as_posix()} holds logins, and no agent ever reads a login: pick the project's own folder"
    for d in load_domains():
        if inside(here, norm(d["folder"])) or inside(norm(d["folder"]), here):
            return "", f"{p.as_posix()} is {'in' if inside(here, norm(d['folder'])) else 'around'} {d['name']}'s own folder: HQ's folders aren't a project to read"
    return p.resolve().as_posix(), None


def check_section(agent: dict, home: str, item: dict) -> str | None:
    from hq.memory import is_memory, memory_path, sections
    from hq.offers import SECTION, remember_ref
    from hq.parts import load_sources
    dom, name = item["domain"], item["name"]
    if not remember_ref(agent, home, dom):
        return f"{agent['name']} can't save to {dom}: its remember isn't on its skills list"
    if not SECTION.match(name):
        return "a section's name is one short lowercase word (shots, sauna-build)"
    if not item.get("card"):
        return "a new section needs its card: one line saying what it holds"
    d = next(x for x in load_domains() if x["name"] == dom)
    mem = next((s for s in load_sources(d) if is_memory(s)), None)
    if mem is None:
        return f"{dom} has no memory"
    have = [s["name"] for s in sections(d, memory_path(d, mem))]
    if name in have:
        return f"{dom} already has a section {name}"
    if len(have) >= MAX_SECTIONS:
        return f"{dom} has {len(have)} sections already: split the domain first"
    return None


def check_item(agent: dict, home: str, raw: dict) -> tuple[dict | None, str | None]:
    """The agent's proposal, checked: (the item, None) or (None, what's wrong)."""
    kind = one_line(raw.get("type")).lower()
    item = {"type": kind, "name": one_line(raw.get("name")).lower(), "title": one_line(raw.get("title")),
            "card": one_line(raw.get("card")), "state": "ask"}
    if kind == "group":
        item["parent"] = one_line(raw.get("parent")).lower() or None
        return (None, err) if (err := check_group(item["name"], item["title"], item["card"], item["parent"])) else (item, None)
    if kind == "domain":
        secs, err = parse_sections(raw.get("sections"))
        if err:
            return None, err
        item |= {"group": one_line(raw.get("group")).lower(), "sections": secs, "icon": one_line(raw.get("icon"))}
        reads, err = check_reads(raw.get("reads"))
        if err:
            return None, err
        if reads:
            item["reads"] = reads
        if raw.get("group_title") or raw.get("group_card"):
            item["new_group"] = {"name": item["group"], "title": one_line(raw.get("group_title")), "card": one_line(raw.get("group_card")),
                                 "parent": one_line(raw.get("parent")).lower() or None}
        return (None, err) if (err := check_domain(item)) else (item, None)
    if kind == "section":
        item["domain"] = one_line(raw.get("domain"))
        if not item["domain"]:
            return None, "a new section needs domain: the domain it goes in"
        if not any(d["name"] == item["domain"] for d in load_domains()):
            return None, f"there's no domain {item['domain']}"
        return (None, err) if (err := check_section(agent, home, item)) else (item, None)
    if kind == "reads":  # Teach HQ 1b: a folder for a domain that's already there
        item["domain"] = one_line(raw.get("domain")).lower()
        reads, err = check_reads(raw.get("reads"))
        if err or not reads:
            return None, err or "reads needs the folder: its full path on this PC"
        item["reads"] = reads
        return (None, err) if (err := check_reads_for(item["domain"])) else (item, None)
    return None, "type is group, domain, section or reads"


def check_reads_for(dom: str) -> str | None:
    """A domain that may get a Reads folder (1b): it's there, live, not HQ, and doesn't read one already."""
    from hq.parts import load_sources
    d = next((x for x in load_domains() if x["name"] == dom), None)
    if d is None:
        return f"there's no domain {dom or '(none given)'}: give domain, the one the folder belongs to"
    if dom == "hq" or d.get("archived"):
        return f"{dom} can't take a Reads folder ({'HQ itself' if dom == 'hq' else 'it is archived'})"
    if any(s["name"] == "project" for s in load_sources(d)):
        return f"{dom} already reads a folder (its source project)"
    return None


def where(item: dict) -> str:
    """Home › Homestead · Work › Jobs · Work › Jobs › tinker · Health › health › shots (step 2f: every level)."""
    groups = load_groups()
    up = lambda name: next((path_title(x) for x in groups if x["name"] == name), name)
    if item["type"] == "group":
        return f"{up(item['parent']) if item.get('parent') else 'Home'} › {item['title']}"
    if item["type"] == "domain":
        g = item.get("new_group")
        title = ((up(g["parent"]) + " › " if g.get("parent") else "") + g["title"]) if g else up(item["group"])
        return f"{title} › {item['name']}"
    from hq.offers import path_of
    return path_of(item["domain"], "" if item["type"] == "reads" else item["name"])


# ---- making it ---------------------------------------------------------------------------------------------------------

def add_group(name: str, title: str, card: str, parent: str | None = None) -> None:
    """Title and card are quoted (a card with a colon broke groups.yaml, owner 2026-11-13); if the file doesn't read
    back with the new group in it, it's put back as it was."""
    before = GROUP_LIST.read_text(encoding="utf-8") if GROUP_LIST.exists() else ""
    text = before.rstrip("\n") + "\n" + f"{name}:\n  title: {q(title)}\n  summary: {q(card)}\n  domains: []\n"
    try:
        GROUP_LIST.write_text(text, encoding="utf-8", newline="\n")
        if parent:
            put_in_group(parent, name, "groups")
        got = load_yaml(GROUP_LIST.read_text(encoding="utf-8")) or {}
        if (got.get(name) or {}).get("summary") != card.replace('"', "'"):
            raise ValueError("groups.yaml didn't read back right")
    except Exception as e:
        GROUP_LIST.write_text(before, encoding="utf-8", newline="\n")
        raise ValueError(f"The group couldn't be added to groups.yaml ({e}); nothing changed") from e


def put_in_group(group: str, domain: str, key: str = "domains") -> None:
    """Adds a domain (or with key groups, a group: step 2f) to a group's one-line list in groups.yaml."""
    text = GROUP_LIST.read_text(encoding="utf-8")
    start = re.search(rf"^{re.escape(group)}:\s*$", text, re.M)
    if not start:
        raise ValueError(f"there's no group {group}")
    nxt = re.search(r"^\S", text[start.end():], re.M)
    end = start.end() + (nxt.start() if nxt else len(text) - start.end())
    block = text[start.end():end]
    m = re.search(rf"^(\s+{key}:\s*\[)([^\]]*)(\])", block, re.M)
    if m:
        names = [x.strip() for x in m.group(2).split(",") if x.strip()]
        block = block[:m.start(2)] + ", ".join(names + [domain]) + block[m.end(2):]
    elif re.search(rf"^\s+{key}:", block, re.M):
        raise ValueError(f"group {group} doesn't list its {key} on one line ({key}: [...])")
    else:
        block = block.rstrip("\n") + f"\n  {key}: [{domain}]\n"
    GROUP_LIST.write_text(text[:start.end()] + block + text[end:], encoding="utf-8", newline="\n")


def add_to_list(path: Path, key: str, values: list[str]) -> None:
    """Adds values to a one-line `key: [a, b]` list in a file's front matter."""
    text = path.read_text(encoding="utf-8")
    m = re.search(rf"^({re.escape(key)}:\s*\[)([^\]]*)(\])", text, re.M)
    if not m:
        raise ValueError(f"{path.name} doesn't list its {key} on one line ({key}: [...])")
    names = [x.strip() for x in m.group(2).split(",") if x.strip()]
    text = text[:m.start(2)] + ", ".join(names + [v for v in values if v not in names]) + text[m.end(2):]
    path.write_text(text, encoding="utf-8", newline="\n")


def add_data(path: Path, ref: str, levels: list[str]) -> None:
    """Adds `ref: [levels]` to an agent's data line: `data: {}`, `data: { a: [read] }` or a data block."""
    text = path.read_text(encoding="utf-8")
    entry = f"{ref}: [{', '.join(levels)}]"
    m = re.search(r"^data:[ \t]*\{([^}\n]*)\}[ \t]*$", text, re.M)
    if m:
        inner = m.group(1).strip()
        text = text[:m.start()] + "data: { " + (inner + ", " if inner else "") + entry + " }" + text[m.end():]
    else:
        m = re.search(r"^data:[ \t]*\n((?:[ \t]+.*\n)*)", text, re.M)
        if not m:
            raise ValueError(f"{path.name} has no data line")
        text = text[:m.end()] + f"  {entry}\n" + text[m.end():]
    path.write_text(text, encoding="utf-8", newline="\n")


def add_reader(recall_file: Path, line: str) -> None:
    """The home domain's recall reads the new memory too: a line in its data block."""
    text = recall_file.read_text(encoding="utf-8")
    m = re.search(r"^data:[ \t]*\n((?:[ \t]+.*\n)*)", text, re.M)
    if not m:
        raise ValueError(f"{recall_file.name} has no data block")
    recall_file.write_text(text[:m.end()] + f"  {line}\n" + text[m.end():], encoding="utf-8", newline="\n")


def q(s: str) -> str:
    return '"' + s.replace('"', "'") + '"'


def add_domain(agent: dict, home: dict, item: dict) -> None:
    """Every file a new domain needs, and the lines that join it to HQ; taken back out if HQ's checks don't pass."""
    from hq.checks import run_checks
    name, me = item["name"], f"{home['name']}/{agent['name']}"
    folder = home["folder"].parent / name
    if folder.exists():
        raise ValueError(f"there's already a folder {folder.as_posix()}")
    agent_file = home["folder"] / ".claude" / "agents" / f"{agent['name']}.md"
    recall_file = home["folder"] / "toolkits" / "memory" / "recall.md"
    keep = {p: p.read_text(encoding="utf-8") for p in (DOMAIN_LIST, GROUP_LIST, agent_file, recall_file) if p.exists()}
    secs = item["sections"]
    options = ", ".join(n for n, _ in secs)
    from hq.domains import front_matter
    said = front_matter(agent_file).get("skills") or []  # every/remember reaches a new domain by itself (12b-1)
    starts = {p: f"started_by: [{{ agent: {me} }}]\n" for p in ("remember", "recall")}  # each version lets its maker start it
    files = {
        "domain.md": "---\n" + f"name: {name}\ntitle: {item['title']}\nicon: {item.get('icon') or 'folder'}\npurpose: {q(item['card'])}\n"
                     "agents: []\nskills: [remember, recall]\nworkflows: []\ngates: []\nsources: [memory]\ntoolkits: [memory]\n"
                     "sections:  # each section's one-line card (step 2b); the count is read live\n"
                     + "".join(f"  {n}: {q(c)}\n" for n, c in secs) + "---\n",
        "about.md": f"## README\n{item['card']}. Made in a chat with {agent['name']} (step 2e). No agent of its own yet: "
                    f"{agent['name']} saves and finds here, with {name}/remember and {name}/recall.\n",
        "sources/memory.md": "---\n" + f"name: memory\ndomain: {name}\npurpose: Everything {item['title']} remembers\n"
                             "where: { memory: data/memory.sqlite }\nkind: working\n"
                             'shape: "a memory: kind, subject, title, text, date, source, strength, pin"\nhistory: none\n'
                             f"used_by:\n  remember: [read, write]\n  recall: [read]\n  {home['name']}/recall: [read]\n---\n",
        "toolkits/memory/remember.md": "---\n" + f"from: memory/remember\ndomain: {name}\ninputs:\n  subject: {{ options: [{options}] }}\n"
                                       f"data:\n  {name}/memory: [read, write]\n" + starts["remember"] + "---\n",
        "toolkits/memory/recall.md": "---\n" + f"from: memory/recall\ndomain: {name}\ninputs:\n  subject: {{ options: [{options}] }}\n"
                                     f"data:\n  {name}/memory: [read]\n" + starts["recall"] + "---\n",
    }
    if item.get("reads"):  # Teach HQ 1a: the project's own folder, read only, for the agent that made it
        files["domain.md"] = files["domain.md"].replace("sources: [memory]", "sources: [memory, project]")
        files["about.md"] += (f"It reads the project's own folder, {item['reads']} (source project, read only: HQ never "
                              "changes it).\n")
        files["sources/project.md"] = project_source(name, item["title"], item["reads"], me)
    try:
        for rel, text in files.items():
            (folder / rel).parent.mkdir(parents=True, exist_ok=True)
            (folder / rel).write_text(text, encoding="utf-8", newline="\n")
        (folder / "data").mkdir(exist_ok=True)
        try:
            spot = folder.resolve().relative_to(ROOT).as_posix()
        except ValueError:
            spot = folder.resolve().as_posix()
        listed = DOMAIN_LIST.read_text(encoding="utf-8")
        DOMAIN_LIST.write_text(listed.rstrip("\n") + f"\n{name}: {spot}\n", encoding="utf-8", newline="\n")
        if item.get("new_group"):
            g = item["new_group"]
            add_group(g["name"], g["title"], g["card"], g.get("parent"))
        put_in_group(item["group"], name)
        add_to_list(agent_file, "skills", [f"{name}/{p}" for p in ("remember", "recall") if f"every/{p}" not in said])
        if item.get("reads"):
            add_data(agent_file, f"{name}/project", ["read"])
        if recall_file.exists():
            add_reader(recall_file, f"{name}/memory: [read]")
        broken = [f for f in run_checks() if f["domain"] in (name, home["name"])]
        if broken:
            raise ValueError("HQ's checks didn't pass: " + "; ".join(f"{f['rule']} {f['domain']}/{f['part']}: {f['what']}" for f in broken[:3]))
        from hq.memory import connect
        connect(folder / "data" / "memory.sqlite").close()  # its own database, empty
    except Exception:
        for p, text in keep.items():
            p.write_text(text, encoding="utf-8", newline="\n")
        shutil.rmtree(folder, ignore_errors=True)
        run_checks()
        raise


def project_source(name: str, title: str, reads: str, me: str) -> str:
    """sources/project.md: the project's own folder on this PC, read only, for the agent that brought it in."""
    return ("---\n" + f"name: project\ndomain: {name}\npurpose: {q(title + ': the project folder on this PC, read only')}\n"
            f"where: {{ folder: {q(reads)} }}\nkind: trusted\n"
            'shape: "the project\'s own files, as you keep them"\nhistory: none\n'
            f"used_by:\n  {me}: [read]\n---\n")


def add_reads(agent: dict, home: dict, item: dict) -> None:
    """1b: a domain that's there gets the folder as its source project, and the agent read on it; put back if HQ's
    checks don't pass."""
    from hq.checks import run_checks
    d = next(x for x in load_domains() if x["name"] == item["domain"])
    me = f"{home['name']}/{agent['name']}"
    agent_file = home["folder"] / ".claude" / "agents" / f"{agent['name']}.md"
    dm, src = d["folder"] / "domain.md", d["folder"] / "sources" / "project.md"
    keep = {p: p.read_text(encoding="utf-8") for p in (dm, agent_file)}
    try:
        src.parent.mkdir(parents=True, exist_ok=True)
        src.write_text(project_source(d["name"], d.get("title") or d["name"], item["reads"], me), encoding="utf-8", newline="\n")
        add_to_list(dm, "sources", ["project"])
        add_data(agent_file, f"{d['name']}/project", ["read"])
        broken = [f for f in run_checks() if f["domain"] in (d["name"], home["name"])]
        if broken:
            raise ValueError("HQ's checks didn't pass: " + "; ".join(f"{f['rule']} {f['domain']}/{f['part']}: {f['what']}" for f in broken[:3]))
    except Exception:
        for p, text in keep.items():
            p.write_text(text, encoding="utf-8", newline="\n")
        src.unlink(missing_ok=True)
        run_checks()
        raise


def make(agent: dict, home: dict, item: dict) -> str:
    """Makes it (your ✓). Where it now is."""
    if item["type"] == "group":
        err = check_group(item["name"], item["title"], item["card"], item.get("parent"))
        if err:
            raise ValueError(err)
        add_group(item["name"], item["title"], item["card"], item.get("parent"))
    elif item["type"] == "domain":
        err = check_domain(item)
        if err:
            raise ValueError(err)
        add_domain(agent, home, item)
    elif item["type"] == "reads":
        err = check_reads_for(item["domain"]) or check_reads(item.get("reads") or "")[1]
        if err:
            raise ValueError(err)
        add_reads(agent, home, item)
    else:
        err = check_section(agent, home["name"], item)
        if err:
            raise ValueError(err)
        from hq.offers import add_section
        d = next(x for x in load_domains() if x["name"] == item["domain"])
        err = add_section(d, item["name"], item["card"])
        if err:
            raise ValueError("The section couldn't be made: " + err)
    return where(item)
