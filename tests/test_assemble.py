from datetime import date

import pytest

from r2s import fm, registry
from r2s.assemble import SPEC_HEADINGS, MissingPart, assemble, render
from r2s.gate import approve
from r2s.paths import spec_path
from r2s.state import Status, load_state, refresh

# render uses Soufflé for the cross-cutting section
pytestmark = pytest.mark.tool


@pytest.fixture
def task_repo(tmp_path):
    """A copy of the shop fixture (the same as tests/checks/conftest.py); (repo, task_dir, None)."""
    import shutil

    from conftest import SHOP, SHOP_CONTAINER
    from r2s import paths
    repo = tmp_path / "shop8"
    shutil.copytree(SHOP, repo)
    return repo, paths.run_dir(repo / SHOP_CONTAINER), None


def test_render_has_all_headings_in_order(task_repo):
    text = render(*task_repo[:2])
    pos = [text.index(h) for h in SPEC_HEADINGS]
    assert pos == sorted(pos)
    assert "## 9. Tasks" not in text


def test_render_is_deterministic_and_has_no_dates(task_repo):
    a = render(*task_repo[:2])
    assert a == render(*task_repo[:2])
    assert date.today().isoformat() not in a


def test_assemble_writes_bmad_frontmatter(task_repo):
    p = assemble(*task_repo[:2])
    assert p == spec_path(task_repo[1])
    meta, body = fm.split(p.read_text())
    assert meta["template"] == "formal-spec" and meta["status"] == "draft"
    assert meta["title"] == "Formal specification: epic-order-payment"
    assert meta["sources"] == fm.split((task_repo[1] / "00-requirements.md").read_text())[0]["sources"]
    assert meta["updated"] == date.today().isoformat() and "source_sha256" not in meta
    assert body == render(*task_repo[:2])


def test_assemble_keeps_created(task_repo):
    p = assemble(*task_repo[:2])
    meta, body = fm.split(p.read_text())
    p.write_text(fm.join({**meta, "created": "2020-01-02"}, body))
    meta, _ = fm.split(assemble(*task_repo[:2]).read_text())
    assert meta["created"] == "2020-01-02"


def test_assemble_over_bad_frontmatter_starts_over(task_repo):
    p = assemble(*task_repo[:2])
    p.write_text("---\ncreated: [unclosed\n---\nbody\n")
    meta, _ = fm.split(assemble(*task_repo[:2]).read_text())
    assert meta["created"] == date.today().isoformat()


def test_scope_part_is_verbatim(task_repo):
    part = (task_repo[1] / "spec-parts" / "01-scope.md").read_text().strip()
    text = render(*task_repo[:2])
    assert part in text.split("## 2. Glossary")[0]


def test_glossary_section_has_definitions_without_ids(task_repo):
    sec = render(*task_repo[:2]).split("## 2. Glossary")[1].split("## 3. Modules")[0]
    for term in ("OrderPaid", "OrderCancelled", "PayOrder", "CancelOrder", "Order", "Customer", "OrderTotal"):
        assert f"**{term}**" in sec
    assert "the payment service charged the order total." in sec
    assert "Irreversible actions" in sec and "Not domain statements" not in sec
    assert "[lifecycle]" not in sec and "E01-REQ-01" not in sec and "INV-" not in sec


def test_modules_section_lists_chosen_variant(task_repo):
    sec = render(*task_repo[:2]).split("## 3. Modules")[1].split("## 4. State machines")[0]
    assert "### orders" in sec and "### payments" in sec and "### shipping" not in sec
    assert "payment.refund" in sec
    assert "INV-1: An order is charged at most once." in sec


def test_automata_section_is_included(task_repo):
    sec = render(*task_repo[:2]).split("## 4. State machines")[1].split("## 5. Properties")[0]
    assert "| Open | PayOrder / OrderPaid | the order is Open | Paid |" in sec
    assert "Paid to Paid: a paid order is never charged again" in sec


def test_properties_table_per_module(task_repo):
    sec = render(*task_repo[:2]).split("## 5. Properties by module")[1].split("## 6. Cross-cutting")[0]
    assert "| Property | Statement | Enforced by | Checks | Source |" in sec
    row = [l for l in sec.splitlines() if l.startswith("| INV-1 |")]
    assert len(row) == 1 and "storage_constraint" in row[0] and "L4: Alloy check INV_1 for 4 but 10 steps (model/order.als)" in row[0]
    assert "INV-1, A-001, A-003" in row[0]


