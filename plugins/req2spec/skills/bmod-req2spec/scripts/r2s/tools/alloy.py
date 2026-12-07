"""Headless Alloy 6 wrapper: runs every command of a model via `alloy exec`."""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from r2s.errors import ToolError

TIMEOUT_S = 120
JAVA = "java"


@dataclass(frozen=True)
class AlloyCommand:
    name: str
    kind: Literal["check", "run"]
    satisfiable: bool  # check: True means a counterexample exists
    scope: str  # scope text as written in the command


def _jar() -> Path:
    env = os.environ.get("REQ2SPEC_ALLOY_JAR")
    if env:
        return Path(env)
    # installed layout: {project-root}/_bmad/req2spec/scripts/r2s/tools/alloy.py
    return Path(__file__).resolve().parents[3] / "vendor" / "alloy.jar"


def _scope(source: str, name: str) -> str:
    rest = re.sub(r"^(check|run)\s+", "", source.strip())
    if rest.startswith("{"):
        depth = 0
        for i, ch in enumerate(rest):
            depth += (ch == "{") - (ch == "}")
            if depth == 0:
                return rest[i + 1:].strip()
        raise ValueError(f"unbalanced braces in command source {source!r}")
    if rest.startswith(name):
        return rest[len(name):].strip()
    return rest.split(None, 1)[1].strip() if " " in rest else ""


def run_alloy(model: Path) -> list[AlloyCommand]:
    jar = _jar()
    if not jar.is_file():
        raise ToolError(f"Alloy jar not found: {jar} (set REQ2SPEC_ALLOY_JAR)")
    model = Path(model).resolve()
    with tempfile.TemporaryDirectory(prefix="req2spec-alloy-") as tmp:
        out = Path(tmp) / "out"
        cmd = [JAVA, "-jar", str(jar), "exec", "-q", "-f", "-c", "*", "-o", str(out), str(model)]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_S, cwd=tmp)
        except FileNotFoundError:
            raise ToolError("Alloy needs Java on PATH (`java` not found)") from None
        except OSError as e:  # PermissionError, ENOEXEC, ...
            raise ToolError(f"Alloy: cannot run `{JAVA}`: {e}") from None
        except subprocess.TimeoutExpired:
            raise ToolError(f"Alloy timed out after {TIMEOUT_S}s on {model.name}") from None
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout).strip().splitlines()
            raise ToolError(f"Alloy exited {proc.returncode} on {model.name}: "
                            f"{detail[0] if detail else 'no output'}")
        try:
            commands = json.loads((out / "receipt.json").read_text())["commands"]
            result = []
            for name, c in commands.items():  # JSON object order is file order
                if c["type"] not in ("check", "run"):
                    raise ValueError(f"unknown command type {c['type']!r}")
                result.append(AlloyCommand(name, c["type"], bool(c.get("solution")),
                                           _scope(c["source"], name)))
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            raise ToolError(f"Alloy produced unparsable output for {model.name}: {e}") from None
    if not result:
        raise ToolError(f"Alloy: {model.name} has no commands")
    return result
