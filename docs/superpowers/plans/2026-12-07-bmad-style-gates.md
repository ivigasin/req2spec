# BMAD-style gate approval Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Gates are approved in the chat the way BMAD approves a document, with no signing setup; an approval is a digest record that goes stale when the files change.

**Architecture:** `approve` records the gate digest in the existing `.gate-<G>.snapshot.json` and journals who approved and what they said. "Approved" everywhere (`start`, `trace`, status sync) means: step `approved` in `state.json` and the snapshot digest equals the current `gate_digest`. All SSH signing, trust-root and git-object verification code is deleted from `gate.py`, and the guard hook keeps only gatekeeper-file protection and self-protection. The specification and registry show BMAD's `draft | final`.

**Tech Stack:** Python 3.11 (uv), pytest, the existing `r2s` package under `plugins/req2spec/skills/bmod-req2spec/scripts`.

## Global Constraints

- Spec: `docs/superpowers/specs/2026-12-07-bmad-style-gates-design.md`. It overrides the gate, signing and guard parts of `docs/superpowers/specs/2026-12-06-req2spec-design.md`.
- Paths below use `S=plugins/req2spec/skills/bmod-req2spec/scripts/r2s`.
- Run tests with `uv run pytest ...` from the repository root. `vendor/alloy.jar` and `vendor/bmad-method` exist (gitignored).
- `state.json` step statuses stay `not_started | draft | verified | approved`.
- Specification frontmatter `status`: `draft | final`. Registry property `status`: `draft | final`; `approved` read from an existing registry loads as `final`.
- `approve` journal entry: actor = repository git `user.name` (fallback `architect`), action `approve`, `step`, `gate`, `fingerprint` = digest, plus `said` when given.
- `approve` prints exactly `approved gate <G> (digest <first 12 hex chars>)`.
- Refusal reasons: `step <n> is <status>`, `no approval record`, `files changed since approval`; shown as `gate <G> not approved: <why>`.
- `summary` ends with the line `To approve, answer "Approve" when the agent asks.`
- No `ssh-keygen`, no signed tags, no `req2spec.trustedKey`, no `.req2spec/allowed_signers` anywhere in code, skills or docs, except one README sentence saying existing ones are ignored.
- Never commit with `--no-verify`. End commit messages with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- On this machine `rm`, `cp`, `mv` are interactive aliases: use `command rm -f`, `command cp -f`, `command mv -f`.

## File map

| File | Change |
|---|---|
| `$S/gate.py` | rewrite approval part; delete all signing code |
| `$S/errors.py` | delete `Unverifiable` |
| `$S/state.py` | `can_start` docstring only |
| `$S/cli.py` | `approve --said`, new output, new `approval_problem` call, drop `clear_cache` |
| `$S/trace.py` | `_stale` uses `approval_problem` |
| `$S/registry.py` | load `approved` as `final` |
| `plugins/req2spec/hooks/req2spec_guard.py` | keep gatekeeper files and self-protection only |
| `plugins/req2spec/skills/**` | gate flow in chat, `final`, no trust root |
| `plugins/req2spec/skills/bmod-req2spec/bmod.toml` | post-install message |
| `tests/gitutil.py` | plain repo, no keys |
| `tests/conftest.py` | `gated`, `gated3` without tags |
| `tests/test_gate.py` | rewritten for digest approval |
| `tests/test_gate_hardening.py` | deleted |
| `tests/test_e2e.py`, `tests/test_trace.py`, `tests/test_assemble.py`, `tests/test_registry.py`, `tests/test_guard_hook.py`, `tests/test_skills_lint.py`, `tests/test_manifests.py` | follow the changes |
| `README.md`, `docs/install-and-use.md`, `docs/tool-notes.md` | docs |

---

### Task 1: Approval is a digest record (signing removed)

Statuses written to the spec and registry stay `approved`/`draft` in this task; Task 2 renames them.

**Files:**
- Modify: `$S/gate.py`, `$S/errors.py`, `$S/state.py:77-101`, `$S/cli.py`, `$S/trace.py:340-362`
- Modify: `tests/gitutil.py`, `tests/conftest.py:137-207`, `tests/test_e2e.py`, `tests/test_trace.py`, `tests/test_assemble.py:190-231`
- Rewrite: `tests/test_gate.py`
- Delete: `tests/test_gate_hardening.py`

**Interfaces:**
- Produces (in `r2s.gate`):
  - `GATES: dict[int, int]` (unchanged `{1: 3, 2: 4, 3: 8}`)
  - `gate_digest(repo: Path, task_dir: Path, gate: int) -> str` (unchanged)
  - `summary(repo: Path, task_dir: Path, gate: int) -> str`
  - `approve(repo: Path, task_dir: Path, gate: int, said: str | None = None) -> str` returns the digest
  - `approval_problem(repo: Path, task_dir: Path, state: st.TaskState, gate: int) -> str | None`
  - `sync_status(repo: Path, task: str, state: st.TaskState, task_dir: Path) -> None`
