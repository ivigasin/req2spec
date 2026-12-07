import re

import pytest
import yaml

from r2s import registry
from r2s.checks import CHECKS
from r2s.checks.step3 import check3
from r2s.checks.step4 import check4

pytestmark = pytest.mark.tool

TASK = "epic-order-payment"


def _edit_b(task_dir, fn):
    f = task_dir / "boundaries.yaml"
    data = yaml.safe_load(f.read_text(encoding="utf-8"))
    fn(data)
    f.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def _edit_prop(repo, pid, **changes):
    reg = registry.load_registry(repo)
    p = next(p for p in reg.properties if p.id == pid and p.task == TASK)
    for k, v in changes.items():
        setattr(p, k, v)
    registry.save_registry(repo, reg)


def _errors(task_repo):
    r = check4(*task_repo[:2])
    assert not r.ok
    return list(r.errors)


def test_registered():
    assert CHECKS[4] is check4


def test_step4_valid_fixture(task_repo):
    r = check4(*task_repo[:2])
    assert r.ok, r.errors
    assert list(r.info) == ["variant A: cross-cutting E01-REQ-04", "variant B: cross-cutting none"]


def test_fixture_still_passes_step3(task_repo):
    assert check3(*task_repo[:2]).ok


def test_s4_no_footprint(task_repo):
    _edit_prop(task_repo[0], "INV-1", footprint=[])
    assert "S4-NO-FOOTPRINT INV-1" in _errors(task_repo)


def test_s4_single_variant(task_repo):
    _edit_b(task_repo[1], lambda d: d["variants"].pop())
    assert any(e.startswith("S4-VARIANTS") for e in _errors(task_repo))


def test_s4_unowned_and_multi_owned(task_repo):
    def edit(d):
        d["variants"][0]["modules"]["payments"].append("order.status")
        d["variants"][1]["modules"]["orders"].remove("charge.declined")
    _edit_b(task_repo[1], edit)
    errs = _errors(task_repo)
    assert "S4-MULTI-OWNED A order.status" in errs
    assert "S4-UNOWNED B E01-REQ-03 charge.declined" in errs


def test_s4_no_choice(task_repo):
    _edit_b(task_repo[1], lambda d: d.pop("chosen"))
    assert "S4-NO-CHOICE" in _errors(task_repo)


def test_s4_unknown_choice(task_repo):
    _edit_b(task_repo[1], lambda d: d.update(chosen="Z"))
    assert "S4-NO-CHOICE" in _errors(task_repo)


def test_s4_missing_mechanism_for_crosscutting(task_repo):
    _edit_b(task_repo[1], lambda d: d.update(crosscutting_mechanisms={}))
    assert "S4-NO-MECHANISM E01-REQ-04" in _errors(task_repo)


def test_s4_mechanism_for_non_crosscutting_is_fine(task_repo):
    _edit_b(task_repo[1], lambda d: d["crosscutting_mechanisms"].update({"INV-1": "saga"}))
    assert check4(*task_repo[:2]).ok


def test_s4_bad_mechanism(task_repo):
    _edit_b(task_repo[1], lambda d: d["crosscutting_mechanisms"].update({"E01-REQ-04": "magic"}))
    assert "S4-BAD-MECHANISM E01-REQ-04" in _errors(task_repo)


def test_s4_wrong_owner(task_repo):
    _edit_prop(task_repo[0], "E01-REQ-04", owner_module="nowhere")
    assert "S4-OWNER E01-REQ-04" in _errors(task_repo)


def test_s4_missing_owner(task_repo):
    _edit_prop(task_repo[0], "INV-1", owner_module=None)
    assert "S4-OWNER INV-1" in _errors(task_repo)


def test_s4_non_crosscutting_owner_must_own_footprint(task_repo):
    _edit_prop(task_repo[0], "INV-1", owner_module="payments")
    assert "S4-OWNER INV-1" in _errors(task_repo)


def test_s4_doc_missing_decision(task_repo):
    doc = task_repo[1] / "04-boundaries.md"
    doc.write_text(re.sub(r"## Decision.*", "", doc.read_text(encoding="utf-8"), flags=re.S))
    assert any(e.startswith("S4-DOC") for e in _errors(task_repo))


