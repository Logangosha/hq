"""Drafts of definition changes (step 17): what part-manager proposes, check-parts checks and add-part, change-part or
remove-part applies.

A draft is plain text, one block per file, each headed by its domain and its path in that domain's folder:
    === fitness/domain.md
    ---
    name: fitness
    ...
    === careatc/.claude/skills/summarize-email/SKILL.md
    ...
Only definition files can be in one (domain.md, about.md, agents, skills and their run.py, sources, workflows, gates),
never data/ or HQ's own settings. A domain that isn't in domains.yaml yet is a new one, at domains/<name>; its draft
must hold its domain.md, and HQ adds its line to domains.yaml when it's written.
A block can also remove (step 17b), with nothing under its line:
    === remove careatc/.claude/skills/summarize-email      a skill: its SKILL.md and run.py
    === remove careatc/workflows/follow-up.md              any one definition file
    === remove fitness                                     a whole domain: everything HQ made in its folder (its
                                                           definition files, HQ's settings, its data) and its line
                                                           in domains.yaml; files HQ didn't make stay
Nothing is left behind (owner, 2026-10-22): the folders a removal empties go, and so does a domain's folder once it's
empty. Data goes too, but only data the Decision page listed by name and size: removing a domain deletes its data/,
removing a local source deletes its file.

checked() runs Checks C0–C20 on a copy of every domain's definition files with the draft applied. It swaps HQ's
root for the copy while it runs, so it's only called from a skill's own process (run.py), never inside HQ."""
import difflib
import re
import shutil
import tempfile
from pathlib import Path

from hq.domains import ROOT, load_domains

NAME = r"[a-z][a-z0-9-]*"
ALLOWED = re.compile(rf"^(domain\.md|about\.md|\.claude/agents/{NAME}\.md|\.claude/skills/{NAME}/(SKILL\.md|run\.py)|"
                     rf"(sources|workflows|gates)/{NAME}\.md)$")
SKILL_FOLDER = re.compile(rf"^\.claude/skills/{NAME}$")
NEW_FOLDERS = [".claude/agents", ".claude/skills", "sources", "data"]  # what every domain has (step 1)
HQ_WRITTEN = [".claude/settings.local.json", ".mcp.json"]  # HQ's own files in a domain with agents (never in git)


class DraftError(Exception):
    """The draft can't be read or names a file it may not: nothing is checked or written."""


