import shutil

import pytest

from conftest import SHOP, SHOP_CONTAINER
from r2s import paths
from r2s.boundaries import CrossResult, Variant, crosscutting, load_boundaries, write_facts

TASK = "epic-order-payment"


@pytest.fixture
def task_repo(tmp_path):
    """A copy of the shop fixture valid for step 4 (overrides the root task_repo)."""
    repo = tmp_path / "shop4"
    shutil.copytree(SHOP, repo)
    return repo, paths.run_dir(repo / SHOP_CONTAINER), None


def test_load_boundaries(task_repo):
    _, task_dir, _ = task_repo
    b = load_boundaries(task_dir)
    assert [v.name for v in b.variants] == ["A", "B"]
    assert b.variants[0].modules["payments"] == ["payment.refund"]
    assert b.chosen == "A"
    assert b.mechanisms == {"E01-REQ-04": "saga"}


@pytest.mark.parametrize("name", ["..", "x/y", "", ".", "a b", "A" * 33])
def test_write_facts_refuses_bad_name(task_repo, name):
    repo, _, _ = task_repo
    with pytest.raises(ValueError):
        write_facts(repo, TASK, Variant(name, {"m": ["i"]}))
    assert not (paths.registry_dir(repo) / "facts").exists()


def test_load_boundaries_missing_file(tmp_path):
    b = load_boundaries(tmp_path)
    assert b.variants == () and b.chosen is None and b.mechanisms == {}


def test_write_facts_replaces_stale_contents(task_repo):
    repo, task_dir, _ = task_repo
    b = load_boundaries(task_dir)
    d = write_facts(repo, TASK, b.variants[0])
    assert d == paths.registry_dir(repo) / "facts" / TASK / "A"
    (d / "stale.facts").write_text("x\ty\n")
    d = write_facts(repo, TASK, b.variants[0])
    assert not (d / "stale.facts").exists()
    reads = (d / "reads.facts").read_text().splitlines()
    assert "E01-REQ-04\torder.status" in reads and "E01-REQ-04\tpayment.refund" in reads
    owns = (d / "owns.facts").read_text().splitlines()
    assert "payments\tpayment.refund" in owns and "orders\torder.status" in owns


@pytest.mark.tool
def test_crosscutting_computed(task_repo):
    repo, task_dir, _ = task_repo
    b = load_boundaries(task_dir)
    assert crosscutting(repo, TASK, b.variants[0]).crosscutting == frozenset({"E01-REQ-04"})
    assert crosscutting(repo, TASK, b.variants[1]).crosscutting == frozenset()


@pytest.mark.tool
def test_unowned_and_multi_owned_reported(task_repo):
    repo, _, _ = task_repo
    v = Variant("X", {"orders": ["order.status", "payment.charge"],
                      "payments": ["payment.charge", "payment.refund"]})
    res = crosscutting(repo, TASK, v)
    assert isinstance(res, CrossResult)
    assert ("E01-REQ-03", "charge.declined") in res.unowned
    assert res.multi_owned == frozenset({"payment.charge"})
