import json

import pytest

from r2s import journal
from r2s.errors import GateError
from r2s.gate import (SIGNERS, approve, gate_digest, summary, tag_message, tag_name)
from r2s.state import Status, load_state
from r2s import registry

pytestmark = pytest.mark.tool


def _tag(gated, gate=1, key="architect"):
    d = gate_digest(gated.repo, gated.task_dir, gate)
    gated.git.sign_tag(tag_name(gated.task, gate, d), tag_message(gate, d), key=key)
    return d


def _reverify(gated, steps=range(4)):
    for n in steps:
        assert gated.cli("start", str(n)) == 0, gated.cli.err
        assert gated.cli("check", str(n)) == 0, gated.cli.err


def test_approve_with_valid_tag(gated):
    _tag(gated)
    assert approve(gated.repo, gated.task_dir, 1) == "architect"
    assert load_state(gated.task_dir).steps[3].status is Status.APPROVED
    assert journal.read(gated.task_dir)[-1]["actor"] == "architect"
    snap = json.loads((gated.task_dir / ".gate-1.snapshot.json").read_text())
    assert snap["assumptions"] == ["A-001"]
    assert {p["id"] for p in snap["properties"]} == {"INV-1", "INV-2"}


def test_no_tag(gated):
    with pytest.raises(GateError, match="no approval tag"):
        approve(gated.repo, gated.task_dir, 1)


def test_unsigned_tag_refused(gated):
    d = gate_digest(gated.repo, gated.task_dir, 1)
    gated.git.run("tag", "-a", tag_name(gated.task, 1, d), "-m", tag_message(1, d))
    with pytest.raises(GateError, match="signature not valid"):
        approve(gated.repo, gated.task_dir, 1)


def test_stranger_signature_refused(gated):
    _tag(gated, key="stranger")
    with pytest.raises(GateError, match="signature not valid or signer not allowed"):
        approve(gated.repo, gated.task_dir, 1)
    assert load_state(gated.task_dir).steps[3].status is Status.VERIFIED


def test_approve_refuses_after_edit(gated):
    _tag(gated)
    (gated.task_dir / "02-assumptions.md").write_text("edited")
    with pytest.raises(GateError):
        approve(gated.repo, gated.task_dir, 1)
    assert load_state(gated.task_dir).steps[3].status is not Status.APPROVED


def test_old_tag_not_accepted_after_rollback(gated):
    _tag(gated)
    approve(gated.repo, gated.task_dir, 1)
    (gated.task_dir / "02-assumptions.md").write_text(
        "# Assumptions\n\n## Answers\n\n- **A-001** Payments are final.\n- **A-002** New.\n")
    assert gated.cli("status") == 0
    _reverify(gated, range(2, 4))
    with pytest.raises(GateError, match="no approval tag"):
        approve(gated.repo, gated.task_dir, 1)


def test_wrong_message_is_stale_digest(gated):
    d = gate_digest(gated.repo, gated.task_dir, 1)
    gated.git.sign_tag(tag_name(gated.task, 1, d), tag_message(1, "0" * 64))
    with pytest.raises(GateError, match="stale digest"):
        approve(gated.repo, gated.task_dir, 1)


def test_step_not_verified(gated):
    assert gated.cli("rollback", "3") == 0
    with pytest.raises(GateError, match="step 3 is draft"):
        approve(gated.repo, gated.task_dir, 1)


def _signers(gated):
    return gated.repo / SIGNERS


def test_signers_uncommitted_change_refused(gated):
    _tag(gated)
    f = _signers(gated)
    f.write_text(f.read_text() + f"stranger {gated.git.pubs['stranger']}\n")
    with pytest.raises(GateError, match="allowed_signers has uncommitted changes"):
        approve(gated.repo, gated.task_dir, 1)


def test_signers_changed_by_unsigned_commit_refused(gated):
    f = _signers(gated)
    f.write_text(f.read_text() + f"stranger {gated.git.pubs['stranger']}\n")
    gated.git.commit_all("add stranger")
    _tag(gated)
    with pytest.raises(GateError, match="allowed_signers changed by unsigned or unauthorized commit"):
        approve(gated.repo, gated.task_dir, 1)


def test_signers_changed_by_signed_commit_accepted(gated):
    f = _signers(gated)
    f.write_text(f.read_text() + f"stranger {gated.git.pubs['stranger']}\n")
    gated.git.commit_all("add stranger", key="architect")
    _tag(gated)
    assert approve(gated.repo, gated.task_dir, 1) == "architect"


def test_summary_contains_command_and_paraphrase(gated):
    s = summary(gated.repo, gated.task_dir, 1)
    d = gate_digest(gated.repo, gated.task_dir, 1)
    assert f'git tag -s {tag_name(gated.task, 1, d)} -m "{tag_message(1, d)}"' in s
    assert "An order is charged at most once." in s and "Irreversible properties:" in s
    assert "Paying the same order twice must never take money twice." in s
    assert f"Digest: {d}" in s
    assert f"Gate 1 — {gated.task}" in s
    assert "New assumptions:\n- A-001" in s
    heads = ["Changed since last approval:", "Sources:", "New assumptions:",
             "Irreversible properties:", "Digest:", "To approve:"]
    assert [s.index(h) for h in heads] == sorted(s.index(h) for h in heads)
    assert "Cross-cutting" not in s


def test_summary_changed_vs_snapshot(gated):
    _tag(gated)
    approve(gated.repo, gated.task_dir, 1)
    reg = registry.load_registry(gated.repo)
    reg.properties[0].statement = "An order is charged exactly once."
    registry.save_registry(gated.repo, reg)
    s = summary(gated.repo, gated.task_dir, 1)
    changed = s.split("Changed since last approval:")[1].split("Sources:")[0]
    assert "INV-1" in changed and "INV-2" not in changed
    assert "New assumptions:\nnone" in s


def test_cross_cutting_listed_for_gate_2(gated):
    (gated.task_dir / "04-boundaries.md").write_text("# Boundaries\n")
    (gated.task_dir / "boundaries.yaml").write_text("crosscutting_mechanisms:\n  saga: {}\n")
    s = summary(gated.repo, gated.task_dir, 2)
    assert "Cross-cutting properties:" in s and "saga" in s


def test_cli_summary_and_approve_exit_codes(gated):
    assert gated.cli("summary", "1") == 0
    assert "Digest:" in gated.cli.out
    assert gated.cli("approve", "1") == 1
    assert "no approval tag" in gated.cli.err
    _tag(gated)
    assert gated.cli("approve", "1") == 0
    assert "approved by architect" in gated.cli.out
    assert gated.cli("approve", "9") == 3


def test_registry_status_follows_gate_1(gated):
    def statuses():
        return {p.status for p in registry.load_registry(gated.repo).properties}
    assert statuses() == {"draft"}
    _tag(gated)
    assert gated.cli("approve", "1") == 0
    assert statuses() == {"approved"}
    assert gated.cli("rollback", "3") == 0
    assert statuses() == {"draft"}
