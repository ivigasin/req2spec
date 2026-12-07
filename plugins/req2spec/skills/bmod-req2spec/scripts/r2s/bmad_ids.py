"""BMAD requirement ids and the source files that declare them (design spec 16.3, 16.4).

Extraction follows BMAD v7.2.0 `skills/method/bmod-method/scripts/tickets.py`
(`body_of`, `section_lines`, `_strip_fenced_lines`, `_section_declared_items`) over BMAD's full
section set: SPEC_SECTIONS of `declared_spec_items` plus the sections of
`_container_invariants`; see docs/tool-notes.md.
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
# Copied verbatim from the same file, tag v7.2.0, line 90 (LEGACY_CONSTRAINT_RE). tickets.py
# accepts it only in the sections `_container_invariants` reads (line 2170,
# `allow_constraint=True`), through `_match_declared_id` (lines 2088-2096).
LEGACY_CONSTRAINT_RE = re.compile(r"^C[0-9]+[A-Za-z]?(?![0-9A-Za-z_-]|\.[0-9A-Za-z])")
# Copied verbatim from BMAD skills/method/bmod-method/scripts/frontmatter.py, tag v7.2.0, line 12.
_FM_FENCE_RE = re.compile(r"^---[ \t]*(?:\r?\n|\Z)", re.MULTILINE)
# Adapted from the same file, tag v7.2.0, line 91 (DECL_SEP_RE): this plan accepts only
# `:`, `(`, `—`, `–` or ` - ` after the id; BMAD also accepts `--` and `-` without a leading space.
DECL_SEP_RE = re.compile(r"^[`*]*(?:[ \t]*[:(—–]|[ \t]+-[ \t])")
# The separator removed from the clause text; `(` stays, it opens a tag such as `(OKR-1)`.
_SEP_STRIP_RE = re.compile(r"^[`*]*[ \t]*(?:[:—–]|-[ \t])?")

SOURCE_TEMPLATES = ("prd", "prd-epic", "prd-program", "srs")
# tickets.py SPEC_SECTIONS (line 86), then the sections of `_container_invariants` (line 2169).
SOURCE_SECTIONS = ("Requirements", "Capabilities", "Capabilities Matrix", "Invariants", "Constraints")
# Sections where tickets.py also accepts a legacy `C<n>` id.
CONSTRAINT_SECTIONS = ("Invariants", "Constraints")
# Capability sections: a table row's clause text is its second cell (the capability) only, and
# the same id with other text further up the tree is not a conflict (the nearest source wins).
# Their other columns differ by template (initiative-template.md lines 39-41 vs
# template-prd.md line 54), so whole-row text would conflict on every real tree.
CAPABILITY_SECTIONS = ("Capabilities", "Capabilities Matrix")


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


def _match_id(token: str, allow_constraint: bool) -> str | None:
    """Mirrors tickets.py `_match_declared_id`."""
    m = ID_RE.match(token)
    if m:
        return m.group(0)
    if allow_constraint:
        cm = LEGACY_CONSTRAINT_RE.match(token)
        if cm:
            return cm.group(0)
    return None


def _items(lines: list[tuple[int, str]], allow_constraint: bool = False,
           capability: bool = False) -> list[tuple[int, str, str]]:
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
            item_id = _match_id(first_tok, allow_constraint)
            if item_id:
                head = _clause(first_clean[len(item_id):])
                if capability and len(cells) > 1:
                    text = normalize(cells[1].replace("**", "").replace("`", ""))
                else:
                    text = _clause(" | ".join(([head] if head else []) + cells[1:]))
                out.append((i, item_id, text))
            continue
        # Indented continuations and sub-bullets declare nothing (so SHA-256 is never an id).
        if raw_line.startswith("\t") or (len(raw_line) - len(raw_line.lstrip(" "))) >= 2:
            continue
        cleaned = re.sub(r"^(?:[-*+]|\d+[.)])[ \t]+", "", s)
        no_wrap = re.sub(r"^[`*]+", "", cleaned)
        item_id = _match_id(no_wrap, allow_constraint)
        if item_id and DECL_SEP_RE.match(no_wrap[len(item_id):]):
            out.append((i, item_id, _clause(no_wrap[len(item_id):])))
    return out


def body_of(text: str) -> str:
    """Mirrors tickets.py `body_of` (lines 143-148) over frontmatter.py `split` (lines 15-24): the
    text after the closing `---` fence, with no YAML parsing; the whole text when there is no
    frontmatter or it is not terminated."""
    text = text.replace("\r\n", "\n").removeprefix("\ufeff")
    opening = _FM_FENCE_RE.match(text)
    if opening is None:
        return text
    closing = _FM_FENCE_RE.search(text, opening.end())
    if closing is None:
        return text
    return text[closing.end():]


def _declared(markdown: str) -> list[tuple[str, str, str]]:
    """(id, clause text, section) declared in SOURCE_SECTIONS, in document order."""
    body = COMMENT_RE.sub("", body_of(markdown))
    lines = _fence_filter(body.split("\n"))
    found: list[tuple[int, str, str, str]] = []
    for sec in SOURCE_SECTIONS:
        items = _items(_section_lines(lines, sec), allow_constraint=sec in CONSTRAINT_SECTIONS,
                       capability=sec in CAPABILITY_SECTIONS)
        found.extend((i, item_id, text, sec) for i, item_id, text in items)
    return [(item_id, text, sec) for _, item_id, text, sec in sorted(found, key=lambda t: t[0])]


def declared_items(markdown: str) -> list[tuple[str, str]]:
    """(id, clause text) declared in SOURCE_SECTIONS, in document order."""
    return [(item_id, text) for item_id, text, _ in _declared(markdown)]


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


def _read(path: Path) -> str:
    # utf-8-sig like tickets.py `read_text` (line 189).
    return path.read_text(encoding="utf-8-sig")


def _template(path: Path) -> str | None:
    """Frontmatter `template`; None when the frontmatter is missing or not valid YAML."""
    try:
        meta, _ = fm.split(_read(path).replace("\r\n", "\n"))
    except ValueError:
        return None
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
    """One Declared per id, from its first occurrence (nearest source, then document order).

    Identical text is one item. A later occurrence with other text is a conflict line
    `{id}: {first path} | {path}` (the same path twice within one file) when both occurrences
    are in Requirements, Invariants or Constraints; when either is in a capability section the
    first occurrence wins silently. Strict occurrences are compared with the first strict one, so
    a nearer capability row never hides a disagreement between two strict declarations."""
    first: dict[str, Declared] = {}
    first_strict: dict[str, Declared] = {}
    conflicts: dict[str, list[str]] = {}
    for src in discover_sources(repo, container):
        where = paths.rel(repo, src)
        for item_id, text, sec in _declared(_read(src)):
            here = Declared(item_id, text, where)
            first.setdefault(item_id, here)
            if sec in CAPABILITY_SECTIONS:
                continue
            seen = first_strict.setdefault(item_id, here)
            if seen is not here and seen.text != text:
                line = f"{item_id}: {seen.path} | {where}"
                if line not in conflicts.setdefault(item_id, []):
                    conflicts[item_id].append(line)
    items = [d for i, d in first.items() if i not in conflicts]
    return items, [line for lines in conflicts.values() for line in lines]
