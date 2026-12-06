"""Per-step checks. Tasks 6-11 register one `CheckFn` per step id in CHECKS."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable


@dataclass(frozen=True)
class CheckResult:
    ok: bool
    errors: tuple[str, ...] = ()
    info: tuple[str, ...] = ()


CheckFn = Callable[[Path, Path], CheckResult]  # (repo, task_dir)

CHECKS: dict[int, CheckFn] = {}
