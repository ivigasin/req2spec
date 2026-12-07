"""Final-review hardening: fingerprint coverage, journaled invalidations and refusals, and approvals
re-verified from their signed tags wherever they are used (never trusted from state.json)."""
import shutil

import pytest

from conftest import SHOP, SHOP_CONTAINER
from r2s import fm, gate as gate_mod, journal, paths, registry
from r2s.gate import approve, gate_digest, summary, tag_message, tag_name
from r2s.state import Status, load_state, save_state
from r2s.trace import trace

pytestmark = pytest.mark.tool


def _tag(gated, gate=1):
    d = gate_digest(gated.repo, gated.task_dir, gate)
    gated.git.sign_tag(tag_name(gated.task, gate, d), tag_message(gate, d), key="architect")
    return d


def _approve1(gated):
    _tag(gated)
    assert gated.cli("approve", "1") == 0, gated.cli.err


def _statuses(gated):
    return [load_state(gated.task_dir).steps[n].status for n in range(9)]


# --- I1: declarations.smt2 ----------------------------------------------------------------------

def test_declarations_edit_after_gate_1_reopens_step_3(gated):
    _approve1(gated)
    decl = gated.repo / "out" / "req2spec-registry" / "declarations.smt2"
    decl.write_text("(declare-const amount Int)\n")
    assert gated.cli("status") == 0
    s = _statuses(gated)
    assert s[3] is Status.DRAFT and all(x is Status.NOT_STARTED for x in s[4:])
    last = gated.cli.journal[-1]
    assert last["actor"] == "gatekeeper" and last["action"] == "invalidate"
    assert last["steps"] == [3, 4, 5, 6, 7, 8] and last["step"] == 3
    assert last["fingerprint"] and "step 3" in last["reason"]
    assert {p.status for p in registry.load_registry(gated.repo).properties} == {"draft"}


# --- I2: a newly appeared source ----------------------------------------------------------------

def test_new_epic_prd_after_gate_1_reopens_step_0(gated):
    _approve1(gated)
    run = gated.container / "prd-epic-order-payment"
    run.mkdir()
    (run / "prd-epic-order-payment.md").write_text(
        "---\ntemplate: prd-epic\n---\n# PRD\n\n## Requirements\n\n"
        "- **E01-REQ-01 — Receipt:** The system shall send a receipt.\n")
    assert gated.cli("status") == 0
    s = _statuses(gated)
    assert s[0] is Status.DRAFT and all(x is Status.NOT_STARTED for x in s[1:])
    assert gated.cli.journal[-1]["action"] == "invalidate"
    assert gated.cli.journal[-1]["steps"] == list(range(9))


def test_invalidation_journaled_once(gated):
    (gated.task_dir / "01-glossary.md").write_text("# Glossary\n\nChanged.\n")
    assert gated.cli("status") == 0
    assert gated.cli("status") == 0
    assert [e["action"] for e in gated.cli.journal].count("invalidate") == 1


# --- I4: refused approvals ------------------------------------------------------------------------

def test_refused_approval_journaled(gated):
    assert gated.cli("approve", "1") == 1
    last = gated.cli.journal[-1]
    assert last["action"] == "approve-refused" and last["gate"] == 1
    assert "no approval tag" in last["error"]


# --- I5: approvals re-verified at the point of use ------------------------------------------------

def _forge_approved(task_dir, step):
    state = load_state(task_dir)
    state.steps[step].status = Status.APPROVED
    save_state(task_dir, state)


def test_forged_gate_1_does_not_open_step_4(gated):
    _forge_approved(gated.task_dir, 3)
    assert gated.cli("start", "4") == 1
    assert "gate 1 not approved" in gated.cli.err and "no approval tag" in gated.cli.err
    assert {p.status for p in registry.load_registry(gated.repo).properties} == {"draft"}


def test_real_gate_1_opens_step_4(gated):
    _approve1(gated)
    assert gated.cli("start", "4") == 0, gated.cli.err
    assert {p.status for p in registry.load_registry(gated.repo).properties} == {"approved"}


def test_forged_gate_2_does_not_open_step_5(gated3):
    d = gate_digest(gated3.repo, gated3.task_dir, 2)
    gated3.git.run("tag", "-d", tag_name(gated3.task, 2, d))
    assert gated3.cli("rollback", "5") == 0
    assert gated3.cli("start", "5") == 1
    assert "gate 2 not approved" in gated3.cli.err


def test_gate_1_tag_also_needed_for_later_steps(gated3):
    d = gate_digest(gated3.repo, gated3.task_dir, 1)
    gated3.git.run("tag", "-d", tag_name(gated3.task, 1, d))
    assert gated3.cli("rollback", "6") == 0
    assert gated3.cli("start", "6") == 1
    assert "gate 1 not approved" in gated3.cli.err


def test_forged_gate_3_is_stale_for_trace_and_keeps_spec_draft(gated3):
    shutil.copytree(SHOP / SHOP_CONTAINER / "tickets", gated3.container / "tickets")
    d = gate_digest(gated3.repo, gated3.task_dir, 3)
    gated3.git.run("tag", "-d", tag_name(gated3.task, 3, d))
    _forge_approved(gated3.task_dir, 8)
    (f,) = trace(gated3.repo, gated3.task_dir)
    # no tag here: it cannot be told from "not fetched", so trace says it cannot verify, and the
    # draft spec is not upgraded
    assert f.code == "TR-STALE" and "gate 3 cannot be verified here" in f.detail
    assert "no approval tag" in f.detail
    assert gated3.cli("status") == 0
    spec = paths.spec_path(gated3.task_dir)
    assert fm.split(spec.read_text())[0]["status"] == "draft"


