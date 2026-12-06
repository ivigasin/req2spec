"""BMAD requirement ids and the source files that declare them (design spec 16.3, 16.4).

Extraction follows BMAD v7.2.0 `skills/method/bmod-method/scripts/tickets.py`
(`section_lines`, `_strip_fenced_lines`, `_section_declared_items`) with the section set of
this plan, SOURCE_SECTIONS. BMAD itself reads requirement ids from "Requirements",
"Capabilities", "Capabilities Matrix" and invariants from "Invariants", "Constraints";
see docs/tool-notes.md.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from . import fm, paths

# Copied verbatim from BMAD skills/method/bmod-method/scripts/tickets.py, tag v7.2.0
# (commit c978bf8), lines 87-89 (DECLARED_ID_RE).
ID_RE = re.compile(
    r"^(?=[A-Z0-9.-]*[0-9])(?:[A-Z][A-Z0-9]{0,5}(?:-[A-Z0-9]+)+|R[0-9]+[A-Za-z]?|(?!E2E\b)E[0-9]+[A-Za-z]?)(?:\.[0-9]+)?(?![0-9A-Za-z_-]|\.[0-9A-Za-z])"
)
# Copied verbatim from the same file, tag v7.2.0: line 83 (COMMENT_RE), lines 84-85
# (FENCE_OPEN_RE, FENCE_CLOSE_RE), line 95 (TABLE_SEP_RE).
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
FENCE_OPEN_RE = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})(.*)$")
FENCE_CLOSE_RE = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})[ \t]*$")
TABLE_SEP_RE = re.compile(r"^\|[\s:\-|]+\|?$")
# Adapted from the same file, tag v7.2.0, line 91 (DECL_SEP_RE): this plan accepts only
# `:`, `(`, `—`, `–` or ` - ` after the id; BMAD also accepts `--` and `-` without a leading space.
DECL_SEP_RE = re.compile(r"^[`*]*(?:[ \t]*[:(—–]|[ \t]+-[ \t])")
# The separator removed from the clause text; `(` stays, it opens a tag such as `(OKR-1)`.
_SEP_STRIP_RE = re.compile(r"^[`*]*[ \t]*(?:[:—–]|-[ \t])?")

SOURCE_TEMPLATES = ("prd", "prd-epic", "prd-program", "srs")
SOURCE_SECTIONS = ("Requirements", "Invariants")


@dataclass(frozen=True)
class Declared:
    id: str
    text: str
    path: str  # project-root-relative


def normalize(text: str) -> str:
    """Collapse every run of Unicode whitespace to one space and strip."""
    return re.sub(r"\s+", " ", text).strip()


def _fence_filter(lines: list[str]) -> list[tuple[int, str]]:
    """(index, line) for lines outside fenced code; mirrors tickets.py `_strip_fenced_lines`."""
    out: list[tuple[int, str]] = []
    fence_char: str | None = None
    fence_len = 0
    for i, line in enumerate(lines):
        if fence_char is not None:
            cm = FENCE_CLOSE_RE.match(line)
            if cm and cm.group(1)[0] == fence_char and len(cm.group(1)) >= fence_len:
                fence_char = None
                fence_len = 0
            continue
        om = FENCE_OPEN_RE.match(line)
        if om:
            tok = om.group(1)
            if tok[0] != "`" or "`" not in om.group(2):
                fence_char = tok[0]
                fence_len = len(tok)
                continue
        out.append((i, line))
    return out


def _section_lines(lines: list[tuple[int, str]], name: str) -> list[tuple[int, str]]:
    """Lines under the first `## <name>` heading, up to the next `#`/`##` heading; mirrors
    tickets.py `section_lines` (case-insensitive heading match)."""
    out: list[tuple[int, str]] = []
    inside = False
    target = name.strip().lower()
    for i, line in lines:
        if line.startswith("#"):
            if inside and re.match(r"^#{1,2}[ \t]+", line.strip()):
                break
            hm = re.match(r"^##[ \t]+(.+?)[ \t]*$", line.strip())
            if hm and hm.group(1).strip().lower() == target:
                inside = True
                continue
        if inside:
            out.append((i, line))
    return out


def _clause(rest: str) -> str:
    rest = _SEP_STRIP_RE.sub("", rest, count=1)
    return normalize(rest.replace("**", "").replace("`", ""))


def _items(lines: list[tuple[int, str]]) -> list[tuple[int, str, str]]:
    """Mirrors tickets.py `_section_declared_items` (fence stripping is done by the caller)."""
    out: list[tuple[int, str, str]] = []
    for k, (i, raw_line) in enumerate(lines):
        s = raw_line.strip()
        if not s or s.startswith("#") or TABLE_SEP_RE.match(s):
            continue
        if s.startswith("|"):
            if k + 1 < len(lines) and TABLE_SEP_RE.match(lines[k + 1][1].strip()):
                continue  # header row
            cells = [c.strip() for c in s.strip("|").split("|")]
            first_clean = re.sub(r"[`*]", "", cells[0]).strip() if cells else ""
            first_tok = first_clean.split()[0] if first_clean else ""
            m = ID_RE.match(first_tok)
            if m:
                item_id = m.group(0)
                head = _clause(first_clean[len(item_id):])
                parts = ([head] if head else []) + cells[1:]
                out.append((i, item_id, _clause(" | ".join(parts))))
            continue
        # Indented continuations and sub-bullets declare nothing (so SHA-256 is never an id).
        if raw_line.startswith("\t") or (len(raw_line) - len(raw_line.lstrip(" "))) >= 2:
            continue
        cleaned = re.sub(r"^(?:[-*+]|\d+[.)])[ \t]+", "", s)
        no_wrap = re.sub(r"^[`*]+", "", cleaned)
        m = ID_RE.match(no_wrap)
        if m and DECL_SEP_RE.match(no_wrap[len(m.group(0)):]):
            out.append((i, m.group(0), _clause(no_wrap[len(m.group(0)):])))
    return out


def body_of(text: str) -> str:
    return fm.split(text.replace("\r\n", "\n"))[1]


def declared_items(markdown: str) -> list[tuple[str, str]]:
    """(id, clause text) declared in SOURCE_SECTIONS, in document order."""
    body = COMMENT_RE.sub("", body_of(markdown))
    lines = _fence_filter(body.split("\n"))
    found: list[tuple[int, str, str]] = []
    for sec in SOURCE_SECTIONS:
        found.extend(_items(_section_lines(lines, sec)))
    return [(item_id, text) for _, item_id, text in sorted(found, key=lambda t: t[0])]


def _containers(repo: Path, container: Path) -> list[Path]:
    """The container, then each ancestor container (parent of a `tickets/` folder)."""
    out = [container]
    cur = container
    while cur.parent.name == "tickets" and paths.CONTAINER_RE.match(cur.parent.parent.name):
        cur = cur.parent.parent
        if repo not in cur.parents:
            break
        out.append(cur)
    return out


def _template(path: Path) -> str | None:
    meta, _ = fm.split(path.read_text(encoding="utf-8"))
    value = meta.get("template")
    return value if isinstance(value, str) else None


def discover_sources(repo: Path, container: Path) -> list[Path]:
    """Source files, nearest container first; see the module docstring."""
    out: list[Path] = []
    for c in _containers(repo, container):
        own = c / f"{c.name}.md"
        if own.is_file():
            out.append(own)
        runs = sorted(d / f"{d.name}.md" for d in c.iterdir() if d.is_dir())
        out.extend(f for f in runs if f.is_file() and _template(f) in SOURCE_TEMPLATES)
    return out


def collect(repo: Path, container: Path) -> tuple[list[Declared], list[str]]:
    """One Declared per id from the nearest source; differing texts become conflict lines."""
    first: dict[str, Declared] = {}
    conflicts: dict[str, list[str]] = {}
    for src in discover_sources(repo, container):
        where = paths.rel(repo, src)
        for item_id, text in declared_items(src.read_text(encoding="utf-8")):
            seen = first.get(item_id)
            if seen is None:
                first[item_id] = Declared(item_id, text, where)
            elif seen.text != text:
                line = f"{item_id}: {seen.path} | {where}"
                if line not in conflicts.setdefault(item_id, []):
                    conflicts[item_id].append(line)
    items = [d for i, d in first.items() if i not in conflicts]
    return items, [line for lines in conflicts.values() for line in lines]