def parse(text: str) -> list[dict]:
    """Draft text → [{domain, path, text, folder, new_domain, remove, whole}], in order."""
    blocks, cur = [], None
    for line in (text or "").replace("\r\n", "\n").split("\n"):
        if line.startswith("=== "):
            cur = {"ref": line[4:].strip(), "lines": []}
            blocks.append(cur)
        elif cur is None:
            if line.strip():
                raise DraftError("a draft starts with a file line, e.g. '=== fitness/domain.md'")
        else:
            cur["lines"].append(line)
    if not blocks:
        raise DraftError("the draft has no files: each starts with a line like '=== fitness/domain.md'")
    domains = {d["name"]: d["folder"] for d in load_domains()}
    out, seen = [], set()
    for b in blocks:
        ref, remove = b["ref"], False
        if ref.startswith("remove "):
            ref, remove = ref[7:].strip(), True
        dom, _, path = ref.partition("/")
        if not re.fullmatch(NAME, dom) or not (path or remove):
            raise DraftError(f"'{b['ref']}' isn't <domain>/<path>, e.g. fitness/domain.md")
        if ref in seen:
            raise DraftError(f"{ref} is in the draft twice")
        seen.add(ref)
        lines = b["lines"]
        while lines and not lines[-1].strip():
            lines.pop()
        folder = domains.get(dom) or ROOT / "domains" / dom
        if remove:
            if lines:
                raise DraftError(f"'=== remove {ref}' takes nothing under it")
            if dom not in domains:
                raise DraftError(f"{dom} isn't a domain in domains.yaml, so nothing in it can be removed")
            if not path and dom == "hq":
                raise DraftError("HQ itself can't be removed")
            if path and not (ALLOWED.match(path) or SKILL_FOLDER.match(path)):
                raise DraftError(f"{ref}: only a definition file or a skill's folder (.claude/skills/<name>) can be removed")
            if path and not (folder / path).exists():
                raise DraftError(f"{ref} doesn't exist, so it can't be removed")
            out.append({"domain": dom, "path": path, "text": "", "folder": folder, "new_domain": False,
                        "remove": True, "whole": not path})
            continue
        if not ALLOWED.match(path):
            raise DraftError(f"{ref}: only definition files can be in a draft (domain.md, about.md, "
                             ".claude/agents/<name>.md, .claude/skills/<name>/SKILL.md or run.py, sources/, workflows/ or gates/<name>.md)")
        out.append({"domain": dom, "path": path, "text": "\n".join(lines) + "\n", "folder": folder,
                    "new_domain": dom not in domains, "remove": False, "whole": False})
    for dom in {f["domain"] for f in out if f["new_domain"]}:
        if not any(f["domain"] == dom and f["path"] == "domain.md" for f in out):
            raise DraftError(f"{dom} isn't a domain yet, so the draft needs its {dom}/domain.md")
        if (ROOT / "domains" / dom).exists():
            raise DraftError(f"domains/{dom} is already a folder, but domains.yaml doesn't list it")
    gone = [f for f in out if f["remove"]]
    for f in out:
        if f["remove"]:
            continue
        if any(g["domain"] == f["domain"] and (g["whole"] or f["path"] == g["path"] or f["path"].startswith(g["path"] + "/"))
               for g in gone):
            raise DraftError(f"{f['domain']}/{f['path']} is both written and removed in this draft")
    return out


def target(f: dict) -> Path:
    return f["folder"] / f["path"]


def is_new(f: dict) -> bool:
    return not f["remove"] and not target(f).exists()


def files_under(folder: Path, under: Path) -> list[str]:
    return sorted(p.relative_to(folder).as_posix() for p in under.rglob("*") if p.is_file()) if under.is_dir() else []


def hq_made(rel: str) -> bool:
    """A file HQ made or keeps in a domain's folder, so removing the domain may take it: never someone's own code."""
    return (rel in HQ_WRITTEN or rel.endswith(".gitkeep") or "/__pycache__/" in f"/{rel}"
            or bool(ALLOWED.match(rel)) or rel.startswith(".claude/skills/"))


def removed_files(f: dict) -> list[str]:
    """The definitions a remove block takes away, as paths in its domain's folder: one file, everything in a skill's
    folder, or everything HQ made in a whole domain's folder outside data/."""
    if f["whole"]:
        return [r for r in files_under(f["folder"], f["folder"]) if not r.startswith("data/") and hq_made(r)]
    if SKILL_FOLDER.match(f["path"]):
        return files_under(f["folder"], target(f))
    return [f["path"]]


def data_files(f: dict) -> list[str]:
    """The data a remove block deletes too: a whole domain's data/, or a removed local source's file or folder."""
    if f["whole"]:
        return files_under(f["folder"], f["folder"] / "data")
    if f["path"].startswith("sources/"):
        from hq.domains import front_matter
        where = front_matter(target(f)).get("where")
        rel = where.get("folder") if isinstance(where, dict) else None
        if rel and str(rel).startswith("data/"):
            p = f["folder"] / rel
            return [str(rel)] if p.is_file() else files_under(f["folder"], p)
    return []


def kept_files(f: dict) -> list[str]:
    """Files in a removed domain's folder that HQ didn't make (e.g. a code repo's): they stay, and so does the folder."""
    if not f["whole"]:
        return []
    kept = [r for r in files_under(f["folder"], f["folder"]) if not r.startswith("data/") and not hq_made(r)]
    return sorted({r.split("/")[0] + ("/" if "/" in r else "") for r in kept})  # a repo's src/ and .git/ as one line each


