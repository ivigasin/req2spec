"""Check 1: the glossary (design spec 8.2)."""
from __future__ import annotations

from pathlib import Path

from .. import documents
from . import CheckResult


def check1(repo: Path, task_dir: Path) -> CheckResult:
    if not (task_dir / "01-glossary.md").is_file():
        return CheckResult(False, ("S1-SECTIONS 01-glossary.md not found",))
    reqs = documents.parse_requirements(task_dir)
    g = documents.parse_glossary(task_dir)
    errors: list[str] = []
    if g.sections_in_order != documents.GLOSSARY_SECTIONS:
        errors.append("S1-SECTIONS expected " + ", ".join(documents.GLOSSARY_SECTIONS))
    errors.extend(f"S1-BAD-LINE {line}" for line in g.bad_lines)
    linked: set[str] = set(g.not_domain)
    for section, terms in g.terms.items():
        for term, refs in terms.items():
            if not refs:
                errors.append(f"S1-NO-REF {term}")
            for ref in refs:
                if ref not in reqs:
                    errors.append(f"S1-UNKNOWN-REF {term} {ref}")
            linked.update(refs)
    for rid in g.not_domain:
        if rid not in reqs:
            errors.append(f"S1-UNKNOWN-REF (not-domain) {rid}")
    errors.extend(f"S1-UNLINKED {rid}" for rid in reqs if rid not in linked)
    commands = g.terms["Commands"]
    errors.extend(f"S1-IRREVERSIBLE-NOT-COMMAND {t}"
                  for t in g.terms["Irreversible actions"] if t not in commands)
    return CheckResult(not errors, tuple(errors))
