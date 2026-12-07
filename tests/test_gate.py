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
    assert "gate 1 not approved" in gated.cli.err


def _demoted(gated, why):
    assert gated.cli("status") == 0
    assert load_state(gated.task_dir).steps[3].status is Status.VERIFIED
    entry = [e for e in journal.read(gated.task_dir) if e["action"] == "invalidate"][-1]
    assert (entry["actor"], entry["step"], entry["gate"], entry["reason"]) == ("gatekeeper", 3, 1, why)
    assert gated.cli("approve", "1", "--said", "Approve") == 0, gated.cli.err
    assert load_state(gated.task_dir).steps[3].status is Status.APPROVED


def test_approved_without_snapshot_is_demoted_to_verified(gated):
    state = load_state(gated.task_dir)
    state.steps[3].status = Status.APPROVED
    save_state(gated.task_dir, state)
    _demoted(gated, "gate 1 approval lost: no approval record")


def test_approved_with_wrong_digest_is_demoted_to_verified(gated):
    approve(gated.repo, gated.task_dir, 1)
    snap = _snapshot_file(gated.task_dir, 1)
    data = json.loads(snap.read_text())
    data["digest"] = "0" * 64
    snap.write_text(json.dumps(data))
    _demoted(gated, "gate 1 approval lost: files changed since approval")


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
    assert gated.cli("status") == 0 and statuses() == {"final"}
    (gated.task_dir / "01-glossary.md").write_text("# Glossary\n\nChanged.\n")
    assert gated.cli("status") == 0 and statuses() == {"draft"}


def test_legacy_approved_registry_is_rewritten_as_final(gated):
    approve(gated.repo, gated.task_dir, 1)
    f = gated.repo / "out" / "req2spec-registry" / "properties.yaml"
    f.write_text(f.read_text().replace("status: final", "status: approved"))
    assert "status: approved" in f.read_text()
    assert gated.cli("status") == 0
    assert "status: approved" not in f.read_text() and "status: final" in f.read_text()
