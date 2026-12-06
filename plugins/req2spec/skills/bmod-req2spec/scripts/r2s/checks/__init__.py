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


def _register() -> None:
    from .step0 import check0
    from .step1 import check1
    from .step2 import check2
    from .step3 import check3
    from .step4 import check4
    from .step5 import check5
    from .step6 import check6
    from .step7 import check7
    from .step8 import check8
    CHECKS.update({0: check0, 1: check1, 2: check2, 3: check3, 4: check4, 5: check5,
                   6: check6, 7: check7, 8: check8})


_register()
