"""Architect gates: the summary, and approval recorded the BMAD way (spec 2026-12-07).

An approval is the gate digest in `.gate-<G>.snapshot.json` with the step `approved` in state.json.
It holds while the digest equals the current files' digest; nothing here is signed."""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from datetime import date
from pathlib import Path

import yaml

from . import documents, fm, journal, paths, registry, state as st
from .errors import GateError, ToolError
from .hashing import step_fingerprint

GATES: dict[int, int] = {1: 3, 2: 4, 3: 8}
FALLBACK_APPROVER = "architect"


def gate_digest(repo: Path, task_dir: Path, gate: int) -> str:
    lines = []
    for step in st.STEPS[:GATES[gate] + 1]:
        fp = step_fingerprint(repo, task_dir, step)
        if fp is None:
            raise GateError(f"step {step.id} has no outputs")
        lines.append(f"{step.id}\t{fp}")
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


# --- summary ---------------------------------------------------------------

def _assumption_ids(task_dir: Path) -> list[str]:
    """A-ids defined under `## Answers` in 02-assumptions.md."""
    return sorted(documents.parse_assumptions(task_dir)[1])


def _step3_properties(repo: Path, task: str) -> list[dict]:
    reg = registry.load_registry(repo)
    return json.loads(registry.projection(reg, task, 3))["properties"]


def _snapshot_file(task_dir: Path, gate: int) -> Path:
    return task_dir / f".gate-{gate}.snapshot.json"


def _load_snapshot(task_dir: Path, gate: int) -> dict | None:
    f = _snapshot_file(task_dir, gate)
    if not f.is_file():
        return None
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except ValueError:
        return None


def _crosscutting(task_dir: Path) -> list[str]:
    f = task_dir / "boundaries.yaml"
    if not f.is_file():
        return []
    data = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
    mech = data.get("crosscutting_mechanisms") if isinstance(data, dict) else None
    return sorted(mech) if isinstance(mech, (dict, list)) else []


def _block(title: str, lines: list[str]) -> str:
    return "\n".join([title, *(lines or ["none"]), ""])


def _changed_steps(repo: Path, task_dir: Path, gate: int, snap: dict | None) -> list[str]:
    """Steps up to the gate whose outputs differ from the last approval's snapshot."""
    old = (snap or {}).get("steps")
    if not isinstance(old, dict):
        return []
    out = []
    for step in st.STEPS[:GATES[gate] + 1]:
        if old.get(str(step.id)) != step_fingerprint(repo, task_dir, step):
            out.append(f"- step {step.id} {step.name}: " + ", ".join(map(_output_label, step.outputs)))
    return out


def _output_label(out: str) -> str:
    if out.startswith("@registry:"):
        return f"registry (step {out.split(':')[1]} fields)"
    return {"@sources": "BMAD sources", "@declarations": "declarations.smt2",
            "@spec": "specification file"}.get(out, out.rstrip("?"))


def _non_properties(repo: Path, task: str) -> list[str]:
    reg = registry.load_registry(repo)
    mine = sorted((n for n in reg.non_properties if n.get("task") == task),
                  key=lambda n: str(n.get("id")))
    return [f"- {n.get('id')}: {n.get('reason') or '(no reason)'}" for n in mine]


def summary(repo: Path, task_dir: Path, gate: int) -> str:
    task = paths.task_name(task_dir.parent)
    digest = gate_digest(repo, task_dir, gate)
    props = _step3_properties(repo, task)
    snap = _load_snapshot(task_dir, gate)
    old = {p["id"]: p for p in snap["properties"]} if snap else {}
    changed = [p["id"] for p in props if old.get(p["id"]) != p]
    changed_steps = _changed_steps(repo, task_dir, gate, snap)
    req = task_dir / "00-requirements.md"
    sources = (fm.split(req.read_text(encoding="utf-8"))[0].get("sources") or []) if req.is_file() else []
    known = set(snap["assumptions"]) if snap else set()
    new_assumptions = [a for a in _assumption_ids(task_dir) if a not in known]
    reg = registry.load_registry(repo)
    irreversible: list[str] = []
    for p in sorted((p for p in reg.properties if p.task == task and p.irreversible),
                    key=lambda p: p.id):
        irreversible += [f"- {p.id}: {p.statement}", f"  {p.paraphrase or '(no paraphrase)'}"]
    blocks = [
        f"Gate {gate} — {task}\n",
        _block("Changed since last approval:", [f"- {i}" for i in changed] + changed_steps),
        _block("Sources:", [f"- {s}" for s in sources]),
        _block("New assumptions:", [f"- {a}" for a in new_assumptions]),
        _block("Irreversible properties:", irreversible),
        _block("Not formalized:", _non_properties(repo, task)),
    ]
    if gate in (2, 3):
        blocks.append(_block("Cross-cutting properties:", [f"- {k}" for k in _crosscutting(task_dir)]))
    blocks.append(f"Digest: {digest}\n")
    blocks.append('To approve, answer "Approve" when the agent asks.\n')
    return "\n".join(blocks)


# --- approval --------------------------------------------------------------

