"""Check 8: the specification file is current, complete and traced (design spec 8.7, 16.5)."""
from __future__ import annotations

from pathlib import Path

from .. import assemble, boundaries, fm, paths, registry
from ..tools.souffle import run_souffle
from . import CheckResult

PROGRAM = Path(__file__).resolve().parent.parent / "datalog" / "traceability.dl"
APPENDIX_A = "## Appendix A. Traceability"


def _heading_errors(body: str) -> list[str]:
    lines = body.split("\n")
    errs: list[str] = []
    last = -1
    for h in assemble.SPEC_HEADINGS:
        idx = next((i for i, l in enumerate(lines) if l.rstrip() == h), None)
        if idx is None:
            errs.append(f"S8-HEADINGS {h}")
        elif idx < last:
            errs.append(f"S8-HEADINGS {h} is out of order")
        else:
            last = idx
    return errs


def check8(repo: Path, task_dir: Path) -> CheckResult:
    task = paths.task_name(task_dir.parent)
    try:
        expected = assemble.render(repo, task_dir)
    except assemble.MissingPart as e:
        return CheckResult(False, (str(e),))
    except boundaries.FactError as e:
        return CheckResult(False, (f"S8-FACTS {e}",))
    errors: list[str] = []
    props = sorted((p for p in registry.load_registry(repo).properties if p.task == task),
                   key=lambda p: p.id)

    f = paths.spec_path(task_dir)
    if not f.is_file():
        errors.append(f"S8-STALE {paths.rel(repo, f)} is missing; run assemble")
    else:
        try:
            meta, body = fm.split(f.read_text(encoding="utf-8").replace("\r\n", "\n"))
        except ValueError:
            errors.append("S8-STALE bad frontmatter")
        else:
            if body != expected:
                errors.append("S8-STALE the body differs from the generated text; run assemble")
            elif list(meta.get("sources") or []) != assemble.requirement_sources(task_dir):
                errors.append("S8-STALE the frontmatter sources differ from 00-requirements.md")
            errors += _heading_errors(body)
            main = body.split(APPENDIX_A)[0]
            errors += [f"S8-FORMULA-IN-MAIN {p.id}" for p in props if p.formal and p.formal in main]

    try:
        facts = assemble.write_trace_facts(repo, task_dir)
    except boundaries.FactError as e:
        return CheckResult(False, (*errors, f"S8-FACTS {e}"))
    out = run_souffle(PROGRAM, facts)
    for rel, code in (("untraced_source", "S8-UNTRACED"), ("unowned_property", "S8-UNOWNED"),
                      ("unenforced_property", "S8-UNENFORCED")):
        errors += [f"{code} {r[0]}" for r in sorted(out.get(rel, []))]
    return CheckResult(not errors, tuple(errors))