- Removed: `tag_name`, `tag_message`, `tag_command`, `approval_check`, `gate_approved`, `clear_cache`, `OK`, `REFUSED`, `UNVERIFIABLE`, `UNVERIFIABLE_NOTE`, `SIGNERS`, `TRUSTED_PRINCIPAL`, `_Git`, `_Objects`, `_ssh_keygen`, `_account_home`, `_read_trusted_key`, `_trusted_key`, `TRUST_HINT`, every `_verify_*`, `verify_signers_file`, signature parsers, `_VERIFIED`, `errors.Unverifiable`.

- [ ] **Step 1: Simplify the test repo helper**

Replace `tests/gitutil.py` entirely:

```python
"""Throwaway git repos for gate tests. Never touches ~/.gitconfig."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path


class Repo:
    def __init__(self, root: Path, global_config: Path):
        self.root = root
        self.global_config = global_config

    def run(self, *git_args: str, check: bool = True) -> str:
        p = subprocess.run(["git", "-C", str(self.root), *git_args], capture_output=True,
                           text=True, env={**os.environ, "GIT_CONFIG_GLOBAL": str(self.global_config),
                                           "GIT_CONFIG_NOSYSTEM": "1"})
        if check and p.returncode != 0:
            raise RuntimeError(f"git {' '.join(git_args)} failed: {p.stderr}")
        return p.stdout

    def commit_all(self, msg: str) -> None:
        self.run("add", "-A")
        self.run("commit", "--no-gpg-sign", "-q", "-m", msg)


def make_repo(tmp_path: Path, monkeypatch=None, user: str = "Dana Lead") -> Repo:
    global_config = tmp_path / "gitconfig-global"
    global_config.write_text("")
    if monkeypatch is not None:
        monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(global_config))
        monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    root = tmp_path / "proj"
    root.mkdir()
    repo = Repo(root, global_config)
    repo.run("init", "-q", "-b", "main")
    repo.run("config", "user.name", user)
    repo.run("config", "user.email", "test@example.com")
    return repo
```

- [ ] **Step 2: Fixtures without tags**

In `tests/conftest.py`:
- `gated`: docstring becomes `"""A git repo that is also the project root, with steps 0-3 verified through the CLI."""`; `git.commit_all("project files")` is unchanged (no `key=`).
- `gated3`: delete the `tag` helper, the three `tag(...)` calls and the `tag_message, tag_name` / `gate_digest` imports. Keep `approve(repo, task_dir, 1)` and `approve(repo, task_dir, 2)`. Docstring: `"""`gated` carried through steps 0-8 verified (fake passing checks) with gates 1 and 2 approved and a specification file written by hand (gate 3 not yet approved)."""`

- [ ] **Step 3: Write the new gate tests (they fail)**

Replace `tests/test_gate.py` entirely:

