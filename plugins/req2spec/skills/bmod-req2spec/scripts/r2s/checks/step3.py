"""Check 3: the property registry (design spec 8.6, 9, 16.4)."""
from __future__ import annotations

import re
from pathlib import Path

from .. import documents, paths, registry
from ..tools.z3check import invariants_satisfiable, scenario_violates
from . import CheckResult

_UPSTREAM_ITEM_RE = re.compile(
    r"^- \*\*(?P<id>INV-[0-9]+) — [^*\n]+:\*\* \S.* \(from A-[0-9]{3}(?:, A-[0-9]{3})*\)$")
_LIST_ITEM_RE = re.compile(r"^[-*+][ \t]")


def _upstream(task_dir: Path) -> tuple[set[str], list[str]]:
    """(ids listed in upstream-changes.md, malformed list-item lines)."""
    f = task_dir / "upstream-changes.md"
    if not f.is_file():
        return set(), []
    ids: set[str] = set()
    bad: list[str] = []
    for line in f.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n"):
        m = _UPSTREAM_ITEM_RE.match(line)
        if m:
            ids.add(m.group("id"))
        elif _LIST_ITEM_RE.match(line):
            bad.append(line.strip())
    return ids, bad


def check3(repo: Path, task_dir: Path) -> CheckResult:
    task = paths.task_name(task_dir.parent)
    reg = registry.load_registry(repo)
    errors: list[str] = list(registry.validate_schema(reg))
    requirements = documents.parse_requirements(task_dir)
    _, answers = documents.parse_assumptions(task_dir)
    known = set(requirements) | set(answers)
    props = [p for p in reg.properties if p.task == task]
    non_props = {n.get("id") for n in reg.non_properties if n.get("task") == task}

    sources: set[str] = set()
    for p in props:
        for src in p.sources:
            if src in known:
                sources.add(src)
            else:
                errors.append(f"S3-UNKNOWN-SOURCE {p.id} {src}")
    for rid in [*requirements, *answers]:
        if rid not in sources and rid not in non_props:
            errors.append(f"S3-UNCOVERED {rid}")

    upstream_ids, upstream_bad = _upstream(task_dir)
    errors += [f"S3-UPSTREAM-FORMAT {line}" for line in upstream_bad]

    decl_file = paths.registry_dir(repo) / "declarations.smt2"
    declarations = decl_file.read_text(encoding="utf-8") if decl_file.is_file() else ""

    for p in props:
        if not (p.violating_scenario or "").strip() or (
                p.formal_lang == "z3" and not (p.violating_scenario_smt or "").strip()):
            errors.append(f"S3-NO-SCENARIO {p.id}")
        if p.irreversible and not (p.paraphrase or "").strip():
            errors.append(f"S3-NO-PARAPHRASE {p.id}")
        base = registry.base_id(p.id)
        if base not in requirements:
            hint = " — add it to the PRD, then roll back to step 0" if base in upstream_ids else ""
            errors.append(f"S3-NOT-DECLARED {p.id}{hint}")

    z3_invariants = {f"{p.task}:{p.id}": p.formal for p in reg.properties
                     if p.kind == "invariant" and p.formal_lang == "z3" and (p.formal or "").strip()}
    if z3_invariants:
        ok, core = invariants_satisfiable(declarations, z3_invariants)
        if not ok:
            errors.append(f"S3-UNSAT {','.join(core)}")

    for p in props:
        if p.formal_lang == "z3" and (p.formal or "").strip() and (p.violating_scenario_smt or "").strip():
            ok, reason = scenario_violates(declarations, p.formal, p.violating_scenario_smt)
            if not ok:
                errors.append(f"S3-SCENARIO {p.id}: {reason}")

    errors = list(dict.fromkeys(errors))
    return CheckResult(not errors, tuple(errors))
