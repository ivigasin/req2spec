"""Step fingerprints: SHA-256 over the step's output files and projections."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from . import bmad_ids, fm, paths, registry
from .state import Step

SPEC_VOLATILE_KEYS = ("status", "updated")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _spec_bytes(task_dir: Path) -> bytes | None:
    f = paths.spec_path(task_dir)
    if not f.is_file():
        return None
    try:
        meta, body = fm.split(f.read_text(encoding="utf-8"))
    except ValueError:
        return f.read_bytes()  # unparsable frontmatter: hash the raw file; check 8 reports it
    meta = {k: v for k, v in meta.items() if k not in SPEC_VOLATILE_KEYS}
    return fm.join(meta, body).encode("utf-8")


# editor and OS litter under model/ (.DS_Store, vim swap, emacs backup and lock files). Nothing else
# is skipped: a hidden `.x.als` is still hashed (check 5 rejects it with S5-HIDDEN).
_JUNK_RE = re.compile(r"(^|/)\.DS_Store$|\.sw[a-p]$|~$|(^|/)#[^/]*#$")


def is_litter(rel: str) -> bool:
    return not rel.endswith(".als") and bool(_JUNK_RE.search(rel))


def _sources(repo: Path, task_dir: Path, recorded: list) -> list[str]:
    """The sources 00-requirements.md lists, plus any the BMAD tree declares now (a new PRD)."""
    try:
        found = [paths.rel(repo, p) for p in bmad_ids.discover_sources(repo, task_dir.parent)]
    except OSError:
        found = []
    return sorted({*map(str, recorded), *found})


def step_fingerprint(repo: Path, task_dir: Path, step: Step) -> str | None:
    pairs: list[tuple[str, str]] = []
    for out in step.outputs:
        if out == "@sources":
            req = task_dir / "00-requirements.md"
            if not req.is_file():
                return None
            meta, _ = fm.split(req.read_text(encoding="utf-8"))
            for src in _sources(repo, task_dir, meta.get("sources") or []):
                f = repo / src
                pairs.append((f"@sources:{src}", _sha(f.read_bytes()) if f.is_file() else "missing"))
        elif out.startswith("@registry:"):
            reg = registry.load_registry(repo)
            task = paths.task_name(task_dir.parent)
            pairs.append((out, _sha(registry.projection(reg, task, int(out.split(":")[1])))))
        elif out == "@declarations":
            f = paths.registry_dir(repo) / "declarations.smt2"
            pairs.append((out, _sha(f.read_bytes()) if f.is_file() else "absent"))
        elif out == "@spec":
            data = _spec_bytes(task_dir)
            if data is None:
                return None
            pairs.append((out, _sha(data)))
        elif out.endswith("/"):
            d = task_dir / out
            files = sorted(p for p in d.rglob("*")
                           if p.is_file() and not is_litter(p.relative_to(d).as_posix())
                           ) if d.is_dir() else []
            if not files:
                return None
            pairs.extend((paths.rel(task_dir, p), _sha(p.read_bytes())) for p in files)
        elif out.endswith("?"):
            f = task_dir / out[:-1]
            pairs.append((out[:-1], _sha(f.read_bytes()) if f.is_file() else "absent"))
        else:
            f = task_dir / out
            if not f.is_file():
                return None
            pairs.append((out, _sha(f.read_bytes())))
    # JSON, not "name<TAB>hash" lines: names under model/ are the agent's and may hold tabs/newlines
    return _sha(json.dumps(sorted(pairs), ensure_ascii=True).encode("utf-8"))