```python
"""Gate approval the BMAD way: a digest record, journaled, stale on change (spec 2026-12-07)."""
import json

import pytest

from r2s import journal, registry
from r2s.errors import GateError
from r2s.gate import _snapshot_file, approval_problem, approve, gate_digest, summary
from r2s.state import Status, load_state, save_state


def test_approve_records_digest_and_journal(gated):
    d = approve(gated.repo, gated.task_dir, 1, said="Approve")
    assert d == gate_digest(gated.repo, gated.task_dir, 1)
    assert load_state(gated.task_dir).steps[3].status is Status.APPROVED
    assert json.loads(_snapshot_file(gated.task_dir, 1).read_text())["digest"] == d
    entry = journal.read(gated.task_dir)[-1]
    assert entry["actor"] == "Dana Lead" and entry["action"] == "approve"
    assert (entry["step"], entry["gate"], entry["fingerprint"], entry["said"]) == (3, 1, d, "Approve")


def test_approve_without_said_has_no_said_key(gated):
    approve(gated.repo, gated.task_dir, 1)
    assert "said" not in journal.read(gated.task_dir)[-1]


def test_approver_falls_back_to_architect(gated):
    gated.git.run("config", "--unset", "user.name")
    approve(gated.repo, gated.task_dir, 1)
    assert journal.read(gated.task_dir)[-1]["actor"] == "architect"


def test_approve_refuses_unverified_step(gated):
    with pytest.raises(GateError, match="step 4 is not_started"):
        approve(gated.repo, gated.task_dir, 2)
    entry = journal.read(gated.task_dir)[-1]
    assert entry["action"] == "approve-refused" and entry["gate"] == 2


def test_valid_approval(gated):
    approve(gated.repo, gated.task_dir, 1)
    assert approval_problem(gated.repo, gated.task_dir, load_state(gated.task_dir), 1) is None


def test_not_approved_step(gated):
    assert approval_problem(gated.repo, gated.task_dir, load_state(gated.task_dir), 1) == "step 3 is verified"


def test_hand_edited_state_is_not_an_approval(gated):
    state = load_state(gated.task_dir)
    state.steps[3].status = Status.APPROVED
    save_state(gated.task_dir, state)
    assert approval_problem(gated.repo, gated.task_dir, state, 1) == "no approval record"
    assert gated.cli("start", "4") == 1
    assert "gate 1 not approved: no approval record" in gated.cli.err


def test_changed_digest_is_stale(gated):
    approve(gated.repo, gated.task_dir, 1)
    snap = _snapshot_file(gated.task_dir, 1)
    data = json.loads(snap.read_text())
    data["digest"] = "0" * 64
    snap.write_text(json.dumps(data))
    state = load_state(gated.task_dir)
    assert approval_problem(gated.repo, gated.task_dir, state, 1) == "files changed since approval"


def test_edit_after_approval_reopens(gated):
    approve(gated.repo, gated.task_dir, 1)
    (gated.task_dir / "01-glossary.md").write_text("# Glossary\n\nChanged.\n")
    assert gated.cli("start", "4") == 1
    assert load_state(gated.task_dir).steps[3].status is not Status.APPROVED


def test_start_after_approval(gated):
    approve(gated.repo, gated.task_dir, 1)
    assert gated.cli("start", "4") == 0, gated.cli.err


def test_summary_has_no_signing(gated):
    text = summary(gated.repo, gated.task_dir, 1)
    assert text.rstrip().endswith('To approve, answer "Approve" when the agent asks.')
    assert f"Digest: {gate_digest(gated.repo, gated.task_dir, 1)}" in text
    for word in ("tag -s", "Trusted key", "ssh-keygen", "allowed_signers"):
        assert word not in text


def test_summary_lists_paraphrase_and_changes(gated):
    text = summary(gated.repo, gated.task_dir, 1)
    assert "Irreversible properties:" in text and "Not formalized:" in text
    approve(gated.repo, gated.task_dir, 1)
    assert "Changed since last approval:\nnone" in summary(gated.repo, gated.task_dir, 1)


def test_cross_cutting_listed_for_gate_2_only(gated):
    assert "Cross-cutting properties:" not in summary(gated.repo, gated.task_dir, 1)


def test_cli_approve_output_and_said(gated):
    assert gated.cli("approve", "1", "--said", "Approve, looks right") == 0, gated.cli.err
    d = gate_digest(gated.repo, gated.task_dir, 1)
    assert gated.cli.out.strip() == f"approved gate 1 (digest {d[:12]})"
    assert journal.read(gated.task_dir)[-1]["said"] == "Approve, looks right"


def test_cli_approve_refused_exit_1(gated):
    assert gated.cli("approve", "2") == 1
    assert "step 4 is not_started" in gated.cli.err


def test_registry_status_follows_gate_1(gated):
    def statuses():
        return {p.status for p in registry.load_registry(gated.repo).properties if p.task == gated.task}
    assert gated.cli("status") == 0 and statuses() == {"draft"}
    approve(gated.repo, gated.task_dir, 1)
    assert gated.cli("status") == 0 and statuses() == {"approved"}
    (gated.task_dir / "01-glossary.md").write_text("# Glossary\n\nChanged.\n")
    assert gated.cli("status") == 0 and statuses() == {"draft"}
```

`gated.cli.out` / `.err` and `gated.cli(...)` come from `CliHelper` in `tests/conftest.py`. If `summary(gated...)` for gate 1 lists no irreversible property in the fixture registry, the `"Irreversible properties:"` heading is still printed (`_block` prints `none`).

- [ ] **Step 4: Run them to see them fail**

Run: `uv run pytest tests/test_gate.py -q`
Expected: FAIL (import error on `approval_problem` signature or `said`, or `tag -s` still in summary).

- [ ] **Step 5: Rewrite `gate.py`**

Keep unchanged: the `--- summary ---` helpers `_assumption_ids`, `_step3_properties`, `_snapshot_file`, `_load_snapshot`, `_crosscutting`, `_block`, `_changed_steps`, `_output_label`, `_non_properties`, and `_set_spec_meta`. Delete everything listed under "Removed" above. The module becomes:

```python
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
    ...  # unchanged body


# --- summary ---------------------------------------------------------------
# (helpers unchanged)

def summary(repo: Path, task_dir: Path, gate: int) -> str:
    # unchanged down to the cross-cutting block, then:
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


# --- statuses --------------------------------------------------------------

def _set_spec_meta(task_dir: Path, **changes: str) -> None:
    ...  # unchanged


def sync_status(repo: Path, task: str, state: st.TaskState, task_dir: Path) -> None:
    """Registry property status follows gate 1; the specification's `status` follows gate 3."""
    want = "draft" if approval_problem(repo, task_dir, state, 1) else "approved"
    reg = registry.load_registry(repo)
    mine = [p for p in reg.properties if p.task == task]
    if mine and not all(p.status == want for p in mine):
        for p in mine:
            p.status = want
        registry.save_registry(repo, reg)
    if approval_problem(repo, task_dir, state, 3):
        _set_spec_meta(task_dir, status="draft")
    else:
        _set_spec_meta(task_dir, status="approved", updated=date.today().isoformat())
```

`documents`, `fm`, `paths` and `yaml` stay imported because the summary helpers use them; remove any import that `ruff`/the tests show unused. `approve` now calls `sync_status` itself, which replaces the old direct `_set_spec_meta(task_dir, status="approved", ...)` call.