def size_line(folder: Path, rel: str) -> str:
    """'data/workouts.json (3 KB, 42 rows)': how much, never what."""
    from hq.parts import count_items
    p = folder / rel
    kb = max(1, round(p.stat().st_size / 1024))
    rows = count_items(p) if p.suffix == ".json" else ""
    return f"{rel} ({kb} KB" + (f", {rows}" if rows and rows != "1 item" else "") + ")"


def describe(files: list[dict]) -> str:
    """'2 new files, 1 changed, 1 removed' and the new or removed domains, in a few words."""
    new = sum(is_new(f) for f in files)
    removed = sum(len(removed_files(f)) + len(data_files(f)) for f in files if f["remove"])
    changed = sum(1 for f in files if not f["remove"] and not is_new(f))
    words = [f"{n} {w}" for n, w in ((new, "new file" + ("s" if new != 1 else "")), (changed, "changed"), (removed, "removed")) if n]
    added = sorted({f["domain"] for f in files if f["new_domain"]})
    dropped = sorted(f["domain"] for f in files if f["whole"])
    return (", ".join(words) + (f"; new domain {', '.join(added)}" if added else "")
            + (f"; domain {', '.join(dropped)} removed" if dropped else ""))


# Principles › Changing parts: a change is small only when it touches nothing but these (wording, personality, a number,
# the model) and the text under the front matter, or only adds, changes or removes schedule lines in started_by (owner,
# 2026-11-15: a schedule reaches nothing new; the part's own gates still apply); anything else is big.
SMALL_FIELDS = {"title", "icon", "purpose", "belongs_here", "not_here", "description", "personality", "model", "budget"}
SAID = {"data": "data line (what it can reach)", "started_by": "started by", "pre_approved": "pre-approvals",
        "used_by": "used by"}  # how a big field is named in the reason


def split_front(text: str) -> tuple[dict | None, str]:
    """(front matter, the text under it); None when it can't be read."""
    from hq.domains import load_yaml
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    try:
        front = load_yaml(parts[1]) if len(parts) == 3 else None
    except Exception:
        front = None
    return (front if isinstance(front, dict) or front is None else None), parts[2] if len(parts) == 3 else ""


def but_schedules(started_by) -> list:
    """A started_by list without its schedule lines: if only those differ, the change is small (step 12c-1)."""
    return [s for s in started_by or [] if not (isinstance(s, dict) and "schedule" in s)] if isinstance(started_by, list) else started_by


def speed(files: list[dict]) -> tuple[str, str]:
    """HQ, not the part manager, says whether a draft is small or big (step 18a): ("small", what it changes) or
    ("big", why). Small: it only changes existing files' wording fields, model or numbers, or the text under them."""
    small = []
    for f in files:
        ref = f"{f['domain']}/{f['path']}" if f["path"] else f["domain"]
        if f["remove"]:
            return "big", f"it removes {ref}"
        if is_new(f):
            return "big", f"it adds {ref}"
        if f["path"].endswith("run.py"):
            return "big", f"it changes what {f['path'].split('/')[-2]} does (its run.py)"
        old, old_body = split_front(target(f).read_text(encoding="utf-8").replace("\r\n", "\n"))
        new, new_body = split_front(f["text"])
        if old is None or new is None:
            return "big", f"{ref}'s front matter can't be read"
        part = (old.get("name") or f["domain"]) if f["path"] != "about.md" else f"{f['domain']}'s About page"
        for k in sorted(set(old) | set(new), key=lambda k: list(new).index(k) if k in new else 99):
            if old.get(k) != new.get(k):
                if k == "started_by" and but_schedules(old.get(k)) == but_schedules(new.get(k)):
                    small.append((part, "schedule"))
                    continue
                if k not in SMALL_FIELDS:
                    return "big", f"it changes {part}'s {SAID.get(k, k.replace('_', ' '))}"
                small.append((part, k.replace("_", " ")))
        if old_body.strip() != new_body.strip():
            small.append((part, "text") if f["path"] != "about.md" else (part, None))
    parts: dict = {}
    for part, field in small:  # "careatc-assistant's personality and text"
        parts.setdefault(part, [])
        if field and field not in parts[part]:
            parts[part].append(field)
    said = [f"{p}'s {' and '.join(fs) if len(fs) < 3 else ', '.join(fs[:-1]) + ' and ' + fs[-1]}" if fs else p
            for p, fs in parts.items()]
    return "small", ", ".join(said) or "nothing"


