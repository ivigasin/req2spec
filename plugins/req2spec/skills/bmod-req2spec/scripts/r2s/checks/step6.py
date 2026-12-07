"""Check 6: design verification with Alloy and Z3; writes 06-verification.md (design spec 7, 8.6, 13)."""
from __future__ import annotations

from pathlib import Path

from .. import paths, registry
from ..tools.alloy import run_alloy
from ..tools.z3check import scenario_violates
from . import CheckResult
from .step5 import model_files

HEADER = "| Property | Tool | Command | Scope | Result |"


def _scope(text: str) -> str:
    """Alloy's command scope, without the inline `{ ... }` block of a `run`."""
    text = text.strip()
    if text.startswith("{"):
        depth = 0
        for i, ch in enumerate(text):
            depth += (ch == "{") - (ch == "}")
            if depth == 0:
                return text[i + 1:].strip()
    return text


def _cell(s: str) -> str:
    return s.replace("|", "\\|").replace("\n", " ")


def check6(repo: Path, task_dir: Path) -> CheckResult:
    task = paths.task_name(task_dir.parent)
    # a ToolError below must not leave the previous run's log looking current
    (task_dir / "06-verification.md").unlink(missing_ok=True)
    props = sorted((p for p in registry.load_registry(repo).properties if p.task == task),
                   key=lambda p: p.id)
    by_name = {registry.alloy_name(p.id): p for p in props if p.formal_lang == "alloy"}
    rows: list[tuple[str, str, str, str, str, str]] = []  # property, tool, command, model, scope, result
    errors: list[str] = []

    files = [(f, False) for f in model_files(task_dir)]
    files += [(f, True) for f in sorted((task_dir / "model" / "negative").glob("*.als"))]
    for f, negative in files:
        rel = f.relative_to(task_dir).as_posix()
        commands = run_alloy(f)
        if negative:
            p = by_name.get(f.stem)
            if p is None:
                continue  # a negative model of no alloy property of this task: nothing to judge
            own = [c for c in commands if c.kind == "check" and c.name == f.stem]
            if not own:
                errors.append(f"S6-NEGATIVE-PASSES {p.id} (no check {f.stem})")
            for c in own:
                scope = _scope(c.scope)
                result = "counterexample" if c.satisfiable else "no counterexample"
                rows.append((p.id, "Alloy", f"negative: check {c.name}", rel, scope, result))
                if not c.satisfiable:
                    errors.append(f"S6-NEGATIVE-PASSES {p.id}")
            continue
        for c in commands:
            if c.kind == "check":
                prop_name = c.name
                result = "counterexample" if c.satisfiable else "no counterexample"
            else:
                prop_name = c.name[len("witness_"):] if c.name.startswith("witness_") else ""
                result = "satisfiable" if c.satisfiable else "unsatisfiable"
            p = by_name.get(prop_name)
            scope = _scope(c.scope)
            rows.append((p.id if p else "—", "Alloy", f"{c.kind} {c.name}", rel, scope, result))
            if p is None:
                continue
            if c.kind == "check" and c.satisfiable:
                errors.append(f"S6-COUNTEREXAMPLE {p.id} {rel} {scope}")
            elif c.kind == "run" and not c.satisfiable:
                errors.append(f"S6-VACUOUS {p.id}")

    decl_file = paths.registry_dir(repo) / "declarations.smt2"
    declarations = decl_file.read_text(encoding="utf-8") if decl_file.is_file() else ""
    for p in props:
        if p.formal_lang != "z3":
            continue
        ok, reason = scenario_violates(declarations, p.formal or "", p.violating_scenario_smt or "")
        rows.append((p.id, "Z3", "scenario", "", "—", "satisfiable" if ok else "unsatisfiable"))
        if not ok:
            errors.append(f"S6-Z3 {p.id}: {reason}")

    rows.sort(key=lambda r: (r[0], r[1], r[2], r[3]))
    lines = [f"# Verification log: {task}", "", HEADER, "|---|---|---|---|---|"]
    for pid, tool, cmd, model, scope, result in rows:
        command = f"{cmd} ({model})" if model else cmd
        lines.append("| " + " | ".join(_cell(x) for x in (pid, tool, command, scope, result)) + " |")
    (task_dir / "06-verification.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    errors = list(dict.fromkeys(errors))
    return CheckResult(not errors, tuple(errors))