- [ ] **Step 6: Delete `Unverifiable`**

In `$S/errors.py` delete the `class Unverifiable(GateError)` block. `grep -rn Unverifiable plugins tests` must print nothing.

- [ ] **Step 7: `state.can_start` docstring**

In `$S/state.py` replace the `can_start` docstring with:

```python
    """Rule 1 of design spec section 10. With `gate_problem` (gate -> why it is not approved for
    the files as they are now, or None), every gate before `step_id` is checked again: an
    `approved` in state.json alone never opens a gate."""
```

- [ ] **Step 8: CLI**

In `$S/cli.py`:
- Parser: replace the `summary`/`approve` loop with

```python
    sub.add_parser("summary").add_argument("gate", type=_gate)
    ap = sub.add_parser("approve")
    ap.add_argument("gate", type=_gate)
    ap.add_argument("--said", help="the architect's reply, word for word")
```

- `_start`: `st.can_start(state, n, lambda g: gate.approval_problem(repo, task_dir, state, g))`.
- Delete the `gate.clear_cache()` call (line ~269).
- `approve` dispatch:

```python
    if args.command == "approve":
        try:
            digest = gate.approve(repo, task_dir, args.gate, args.said)
        except (GateError, ToolError) as e:  # gate.approve has journaled the refusal
            _err(str(e))
            return 1 if isinstance(e, GateError) else 2
        state.steps.update(st.load_state(task_dir).steps)
        print(f"approved gate {args.gate} (digest {digest[:12]})")
        return 0
```

- [ ] **Step 9: Trace**

In `$S/trace.py` `_stale`, replace the gate loop with:

```python
    for g in sorted(gate.GATES):
        why = gate.approval_problem(repo, task_dir, state, g)
        if why:
            return Finding("TR-STALE", task, f"gate {g} not approved: {why}")
    return None
```

- [ ] **Step 10: Other tests follow**

- `tests/test_gate_hardening.py`: `command rm -f tests/test_gate_hardening.py`.
- `tests/test_trace.py`: line 13 comment becomes `# \`traced\` builds on \`gated3\`.`; the `traced` docstring becomes `"""`gated3` with gate 3 approved and the shop epic's tickets/ copied in."""`. Any test asserting "cannot be verified here" or signing is deleted.
- `tests/test_assemble.py` `test_sync_status_writes_only_on_change`: replace the body after `before = f.read_bytes()` with

```python
    gate.sync_status(gated3.repo, state.task, state, gated3.task_dir)   # already draft: no write
    assert f.read_bytes() == before and f not in writes
    approve(gated3.repo, gated3.task_dir, 3)                            # approval: one write
    assert fm.split(f.read_text())[0]["status"] == "approved" and writes.count(f) == 1
    state = load_state(gated3.task_dir)
    gate.sync_status(gated3.repo, state.task, state, gated3.task_dir)   # identical: no write
    assert writes.count(f) == 1
```

- `tests/test_e2e.py`:
  - module docstring: `"""End to end: the worked example in examples/order-payment through all nine steps and three gates, with the real tools (Alloy, Souffle, Z3), approved in chat as BMAD does, then the story trace. The walk runs once per module; each test gets its own copy of the walked project."""`
  - imports: drop `_ssh_keygen, gate_digest, tag_command, tag_message, tag_name`; add `from r2s.gate import gate_digest` and `from r2s import journal`.
  - `walk_all_gates(run: Runner) -> None`: replace the tag block with

```python
            assert run("summary", str(gate)) == 0, run.err
            assert 'To approve, answer "Approve" when the agent asks.' in run.out
            d = gate_digest(run.root, run.task_dir, gate)
            assert run("approve", str(gate), "--said", "Approve") == 0, run.err
            assert run.out.strip() == f"approved gate {gate} (digest {d[:12]})"
```

  - `walked`: `git = gitutil.make_repo(base, mp)`, `copy_example(git.root)`, `git.commit_all("example")`, `walk_all_gates(Runner(git.root))`, `yield git.root, git.global_config`.
  - `run`: `root, global_config = walked`; set `GIT_CONFIG_GLOBAL` to `str(global_config)` and `GIT_CONFIG_NOSYSTEM`; delete the `_account_home` monkeypatch.
  - `test_full_pipeline`: add `assert [e["said"] for e in journal.read(run.task_dir) if e["action"] == "approve"] == ["Approve"] * 3`.

- [ ] **Step 11: Run the whole suite**

Run: `uv run pytest -q`
Expected: all pass. Then `grep -rnE "ssh-keygen|trustedKey|allowed_signers|tag_name|Unverifiable|_account_home" plugins/req2spec/skills/bmod-req2spec/scripts tests` prints nothing (skill and doc text is Task 4/5).

- [ ] **Step 12: Commit**

```bash
git add -A plugins/req2spec/skills/bmod-req2spec/scripts tests
git commit -m "feat: gate approval is a digest record; signing removed"
```

---

### Task 2: BMAD status names (`final`)

