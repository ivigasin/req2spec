"""Check 2: the mandatory gap list per glossary command (design spec 8.3)."""
from __future__ import annotations

import re
from pathlib import Path

from .. import documents
from . import CheckResult

_AID_RE = re.compile(r"^A-[0-9]{3}$")
_NA_RE = re.compile(r"^n/a — \S")  # the em-dash form of spec 8.3 only


def check2(repo: Path, task_dir: Path) -> CheckResult:
    glossary = documents.parse_glossary(task_dir)
    commands, answers = documents.parse_assumptions(task_dir)
    errors: list[str] = [f"S2-BAD-LINE {line}" for line in documents.assumption_bad_lines(task_dir)]
    for cmd in glossary.terms["Commands"]:
        keys = commands.get(cmd)
        if keys is None:
            errors.append(f"S2-MISSING-COMMAND {cmd}")
            continue
        for key in documents.GAP_KEYS:
            value = keys.get(key)
            if value is None:
                errors.append(f"S2-MISSING-KEY {cmd}/{key}")
            elif _AID_RE.match(value):
                if value not in answers:
                    errors.append(f"S2-UNDEFINED {value}")
            elif not _NA_RE.match(value):
                errors.append(f"S2-BAD-VALUE {cmd}/{key}")
    for aid, defs in answers.items():
        if len(defs) > 1:
            errors.append(f"S2-DUPLICATE {aid}")
        if any(not d.question or not d.answer for d in defs):
            errors.append(f"S2-EMPTY-ANSWER {aid}")
    return CheckResult(not errors, tuple(dict.fromkeys(errors)))