def test_crosscutting_section(task_repo):
    sec = render(*task_repo[:2]).split("## 6. Cross-cutting properties")[1].split("## 7.")[0]
    assert "| Property | Statement | Mechanism | Source |" in sec
    assert "| E01-REQ-04 |" in sec and "saga" in sec and "| INV-1 |" not in sec


def test_assumptions_section_lists_every_assumption(task_repo):
    sec = render(*task_repo[:2]).split("## 7. Architect assumptions")[1].split("## 8.")[0]
    for i in range(1, 11):
        assert f"**A-{i:03d}**: " in sec
    assert ("**A-001**: The customer pressed Pay twice and was charged twice. Is that allowed? "
            "— No. The second payment is rejected.") in sec


def test_required_checks_section(task_repo):
    sec = render(*task_repo[:2]).split("## 8. Required checks")[1].split("## 9.")[0]
    assert "- INV-1: L2: property-based test: for any interleaving of pay requests on one order, at most one charge is stored" in sec
    assert "- E01-REQ-03: L1: unit test a declined charge leaves the order open" in sec


def test_story_binding_section_is_fixed(task_repo):
    sec = render(*task_repo[:2]).split("## 9. Story binding")[1].split("## Appendix A")[0]
    assert sec.strip() == ("Stories are bound to these properties by BMAD. Run `req2spec.py trace`; "
                           "the result is in `story-binding.md` beside this file.")


def test_appendix_a_rows(task_repo):
    sec = render(*task_repo[:2]).split("## Appendix A. Traceability")[1].split("## Appendix B")[0]
    assert "| Source | Property | Module | Check |" in sec
    assert any(l.startswith("| A-003 | INV-1 | orders |") for l in sec.splitlines())
    assert any(l.startswith("| INV-3 | — | — |") and "audit logging" in l for l in sec.splitlines())


def test_appendix_b_has_formal_model_and_log(task_repo):
    sec = render(*task_repo[:2]).split("## Appendix B. Formal part")[1]
    assert "assert INV_1 { always (all o: Order | lone o.charges) }" in sec
    assert "model/order.als" in sec
    assert "| INV-1 | Alloy | check INV_1 (model/order.als) | for 4 but 10 steps | no counterexample |" in sec
    assert "(assert (not (and cancelled charged)))" in sec and "| INV-2 | Z3 | scenario |" in sec


def test_appendix_b_without_log(task_repo):
    (task_repo[1] / "06-verification.md").unlink()
    sec = render(*task_repo[:2]).split("## Appendix B. Formal part")[1]
    assert sec.count("No verification log.") == 5


def test_main_text_has_no_formulas(task_repo):
    text = render(*task_repo[:2])
    main = text[: text.index("## Appendix A. Traceability")]
    props = registry.load_registry(task_repo[0]).properties
    assert props and all(p.formal not in main for p in props)


def test_trace_facts_replaced_each_run(task_repo):
    from r2s import paths
    from r2s.checks.step8 import check8
    assemble(*task_repo[:2])
    assert check8(*task_repo[:2]).ok
    d = paths.registry_dir(task_repo[0]) / "facts" / "epic-order-payment" / ".trace"
    stale = d / "stale.facts"
    stale.write_text("x\n")
    assert check8(*task_repo[:2]).ok
    assert not stale.exists() and (d / "source.facts").is_file()
    assert "INV-1\tINV-1\n" in (d / "derives.facts").read_text()


def test_assemble_without_scope_part(task_repo):
    (task_repo[1] / "spec-parts" / "01-scope.md").unlink()
    spec_path(task_repo[1]).unlink()      # the shop fixture commits an assembled specification
    with pytest.raises(MissingPart):
        assemble(*task_repo[:2])
    assert not spec_path(task_repo[1]).exists()


def test_cli_assemble(task_repo, capsys):
    from r2s import state as st
    from r2s.cli import main
    repo, task_dir, _ = task_repo
    st.save_state(task_dir, st.new_state("epic-order-payment", "out/initiative-shop/tickets/epic-order-payment"))
    args = ["--project-root", str(repo), "--container", "out/initiative-shop/tickets/epic-order-payment"]
    assert main([*args, "assemble"]) == 0
    assert capsys.readouterr().out.strip() == str(spec_path(task_dir))
    (task_dir / "spec-parts" / "01-scope.md").unlink()
    assert main([*args, "assemble"]) == 1
    assert capsys.readouterr().err.startswith("S8-PARTS")


