"""Module boundary variants and the cross-cutting computation (design spec 8.4, section 7)."""
from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from pathlib import Path

import yaml

from . import paths, registry
from .tools.souffle import run_souffle

NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
PROGRAM = Path(__file__).parent / "datalog" / "crosscutting.dl"


@dataclass(frozen=True)
class Variant:
    name: str
    modules: dict[str, list[str]]


@dataclass(frozen=True)
class Boundaries:
    variants: tuple[Variant, ...]
    chosen: str | None
    mechanisms: dict[str, str]


@dataclass(frozen=True)
class CrossResult:
    crosscutting: frozenset[str]
    unowned: frozenset[tuple[str, str]]      # (property id, item)
    multi_owned: frozenset[str]


def load_boundaries(task_dir: Path) -> Boundaries:
    f = task_dir / "boundaries.yaml"
    if not f.is_file():
        return Boundaries((), None, {})
    data = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError("boundaries.yaml must be a mapping")
    variants = []
    for raw in data.get("variants") or []:
        mods = {str(m): [str(i) for i in (items or [])]
                for m, items in (raw.get("modules") or {}).items()}
        variants.append(Variant(str(raw["name"]), mods))
    chosen = data.get("chosen")
    mechs = {str(k): str(v) for k, v in (data.get("crosscutting_mechanisms") or {}).items()}
    return Boundaries(tuple(variants), None if chosen is None else str(chosen), mechs)


def write_facts(repo: Path, task: str, variant: Variant) -> Path:
    if not NAME_RE.fullmatch(variant.name):
        raise ValueError(f"bad variant name {variant.name!r}")
    base = (paths.registry_dir(repo) / "facts" / task).resolve()
    d = base / variant.name
    if d.parent != base:
        raise ValueError(f"variant directory escapes {base}: {variant.name!r}")
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    props = sorted((p for p in registry.load_registry(repo).properties if p.task == task),
                   key=lambda p: p.id)
    reads = [f"{p.id}\t{item}\n" for p in props for item in p.footprint]
    owns = [f"{m}\t{item}\n" for m, items in variant.modules.items() for item in items]
    (d / "reads.facts").write_text("".join(reads), encoding="utf-8")
    (d / "owns.facts").write_text("".join(owns), encoding="utf-8")
    return d


def crosscutting(repo: Path, task: str, variant: Variant) -> CrossResult:
    out = run_souffle(PROGRAM, write_facts(repo, task, variant))
    return CrossResult(
        frozenset(r[0] for r in out.get("crosscutting", [])),
        frozenset((r[0], r[1]) for r in out.get("unowned", [])),
        frozenset(r[0] for r in out.get("multi_owned", [])),
    )