def test_forged_gate_3_with_bad_tag_is_refused(gated3):
    shutil.copytree(SHOP / SHOP_CONTAINER / "tickets", gated3.container / "tickets")
    d = gate_digest(gated3.repo, gated3.task_dir, 3)
    name = tag_name(gated3.task, 3, d)
    gated3.git.run("tag", "-d", name)
    gated3.git.sign_tag(name, tag_message(3, d), key="stranger")
    _forge_approved(gated3.task_dir, 8)
    (f,) = trace(gated3.repo, gated3.task_dir)
    assert f.code == "TR-STALE" and "gate 3 not approved: signature not valid" in f.detail


def test_real_gate_3_marks_spec_approved(gated3):
    assert gated3.cli("approve", "3") == 0, gated3.cli.err
    spec = paths.spec_path(gated3.task_dir)
    assert fm.split(spec.read_text())[0]["status"] == "approved"


# --- I6: the printed tag command pins the signing program ----------------------------------------

def test_summary_prints_pinned_tag_command(gated):
    s = summary(gated.repo, gated.task_dir, 1)
    d = gate_digest(gated.repo, gated.task_dir, 1)
    keygen = gate_mod._ssh_keygen()
    want = (f"git -c gpg.format=ssh -c gpg.ssh.program={keygen} tag -s "
            f'{tag_name(gated.task, 1, d)} -m "{tag_message(1, d)}"')
    assert want in s.splitlines()


# --- summary: non-properties and changed step outputs --------------------------------------------

def test_summary_lists_non_properties(gated):
    s = summary(gated.repo, gated.task_dir, 1)
    block = s.split("Not formalized:")[1].split("\n\n")[0]
    assert "- CAP-1: UI wish" in block


def test_summary_gate_2_lists_changed_step_outputs(gated):
    _approve1(gated)
    assert gated.cli("start", "4") == 0, gated.cli.err
    gated.cli.write("04-boundaries.md", "# Boundaries\n")
    gated.cli.write("boundaries.yaml", "chosen: A\n")
    assert gated.cli("check", "4") == 0, gated.cli.err
    _tag(gated, 2)
    assert gated.cli("approve", "2") == 0, gated.cli.err
    gated.cli.write("boundaries.yaml", "chosen: B\n")
    s = summary(gated.repo, gated.task_dir, 2)
    changed = s.split("Changed since last approval:")[1].split("Sources:")[0]
    assert "step 4 boundaries" in changed and "step 3" not in changed


# --- N2: verification that cannot run never downgrades ------------------------------------------

def _spec_status(g):
    return fm.split(paths.spec_path(g.task_dir).read_text())[0]["status"]


def _reg_statuses(g):
    return {p.status for p in registry.load_registry(g.repo).properties}


def test_no_trusted_key_here_keeps_committed_approval(gated3):
    """A teammate or CI account without req2spec.trustedKey: nothing is downgraded, and start and
    trace say verification cannot run here."""
    assert gated3.cli("approve", "3") == 0, gated3.cli.err
    assert _spec_status(gated3) == "approved" and _reg_statuses(gated3) == {"approved"}
    gated3.git.set_trusted_key(None)
    assert gated3.cli("status") == 0
    assert _spec_status(gated3) == "approved" and _reg_statuses(gated3) == {"approved"}
    shutil.copytree(SHOP / SHOP_CONTAINER / "tickets", gated3.container / "tickets")
    gate_mod.clear_cache()
    (f,) = trace(gated3.repo, gated3.task_dir)
    assert f.code == "TR-STALE" and "cannot be verified here" in f.detail
    assert "no trusted key" in f.detail
    assert gated3.cli("rollback", "6") == 0
    assert gated3.cli("start", "6") == 1
    assert "cannot be verified here" in gated3.cli.err and "no trusted key" in gated3.cli.err


def test_missing_ssh_keygen_keeps_committed_approval(gated3, monkeypatch):
    assert gated3.cli("approve", "3") == 0, gated3.cli.err
    real = gate_mod._which
    monkeypatch.setattr(gate_mod, "_which", lambda n: None if n == "ssh-keygen" else real(n))
    assert gated3.cli("status") == 0
    assert _spec_status(gated3) == "approved" and _reg_statuses(gated3) == {"approved"}


def test_refused_signature_downgrades(gated3):
    """A tag that is present and verified as bad (signed by a stranger) is a definite refusal."""
    assert gated3.cli("approve", "3") == 0, gated3.cli.err
    d = gate_digest(gated3.repo, gated3.task_dir, 3)
    name = tag_name(gated3.task, 3, d)
    gated3.git.run("tag", "-d", name)
    gated3.git.sign_tag(name, tag_message(3, d), key="stranger")
    assert gated3.cli("status") == 0
    assert _spec_status(gated3) == "draft"


# --- N1: hidden model files ------------------------------------------------------------------------

def test_hidden_model_file_edit_reopens_step_5(gated3):
    assert gated3.cli("rollback", "5") == 0
    gated3.cli.write("model/.x.als", "sig X {}\n")
    assert gated3.cli("check", "5") == 0, gated3.cli.err   # `passing` fake checks
    gated3.cli.write("model/.x.als", "sig Y {}\n")
    assert gated3.cli("status") == 0
    assert load_state(gated3.task_dir).steps[5].status is Status.DRAFT


# --- nits ------------------------------------------------------------------------------------------

def test_tag_command_quotes_keygen_path():
    cmd = gate_mod.tag_command("/opt/my tools/ssh-keygen", "req2spec/t/gate-1-abc", "gate=1 digest=x")
    assert "gpg.ssh.program='/opt/my tools/ssh-keygen' tag -s" in cmd