def test_s4_doc_missing_variant_section(task_repo):
    doc = task_repo[1] / "04-boundaries.md"
    doc.write_text(doc.read_text(encoding="utf-8").replace("## Variant B", "## Other"))
    assert any(e.startswith("S4-DOC") and "Variant B" in e for e in _errors(task_repo))


def test_s4_doc_decision_names_wrong_variant(task_repo):
    doc = task_repo[1] / "04-boundaries.md"
    doc.write_text(doc.read_text(encoding="utf-8").replace("Variant A. The only", "The only"))
    assert any(e.startswith("S4-DOC") for e in _errors(task_repo))


def test_s4_bad_variant_name(task_repo):
    _edit_b(task_repo[1], lambda d: d["variants"][0].update(name=".."))
    assert "S4-VARIANTS bad name '..'" in _errors(task_repo)
    assert not (task_repo[0] / "out" / "req2spec-registry" / "facts" / TASK).exists()


def test_s4_slash_variant_name(task_repo):
    _edit_b(task_repo[1], lambda d: d["variants"][0].update(name="x/y"))
    assert "S4-VARIANTS bad name 'x/y'" in _errors(task_repo)


def test_s4_duplicate_variant_name(task_repo):
    _edit_b(task_repo[1], lambda d: d["variants"][1].update(name="A"))
    assert "S4-VARIANTS duplicate A" in _errors(task_repo)


def test_s4_four_variants(task_repo):
    def edit(d):
        d["variants"] += [{"name": "C", "modules": {"orders": ["order.status"]}},
                          {"name": "D", "modules": {"orders": ["order.status"]}}]
    _edit_b(task_repo[1], edit)
    assert any(e.startswith("S4-VARIANTS") for e in _errors(task_repo))


def test_s4_malformed_boundaries_yaml(task_repo):
    (task_repo[1] / "boundaries.yaml").write_text("- just\n- a list\n", encoding="utf-8")
    assert any(e.startswith("S4-VARIANTS") for e in _errors(task_repo))


def test_s4_doc_file_missing(task_repo):
    (task_repo[1] / "04-boundaries.md").unlink()
    assert any(e.startswith("S4-DOC") for e in _errors(task_repo))


def test_s4_doc_decision_stray_letter_does_not_count(task_repo):
    doc = task_repo[1] / "04-boundaries.md"
    text = doc.read_text(encoding="utf-8")
    text = re.sub(r"## Decision.*", "## Decision\n\nA saga handles it. Variant B wins.\n", text, flags=re.S)
    doc.write_text(text)
    assert any(e.startswith("S4-DOC") for e in _errors(task_repo))


def test_s4_crosscutting_owner_not_in_chosen_variant(task_repo):
    _edit_prop(task_repo[0], "E01-REQ-04", owner_module="shipping")
    assert "S4-OWNER E01-REQ-04" in _errors(task_repo)


def test_shop_non_properties_are_well_formed(task_repo):
    reg = registry.load_registry(task_repo[0])
    assert reg.non_properties
    for n in reg.non_properties:
        assert set(n) == {"id", "task", "reason"}, n
        assert len(n["reason"].split()) > 1, n


@pytest.mark.parametrize("bad", ["order.status\tx", "order.status\nowns(m, i)", "a\rb"])
def test_s4_facts_reject_tab_newline_cr_in_footprint(task_repo, bad):
    _edit_prop(task_repo[0], "INV-1", footprint=[bad])
    errs = _errors(task_repo)
    assert any(e.startswith("S4-FACTS") for e in errs), errs


def test_s4_facts_reject_tab_in_module_name(task_repo):
    def edit(d):
        mods = d["variants"][0]["modules"]
        name = next(iter(mods))
        mods[name + "\tx"] = mods.pop(name)
    _edit_b(task_repo[1], edit)
    assert any(e.startswith("S4-FACTS") for e in _errors(task_repo))


def test_s4_facts_non_string_value_is_a_check_error():
    from r2s import boundaries
    with pytest.raises(boundaries.FactError):
        boundaries.fact_rows("x", [(1, "a")])