**Files:**
- Modify: `$S/gate.py` (`sync_status`), `$S/registry.py` (`load_registry`)
- Modify: `tests/test_gate.py`, `tests/test_assemble.py:190-231`, `tests/test_e2e.py`, `tests/test_registry.py`

**Interfaces:**
- Consumes: `approval_problem`, `sync_status`, `approve` from Task 1.
- Produces: spec frontmatter `status: draft | final`; registry property `status: draft | final`.

- [ ] **Step 1: Failing tests**

In `tests/test_registry.py` add:

```python
def test_approved_status_loads_as_final(project):
    root = project[0]
    reg_dir = root / "out" / "req2spec-registry"
    reg_dir.mkdir(parents=True)
    (reg_dir / "properties.yaml").write_text(
        "properties:\n- id: INV-1\n  task: epic-x\n  statement: s\n  status: approved\n")
    assert load_registry(root).properties[0].status == "final"
```

(`project` is the conftest fixture returning `(root, container)`; `load_registry` is already imported in that module.)

Change the expected values:
- `tests/test_gate.py::test_registry_status_follows_gate_1`: `{"approved"}` → `{"final"}`.
- `tests/test_assemble.py`: rename `test_approve_3_writes_status_and_stays_approved` to `test_approve_3_writes_final_and_stays_final`; every `== "approved"` on spec frontmatter becomes `== "final"`. Add:

```python
def test_updated_set_only_when_becoming_final(gated3, monkeypatch):
    approve(gated3.repo, gated3.task_dir, 3)
    f = spec_path(gated3.task_dir)
    meta = fm.split(f.read_text())[0]
    f.write_text(fm.join({**meta, "updated": "2000-01-01"}, fm.split(f.read_text())[1]))
    assert gated3.cli("status") == 0
    assert fm.split(f.read_text())[0]["updated"] == "2000-01-01"   # already final: untouched
```

- `tests/test_e2e.py`: `meta["status"] == "approved"` → `"final"`; `p["status"] == "approved"` → `"final"`. Add the BMAD cross-check (it fails until the spec is `final` if BMAD cares, and must pass after):

```python
def test_bmad_trace_clean_on_walked_example(run):
    import subprocess
    tickets = ROOT / "vendor" / "bmad-method" / "skills" / "method" / "bmod-method" / "scripts" / "tickets.py"
    p = subprocess.run(["uv", "run", str(tickets), "--project-root", str(run.root), "trace", C],
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr
```

- [ ] **Step 2: Run to see them fail**

Run: `uv run pytest tests/test_registry.py tests/test_assemble.py tests/test_gate.py -q`
Expected: FAIL on `final`.

- [ ] **Step 3: Implement**

`$S/registry.py` `load_registry`, after building `props`:

```python
    for p in props:
        if p.status == "approved":   # registries written before 2026-12-07
            p.status = "final"
```

`$S/gate.py` `sync_status`: `"approved"` → `"final"` for the registry, and the spec part becomes

```python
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
```

Also update the `sync_status` docstring: `final` / `draft`.

- [ ] **Step 4: Run the whole suite**

Run: `uv run pytest -q`
Expected: all pass.

- [ ] **Step 5: BMAD cross-check**

`tests/test_e2e.py::test_bmad_trace_clean_on_walked_example` (step 1) is the cross-check. If it fails with a BMAD finding about the specification's `status`, stop and report it; do not change the status names on your own.

- [ ] **Step 6: Commit**

```bash
git add -A plugins/req2spec/skills/bmod-req2spec/scripts tests
git commit -m "feat: specification and registry use BMAD's draft/final"
```

---

### Task 3: Guard hook keeps gatekeeper files and self-protection only

**Files:**
- Modify: `plugins/req2spec/hooks/req2spec_guard.py`
- Modify: `tests/test_guard_hook.py`

**Interfaces:**
- Consumes: nothing from Tasks 1-2 (the guard is a standalone script).
- Produces: `decide(data) -> str | None`, `decide_bash(cmd, cwd)`, `decide_edit(tool, inp, cwd)` keep their signatures.

- [ ] **Step 1: Tests first**

In `tests/test_guard_hook.py`:
- Delete these tests (and their parameter lists): `test_git_trust_files_denied`, `test_trust_root_bash_denied`, `test_trust_root_bash_allowed`, `test_fix1_bash_denied`, `test_fix1_bash_allowed`, `test_fix1_message_does_not_hide_flags`, `test_fix1_known_false_positives`, `test_fix2_gate_refs_denied`, `test_fix2_gate_refs_allowed`, `test_fix2_git_c_reason_wording`, `test_fix3_git_objects_files_denied`, `test_fix3_git_objects_bash_denied`, `test_fix3_git_objects_reads_allowed`, `test_final_path_variants_denied`, `test_final_cwd_inside_git_dir_denied`, and from `test_fix1_files_denied` / `test_bypass_attempts_denied` / `test_bash_denied` every case about `approve`, signing, tags, git config, `.git/`, `allowed_signers`, `trustedKey`, grafts, shallow or replace refs. Keep every case about gatekeeper files and Claude Code settings/plugins.
- Add:

