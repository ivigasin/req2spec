from r2s import paths, state
from r2s.checks import CHECKS, CheckResult
from r2s.cli import main
from r2s.errors import ToolError
from r2s.state import Status

REQ = "---\nsources: []\n---\nx"


def _args(repo, container):
    return ["--project-root", str(repo), "--container", paths.rel(repo, container)]


def test_init_creates_state(project):
    repo, c = project
    args = _args(repo, c)
    assert main([*args, "init"]) == 0
    assert (c / "formal-spec-order-payment" / "state.json").exists()
    assert main([*args, "init"]) == 1


def test_init_refuses_reused_task_name(project, capsys):
    repo, c = project
    assert main([*_args(repo, c), "init"]) == 0
    other = repo / "out" / "initiative-b" / "tickets" / "epic-order-payment"
    other.mkdir(parents=True)
    capsys.readouterr()
    assert main([*_args(repo, other), "init"]) == 1
    err = capsys.readouterr().err
    assert "task name epic-order-payment already used by out/initiative-shop/tickets/epic-order-payment" in err
    assert not (other / "formal-spec-order-payment" / "state.json").exists()


def test_no_container_is_usage_error(project, monkeypatch):
    monkeypatch.delenv("REQ2SPEC_CONTAINER", raising=False)
    assert main(["--project-root", str(project[0]), "status"]) == 3


def test_container_from_env(project, monkeypatch):
    repo, c = project
    monkeypatch.setenv("REQ2SPEC_CONTAINER", paths.rel(repo, c))
    assert main(["--project-root", str(repo), "init"]) == 0


def test_container_must_be_a_bmad_container(project):
    repo, _ = project
    bad = repo / "out" / "initiative-shop" / "prd-shop"
    bad.mkdir(parents=True)
    assert main(["--project-root", str(repo), "--container", paths.rel(repo, bad), "status"]) == 3


def test_missing_container_folder_is_usage_error(project):
    repo, _ = project
    assert main(["--project-root", str(repo), "--container", "out/epic-nope", "status"]) == 3


def test_argparse_error_exits_3(project):
    assert main(["--project-root", str(project[0]), "bogus"]) == 3


def test_start_refused_out_of_order(cli):
    assert cli("start", "1") == 1
    assert "step 0 is not_started" in cli.err


def test_start_sets_draft_and_journals(cli):
    assert cli("start", "0") == 0
    assert cli.state.steps[0].status is Status.DRAFT
    assert cli.journal[-1]["action"] == "start" and cli.journal[-1]["actor"] == "agent"


def test_check_sets_verified_and_journals(cli, passing):
    cli("start", "0")
    cli.write("00-requirements.md", REQ)
    assert cli("check", "0") == 0
    assert cli.state.steps[0].status is Status.VERIFIED
    assert cli.state.steps[0].fingerprint
    assert cli.journal[-1]["action"] == "check"


def test_check_prints_info(cli, monkeypatch):
    monkeypatch.setitem(CHECKS, 0, lambda r, t: CheckResult(True, info=("note one",)))
    cli("start", "0")
    cli.write("00-requirements.md", REQ)
    assert cli("check", "0") == 0
    assert "note one" in cli.out


def test_check_keeps_approved_when_fingerprint_unchanged(cli, passing):
    cli("start", "0")
    cli.write("00-requirements.md", REQ)
    cli("check", "0")
    st = cli.state
    st.steps[0].status = Status.APPROVED
    state.save_state(cli.task_dir, st)
    assert cli("check", "0") == 0
    assert cli.state.steps[0].status is Status.APPROVED


def test_check_refused_when_not_started(cli, passing):
    assert cli("check", "0") == 1
    assert cli.state.steps[0].status is Status.NOT_STARTED


def test_check_without_registered_check(cli, monkeypatch):
    monkeypatch.delitem(CHECKS, 0, raising=False)
    cli("start", "0")
    assert cli("check", "0") == 1
    assert "no check registered for step 0" in cli.err
    assert cli.state.steps[0].status is Status.DRAFT


