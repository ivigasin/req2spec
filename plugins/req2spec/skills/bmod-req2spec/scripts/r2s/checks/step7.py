"""Check 7: enforcement and rigor levels of the task's properties (design spec 7)."""
from __future__ import annotations

from pathlib import Path

from .. import paths, registry
from . import CheckResult


def _prop_errors(p: registry.Property) -> list[str]:
    errs: list[str] = []
    if not p.enforced_by:
        errs.append(f"S7-NO-ENFORCEMENT {p.id}")
    elif p.enforced_by not in registry.ENFORCEMENTS:
        errs.append(f"S7-BAD-ENFORCEMENT {p.id}")
    levels = [str(x) for x in (p.levels or [])]
    if not levels:
        errs.append(f"S7-NO-LEVELS {p.id}")
    for lv in levels:
        if lv == "L5":
            errs.append(f"S7-BAD-LEVEL {p.id} L5 L5 is not available in v1")
        elif lv not in registry.LEVELS:
            errs.append(f"S7-BAD-LEVEL {p.id} {lv}")
    if levels:
        if p.irreversible and not {"L2", "L3"} <= set(levels):
            errs.append(f"S7-MIN-LEVEL {p.id} needs L2+L3")
        if p.irreversible and p.concurrent and "L4" not in levels:
            errs.append(f"S7-MIN-LEVEL {p.id} needs L4")
    checks = [str(c) for c in (p.checks or [])]
    if not checks:
        errs.append(f"S7-NO-CHECKS {p.id}")
    for lv in levels:
        if not any(c.startswith(f"{lv}: ") for c in checks):
            errs.append(f"S7-CHECK-LEVEL {p.id} {lv}")
    return errs


def check7(repo: Path, task_dir: Path) -> CheckResult:
    task = paths.task_name(task_dir.parent)
    props = sorted((p for p in registry.load_registry(repo).properties if p.task == task),
                   key=lambda p: p.id)
    errors = [e for p in props for e in _prop_errors(p)]
    return CheckResult(not errors, tuple(errors))
