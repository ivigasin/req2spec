"""Per-task step state: statuses, ordering rules and invalidation."""
from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from pathlib import Path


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
    Step(3, "properties", ("@registry:3", "upstream-changes.md?"), 1),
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


def can_start(state: TaskState, step_id: int) -> tuple[bool, str]:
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


def refresh(repo: Path, task_dir: Path, state: TaskState) -> list[int]:
    """Recompute stored fingerprints; invalidate from the first mismatch and return those ids."""
    from .hashing import step_fingerprint  # hashing imports Step from here

    for s in STEPS:
        stored = state.steps[s.id].fingerprint
        if stored is not None and step_fingerprint(repo, task_dir, s) != stored:
            invalidate_from(state, s.id)
            return [x.id for x in STEPS if x.id >= s.id]
    return []
