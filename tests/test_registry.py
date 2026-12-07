from dataclasses import replace

import pytest

from r2s.registry import (Property, alloy_name, base_id, load_registry, projection,
                          save_registry, validate_schema)


def test_valid_registry_has_no_errors(reg_repo):
    assert validate_schema(load_registry(reg_repo)) == []


def test_missing_file_is_empty(project):
    assert load_registry(project[0]).properties == []


def test_same_id_in_two_tasks_is_allowed(reg_repo):
    reg = load_registry(reg_repo)
    reg.properties.append(replace(reg.properties[0], task="epic-other"))
    assert validate_schema(reg) == []


def test_duplicate_id_in_one_task(reg_repo):
    reg = load_registry(reg_repo)
    reg.properties.append(replace(reg.properties[0]))
    assert any(e.startswith("REG-DUP-ID epic-order-payment INV-1") for e in validate_schema(reg))


@pytest.mark.parametrize("bad", ["inv-1", "INV-1.", "INV-1.a", "E2E", "order paid"])
def test_bad_ids(reg_repo, bad):
    reg = load_registry(reg_repo)
    reg.properties[0].id = bad
    assert any(e.startswith("REG-BAD-ID") for e in validate_schema(reg))


def test_no_source_rejected(reg_repo):
    reg = load_registry(reg_repo)
    reg.properties[0].sources = []
    assert any(e.startswith("REG-NO-SOURCE INV-1") for e in validate_schema(reg))


def test_other_error_codes(reg_repo):
    reg = load_registry(reg_repo)
    p = reg.properties[0]
    p.kind, p.formal_lang, p.statement, p.task = "x", "y", " ", ""
    codes = {e.split()[0] for e in validate_schema(reg)}
    assert {"REG-KIND", "REG-LANG", "REG-NO-STATEMENT", "REG-NO-TASK"} <= codes


def test_save_load_roundtrip_sorted(reg_repo):
    reg = load_registry(reg_repo)
    reg.properties.reverse()
    save_registry(reg_repo, reg)
    again = load_registry(reg_repo)
    assert [p.id for p in again.properties] == ["INV-1", "INV-2"]
    assert again.properties[0] == reg.properties[1]
    assert again.non_properties == reg.non_properties


def test_projection_ignores_other_tasks(reg_repo):
    reg = load_registry(reg_repo)
    before = projection(reg, "epic-order-payment", 3)
    reg.properties.append(Property(id="INV-900", task="epic-other", statement="x", kind="invariant",
                                   formal="x", formal_lang="alloy", sources=["INV-900"]))
    assert projection(reg, "epic-order-payment", 3) == before


def test_projection_is_per_step(reg_repo):
    reg = load_registry(reg_repo)
    s3, s4 = projection(reg, "epic-order-payment", 3), projection(reg, "epic-order-payment", 4)
    reg.properties[0].owner_module = "billing"
    assert projection(reg, "epic-order-payment", 3) == s3
    assert projection(reg, "epic-order-payment", 4) != s4


def test_projection_step3_includes_non_properties(reg_repo):
    reg = load_registry(reg_repo)
    assert b'"CAP-1"' in projection(reg, "epic-order-payment", 3)
    assert b'"CAP-1"' not in projection(reg, "epic-order-payment", 4)


def test_fixture_statement(reg_repo):
    assert load_registry(reg_repo).properties[0].statement == "An order is charged at most once."


def test_ids():
    assert base_id("E01-REQ-03.2") == "E01-REQ-03" and base_id("INV-1") == "INV-1"
    assert alloy_name("E01-REQ-03.2") == "E01_REQ_03_2" and alloy_name("INV-1") == "INV_1"


def test_approved_status_loads_as_final(project):
    root = project[0]
    reg_dir = root / "out" / "req2spec-registry"
    reg_dir.mkdir(parents=True)
    (reg_dir / "properties.yaml").write_text(
        "properties:\n- id: INV-1\n  task: epic-x\n  statement: s\n  status: approved\n")
    assert load_registry(root).properties[0].status == "final"
