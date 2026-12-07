"""Append-only journal: one JSON object per line."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


def _file(task_dir: Path) -> Path:
    return task_dir / "journal.log"


def append(task_dir: Path, actor: str, action: str, step: int | None = None,
           gate: int | None = None, fingerprint: str | None = None, **extra) -> None:
    """`extra` adds keys after the fixed ones (`steps`, `reason`, `error`, ...)."""
    entry = {"ts": datetime.now(timezone.utc).isoformat(), "actor": actor, "action": action,
             "step": step, "gate": gate, "fingerprint": fingerprint, **extra}
    with _file(task_dir).open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def read(task_dir: Path) -> list[dict]:
    f = _file(task_dir)
    if not f.is_file():
        return []
    return [json.loads(line) for line in f.read_text(encoding="utf-8").splitlines() if line.strip()]
