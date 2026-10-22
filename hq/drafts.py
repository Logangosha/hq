"""Drafts of definition changes (step 17): what part-manager proposes, check-parts checks and add-part applies.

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
NEW_FOLDERS = [".claude/agents", ".claude/skills", "sources", "data"]  # what every domain has (step 1)


class DraftError(Exception):
    """The draft can't be read or names a file it may not: nothing is checked or written."""


def parse(text: str) -> list[dict]:
    """Draft text → [{domain, path, text, folder, new_domain}], in order."""
    files, cur = [], None
    for line in (text or "").replace("\r\n", "\n").split("\n"):
        if line.startswith("=== "):
            cur = {"ref": line[4:].strip(), "lines": []}
            files.append(cur)
        elif cur is None:
            if line.strip():
                raise DraftError("a draft starts with a file line, e.g. '=== fitness/domain.md'")
        else:
            cur["lines"].append(line)
    if not files:
        raise DraftError("the draft has no files: each starts with a line like '=== fitness/domain.md'")
    domains = {d["name"]: d["folder"] for d in load_domains()}
    out, seen = [], set()
    for f in files:
        dom, _, path = f["ref"].partition("/")
        if not re.fullmatch(NAME, dom) or not path:
            raise DraftError(f"'{f['ref']}' isn't <domain>/<path>, e.g. fitness/domain.md")
        if not ALLOWED.match(path):
            raise DraftError(f"{f['ref']}: only definition files can be in a draft (domain.md, about.md, "
                             ".claude/agents/<name>.md, .claude/skills/<name>/SKILL.md or run.py, sources/, workflows/ or gates/<name>.md)")
        if f["ref"] in seen:
            raise DraftError(f"{f['ref']} is in the draft twice")
        seen.add(f["ref"])
        lines = f["lines"]
        while lines and not lines[-1].strip():
            lines.pop()
        out.append({"domain": dom, "path": path, "text": "\n".join(lines) + "\n",
                    "folder": domains.get(dom) or ROOT / "domains" / dom, "new_domain": dom not in domains})
    for dom in {f["domain"] for f in out if f["new_domain"]}:
        if not any(f["domain"] == dom and f["path"] == "domain.md" for f in out):
            raise DraftError(f"{dom} isn't a domain yet, so the draft needs its {dom}/domain.md")
        if (ROOT / "domains" / dom).exists():
            raise DraftError(f"domains/{dom} is already a folder, but domains.yaml doesn't list it")
    return out


def target(f: dict) -> Path:
    return f["folder"] / f["path"]


def is_new(f: dict) -> bool:
    return not target(f).exists()


def describe(files: list[dict]) -> str:
    """'2 new files, 1 changed' and the new domains, in a few words."""
    new = sum(is_new(f) for f in files)
    changed = len(files) - new
    words = [f"{new} new file{'s' if new != 1 else ''}"] if new else []
    words += [f"{changed} changed"] if changed else []
    doms = sorted({f["domain"] for f in files if f["new_domain"]})
    return ", ".join(words) + (f"; new domain {', '.join(doms)}" if doms else "")


def change_blocks(text: str) -> list[dict]:
    """The draft as change blocks for its Decision page: a new file whole (+ lines), a changed one as a diff against now."""
    try:
        files = parse(text)
    except DraftError as e:
        return [{"type": "callout", "text": f"The draft can't be read: {e}"}]
    blocks = []
    for f in files:
        ref = f"{f['domain']}/{f['path']}"
        if is_new(f):
            blocks.append({"type": "change", "file": ref, "note": "new", "lines": ["+" + l for l in f["text"].rstrip("\n").split("\n")]})
            continue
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
    """The checks this draft would newly break: C0–C18 on a copy with the draft applied, less what's already broken."""
    import hq.checks as checks
    import hq.domains as domains
    before = {key(f) for f in checks.run_checks()}
    with tempfile.TemporaryDirectory() as tmp:
        top = Path(tmp)
        lines = []
        for d in load_domains():
            rel = d["folder"].relative_to(ROOT).as_posix() if d["folder"].is_relative_to(ROOT) else f"elsewhere/{d['name']}"
            for f in definition_files(d["folder"]):
                (top / rel / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(d["folder"] / f, top / rel / f)
            lines.append(f"{d['name']}: {rel}")
        for f in files:
            rel = (f["folder"].relative_to(ROOT).as_posix() if f["folder"].is_relative_to(ROOT)
                   else f"elsewhere/{f['domain']}")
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


def write(text: str) -> list[str]:
    """Write a draft you OK'd (HQ does this act, never the skill): every file at once; a new domain gets its folders
    and its line in domains.yaml. Returns what was written, as domain/path."""
    files = parse(text)
    for f in files:
        p = target(f)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f["text"], encoding="utf-8", newline="\n")
    for dom in sorted({f["domain"] for f in files if f["new_domain"]}):
        for sub in NEW_FOLDERS:
            (ROOT / "domains" / dom / sub).mkdir(parents=True, exist_ok=True)
        listed = (ROOT / "domains.yaml").read_text(encoding="utf-8")
        sep = "" if listed.endswith("\n") else "\n"
        (ROOT / "domains.yaml").write_text(f"{listed}{sep}{dom}: domains/{dom}\n", encoding="utf-8", newline="\n")
    from hq.access import install_hooks
    install_hooks()  # a domain that now has agents gets the permission hook and HQ's tool server
    return [f"{f['domain']}/{f['path']}" for f in files]
