"""Soufflé wrapper: runs a Datalog program and returns its output relations."""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

from r2s.errors import ToolError

TIMEOUT_S = 120


def run_souffle(program: Path, facts_dir: Path) -> dict[str, list[tuple[str, ...]]]:
    exe = os.environ.get("REQ2SPEC_SOUFFLE", "souffle")
    name = Path(program).name
    with tempfile.TemporaryDirectory(prefix="req2spec-souffle-") as tmp:
        cmd = [exe, "-F", str(facts_dir), "-D", tmp, str(program)]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_S)
        except (FileNotFoundError, PermissionError):
            raise ToolError(f"Soufflé not found or not executable: {exe} (set REQ2SPEC_SOUFFLE)") from None
        except subprocess.TimeoutExpired:
            raise ToolError(f"Soufflé timed out after {TIMEOUT_S}s on {name}") from None
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout).strip().splitlines()
            raise ToolError(f"Soufflé exited {proc.returncode} on {name}: "
                            f"{detail[0] if detail else 'no output'}")
        try:
            return {
                f.stem: [tuple(line.split("\t")) for line in f.read_text().splitlines()]
                for f in sorted(Path(tmp).glob("*.csv"))
            }
        except (OSError, UnicodeDecodeError) as e:
            raise ToolError(f"Soufflé produced unreadable output: {e}") from None
