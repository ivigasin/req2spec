"""Check 5: state machines and Alloy model parity (design spec 8.5, 8.6, 13). Static: no tool runs."""
from __future__ import annotations

import re
from pathlib import Path

from .. import documents, paths, registry
from ..hashing import is_litter
from . import CheckResult

HEADER = ("From", "Command/Event", "Guard", "To")
_ID = r"[A-Za-z_][\w$']*"
_START = r"(?:^|[};])\s*"  # a statement starts at the file start or after `}` or `;`
_LABEL = rf"(?:{_ID}\s*:\s*)?"
_ASSERT_RE = re.compile(rf"{_START}assert\s+({_ID})", re.M)
_CHECK_RE = re.compile(rf"{_START}{_LABEL}check\s+({_ID})", re.M)
_RUN_RE = re.compile(rf"{_START}{_LABEL}run\s+({_ID})", re.M)
_COMMENT_RE = re.compile(r"/\*.*?\*/|//[^\n]*|--[^\n]*", re.S)


def strip_comments(text: str) -> str:
    return _COMMENT_RE.sub(lambda m: "\n" * m.group(0).count("\n"), text)


def model_files(task_dir: Path) -> list[Path]:
    return sorted((task_dir / "model").glob("*.als"))


def _sections(text: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    cur = None
    for line in text.replace("\r\n", "\n").split("\n"):
        m = re.match(r"^##[ \t]+(.+?)[ \t]*$", line)
        if m:
            cur = m.group(1)
            out[cur] = []
        elif cur is not None:
            out[cur].append(line)
    return out


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _table_ok(lines: list[str]) -> bool:
    rows = [ln for ln in lines if ln.strip().startswith("|")]
    if len(rows) < 3 or tuple(_cells(rows[0])) != HEADER:
        return False
    sep = _cells(rows[1])
    if len(sep) != 4 or not all(re.fullmatch(r":?-+:?", c) for c in sep):
        return False
    return any(len(_cells(r)) == 4 and all(_cells(r)) for r in rows[2:])


def _forbidden_ok(lines: list[str]) -> bool:
    for i, ln in enumerate(lines):
        if re.match(r"^[ \t]*Forbidden:[ \t]*$", ln):
            return any(re.match(r"^[-*+][ \t]+\S", x) for x in lines[i + 1:])
    return False


def check5(repo: Path, task_dir: Path) -> CheckResult:
    task = paths.task_name(task_dir.parent)
    errors: list[str] = []

    entities = sorted(documents.parse_glossary(task_dir).lifecycle_entities)
    f = task_dir / "05-automata.md"
    sections = _sections(f.read_text(encoding="utf-8")) if f.is_file() else {}
    for e in entities:
        if e not in sections:
            errors.append(f"S5-NO-AUTOMATON {e}")
            continue
        if not _table_ok(sections[e]):
            errors.append(f"S5-TABLE {e}")
        if not _forbidden_ok(sections[e]):
            errors.append(f"S5-FORBIDDEN {e}")

    model = task_dir / "model"
    if model.is_dir():
        for f in sorted(model.rglob("*")):
            rel = f.relative_to(model).as_posix()
            if f.is_file() and not is_litter(rel) and any(part.startswith(".") for part in rel.split("/")):
                errors.append(f"S5-HIDDEN model/{rel}")

    props = sorted((p for p in registry.load_registry(repo).properties
                    if p.task == task and p.formal_lang == "alloy"), key=lambda p: p.id)
    asserts: dict[str, int] = {}
    checks: set[str] = set()
    runs: set[str] = set()
    for mf in model_files(task_dir):
        text = strip_comments(mf.read_text(encoding="utf-8"))
        for name in _ASSERT_RE.findall(text):
            asserts[name] = asserts.get(name, 0) + 1
        checks.update(_CHECK_RE.findall(text))
        runs.update(_RUN_RE.findall(text))
    known = {registry.alloy_name(p.id) for p in props}
    for p in props:
        n = registry.alloy_name(p.id)
        if n not in asserts:
            errors.append(f"S5-NO-ASSERT {p.id}")
        elif asserts[n] > 1:
            errors.append(f"S5-DUP-ASSERT {p.id}")
        if n not in checks:
            errors.append(f"S5-NO-CHECK {p.id}")
        if f"witness_{n}" not in runs:
            errors.append(f"S5-NO-WITNESS {p.id}")
        neg = task_dir / "model" / "negative" / f"{n}.als"
        if not neg.is_file() or n not in _CHECK_RE.findall(strip_comments(neg.read_text(encoding="utf-8"))):
            errors.append(f"S5-NO-NEGATIVE {p.id}")
    errors += [f"S5-EXTRA-ASSERT {n}" for n in sorted(asserts) if n not in known]

    errors = list(dict.fromkeys(errors))
    return CheckResult(not errors, tuple(errors))