```python
APPROVE = 'uv run "/p/_bmad/req2spec/scripts/req2spec.py" --container out/x/tickets/epic-a'


@pytest.mark.parametrize("cmd", [
    f"{APPROVE} approve 1",
    f"{APPROVE} approve 3 --said 'Approve'",
    "git tag v1.0",
    "git tag -s v1.0 -m release",
    "git config --global user.name Dana",
    "git commit -S -m x",
    "cat .git/config",
])
def test_no_longer_guarded(cmd):
    assert decide_bash(cmd, "/p") is None


@pytest.mark.parametrize("path", ["/p/.git/config", "/p/.req2spec/allowed_signers", "/home/a/.gitconfig"])
def test_git_files_no_longer_guarded(path):
    assert decide_edit("Write", {"file_path": path, "content": "x"}, "/p") is None


@pytest.mark.parametrize("cmd", [
    "echo '{}' > out/x/tickets/epic-a/formal-spec-a/state.json",
    "sed -i s/verified/approved/ out/x/tickets/epic-a/formal-spec-a/state.json",
    "tee out/x/tickets/epic-a/formal-spec-a/.gate-1.snapshot.json < /tmp/s",
    "cp /tmp/x out/x/tickets/epic-a/formal-spec-a/formal-spec-a.md",
    "python3 -c 'open(\"out/x/tickets/epic-a/formal-spec-a/journal.log\",\"a\")'",
])
def test_gatekeeper_files_still_guarded(cmd):
    assert decide_bash(cmd, "/p")
```

(Use the module's existing import names for `decide_bash` / `decide_edit`; match the file's existing helpers if it calls the hook through a subprocess instead.)

- [ ] **Step 2: Run to see the new tests fail**

Run: `uv run pytest tests/test_guard_hook.py -q`
Expected: FAIL in `test_no_longer_guarded` and `test_git_files_no_longer_guarded`.

- [ ] **Step 3: Slim the guard**

In `plugins/req2spec/hooks/req2spec_guard.py`:
- Module docstring: say the guard keeps the agent from hand-editing gatekeeper files and from switching the guard off; approval itself is in the chat.
- `PATH_RULES`: keep the first four rules (gatekeeper files, snapshot, specification file, registry `facts/`) and the `/\.claude/plugins/` rule; delete the `allowed_signers`, `.gitconfig`, `.config/git/config`, `.git/...config`, `grafts`, `shallow`, `refs`, `packed-refs`, `objects`, `hooks` rules and the `TRUST` constant.
- Delete: `GIT_OPT_WITH_ARG`, `SENSITIVE_KEY_RE`, `CONFIG_READ`, `CONFIG_WRITE`, `TAG_LIST_LONG`, `GIT_READ_ONLY`, `GATE_REF_RE`, `TAG_MODE_LONG`, `FORBIDDEN_GIT`, `GIT_DIR_CD_RE`, `_git_dir_paths`, `_long_prefix`, `_tag_sign_flag`, `_git_reasons`, `_is_config_read`.
- `MSG_KEEP_RE`: `re.compile(r"req2spec|r2s|_bmad|formal-spec-|state\.json|journal\.log|[>$`]")`.
- `decide_bash` becomes:

```python
def decide_bash(cmd: str, cwd: str | None) -> str | None:
    norm = _collapse_paths(_normalise(cmd))
    low = re.sub(r"[ \t]+", " ", norm.lower()).strip()
    in_task = bool(cwd and "/formal-spec-" in cwd.lower())

    if "disableallhooks" in low or "req2spec_guard" in low or \
            re.search(r"\bclaude\s+plugins?\b.*\b(disable|uninstall|remove|rm)\b", low):
        return "the req2spec guard is not switched off by the agent"

    writes = bool(WRITE_RE.search(NULL_REDIRECT_RE.sub(" ", low)))
    if writes and re.search(r"\.claude/plugins|\.claude/settings|settings\.local\.json", low):
        return "Claude Code plugins and settings are not changed by the agent through the shell"

    if _exempt(cmd, low):
        return None
    owned = re.search(r"state\.json|journal\.log|\.snapshot\.json", low)
    if owned and ("formal-spec-" in low or in_task or writes):
        return f"{owned.group(0)} {GATEKEEPER}"
    if writes:
        if re.search(r"00-requirements\.md|06-verification\.md|story-binding\.md"
                     r"|formal-spec-[^\s/]+\.md|req2spec-registry/facts", low):
            return f"that file {GATEKEEPER}"
        if re.search(r"formal-spec-[^\s/]+/?(\s|$)", low):
            return "a formal-spec run folder holds gatekeeper files; the agent does not move, delete or restore it as a whole"
    return None
```

- `posixpath` import: delete if unused.

- [ ] **Step 4: Run the guard tests and the whole suite**

Run: `uv run pytest tests/test_guard_hook.py -q && uv run pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add plugins/req2spec/hooks/req2spec_guard.py tests/test_guard_hook.py
git commit -m "feat: guard keeps gatekeeper files and itself; signing rules removed"
```

---

### Task 4: Skills approve in the chat