def test_check_missing_outputs_fails(cli, passing):
    cli("start", "0")
    assert cli("check", "0") == 1
    assert "no outputs for step 0" in cli.err
    assert cli.state.steps[0].status is Status.DRAFT


def test_start_reruns_previous_check(cli, passing, monkeypatch):
    cli("start", "0")
    cli.write("00-requirements.md", REQ)
    cli("check", "0")
    monkeypatch.setitem(CHECKS, 0, lambda r, t: CheckResult(False, ("S0-EMPTY",)))
    assert cli("start", "1") == 1
    assert "step 0 no longer passes" in cli.err
    assert cli.state.steps[1].status is Status.NOT_STARTED


def test_start_rerun_tool_error_exit_2(cli, passing, monkeypatch):
    cli("start", "0")
    cli.write("00-requirements.md", REQ)
    cli("check", "0")

    def boom(r, t):
        raise ToolError("Alloy: jar not found")
    monkeypatch.setitem(CHECKS, 0, boom)
    assert cli("start", "1") == 2 and "Alloy" in cli.err
    assert cli.state.steps[1].status is Status.NOT_STARTED


def test_check_failure_prints_codes(cli, monkeypatch):
    monkeypatch.setitem(CHECKS, 0, lambda r, t: CheckResult(False, ("S0-EMPTY",)))
    cli("start", "0")
    assert cli("check", "0") == 1 and "S0-EMPTY" in cli.err
    assert cli.state.steps[0].status is Status.DRAFT


def test_check_tool_error_exit_2(cli, monkeypatch):
    def boom(r, t):
        raise ToolError("Alloy: jar not found")
    monkeypatch.setitem(CHECKS, 0, boom)
    cli("start", "0")
    assert cli("check", "0") == 2 and "Alloy" in cli.err
    assert cli.state.steps[0].status is Status.DRAFT


def test_rollback_resets_later_steps(cli, passing):
    cli("start", "0")
    cli.write("00-requirements.md", REQ)
    cli("check", "0")
    cli("start", "1")
    assert cli("rollback", "0") == 0
    st = cli.state
    assert st.steps[0].status is Status.DRAFT and st.steps[0].fingerprint is None
    assert st.steps[1].status is Status.NOT_STARTED
    assert cli.journal[-1]["action"] == "rollback" and cli.journal[-1]["step"] == 0


def test_rollback_unknown_step(cli):
    assert cli("rollback", "9") == 3


def test_status_lists_nine_steps(cli):
    cli("status")
    lines = cli.out.strip().splitlines()
    assert len(lines) == 9
    assert lines[0] == "0 intake        not_started"


def test_status_without_init_is_refused(project):
    repo, c = project
    assert main([*_args(repo, c), "status"]) == 1


def _verified_step0(cli):
    cli("start", "0")
    cli.write("00-requirements.md", REQ)
    assert cli("check", "0") == 0


def test_start_refused_on_verified_step(cli, passing):
    _verified_step0(cli)
    before = cli.state
    assert cli("start", "0") == 1
    assert "step 0 is verified; use rollback 0" in cli.err
    assert cli.state == before


def test_start_refused_on_approved_step(cli, passing):
    _verified_step0(cli)
    st = cli.state
    st.steps[0].status = Status.APPROVED
    state.save_state(cli.task_dir, st)
    assert cli("start", "0") == 1
    assert "step 0 is approved; use rollback 0" in cli.err
    assert cli.state.steps[0].status is Status.APPROVED


def test_start_allowed_after_rollback_and_from_draft(cli, passing):
    _verified_step0(cli)
    assert cli("rollback", "0") == 0
    assert cli.state.steps[0].status is Status.DRAFT
    assert cli("start", "0") == 0
    assert cli("start", "0") == 0
