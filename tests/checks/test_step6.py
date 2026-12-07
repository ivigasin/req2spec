import pytest
import yaml

from r2s import registry
from r2s.checks import CHECKS
from r2s.checks.step6 import check6
from r2s.errors import ToolError

pytestmark = pytest.mark.tool


def _errors(task_repo):
    r = check6(*task_repo[:2])
    assert not r.ok
    return list(r.errors)


def test_registered():
    assert CHECKS[6] is check6


def test_step6_valid_writes_log(task_repo):
    repo, task_dir, _ = task_repo
    r = check6(repo, task_dir)
    assert r.ok, r.errors
    log = (task_dir / "06-verification.md").read_text()
    assert log.startswith("# Verification log: epic-order-payment\n")
    assert "| Property | Tool | Command | Scope | Result |" in log
    assert "| INV-1 | Alloy |" in log and "for 4 but 10 steps" in log and "no counterexample" in log
    assert "| INV-1 | Alloy | check INV_1 (model/order.als) | for 4 but 10 steps | no counterexample |" in log
    assert "| INV-1 | Alloy | negative: check INV_1 (model/negative/INV_1.als) | for 4 but 10 steps | counterexample |" in log
    assert "negative/INV_1.als) | for 4 but 10 steps | no counterexample" not in log
    assert "check E01_REQ_01 (model/negative/INV_1.als)" not in log
    assert "witness_INV_1 (model/negative" not in log
    assert "| INV-1 | Alloy | run witness_INV_1 (model/order.als) | for 4 but 10 steps | satisfiable |" in log
    assert "| INV-2 | Z3 | scenario | — | satisfiable |" in log
    assert "{" not in log


def test_step6_tool_error_leaves_no_stale_log(task_repo, monkeypatch):
    repo, task_dir, _ = task_repo
    assert check6(repo, task_dir).ok
    assert (task_dir / "06-verification.md").is_file()
    monkeypatch.setenv("REQ2SPEC_ALLOY_JAR", "/nonexistent.jar")
    with pytest.raises(ToolError):
        check6(repo, task_dir)
    assert not (task_dir / "06-verification.md").exists()


def test_step6_log_is_deterministic(task_repo):
    repo, task_dir, _ = task_repo
    check6(repo, task_dir)
    first = (task_dir / "06-verification.md").read_bytes()
    check6(repo, task_dir)
    assert (task_dir / "06-verification.md").read_bytes() == first


def test_s6_counterexample(task_repo):
    _, task_dir, _ = task_repo
    model = task_dir / "model"
    (model / "order.als").write_text((model / "negative" / "INV_1.als").read_text())
    errors = _errors(task_repo)
    assert "S6-COUNTEREXAMPLE INV-1 model/order.als for 4 but 10 steps" in errors
    assert "counterexample" in (task_dir / "06-verification.md").read_text()


def test_s6_vacuous(task_repo):
    _, task_dir, _ = task_repo
    f = task_dir / "model" / "order.als"
    text = f.read_text()
    old = "run witness_INV_1 { eventually some o: Order | o.state = Paid }"
    assert old in text
    f.write_text(text.replace(old, "run witness_INV_1 { some o: Order | o.state = Paid and o.state = Open }"))
    assert _errors(task_repo) == ["S6-VACUOUS INV-1"]


def test_s6_negative_passes(task_repo):
    _, task_dir, _ = task_repo
    model = task_dir / "model"
    (model / "negative" / "INV_1.als").write_text((model / "order.als").read_text())
    assert _errors(task_repo) == ["S6-NEGATIVE-PASSES INV-1"]


def test_s6_z3_failure(task_repo):
    repo, task_dir, _ = task_repo
    f = repo / "out" / "req2spec-registry" / "properties.yaml"
    data = yaml.safe_load(f.read_text(encoding="utf-8"))
    p = next(p for p in data["properties"] if p["id"] == "INV-2")
    p["violating_scenario_smt"] = "(assert (not cancelled))"
    f.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    errors = _errors(task_repo)
    assert len(errors) == 1 and errors[0].startswith("S6-Z3 INV-2: ")
    assert "| INV-2 | Z3 | scenario | — | unsatisfiable |" in (task_dir / "06-verification.md").read_text()


def test_check6_overwrites_log(task_repo):
    repo, task_dir, _ = task_repo
    log = task_dir / "06-verification.md"
    log.write_text("hand edit\n")
    assert check6(repo, task_dir).ok
    assert "hand edit" not in log.read_text()


def test_check6_tool_error_propagates(task_repo, monkeypatch):
    monkeypatch.setenv("REQ2SPEC_ALLOY_JAR", "/nonexistent.jar")
    log = task_repo[1] / "06-verification.md"
    log.unlink()  # the fixture ships a generated log
    with pytest.raises(ToolError):
        check6(*task_repo[:2])
    assert not log.exists()


def test_s6_negative_without_own_check(task_repo):
    _, task_dir, _ = task_repo
    f = task_dir / "model" / "negative" / "INV_1.als"
    f.write_text(f.read_text().replace("check INV_1 for 4 but 10 steps\n", ""))
    assert _errors(task_repo) == ["S6-NEGATIVE-PASSES INV-1 (no check INV_1)"]


def test_s6_guard_second_event_that_charges_a_paid_order(task_repo):
    """A new event `retry` charges a Paid order: E01-REQ-01 must find it."""
    _, task_dir, _ = task_repo
    f = task_dir / "model" / "order.als"
    text = f.read_text()
    assert "or cancel[o])" in text
    text = text.replace("or cancel[o])", "or cancel[o] or retry[o])")
    text += """
pred retry[o: Order] {
  o.state = Paid
  o.state' = Paid
  some c: Charge | c not in Order.charges and o.charges' = o.charges + c
  all p: Order - o | p.state' = p.state and p.charges' = p.charges
  no Declined'
}
"""
    f.write_text(text)
    errors = _errors(task_repo)
    assert any(e.startswith("S6-COUNTEREXAMPLE E01-REQ-01 model/order.als ") for e in errors)


def test_fixture_verification_log_is_current(task_repo):
    """The committed tests/fixtures/shop 06-verification.md is what a fresh check6 produces."""
    from conftest import SHOP, SHOP_CONTAINER
    from r2s import paths
    committed = (paths.run_dir(SHOP / SHOP_CONTAINER) / "06-verification.md").read_bytes()
    repo, task_dir, _ = task_repo
    (task_dir / "06-verification.md").unlink(missing_ok=True)
    assert check6(repo, task_dir).ok
    assert (task_dir / "06-verification.md").read_bytes() == committed