**Files:**
- Modify: `plugins/req2spec/skills/req2spec/SKILL.md`, `plugins/req2spec/skills/req2spec-step-3-properties/SKILL.md`, `plugins/req2spec/skills/req2spec-step-4-boundaries/SKILL.md`, `plugins/req2spec/skills/req2spec-step-8-assembly/SKILL.md`, `plugins/req2spec/skills/req2spec-trace/SKILL.md`, `plugins/req2spec/skills/bmod-req2spec/help/req2spec.md`, `plugins/req2spec/skills/bmod-req2spec/bmod.toml` (`post_install_message`)
- Modify: `tests/test_skills_lint.py`, `tests/test_manifests.py:80`

**Interfaces:**
- Consumes: CLI `summary <G>`, `approve <G> --said TEXT`, statuses `draft | final` (Tasks 1-2).

- [ ] **Step 1: Lint tests first**

In `tests/test_skills_lint.py`:
- Replace `FORBID` with

```python
GATE_ASK = ('Present the summary, then HALT and ask: "Approve gate {g}?" Do not continue until '
            'the architect answers.')
GATE_APPROVE = ('When the architect approves, run `{run} approve {g} --said "<the architect\'s '
                'reply, word for word>"`. Any other answer is a change request: go back into '
                'the step.')
```

- `test_step_skill` and `test_before_you_start_and_finish`: delete the `"Never run or suggest running the approve command yourself."` assertions. In both, for `n in GATE_OF`, keep the `summary` assertion and add
  `assert " ".join(GATE_ASK.format(g=GATE_OF[n]).split()) in " ".join(finish.split())` and the same for `GATE_APPROVE.format(run=RUN, g=GATE_OF[n])` (in `test_step_skill` use the whole text).
- Delete `test_gate_skills_teach_trust_root` and add:

```python
@pytest.mark.parametrize("member", MEMBERS)
def test_no_signing_left(member):
    text = (SKILLS / member / "SKILL.md").read_text(encoding="utf-8")
    for word in ("trustedKey", "allowed_signers", "tag -s", "ssh-keygen", "signed tag"):
        assert word not in text, (member, word)
```

- In the command-usage test, the approve rules become: `--said` is the only flag allowed after `approve` (`assert cmd in ("trace", "approve") and flag == {"trace": "--json", "approve": "--said"}[cmd]`), and delete `assert f"{RUN} approve" not in text`.
- `test_agent_never_approves` becomes:

```python
@pytest.mark.parametrize("member", ["req2spec", *(f"req2spec-step-{n}-{STEP_DIRS[n]}" for n in GATE_OF)])
def test_agent_approves_only_on_the_architects_word(member):
    text = " ".join((SKILLS / member / "SKILL.md").read_text(encoding="utf-8").split())
    assert "Never run the approve command unless the architect has just approved in this conversation." in text
```

In `tests/test_manifests.py::test_help_topic` the word list becomes `("Gate 1", "Gate 2", "Gate 3", "formal-spec-", "summary", "Approve")`.

- [ ] **Step 2: Run to see them fail**

Run: `uv run pytest tests/test_skills_lint.py tests/test_manifests.py -q`
Expected: FAIL.

- [ ] **Step 3: Gate skills (steps 3, 4, 8)**

Replace the `## Finish` items from "Stop at gate …" to the end of the section with (shown for step 3, gate 1; use 2 / 3 for steps 4 / 8):

```markdown
3. Gate 1. Run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" summary 1` (with the
   container, as above). Present the summary, then HALT and ask: "Approve gate 1?" Do not continue
   until the architect answers.
4. When the architect approves, run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" approve 1 --said "<the architect's reply, word for word>"`. Any other answer is a change request: go back into the step.

