from r2s import registry
from r2s.checks import CHECKS
from r2s.checks.step7 import check7


def set_prop(task_repo, pid, **fields):
    repo = task_repo[0]
    reg = registry.load_registry(repo)
    p = next(p for p in reg.properties if p.id == pid and p.task == "epic-order-payment")
    for k, v in fields.items():
        setattr(p, k, v)
    registry.save_registry(repo, reg)


def errors(task_repo):
    r = check7(*task_repo[:2])
    assert not r.ok
    return list(r.errors)


def test_registered():
    assert CHECKS[7] is check7


def test_step7_valid(task_repo):
    r = check7(*task_repo[:2])
    assert r.ok, r.errors


def test_s7_irreversible_needs_l2_l3(task_repo):
    set_prop(task_repo, "INV-1", levels=["L2"], checks=["L2: x"])
    assert "S7-MIN-LEVEL INV-1 needs L2+L3" in errors(task_repo)


def test_s7_irreversible_concurrent_needs_l4(task_repo):
    set_prop(task_repo, "INV-1", levels=["L2", "L3"], checks=["L2: x", "L3: y"])
    errs = errors(task_repo)
    assert "S7-MIN-LEVEL INV-1 needs L4" in errs
    assert "S7-MIN-LEVEL INV-1 needs L2+L3" not in errs


def test_s7_both_min_lines_together(task_repo):
    set_prop(task_repo, "INV-1", levels=["L1"], checks=["L1: x"])
    errs = errors(task_repo)
    assert "S7-MIN-LEVEL INV-1 needs L2+L3" in errs and "S7-MIN-LEVEL INV-1 needs L4" in errs


def test_s7_reversible_needs_no_minimum(task_repo):
    set_prop(task_repo, "E01-REQ-01", levels=["L1"], checks=["L1: x"])
    assert check7(*task_repo[:2]).ok


def test_s7_l5_rejected(task_repo):
    set_prop(task_repo, "INV-1", levels=["L2", "L3", "L4", "L5"],
             checks=["L2: a", "L3: b", "L4: c", "L5: d"])
    assert "S7-BAD-LEVEL INV-1 L5 L5 is not available in v1" in errors(task_repo)


def test_s7_unknown_level(task_repo):
    set_prop(task_repo, "E01-REQ-01", levels=["L1", "X9"], checks=["L1: a", "X9: b"])
    assert "S7-BAD-LEVEL E01-REQ-01 X9" in errors(task_repo)


def test_s7_bad_enforcement(task_repo):
    set_prop(task_repo, "E01-REQ-01", enforced_by="magic")
    assert "S7-BAD-ENFORCEMENT E01-REQ-01" in errors(task_repo)


def test_s7_level_without_check(task_repo):
    set_prop(task_repo, "E01-REQ-01", levels=["L1", "L2"], checks=["L1: a"])
    assert "S7-CHECK-LEVEL E01-REQ-01 L2" in errors(task_repo)


def test_s7_check_with_undeclared_level_is_fine(task_repo):
    set_prop(task_repo, "E01-REQ-01", levels=["L1"], checks=["L1: a", "L3: b"])
    assert check7(*task_repo[:2]).ok


def test_s7_empty_fields(task_repo):
    set_prop(task_repo, "E01-REQ-01", enforced_by=None, levels=[], checks=[])
    errs = errors(task_repo)
    assert "S7-NO-ENFORCEMENT E01-REQ-01" in errs
    assert "S7-NO-LEVELS E01-REQ-01" in errs
    assert "S7-NO-CHECKS E01-REQ-01" in errs


def test_s7_other_tasks_ignored(task_repo):
    repo = task_repo[0]
    reg = registry.load_registry(repo)
    reg.properties.append(registry.Property(id="X-1", task="epic-other"))
    registry.save_registry(repo, reg)
    assert check7(*task_repo[:2]).ok