def removed_names(f: dict) -> str:
    """The name a remove block takes away: a skill's folder, a file's stem, or a whole domain."""
    return f["domain"] if f["whole"] else Path(f["path"]).stem if f["path"].endswith(".md") else Path(f["path"]).name


def used_by(text: str) -> list[tuple[str, str]]:
    """What named a removed part before this draft, and the line the draft takes it out of (U18 ③, T10): from each
    changed file's lines that name it and are gone after the change. [(domain/file, the line it had)]."""
    try:
        files = parse(text)
    except DraftError:
        return []
    names = {removed_names(f) for f in files if f["remove"]}
    out = []
    for f in files:
        if f["remove"] or is_new(f) or not names:
            continue
        old = target(f).read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")
        new = set(f["text"].split("\n"))
        for line in old:
            if line not in new and any(re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", line) for n in names):
                out.append((f"{f['domain']}/{f['path']}", line.strip()))
    return out


def change_blocks(text: str) -> list[dict]:
    """The draft as change blocks for its Decision page: a new file whole (+ lines), a changed one as a diff against
    now, a removed one whole (- lines); a whole domain as the list of its files."""
    try:
        files = parse(text)
    except DraftError as e:
        return [{"type": "callout", "text": f"The draft can't be read: {e}"}]
    blocks = []
    for f in files:
        ref = f"{f['domain']}/{f['path']}" if f["path"] else f["domain"]
        data = data_files(f) if f["remove"] else []
        if data:
            blocks.append({"type": "callout", "text": f"This also deletes {f['domain']}'s data: "
                           + " · ".join(size_line(f["folder"], d) for d in data)
                           + ". Data isn't in git, so it can't be brought back. To keep it, choose No and move it first."})
        if f["whole"]:
            kept = kept_files(f)
            empty = not (f["folder"] / "data").exists() or not data
            blocks.append({"type": "change", "file": ref, "note": "whole domain removed" + ("" if kept else ", folder and all"),
                           "lines": ["-" + p for p in removed_files(f) + data]
                           + (["-data/ (empty)"] if empty and (f["folder"] / "data").exists() else [])
                           + ["-domains.yaml: " + f["domain"]]})
            if kept:
                blocks.append({"type": "change", "file": f"{ref}: not HQ's, kept", "note": "its folder stays for these",
                               "lines": [" " + k for k in kept]})
        elif f["remove"]:
            for p in removed_files(f):
                path = f["folder"] / p
                old = (path.read_text(encoding="utf-8").replace("\r\n", "\n").rstrip("\n").split("\n")
                       if path.suffix in (".md", ".py") else [f"({path.name}: a file Python made)"])
                blocks.append({"type": "change", "file": f"{f['domain']}/{p}", "note": "removed", "lines": ["-" + l for l in old]})
            for d in data:
                blocks.append({"type": "change", "file": f"{f['domain']}/{d}", "note": "data, removed", "lines": ["-" + size_line(f["folder"], d)]})
        elif is_new(f):
            blocks.append({"type": "change", "file": ref, "note": "new", "lines": ["+" + l for l in f["text"].rstrip("\n").split("\n")]})
        else:
            old = target(f).read_text(encoding="utf-8").replace("\r\n", "\n")
            diff = [l for l in difflib.unified_diff(old.split("\n"), f["text"].split("\n"), lineterm="", n=2)
                    if not l.startswith(("---", "+++"))]
            blocks.append({"type": "change", "file": ref, "note": "changed" if diff else "no change", "lines": diff})
    return blocks


def definition_files(folder: Path):
    """A domain's definition files (never data/, never HQ's own settings), as paths relative to its folder."""
    for rel in ("domain.md", "about.md"):
        if (folder / rel).is_file():
            yield rel
    for pattern in (".claude/agents/*.md", ".claude/skills/*/SKILL.md", ".claude/skills/*/run.py",
                    "sources/*.md", "workflows/*.md", "gates/*.md", "toolkits/*/*.md"):  # toolkits and versions (step 20)
        for p in folder.glob(pattern):
            yield p.relative_to(folder).as_posix()


def key(f: dict) -> tuple:
    return f["domain"], f["rule"], f["part"], f["what"]


def checked(files: list[dict]) -> list[dict]:
    """The checks this draft would newly break: C0–C20 on a copy with the draft applied, less what's already broken.
    A removed part that something still names fails C1 here, which is how remove-part lists what still uses it."""
    import hq.checks as checks
    import hq.domains as domains
    before = {key(f) for f in checks.run_checks()}
    dropped = {f["domain"] for f in files if f["whole"]}
    where = lambda dom, folder: folder.relative_to(ROOT).as_posix() if folder.is_relative_to(ROOT) else f"elsewhere/{dom}"
    with tempfile.TemporaryDirectory() as tmp:
        top = Path(tmp)
        lines = []
        for d in load_domains():
            if d["name"] in dropped:
                continue
            rel = where(d["name"], d["folder"])
            for f in definition_files(d["folder"]):
                (top / rel / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(d["folder"] / f, top / rel / f)
            lines.append(f"{d['name']}: {rel}")
        for f in files:
            rel = where(f["domain"], f["folder"])
            if f["whole"]:
                continue
            if f["remove"]:
                for p in removed_files(f):
                    (top / rel / p).unlink(missing_ok=True)
                continue
            if f["new_domain"] and f"{f['domain']}: {rel}" not in lines:
                lines.append(f"{f['domain']}: {rel}")
            (top / rel / f["path"]).parent.mkdir(parents=True, exist_ok=True)
            (top / rel / f["path"]).write_text(f["text"], encoding="utf-8", newline="\n")
        (top / "domains.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")
        saved = domains.ROOT, domains.DOMAIN_LIST, checks.ROOT
        domains.ROOT, domains.DOMAIN_LIST, checks.ROOT = top, top / "domains.yaml", top
        try:
            after = checks.run_checks()
        finally:
            domains.ROOT, domains.DOMAIN_LIST, checks.ROOT = saved
    return [f for f in after if key(f) not in before]


def failure_lines(fails: list[dict]) -> list[str]:
    return [f"{f['rule']} · {f['domain']}/{f['part']}: {f['what']}" for f in fails]


def act_of(files: list[dict]) -> str:
    """apply-part's act for a draft part-rollout reviewed: remove if it removes anything, add if it adds anything, else change."""
    return "remove" if any(f["remove"] for f in files) else "add" if any(is_new(f) for f in files) else "change"


def part_skill(act: str | None, job: dict) -> dict:
    """change-part and apply-part (their run.py): check the draft fits the skill and passes every check, then hand it to
    HQ as the act on hq/definitions. change-part (act "change", in a session) takes small changes only: they wait at
    small-change. apply-part (act None: picked from the draft) is part-rollout's last step: your OK at rollout-review
    covers it, so it doesn't wait again. Any problem goes back to whoever sent it."""
    change, draft = job["inputs"].get("change") or "", job["inputs"]["draft"]
    try:
        files = parse(draft)
    except DraftError as e:
        return {"errors": {"draft": str(e)}}
    rollout = act is None
    by = str(job.get("by") or "")
    from hq.terminal import job_for  # a job you said Yes to holds these files (owner, 2026-12-07): its Yes is the OK, big or new
    covered = (not rollout and by.startswith("agent:") and not any(f["remove"] for f in files)
               and job_for(str(job.get("session") or ""), by[6:], [target(f) for f in files]))
    act = act_of(files) if covered else act or act_of(files)
    change = change or describe(files)
    how, what = speed(files)
    if not rollout and how == "big" and not covered:  # step 18b: big changes are proven by the tester first
        return {"errors": {"draft": f"this change is big ({what}), so it goes through part-rollout, not change-part: "
                                    "start the part-rollout workflow with the request"}}
    if not rollout and act == "change" and all(f["text"] == target(f).read_text(encoding="utf-8").replace("\r\n", "\n") for f in files):
        # a rollout you OK'd whose files are already so (owner, 2026-11-17) goes on: writing them again changes nothing
        return {"errors": {"draft": "it doesn't change anything"}}
    fails = checked(files)  # small or big, every change is checked first (owner, 2026-10-22): a failing one never reaches you
    if fails:
        return {"errors": {"draft": "checks would fail, so nothing was sent for an OK: " + "; ".join(failure_lines(fails))}}
    size = (f"Small: it only changes {what}. " if how == "small" else f"Big: {what}. ") if act == "change" else ""
    return {"actions": [{"act": {"source": "definitions", "act": act, "row": {
        "change": change, "files": draft, "checks": f"{size}Every check (C0–C20) passes with this change ({describe(files)})"}}}],
        "summary": change[:90]}


def prune(folder: Path, stop: Path, keep=(".claude", *NEW_FOLDERS, "workflows", "gates")) -> None:
    """Remove empty folders from folder up to (not including) stop, leaving the folders every domain has."""
    while (folder != stop and folder.is_relative_to(stop) and folder.relative_to(stop).as_posix() not in keep
           and folder.is_dir() and not any(folder.iterdir())):
        folder.rmdir()
        folder = folder.parent


def empty_folders(folder: Path) -> None:
    """Remove every empty folder inside folder, deepest first, then folder itself if it's empty."""
    for d in sorted((p for p in folder.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
        if not any(d.iterdir()):
            d.rmdir()
    if folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()


def write(text: str) -> list[str]:
    """Write a draft you OK'd (HQ does this act, never the skill): every file at once. A new domain gets its folders and
    its line in domains.yaml; a removed one loses its definition files and its line, and keeps its data/.
    Returns what was written or removed, as domain/path."""
    files = parse(text)
    done = []
    for f in files:
        if f["remove"]:
            for p in removed_files(f) + data_files(f):
                (f["folder"] / p).unlink(missing_ok=True)
                if not f["whole"]:
                    prune((f["folder"] / p).parent, f["folder"])
                done.append(f"{f['domain']}/{p}")
            if f["whole"]:
                empty_folders(f["folder"])  # nothing left behind; files HQ didn't make keep their folders
            continue
        p = target(f)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f["text"], encoding="utf-8", newline="\n")
        done.append(f"{f['domain']}/{f['path']}")
    listed = (ROOT / "domains.yaml").read_text(encoding="utf-8")
    for f in files:
        if f["whole"]:
            listed = re.sub(rf"(?m)^{re.escape(f['domain'])}:.*\n?", "", listed)
    for dom in sorted({f["domain"] for f in files if f["new_domain"]}):
        for sub in NEW_FOLDERS:
            (ROOT / "domains" / dom / sub).mkdir(parents=True, exist_ok=True)
        listed += ("" if listed.endswith("\n") else "\n") + f"{dom}: domains/{dom}\n"
    (ROOT / "domains.yaml").write_text(listed, encoding="utf-8", newline="\n")
    from hq.access import install_hooks
    install_hooks()  # a domain that now has agents gets the permission hook and HQ's tool server
    return done