Never run the approve command unless the architect has just approved in this conversation.
```

Remove the trust-root bullet list and the old "Never run the approve command, never create a git tag…" paragraph. The step-8 skill's frontmatter line becomes `status: draft | final` and its rule becomes "`status: final` is written only by the gatekeeper when gate 3 is approved; never write `status` or `updated` yourself."

- [ ] **Step 4: Orchestrator `req2spec/SKILL.md`**

- Section 3 item 1: statuses unchanged.
- Item 2 becomes: Go through steps 3, 4 and 8 in order; stop at the first one that is `verified` but not `approved` while every step before it is `verified` or `approved`. Run that gate's `summary` (`… summary 1|2|3`, one line each as today), present it, then HALT and ask "Approve gate <G>?", and on approval run `… approve <G> --said "<the architect's reply, word for word>"`. Any other answer: load that step's skill to rework it.
- Delete the trust-root and tag bullets.
- Rules: replace the two approve-related rules with "Never run the approve command unless the architect has just approved in this conversation." and keep "only the architect's approval sets `approved`".
- Item 4: after gate 3 the specification's frontmatter is `status: final`.

- [ ] **Step 5: Trace skill, help topic, bmod.toml**

- `req2spec-trace/SKILL.md`: description says "formal specification is final (gate 3)"; `TR-STALE` line: "the specification is not approved, a gate's approval no longer matches the files, or a step went stale".
- `bmod-req2spec/help/req2spec.md`: describe the three gates as: the agent shows the `summary`, asks "Approve gate N?", and records the architect's answer with `approve N --said`; an approval holds while the files are unchanged. Remove every signing, tag and trust-root sentence.
- `bmod.toml` `post_install_message`: delete the paragraph starting "Before gate 1 the architect runs".

- [ ] **Step 6: Run the lint tests and the whole suite**

Run: `uv run pytest -q`
Expected: all pass. Also: `uv run vendor/bmad-method/skills/core-tools/bmad/scripts/validate_manifests.py --project-root plugins/req2spec` exits 0.

- [ ] **Step 7: Commit**

```bash
git add plugins/req2spec/skills tests/test_skills_lint.py tests/test_manifests.py
git commit -m "feat: skills ask for gate approval in the chat, BMAD-style"
```

---

### Task 5: Docs

**Files:**
- Modify: `README.md`, `docs/install-and-use.md`, `docs/tool-notes.md`

**Interfaces:**
- Consumes: final behaviour of Tasks 1-4.

- [ ] **Step 1: README**

- Opening list: replace the "three architect gates approved by an SSH-signed git tag…" bullet with "**three architect gates**, approved in the chat as in BMAD; an approval is tied to the files it covered and goes stale when any of them changes". Replace "nothing stops an agent from approving its own work" with a sentence that BMAD does not check the specification itself, and add after the list: "As in BMAD, an approval is the architect's answer recorded by the agent: nothing technical stops an agent from running `approve` by itself. What req2spec guarantees is that the gap answers are the architect's, every check is run by the gatekeeper, and an approval no longer counts once the files it covered change."
- Table at the top: the Gate column text unchanged; step 8 row "the spec is current, complete and traced (Datalog)".
- Prerequisites: delete the git-signing and `ssh-keygen` rows; git row "any recent".
- Delete the whole "One-time signing setup" section.
- "Running a task": "At steps 3, 4 and 8 the agent shows the gate summary and asks you to approve."
- "Approving a gate": rewrite as: the agent runs `summary N`, presents it, and asks "Approve gate N?"; you answer in the chat; on approval it runs `approve N --said "<your reply>"`, which records the digest, your git `user.name`, the time and your words in `journal.log`. An approval counts while the files match (`start`, `trace` and the status sync check it each time). A changed file drops the step and later ones back to draft. After gate 3 the specification is `status: final`. Projects that still have `.req2spec/allowed_signers` or `req2spec/...` gate tags: both are ignored.
- Walk-through: drop the `.req2spec` line, `git commit -S` becomes `git commit -m "worked example"`, every `summary N` + tag pair becomes `r2s summary N` then `r2s approve N --said Approve`; the result line says `status: final`.
- "Story trace": drop the paragraph about trusted keys, ssh-keygen and fetching tags; `TR-STALE` text as in the trace skill.
- "What the guard protects": rewrite to section 6 of the spec (gatekeeper files and self-protection; a speed bump, not a sandbox). Delete the "real control is cryptographic" part and its bullet list.
- Limits: add "Approval is not unforgeable (see the opening section)."

- [ ] **Step 2: `docs/install-and-use.md`**

- Intro: two roles stay; "Only you can approve a gate" becomes "You approve each gate in the chat".
- Tools table: delete the git-signing and OpenSSH rows.
- Delete sections 3 and 4; renumber. Keep the `r2s` shell function (move it into "Run req2spec on an epic").
- "Approve a gate": the agent shows the summary and asks "Approve gate N?"; answer "Approve" (or say what to change). The approval holds until a covered file changes; `r2s rollback <step>` reopens a step on purpose.
- Worked example: drop the signing lines and `.req2spec`; `git commit -m "worked example"`; each gate is `r2s summary N` then `r2s approve N --said Approve`.
- Troubleshooting: delete the "Trusted key", "cannot be verified here" rows; `gate N not approved: ...` row explains the three reasons.

- [ ] **Step 3: `docs/tool-notes.md`**

Add at the top of every signing, trust-root or guard-bypass section: `> Historical (before 2026-12-07): gates are no longer signed; see docs/superpowers/specs/2026-12-07-bmad-style-gates-design.md.` Do not delete those sections.

- [ ] **Step 4: Check**

Run: `grep -nE "trustedKey|allowed_signers|tag -s|ssh-keygen|signing" README.md docs/install-and-use.md`
Expected: only the README sentence about ignored `.req2spec/allowed_signers` and gate tags.
Run: `uv run pytest -q`
Expected: all pass (the lint tests read README-adjacent files only through the skills).

- [ ] **Step 5: Commit**

```bash
git add README.md docs/install-and-use.md docs/tool-notes.md
git commit -m "docs: gates approved in the chat; signing setup removed"
```

---

## After the plan (controller)

- Replace the memory note `req2spec-trust-root` with one recording the 2026-12-07 decision (gates approved in chat, BMAD-style; signing removed; why: the user wanted no setup outside the BMAD flow) and update `MEMORY.md`.
- Full suite on the final head; BMAD `validate_manifests.py` and `tickets.py trace` on the example and the fixture.
