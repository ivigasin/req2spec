"""Soufflé wrapper: runs a Datalog program and returns its output relations."""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path

from r2s.errors import ToolError

TIMEOUT_S = 120
_OUTPUT_RE = re.compile(r"^[ \t]*\.output[ \t]+([^\n]*)$", re.M)


def output_relations(program: Path) -> list[str]:
    """Relation names the program declares with `.output` (comma lists and IO options allowed)."""
    text = re.sub(r"//[^\n]*|/\*.*?\*/", "", Path(program).read_text(encoding="utf-8"), flags=re.S)
    names: set[str] = set()
    for m in _OUTPUT_RE.finditer(text):
        rest = re.sub(r"\([^)]*\)", "", m.group(1))
        names.update(n.strip() for n in rest.split(",") if n.strip())
    return sorted(names)


def run_souffle(program: Path, facts_dir: Path) -> dict[str, list[tuple[str, ...]]]:
    exe = os.environ.get("REQ2SPEC_SOUFFLE", "souffle")
    name = Path(program).name
    with tempfile.TemporaryDirectory(prefix="req2spec-souffle-") as tmp:
        cmd = [exe, "-F", str(facts_dir), "-D", tmp, str(program)]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_S)
        except OSError:  # missing, not executable, ENOEXEC
            raise ToolError(f"Soufflé not found or not executable: {exe} (set REQ2SPEC_SOUFFLE)") from None
        except subprocess.TimeoutExpired:
            raise ToolError(f"Soufflé timed out after {TIMEOUT_S}s on {name}") from None
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout).strip().splitlines()
            raise ToolError(f"Soufflé exited {proc.returncode} on {name}: "
                            f"{detail[0] if detail else 'no output'}")
        try:
            out = {
                f.stem: [tuple(line.split("\t")) for line in f.read_text(encoding="utf-8").splitlines()]
                for f in sorted(Path(tmp).glob("*.csv"))
            }
            declared = output_relations(program)
        except (OSError, UnicodeDecodeError) as e:
            raise ToolError(f"Soufflé produced unreadable output: {e}") from None
        # Soufflé writes every .output relation, empty or not: a missing one is a broken run, and
        # reading it as "no rows" would pass the check it feeds.
        missing = [r for r in declared if r not in out]
        if missing:
            raise ToolError(f"Soufflé wrote no output for relation {', '.join(missing)} of {name}")
        return out