def _approver(repo: Path) -> str:
    """The repository's git user.name, or `architect` when git or the name is missing."""
    git = shutil.which("git")
    if not git:
        return FALLBACK_APPROVER
    try:
        p = subprocess.run([git, "-C", str(repo), "config", "user.name"], capture_output=True,
                           text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return FALLBACK_APPROVER
    return p.stdout.strip() or FALLBACK_APPROVER


def approve(repo: Path, task_dir: Path, gate: int, said: str | None = None) -> str:
    """Record the architect's approval of the gate; return its digest. A refusal is journaled
    before it is raised."""
    try:
        return _approve(repo, task_dir, gate, said)
    except (GateError, ToolError) as e:
        journal.append(task_dir, "gatekeeper", "approve-refused", step=GATES[gate], gate=gate,
                       error=str(e))
        raise


def _approve(repo: Path, task_dir: Path, gate: int, said: str | None) -> str:
    state = st.load_state(task_dir)
    st.refresh_logged(repo, task_dir, state)
    st.save_state(task_dir, state)
    n = GATES[gate]
    status = state.steps[n].status
    if status is not st.Status.VERIFIED:
        raise GateError(f"step {n} is {status.value}")
    digest = gate_digest(repo, task_dir, gate)
    snap = {"gate": gate, "digest": digest,
            "properties": _step3_properties(repo, state.task),
            "assumptions": _assumption_ids(task_dir),
            "steps": {str(s.id): step_fingerprint(repo, task_dir, s) for s in st.STEPS[:n + 1]}}
    _snapshot_file(task_dir, gate).write_text(json.dumps(snap, indent=2) + "\n", encoding="utf-8")
    state.steps[n].status = st.Status.APPROVED
    st.save_state(task_dir, state)
    sync_status(repo, state.task, state, task_dir)
    extra = {"said": said} if said else {}
    journal.append(task_dir, _approver(repo), "approve", step=n, gate=gate, fingerprint=digest,
                   **extra)
    return digest


def approval_problem(repo: Path, task_dir: Path, state: st.TaskState, gate: int) -> str | None:
    """None when the gate is approved for the files as they are now; else why not."""
    n = GATES[gate]
    status = state.steps[n].status
    if status is not st.Status.APPROVED:
        return f"step {n} is {status.value}"
    snap = _load_snapshot(task_dir, gate)
    if not isinstance(snap, dict) or not isinstance(snap.get("digest"), str):
        return "no approval record"
    try:
        current = gate_digest(repo, task_dir, gate)
    except GateError:
        return "files changed since approval"
    return None if snap["digest"] == current else "files changed since approval"


def demote_lost_approvals(repo: Path, task_dir: Path, state: st.TaskState) -> list[int]:
    """Step back to `verified` every gate step that is `approved` without a valid approval record
    (missing or corrupt snapshot, or a digest that no longer matches), so the orchestrator routes it
    back to the gate. Journaled like a refresh invalidation. Returns the gates demoted."""
    demoted = []
    for g, n in sorted(GATES.items()):
        if state.steps[n].status is not st.Status.APPROVED:
            continue
        why = approval_problem(repo, task_dir, state, g)
        if why is None:
            continue
        state.steps[n].status = st.Status.VERIFIED
        journal.append(task_dir, "gatekeeper", "invalidate", step=n, gate=g,
                       fingerprint=state.steps[n].fingerprint, steps=[n],
                       reason=f"gate {g} approval lost: {why}")
        demoted.append(g)
    return demoted


# --- statuses --------------------------------------------------------------

def _set_spec_meta(task_dir: Path, **changes: str) -> None:
    """Set frontmatter keys of the specification file; write only when a value changes.

    `status` and `updated` are ignored by the `@spec` fingerprint, so this never invalidates step 8."""
    f = paths.spec_path(task_dir)
    if not f.is_file():
        return
    try:
        meta, body = fm.split(f.read_text(encoding="utf-8"))
    except ValueError:
        return  # unparsable frontmatter: leave the file untouched; check 8 reports S8-STALE
    if all(meta.get(k) == v for k, v in changes.items()):
        return
    f.write_text(fm.join({**meta, **changes}, body), encoding="utf-8", newline="\n")


def sync_status(repo: Path, task: str, state: st.TaskState, task_dir: Path) -> None:
    """Registry property status (`final` / `draft`) follows gate 1; the specification's `status`
    (`final` / `draft`) follows gate 3, and `updated` is set only when it becomes `final`."""
    want = "draft" if approval_problem(repo, task_dir, state, 1) else "final"
    reg = registry.load_registry(repo)
    mine = [p for p in reg.properties if p.task == task]
    if reg.migrated or (mine and not all(p.status == want for p in mine)):
        for p in mine:
            p.status = want
        registry.save_registry(repo, reg)
    if approval_problem(repo, task_dir, state, 3):
        _set_spec_meta(task_dir, status="draft")
    elif _spec_status(task_dir) != "final":
        _set_spec_meta(task_dir, status="final", updated=date.today().isoformat())


def _spec_status(task_dir: Path) -> str | None:
    f = paths.spec_path(task_dir)
    if not f.is_file():
        return None
    try:
        return fm.split(f.read_text(encoding="utf-8"))[0].get("status")
    except ValueError:
        return None
