"""The property registry (design spec sections 9 and 16.4)."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

import yaml

from r2s.paths import registry_dir

# Copied verbatim from BMAD skills/method/bmod-method/scripts/tickets.py,
# tag v7.2.0, lines 87-89 (DECLARED_ID_RE). Task 6 moves it to bmad_ids.py.
DECLARED_ID_RE = re.compile(
    r"^(?=[A-Z0-9.-]*[0-9])(?:[A-Z][A-Z0-9]{0,5}(?:-[A-Z0-9]+)+|R[0-9]+[A-Za-z]?|(?!E2E\b)E[0-9]+[A-Za-z]?)(?:\.[0-9]+)?(?![0-9A-Za-z_-]|\.[0-9A-Za-z])"
)

KINDS = ("invariant", "ordering", "obligation")
FORMAL_LANGS = ("alloy", "z3")
ENFORCEMENTS = ("type", "storage_constraint", "transition",
                "pre_action_check", "journal_observer", "reconciliation")
LEVELS = ("L1", "L2", "L3", "L4")
MECHANISMS = ("shared_transaction", "saga", "reconciliation")
FIELDS_BY_STEP = {
    3: ("id", "statement", "kind", "formal", "formal_lang", "sources", "irreversible",
        "concurrent", "paraphrase", "violating_scenario", "violating_scenario_smt"),
    4: ("id", "footprint", "owner_module"),
    7: ("id", "enforced_by", "levels", "checks"),
}


def is_property_id(s: str) -> bool:
    m = DECLARED_ID_RE.match(s)
    return bool(m) and m.end() == len(s)


@dataclass
class Property:
    id: str
    task: str = ""
    statement: str = ""
    kind: str = ""
    formal: str = ""
    formal_lang: str = ""
    sources: list = field(default_factory=list)
    irreversible: bool = False
    concurrent: bool = False
    paraphrase: str | None = None
    violating_scenario: str | None = None
    violating_scenario_smt: str | None = None
    footprint: list = field(default_factory=list)
    owner_module: str | None = None
    enforced_by: str | None = None
    levels: list = field(default_factory=list)
    checks: list = field(default_factory=list)
    status: str = "draft"


@dataclass
class Registry:
    properties: list[Property] = field(default_factory=list)
    non_properties: list[dict] = field(default_factory=list)


_PROP_KEYS = tuple(f.name for f in fields(Property))


def _file(repo: Path) -> Path:
    return registry_dir(repo) / "properties.yaml"


def load_registry(repo: Path) -> Registry:
    f = _file(repo)
    if not f.is_file():
        return Registry()
    data = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
    props = [Property(**{k: v for k, v in raw.items() if k in _PROP_KEYS})
             for raw in data.get("properties") or []]
    return Registry(props, [dict(x) for x in data.get("non_properties") or []])


def save_registry(repo: Path, reg: Registry) -> None:
    props = sorted(reg.properties, key=lambda p: (p.task, p.id))
    nps = sorted(reg.non_properties, key=lambda n: (n.get("task", ""), n.get("id", "")))
    data = {
        "properties": [asdict(p) for p in props],
        "non_properties": [{k: n[k] for k in ("id", "task", "reason") if k in n} for n in nps],
    }
    f = _file(repo)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")


def validate_schema(reg: Registry) -> list[str]:
    errs: list[str] = []
    seen: set[tuple[str, str]] = set()
    for p in reg.properties:
        if not is_property_id(p.id):
            errs.append(f"REG-BAD-ID {p.id}")
        if not p.task:
            errs.append(f"REG-NO-TASK {p.id}")
        key = (p.task, p.id)
        if key in seen:
            errs.append(f"REG-DUP-ID {p.task} {p.id}")
        seen.add(key)
        if p.kind not in KINDS:
            errs.append(f"REG-KIND {p.id}")
        if p.formal_lang not in FORMAL_LANGS:
            errs.append(f"REG-LANG {p.id}")
        if not p.sources:
            errs.append(f"REG-NO-SOURCE {p.id}")
        if not (p.statement or "").strip():
            errs.append(f"REG-NO-STATEMENT {p.id}")
    return errs


def projection(reg: Registry, task: str, step_id: int) -> bytes:
    keys = FIELDS_BY_STEP[step_id]
    props = sorted((p for p in reg.properties if p.task == task), key=lambda p: p.id)
    out: dict = {"properties": [{k: getattr(p, k) for k in keys} for p in props]}
    if step_id == 3:
        out["non_properties"] = sorted(
            (n for n in reg.non_properties if n.get("task") == task), key=lambda n: n["id"])
    return json.dumps(out, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def base_id(prop_id: str) -> str:
    return re.sub(r"\.[0-9]+$", "", prop_id)


def alloy_name(prop_id: str) -> str:
    return prop_id.replace("-", "_").replace(".", "_")
