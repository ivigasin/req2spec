"""Architect gates: summary text and approval through a signed git tag (design spec sections 10-11)."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path

import yaml

from . import fm, journal, paths, registry, state as st
from .errors import GateError, ToolError
from .hashing import step_fingerprint

GATES: dict[int, int] = {1: 3, 2: 4, 3: 8}
SIGNERS = ".req2spec/allowed_signers"

_GOOD_SIG = re.compile(r'Good "git" signature for (\S+) with')


def _git(repo: Path, *args: str, config: tuple[str, ...] = ()) -> subprocess.CompletedProcess:
    cmd = ["git", "-C", str(repo)]
    for c in config:
        cmd += ["-c", c]
    try:
        return subprocess.run([*cmd, *args], capture_output=True, text=True)
    except OSError as e:
        raise ToolError(f"git not usable: {e}") from e


def gate_digest(repo: Path, task_dir: Path, gate: int) -> str:
    lines = []
    for step in st.STEPS[:GATES[gate] + 1]:
        fp = step_fingerprint(repo, task_dir, step)
        if fp is None:
            raise GateError(f"step {step.id} has no outputs")
        lines.append(f"{step.id}\t{fp}")
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def tag_name(task: str, gate: int, digest: str) -> str:
    return f"req2spec/{task}/gate-{gate}-{digest[:12]}"


def tag_message(gate: int, digest: str) -> str:
    return f"gate={gate} digest={digest}"


# --- summary ---------------------------------------------------------------

def _assumption_ids(task_dir: Path) -> list[str]:
    """A-ids defined under `## Answers` in 02-assumptions.md. Task 6 replaces this helper."""
    f = task_dir / "02-assumptions.md"
    if not f.is_file():
        return []
    text = f.read_text(encoding="utf-8")
    m = re.search(r"^## Answers[ \t]*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    if not m:
        return []
    ids = re.findall(r"\*\*(A-\d{3})\*\*", m.group(1))
    return sorted(set(ids))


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


def summary(repo: Path, task_dir: Path, gate: int) -> str:
    task = paths.task_name(task_dir.parent)
    digest = gate_digest(repo, task_dir, gate)
    props = _step3_properties(repo, task)
    snap = _load_snapshot(task_dir, gate)
    old = {p["id"]: p for p in snap["properties"]} if snap else {}
    changed = [p["id"] for p in props if old.get(p["id"]) != p]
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
        _block("Changed since last approval:", [f"- {i}" for i in changed]),
        _block("Sources:", [f"- {s}" for s in sources]),
        _block("New assumptions:", [f"- {a}" for a in new_assumptions]),
        _block("Irreversible properties:", irreversible),
    ]
    if gate in (2, 3):
        blocks.append(_block("Cross-cutting properties:", [f"- {k}" for k in _crosscutting(task_dir)]))
    tag, msg = tag_name(task, gate, digest), tag_message(gate, digest)
    blocks.append(f"Digest: {digest}\n")
    blocks.append(f'To approve:\ngit tag -s {tag} -m "{msg}"\n')
    return "\n".join(blocks)


# --- approval --------------------------------------------------------------

def verify_signers_file(repo: Path) -> None:
    f = repo / SIGNERS
    if not f.is_file():
        raise GateError(f"{SIGNERS} not found")
    if _git(repo, "status", "--porcelain", "--", SIGNERS).stdout.strip():
        raise GateError("allowed_signers has uncommitted changes")
    log = _git(repo, "log", "--full-history", "--reverse", "--format=%H", "--", SIGNERS)
    commits = log.stdout.split()
    if not commits:
        raise GateError("allowed_signers has uncommitted changes")
    for sha in commits[1:]:
        bad = GateError(f"allowed_signers changed by unsigned or unauthorized commit {sha[:8]}")
        parent = _git(repo, "show", f"{sha}^:{SIGNERS}")
        if parent.returncode != 0:
            raise bad
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td) / "allowed_signers"
            tmp.write_text(parent.stdout, encoding="utf-8")
            r = _git(repo, "verify-commit", sha, config=(f"gpg.ssh.allowedSignersFile={tmp}",))
        if r.returncode != 0:
            raise bad


def approve(repo: Path, task_dir: Path, gate: int) -> str:
    state = st.load_state(task_dir)
    st.refresh(repo, task_dir, state)
    st.save_state(task_dir, state)
    n = GATES[gate]
    status = state.steps[n].status
    if status is not st.Status.VERIFIED:
        raise GateError(f"step {n} is {status.value}")
    verify_signers_file(repo)
    digest = gate_digest(repo, task_dir, gate)
    tag = tag_name(state.task, gate, digest)
    if _git(repo, "rev-parse", "-q", "--verify", f"refs/tags/{tag}").returncode != 0:
        raise GateError(f"no approval tag {tag}; run `req2spec summary {gate}`")
    r = _git(repo, "verify-tag", tag, config=(f"gpg.ssh.allowedSignersFile={repo / SIGNERS}",))
    m = _GOOD_SIG.search(r.stdout + r.stderr)
    if r.returncode != 0 or not m:
        raise GateError("signature not valid or signer not allowed")
    principal = m.group(1)
    body = _git(repo, "tag", "-l", "--format=%(contents:subject)", tag).stdout.strip()
    if body != tag_message(gate, digest):
        raise GateError(f"stale digest; run `req2spec summary {gate}` again")
    state.steps[n].status = st.Status.APPROVED
    snap = {"gate": gate, "digest": digest,
            "properties": _step3_properties(repo, state.task),
            "assumptions": _assumption_ids(task_dir)}
    _snapshot_file(task_dir, gate).write_text(json.dumps(snap, indent=2) + "\n", encoding="utf-8")
    st.save_state(task_dir, state)
    journal.append(task_dir, principal, "approve", step=n, gate=gate, fingerprint=digest)
    return principal


def sync_registry_status(repo: Path, task: str, state: st.TaskState) -> None:
    want = "approved" if state.steps[3].status is st.Status.APPROVED else "draft"
    reg = registry.load_registry(repo)
    mine = [p for p in reg.properties if p.task == task]
    if all(p.status == want for p in mine):
        return
    for p in mine:
        p.status = want
    registry.save_registry(repo, reg)
