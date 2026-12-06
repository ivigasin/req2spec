"""Task documents of steps 0-2: 00-requirements.md, 01-glossary.md, 02-assumptions.md
(design spec 8.2, 8.3, 16.3)."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from . import bmad_ids, fm, paths
from .bmad_ids import normalize

__all__ = ["GAP_KEYS", "GLOSSARY_SECTIONS", "Glossary", "Assumption", "normalize",
           "render_requirements", "parse_requirements", "parse_glossary", "parse_assumptions",
           "assumption_bad_lines"]

GAP_KEYS = ("repeat", "cancel", "concurrent", "failure", "bounds",
            "permission", "deadline", "irreversible")
GLOSSARY_SECTIONS = ("Events", "Commands", "Entities", "Actors", "Values",
                     "Irreversible actions", "Not domain statements")
TERM_SECTIONS = GLOSSARY_SECTIONS[:6]

_HEADING_RE = re.compile(r"^##[ \t]+(.+?)[ \t]*$")
_REQ_RE = re.compile(r"^- \*\*(?P<id>[^*]+)\*\*: ?(?P<text>.*)$")
_TERM_RE = re.compile(
    r"^- \*\*(?P<term>[^*]+?)\*\*(?P<life>[ \t]*\[lifecycle\])?[ \t]*(?:\((?P<refs>[^)]*)\))?[ \t]*:")
_NOT_DOMAIN_RE = re.compile(r"^- (?P<id>[^\s:]+)[ \t]*:[ \t]*(?P<reason>.*)$")
_KEY_RE = re.compile(r"^- (?P<key>[A-Za-z_-]+)[ \t]*:[ \t]*(?P<value>.*)$")
_ANSWER_RE = re.compile(r"^- \*\*(?P<id>A-[0-9]{3})\*\*[ \t]*(?:\[(?P<tag>[^\]]*)\])?[ \t]*:?[ \t]*(?P<rest>.*)$")
_LIST_ITEM_RE = re.compile(r"^[-*+][ \t]")  # any list item; only `- ` forms parse
_QA_RE = re.compile(r"^Q:[ \t]*(?P<q>.*?)[ \t]*[—–][ \t]*A:[ \t]*(?P<a>.*)$")


@dataclass(frozen=True)
class Glossary:
    terms: dict[str, dict[str, list[str]]]   # section -> term -> requirement ids (first six sections)
    lifecycle_entities: frozenset[str]
    not_domain: dict[str, str]               # requirement id -> reason
    sections_in_order: tuple[str, ...]
    bad_lines: tuple[str, ...] = ()          # list-item lines in term sections that are not term lines


@dataclass(frozen=True)
class Assumption:
    id: str
    tag: str
    question: str
    answer: str


def _read(f: Path) -> str | None:
    return f.read_text(encoding="utf-8").replace("\r\n", "\n") if f.is_file() else None


def _sections(text: str) -> list[tuple[str, list[str]]]:
    """(`## ` heading, its lines) in document order; text before the first heading is dropped."""
    out: list[tuple[str, list[str]]] = []
    for line in text.split("\n"):
        m = _HEADING_RE.match(line)
        if m:
            out.append((m.group(1), []))
        elif out:
            out[-1][1].append(line)
    return out


# --- 00-requirements.md ----------------------------------------------------

def render_requirements(repo: Path, task_dir: Path) -> str:
    """Full text of 00-requirements.md, generated from the BMAD sources."""
    container = task_dir.parent
    task = paths.task_name(container)
    items, _ = bmad_ids.collect(repo, container)
    sources = bmad_ids.discover_sources(repo, container)
    meta = {"task": task, "container": paths.rel(repo, container),
            "sources": [paths.rel(repo, p) for p in sources],
            "source_sha256": {paths.rel(repo, p): hashlib.sha256(p.read_bytes()).hexdigest()
                              for p in sources}}
    lines = [f"# Requirements: {task}", ""] + [f"- **{d.id}**: {d.text}" for d in items]
    return fm.join(meta, "\n".join(lines) + "\n")


def parse_requirements(task_dir: Path) -> dict[str, str]:
    text = _read(task_dir / "00-requirements.md")
    if text is None:
        return {}
    _, body = fm.split(text)
    out: dict[str, str] = {}
    for line in body.split("\n"):
        m = _REQ_RE.match(line)
        if m:
            out.setdefault(m.group("id"), normalize(m.group("text")))
    return out


# --- 01-glossary.md --------------------------------------------------------

def parse_glossary(task_dir: Path) -> Glossary:
    text = _read(task_dir / "01-glossary.md") or ""
    sections = _sections(text)
    terms: dict[str, dict[str, list[str]]] = {s: {} for s in TERM_SECTIONS}
    lifecycle: set[str] = set()
    not_domain: dict[str, str] = {}
    bad: list[str] = []
    for name, lines in sections:
        for line in lines:
            if name in TERM_SECTIONS:
                m = _TERM_RE.match(line)
                if not m:
                    if _LIST_ITEM_RE.match(line):
                        bad.append(line.strip())
                    continue
                term = m.group("term").strip()
                refs = [r.strip() for r in (m.group("refs") or "").split(",") if r.strip()]
                terms[name].setdefault(term, []).extend(refs)
                if name == "Entities" and m.group("life"):
                    lifecycle.add(term)
            elif name == "Not domain statements":
                m = _NOT_DOMAIN_RE.match(line)
                if m:
                    not_domain[m.group("id").strip("*`")] = normalize(m.group("reason"))
    return Glossary(terms, frozenset(lifecycle), not_domain, tuple(n for n, _ in sections), tuple(bad))


def parse_glossary_definitions(task_dir: Path) -> dict[str, list[tuple[str, str]]]:
    """Term sections -> (term, definition) in file order; a definition is the text after the colon."""
    text = _read(task_dir / "01-glossary.md") or ""
    out: dict[str, list[tuple[str, str]]] = {s: [] for s in TERM_SECTIONS}
    for name, lines in _sections(text):
        if name not in TERM_SECTIONS:
            continue
        for line in lines:
            m = _TERM_RE.match(line)
            if m:
                out[name].append((m.group("term").strip(), normalize(line[m.end():])))
    return out


# --- 02-assumptions.md -----------------------------------------------------

def parse_assumptions(task_dir: Path) -> tuple[dict[str, dict[str, str]], dict[str, list[Assumption]]]:
    """(command -> key -> raw value, A-id -> every definition under `## Answers`)."""
    commands, answers, _ = _parse_assumptions(task_dir)
    return commands, answers


def assumption_bad_lines(task_dir: Path) -> list[str]:
    """List-item lines (`-`, `*`, `+`) in 02-assumptions.md that are neither a `- key: value` line
    of a command section nor a `- **A-NNN**` line under `## Answers`."""
    return _parse_assumptions(task_dir)[2]


def _parse_assumptions(task_dir: Path):
    text = _read(task_dir / "02-assumptions.md") or ""
    commands: dict[str, dict[str, str]] = {}
    answers: dict[str, list[Assumption]] = {}
    bad: list[str] = []
    for name, lines in _sections(text):
        if name == "Answers":
            for line in lines:
                m = _ANSWER_RE.match(line)
                if not m:
                    if _LIST_ITEM_RE.match(line):
                        bad.append(line.strip())
                    continue
                qa = _QA_RE.match(m.group("rest").strip())
                q, a = (normalize(qa.group("q")), normalize(qa.group("a"))) if qa else ("", "")
                answers.setdefault(m.group("id"), []).append(
                    Assumption(m.group("id"), (m.group("tag") or "").strip(), q, a))
            continue
        keys = commands.setdefault(name, {})
        for line in lines:
            m = _KEY_RE.match(line)
            if m:
                keys.setdefault(m.group("key"), normalize(m.group("value")))
            elif _LIST_ITEM_RE.match(line):
                bad.append(line.strip())
    return commands, answers, bad
