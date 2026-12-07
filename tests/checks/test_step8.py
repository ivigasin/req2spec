import pytest

from r2s import fm, registry
from r2s.assemble import assemble
from r2s.checks import CHECKS
from r2s.checks.step8 import check8


def codes(result):
    return [e.split()[0] for e in result.errors]


def set_prop(task_repo, pid, **fields):
    repo = task_repo[0]
    reg = registry.load_registry(repo)
    p = next(p for p in reg.properties if p.id == pid and p.task == "epic-order-payment")
    for k, v in fields.items():
        setattr(p, k, v)
    registry.save_registry(repo, reg)


def test_registered():
    assert CHECKS[8] is check8


@pytest.mark.tool
def test_step8_valid(task_repo):
    assemble(*task_repo[:2])
    r = check8(*task_repo[:2])
    assert r.ok, r.errors


def test_s8_parts_missing(task_repo):
    (task_repo[1] / "spec-parts" / "01-scope.md").unlink()
    assert codes(check8(*task_repo[:2])) == ["S8-PARTS"]


def test_s8_parts_empty(task_repo):
    (task_repo[1] / "spec-parts" / "01-scope.md").write_text("  \n")
    assert codes(check8(*task_repo[:2])) == ["S8-PARTS"]


@pytest.mark.tool
def test_s8_stale(task_repo):
    p = assemble(*task_repo[:2])
    p.write_text(p.read_text() + "\nextra")
    assert "S8-STALE" in codes(check8(*task_repo[:2]))


@pytest.mark.tool
def test_committed_spec_is_current(task_repo):
    """The shop fixture commits a fresh `assemble` output (BMAD's trace checks story context paths exist)."""
    r = check8(*task_repo[:2])
    assert r.ok, r.errors


@pytest.mark.tool
def test_s8_stale_when_missing(task_repo):
    from r2s.paths import spec_path
    spec_path(task_repo[1]).unlink()
    assert "S8-STALE" in codes(check8(*task_repo[:2]))


@pytest.mark.tool
def test_s8_stale_when_sources_differ(task_repo):
    p = assemble(*task_repo[:2])
    meta, body = fm.split(p.read_text())
    p.write_text(fm.join({**meta, "sources": meta["sources"][:-1]}, body))
    assert codes(check8(*task_repo[:2])) == ["S8-STALE"]


@pytest.mark.tool
def test_s8_stale_when_registry_changes(task_repo):
    assemble(*task_repo[:2])
    set_prop(task_repo, "INV-1", statement="An order is charged exactly once.")
    assert codes(check8(*task_repo[:2])) == ["S8-STALE"]


@pytest.mark.tool
def test_s8_headings(task_repo):
    p = assemble(*task_repo[:2])
    meta, body = fm.split(p.read_text())
    p.write_text(fm.join(meta, body.replace("## 4. State machines", "## 4. Automata")))
    assert "S8-HEADINGS ## 4. State machines" in check8(*task_repo[:2]).errors


@pytest.mark.tool
def test_s8_unenforced(task_repo):
    set_prop(task_repo, "E01-REQ-04", enforced_by=None)
    assemble(*task_repo[:2])
    assert check8(*task_repo[:2]).errors == ("S8-UNENFORCED E01-REQ-04",)


@pytest.mark.tool
def test_s8_unowned(task_repo):
    set_prop(task_repo, "E01-REQ-03", owner_module=None)
    assemble(*task_repo[:2])
    assert check8(*task_repo[:2]).errors == ("S8-UNOWNED E01-REQ-03",)


@pytest.mark.tool
def test_s8_untraced(task_repo):
    repo = task_repo[0]
    reg = registry.load_registry(repo)
    for p in reg.properties:
        p.sources = [s for s in p.sources if s != "INV-3"]
    reg.non_properties = [n for n in reg.non_properties if n["id"] != "INV-3"]
    registry.save_registry(repo, reg)
    assemble(*task_repo[:2])
    assert check8(*task_repo[:2]).errors == ("S8-UNTRACED INV-3",)


@pytest.mark.tool
def test_s8_untraced_assumption(task_repo):
    repo = task_repo[0]
    reg = registry.load_registry(repo)
    reg.non_properties = [n for n in reg.non_properties if n["id"] != "A-010"]
    registry.save_registry(repo, reg)
    assemble(*task_repo[:2])
    assert check8(*task_repo[:2]).errors == ("S8-UNTRACED A-010",)


@pytest.mark.tool
def test_s8_formula_in_main(task_repo):
    p = assemble(*task_repo[:2])
    meta, body = fm.split(p.read_text())
    f = next(x.formal for x in registry.load_registry(task_repo[0]).properties if x.id == "INV-1")
    p.write_text(fm.join(meta, body.replace("## 4. State machines", f"{f}\n\n## 4. State machines")))
    assert "S8-FORMULA-IN-MAIN INV-1" in check8(*task_repo[:2]).errors


@pytest.mark.tool
def test_s8_facts_reject_tab_in_source(task_repo):
    set_prop(task_repo, "INV-1", sources=["INV-1\tREQ-99"])
    assert "S8-FACTS" in codes(check8(*task_repo[:2]))
