"""Check 4: footprints, boundary variants and cross-cutting mechanisms (design spec 7, 8.4)."""
from __future__ import annotations

import re
from pathlib import Path

from .. import boundaries, paths, registry
from . import CheckResult


def _doc_errors(task_dir: Path, b: boundaries.Boundaries) -> list[str]:
    f = task_dir / "04-boundaries.md"
    if not f.is_file():
        return ["S4-DOC 04-boundaries.md is missing"]
    sections: dict[str, str] = {}
    cur = None
    for line in f.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n"):
        m = re.match(r"^##[ \t]+(.+?)[ \t]*$", line)
        if m:
            cur = m.group(1)
            sections[cur] = ""
        elif cur is not None:
            sections[cur] += line + "\n"
    errs = [f"S4-DOC missing section '## Variant {v.name}'"
            for v in b.variants if f"Variant {v.name}" not in sections]
    decision = sections.get("Decision")
    if decision is None:
        errs.append("S4-DOC missing section '## Decision'")
    elif b.chosen and not re.search(rf"\bVariant[ \t]+{re.escape(b.chosen)}(?![\w-])", decision):
        errs.append(f"S4-DOC '## Decision' does not name the chosen variant {b.chosen}")
    return errs


def check4(repo: Path, task_dir: Path) -> CheckResult:
    task = paths.task_name(task_dir.parent)
    props = sorted((p for p in registry.load_registry(repo).properties if p.task == task),
                   key=lambda p: p.id)
    errors: list[str] = [f"S4-NO-FOOTPRINT {p.id}" for p in props if not p.footprint]
    try:
        b = boundaries.load_boundaries(task_dir)
    except (ValueError, KeyError, AttributeError, TypeError) as e:
        return CheckResult(False, (*errors, f"S4-VARIANTS boundaries.yaml is malformed: {e}"))
    if not 2 <= len(b.variants) <= 3:
        errors.append(f"S4-VARIANTS expected 2 or 3 variants, found {len(b.variants)}")
    seen: set[str] = set()
    for v in b.variants:
        if not boundaries.NAME_RE.fullmatch(v.name):
            errors.append(f"S4-VARIANTS bad name {v.name!r}")
        elif v.name in seen:
            errors.append(f"S4-VARIANTS duplicate {v.name}")
        seen.add(v.name)
    if any(e.startswith("S4-VARIANTS bad name") or e.startswith("S4-VARIANTS duplicate") for e in errors):
        return CheckResult(False, tuple(errors))

    results: dict[str, boundaries.CrossResult] = {}
    info: list[str] = []
    for v in b.variants:
        try:
            res = boundaries.crosscutting(repo, task, v)
        except boundaries.FactError as e:
            return CheckResult(False, (*errors, f"S4-FACTS {e}"))
        results[v.name] = res
        errors += [f"S4-UNOWNED {v.name} {pid} {item}" for pid, item in sorted(res.unowned)]
        errors += [f"S4-MULTI-OWNED {v.name} {item}" for item in sorted(res.multi_owned)]
        ids = ", ".join(sorted(res.crosscutting)) or "none"
        info.append(f"variant {v.name}: cross-cutting {ids}")

    chosen = next((v for v in b.variants if v.name == b.chosen), None)
    if chosen is None:
        errors.append("S4-NO-CHOICE")
    else:
        cross = results[chosen.name].crosscutting
        for p in props:
            if p.id in cross and p.id not in b.mechanisms:
                errors.append(f"S4-NO-MECHANISM {p.id}")
        for pid, mech in sorted(b.mechanisms.items()):
            if mech not in registry.MECHANISMS:
                errors.append(f"S4-BAD-MECHANISM {pid}")
        for p in props:
            if not p.owner_module or p.owner_module not in chosen.modules:
                errors.append(f"S4-OWNER {p.id}")
            elif p.id not in cross:
                owners = {m for m, items in chosen.modules.items()
                          if any(i in items for i in p.footprint)}
                if owners and owners != {p.owner_module}:
                    errors.append(f"S4-OWNER {p.id}")

    errors += _doc_errors(task_dir, b)
    return CheckResult(not errors, tuple(errors), tuple(info))
