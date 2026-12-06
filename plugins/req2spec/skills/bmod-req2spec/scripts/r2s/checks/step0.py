"""Check 0: 00-requirements.md equals what the BMAD sources declare (design spec 16.3)."""
from __future__ import annotations

from pathlib import Path

from .. import bmad_ids, documents
from . import CheckResult


def check0(repo: Path, task_dir: Path) -> CheckResult:
    container = task_dir.parent
    if not bmad_ids.discover_sources(repo, container):
        return CheckResult(False, ("S0-NO-SOURCES",))
    items, conflicts = bmad_ids.collect(repo, container)
    errors = [f"S0-CONFLICT {line}" for line in conflicts]
    if not items and not conflicts:
        errors.append("S0-EMPTY")
    if errors:
        return CheckResult(False, tuple(errors))
    f = task_dir / "00-requirements.md"
    on_disk = f.read_text(encoding="utf-8").replace("\r\n", "\n") if f.is_file() else None
    if on_disk != documents.render_requirements(repo, task_dir):
        return CheckResult(False, ("S0-STALE 00-requirements.md differs from the sources; run intake",))
    return CheckResult(True, info=(f"{len(items)} requirements",))