def test_approve_3_writes_final_and_stays_final(gated3):
    approve(gated3.repo, gated3.task_dir, 3)
    meta, _ = fm.split(spec_path(gated3.task_dir).read_text())
    assert meta["status"] == "final" and meta["updated"] == date.today().isoformat()
    state = load_state(gated3.task_dir)
    assert state.steps[8].status is Status.APPROVED
    assert refresh(gated3.repo, gated3.task_dir, state) == []
    assert gated3.cli("status") == 0
    assert fm.split(spec_path(gated3.task_dir).read_text())[0]["status"] == "final"


def test_rollback_sets_status_draft(gated3):
    approve(gated3.repo, gated3.task_dir, 3)
    assert gated3.cli("rollback", "8") == 0, gated3.cli.err
    assert fm.split(spec_path(gated3.task_dir).read_text())[0]["status"] == "draft"


def test_refresh_invalidating_step_8_sets_status_draft(gated3):
    approve(gated3.repo, gated3.task_dir, 3)
    (gated3.task_dir / "spec-parts" / "01-scope.md").write_text("Changed scope.\n")
    assert gated3.cli("status") == 0
    assert load_state(gated3.task_dir).steps[8].status is Status.DRAFT
    assert fm.split(spec_path(gated3.task_dir).read_text())[0]["status"] == "draft"


def test_sync_status_writes_only_on_change(gated3, monkeypatch):
    from pathlib import Path

    from r2s import gate
    f = spec_path(gated3.task_dir)
    state = load_state(gated3.task_dir)
    writes = []
    orig = Path.write_text
    monkeypatch.setattr(Path, "write_text",
                        lambda self, *a, **k: (writes.append(self), orig(self, *a, **k))[1])
    before = f.read_bytes()
    gate.sync_status(gated3.repo, state.task, state, gated3.task_dir)   # already draft: no write
    assert f.read_bytes() == before and f not in writes
    approve(gated3.repo, gated3.task_dir, 3)                            # approval: one write
    assert fm.split(f.read_text())[0]["status"] == "final" and writes.count(f) == 1
    state = load_state(gated3.task_dir)
    gate.sync_status(gated3.repo, state.task, state, gated3.task_dir)   # identical: no write
    assert writes.count(f) == 1


def _break_frontmatter(gated3):
    f = spec_path(gated3.task_dir)
    f.write_text("---\nstatus: [unclosed\n---\n## 1. Task and scope\n")
    return f


def test_bad_spec_frontmatter_status_command_survives(gated3):
    f = _break_frontmatter(gated3)
    raw = f.read_bytes()
    assert gated3.cli("status") == 0, gated3.cli.err
    assert "8 assembly      draft" in gated3.cli.out
    assert f.read_bytes() == raw       # left untouched


def test_bad_spec_frontmatter_check_8_reports_stale(gated3, monkeypatch):
    from r2s.checks import CHECKS
    from r2s.checks.step8 import check8
    monkeypatch.setitem(CHECKS, 8, check8)
    _break_frontmatter(gated3)
    # step 8 was invalidated by the changed fingerprint: start it again, then check it
    assert gated3.cli("start", "8") == 0, gated3.cli.err
    assert gated3.cli("check", "8") == 1
    assert "S8-STALE bad frontmatter" in gated3.cli.err


def test_trace_facts_do_not_touch_a_variant_named_trace(task_repo):
    from r2s import boundaries, paths
    from r2s.assemble import write_trace_facts
    repo, task_dir, _ = task_repo
    variant = boundaries.Variant("trace", {"orders": ["order.status"]})
    vdir = boundaries.write_facts(repo, "epic-order-payment", variant)
    trace = write_trace_facts(repo, task_dir)
    assert trace != vdir and trace.parent == vdir.parent
    assert (vdir / "owns.facts").is_file() and (trace / "source.facts").is_file()
    boundaries.write_facts(repo, "epic-order-payment", variant)
    assert (trace / "source.facts").is_file()
    write_trace_facts(repo, task_dir)
    assert (vdir / "owns.facts").is_file()


def test_updated_set_only_when_becoming_final(gated3, monkeypatch):
    approve(gated3.repo, gated3.task_dir, 3)
    f = spec_path(gated3.task_dir)
    meta = fm.split(f.read_text())[0]
    f.write_text(fm.join({**meta, "updated": "2000-01-01"}, fm.split(f.read_text())[1]))
    assert gated3.cli("status") == 0
    assert fm.split(f.read_text())[0]["updated"] == "2000-01-01"   # already final: untouched
