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
    === remove fitness                                     a whole domain: its definition files and its line in
                                                           domains.yaml; its data/ stays where it is (U18)

checked() runs Checks C0–C18 on a copy of every domain's definition files with the draft applied. It swaps HQ's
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


def removed_files(f: dict) -> list[str]:
    """What a remove block takes away, as paths in its domain's folder: one file, a skill's files, or a whole domain's."""
    if f["whole"]:
        return list(definition_files(f["folder"]))
    if SKILL_FOLDER.match(f["path"]):
        return [p.relative_to(f["folder"]).as_posix() for p in sorted(target(f).glob("*")) if p.is_file()]
    return [f["path"]]


def describe(files: list[dict]) -> str:
    """'2 new files, 1 changed, 1 removed' and the new or removed domains, in a few words."""
    new = sum(is_new(f) for f in files)
    removed = sum(len(removed_files(f)) for f in files if f["remove"])
    changed = sum(1 for f in files if not f["remove"] and not is_new(f))
    words = [f"{n} {w}" for n, w in ((new, "new file" + ("s" if new != 1 else "")), (changed, "changed"), (removed, "removed")) if n]
    added = sorted({f["domain"] for f in files if f["new_domain"]})
    dropped = sorted(f["domain"] for f in files if f["whole"])
    return (", ".join(words) + (f"; new domain {', '.join(added)}" if added else "")
            + (f"; domain {', '.join(dropped)} removed (its data/ stays)" if dropped else ""))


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
        if f["whole"]:
            blocks.append({"type": "change", "file": ref, "note": "whole domain removed; its data/ stays",
                           "lines": ["-" + p for p in removed_files(f)] + ["-domains.yaml: " + f["domain"]]})
        elif f["remove"]:
            for p in removed_files(f):
                old = (f["folder"] / p).read_text(encoding="utf-8").replace("\r\n", "\n").rstrip("\n").split("\n")
                blocks.append({"type": "change", "file": f"{f['domain']}/{p}", "note": "removed", "lines": ["-" + l for l in old]})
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
                    "sources/*.md", "workflows/*.md", "gates/*.md"):
        for p in folder.glob(pattern):
            yield p.relative_to(folder).as_posix()


def key(f: dict) -> tuple:
    return f["domain"], f["rule"], f["part"], f["what"]


def checked(files: list[dict]) -> list[dict]:
    """The checks this draft would newly break: C0–C18 on a copy with the draft applied, less what's already broken.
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


WHAT_IT_DOES = {"add": "add-part adds a part", "change": "change-part changes parts that exist",
                "remove": "remove-part removes a part"}


def part_skill(act: str, job: dict) -> dict:
    """add-part, change-part and remove-part (their run.py): check the draft fits the skill and passes every check, then
    hand it to HQ as the act on hq/definitions, which waits at part-check. Any problem goes back to part-manager."""
    change, draft = job["inputs"]["change"], job["inputs"]["draft"]
    try:
        files = parse(draft)
    except DraftError as e:
        return {"errors": {"draft": str(e)}}
    removes = [f for f in files if f["remove"]]
    new = [f for f in files if is_new(f)]
    if act != "remove" and removes:
        problem = "it removes files: use remove-part for that"
    elif act == "add" and not new:
        problem = "every file in it already exists: use change-part to change them"
    elif act == "change" and new:
        problem = f"{new[0]['domain']}/{new[0]['path']} is new: use add-part to add parts"
    elif act == "change" and all(f["text"] == target(f).read_text(encoding="utf-8").replace("\r\n", "\n") for f in files):
        problem = "it doesn't change anything"
    elif act == "remove" and not removes:
        problem = "it removes nothing: a block like '=== remove careatc/.claude/skills/summarize-email' does"
    else:
        problem = None
    if problem:
        return {"errors": {"draft": f"{WHAT_IT_DOES[act]}, but {problem}"}}
    fails = checked(files)
    if fails:
        return {"errors": {"draft": "checks would fail, so nothing was sent for an OK: " + "; ".join(failure_lines(fails))}}
    return {"actions": [{"act": {"source": "definitions", "act": act, "row": {
        "change": change, "files": draft, "checks": f"Every check (C0–C18) passes with this change ({describe(files)})"}}}],
        "summary": change[:90]}


def prune(folder: Path, stop: Path, keep=(".claude", *NEW_FOLDERS, "workflows", "gates")) -> None:
    """Remove empty folders from folder up to (not including) stop, leaving the folders every domain has."""
    while (folder != stop and folder.is_relative_to(stop) and folder.relative_to(stop).as_posix() not in keep
           and folder.is_dir() and not any(folder.iterdir())):
        folder.rmdir()
        folder = folder.parent


def write(text: str) -> list[str]:
    """Write a draft you OK'd (HQ does this act, never the skill): every file at once. A new domain gets its folders and
    its line in domains.yaml; a removed one loses its definition files and its line, and keeps its data/.
    Returns what was written or removed, as domain/path."""
    files = parse(text)
    done = []
    for f in files:
        if f["remove"]:
            for p in removed_files(f) + (HQ_WRITTEN if f["whole"] else []):
                (f["folder"] / p).unlink(missing_ok=True)
                prune((f["folder"] / p).parent, f["folder"], keep=("data",) if f["whole"] else prune.__defaults__[0])
                done.append(f"{f['domain']}/{p}")
            continue
        p = target(f)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f["text"], encoding="utf-8", newline="\n")
        done.append(f"{f['domain']}/{f['path']}")
    listed = (ROOT / "domains.yaml").read_text(encoding="utf-8")
    for f in files:
        if f["whole"]:
            listed = re.sub(rf"(?m)^{re.escape(f['domain'])}:.*\n?", "", listed)
            for sub in (".claude/agents", ".claude/skills", "sources", "workflows", "gates"):  # its empty folders go; data/ stays
                prune(f["folder"] / sub, f["folder"], keep=("data",))
    for dom in sorted({f["domain"] for f in files if f["new_domain"]}):
        for sub in NEW_FOLDERS:
            (ROOT / "domains" / dom / sub).mkdir(parents=True, exist_ok=True)
        listed += ("" if listed.endswith("\n") else "\n") + f"{dom}: domains/{dom}\n"
    (ROOT / "domains.yaml").write_text(listed, encoding="utf-8", newline="\n")
    from hq.access import install_hooks
    install_hooks()  # a domain that now has agents gets the permission hook and HQ's tool server
    return done
