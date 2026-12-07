"""Per-task step state: statuses, ordering rules and invalidation."""
from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Callable


class Status(str, Enum):
    NOT_STARTED = "not_started"
    DRAFT = "draft"
    VERIFIED = "verified"
    APPROVED = "approved"


@dataclass(frozen=True)
class Step:
    id: int
    name: str
    outputs: tuple[str, ...]
    gate_after: int | None


STEPS: tuple[Step, ...] = (
    Step(0, "intake", ("00-requirements.md", "@sources"), None),
    Step(1, "glossary", ("01-glossary.md",), None),
    Step(2, "gaps", ("02-assumptions.md",), None),
    Step(3, "properties", ("@registry:3", "@declarations", "upstream-changes.md?"), 1),
    Step(4, "boundaries", ("04-boundaries.md", "boundaries.yaml", "@registry:4"), 2),
    Step(5, "automata", ("05-automata.md", "model/"), None),
    Step(6, "verification", ("06-verification.md",), None),
    Step(7, "enforcement", ("@registry:7",), None),
    Step(8, "assembly", ("spec-parts/01-scope.md", "@spec"), 3),
)


@dataclass
class StepState:
    status: Status = Status.NOT_STARTED
    fingerprint: str | None = None


@dataclass
class TaskState:
    task: str
    container: str  # project-root-relative
    steps: dict[int, StepState]


def new_state(task: str, container: str) -> TaskState:
    return TaskState(task, container, {s.id: StepState() for s in STEPS})


def _file(task_dir: Path) -> Path:
    return task_dir / "state.json"


def load_state(task_dir: Path) -> TaskState:
    data = json.loads(_file(task_dir).read_text(encoding="utf-8"))
    steps = {int(k): StepState(Status(v["status"]), v["fingerprint"])
             for k, v in data["steps"].items()}
    return TaskState(data["task"], data["container"], steps)


def save_state(task_dir: Path, state: TaskState) -> None:
    data = {
        "task": state.task,
        "container": state.container,
        "steps": {str(i): {"status": s.status.value, "fingerprint": s.fingerprint}
                  for i, s in sorted(state.steps.items())},
    }
    _file(task_dir).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def can_start(state: TaskState, step_id: int,
              gate_problem: Callable[[int], str | None] | None = None) -> tuple[bool, str]:
    """Rule 1 of design spec section 10. With `gate_problem` (gate -> why it is not approved for
    the files as they are now, or None), every gate before `step_id` is checked again: an
    `approved` in state.json alone never opens a gate."""
    if step_id not in {s.id for s in STEPS}:
        return False, f"unknown step {step_id}"
    if step_id == 0:
        return True, ""
    prev = STEPS[step_id - 1]
    status = state.steps[prev.id].status
    if status not in (Status.VERIFIED, Status.APPROVED):
        return False, f"step {prev.id} is {status.value}"
    if prev.gate_after is not None and status is not Status.APPROVED:
        return False, f"gate {prev.gate_after} not approved"
    if gate_problem is not None:
        for s in STEPS[:step_id]:
            if s.gate_after is None:
                continue
            if state.steps[s.id].status is not Status.APPROVED:
                return False, f"gate {s.gate_after} not approved"
            why = gate_problem(s.gate_after)
            if why:
                return False, f"gate {s.gate_after} not approved: {why}"
    return True, ""


def invalidate_from(state: TaskState, step_id: int) -> None:
    for s in STEPS:
        if s.id < step_id:
            continue
        ss = state.steps[s.id]
        ss.fingerprint = None
        if s.id == step_id:
            if ss.status is not Status.NOT_STARTED:
                ss.status = Status.DRAFT
        else:
            ss.status = Status.NOT_STARTED


def _first_stale(repo: Path, task_dir: Path, state: TaskState) -> tuple[Step, str | None] | None:
    """The first step whose stored fingerprint no longer matches, with its current fingerprint."""
    from .hashing import step_fingerprint  # hashing imports Step from here

    for s in STEPS:
        stored = state.steps[s.id].fingerprint
        if stored is not None:
            now = step_fingerprint(repo, task_dir, s)
            if now != stored:
                return s, now
    return None


def refresh(repo: Path, task_dir: Path, state: TaskState) -> list[int]:
    """Recompute stored fingerprints; invalidate from the first mismatch and return those ids.

    Writes nothing: `trace` runs it on a copy. The gatekeeper uses `refresh_logged`."""
    hit = _first_stale(repo, task_dir, state)
    if hit is None:
        return []
    invalidate_from(state, hit[0].id)
    return [x.id for x in STEPS if x.id >= hit[0].id]


def refresh_logged(repo: Path, task_dir: Path, state: TaskState) -> list[int]:
    """`refresh`, plus a journal line when it invalidates (design spec section 10, rule 6)."""
    from . import journal

    hit = _first_stale(repo, task_dir, state)
    if hit is None:
        return []
    step, now = hit
    old = state.steps[step.id].fingerprint
    invalidate_from(state, step.id)
    ids = [x.id for x in STEPS if x.id >= step.id]
    reason = (f"step {step.id} outputs changed" if now is not None
              else f"step {step.id} outputs are missing")
    journal.append(task_dir, "gatekeeper", "invalidate", step=step.id, fingerprint=now,
                   steps=ids, reason=reason, previous=old)
    return ids
