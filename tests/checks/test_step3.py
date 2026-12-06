import yaml

from r2s import registry
from r2s.checks.step3 import check3


def _edit_reg(repo, fn):
    f = repo / "out" / "req2spec-registry" / "properties.yaml"
    data = yaml.safe_load(f.read_text(encoding="utf-8"))
    fn(data)
    f.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def _prop(data, pid, task="epic-order-payment"):
    return next(p for p in data["properties"] if p["id"] == pid and p["task"] == task)


def _errors(task_repo):
    r = check3(*task_repo[:2])
    assert not r.ok
    return list(r.errors)


def _new_prop(pid, **kw):
    p = {"id": pid, "task": "epic-order-payment", "statement": "s", "kind": "invariant",
         "formal": "(assert (not (and cancelled charged)))", "formal_lang": "z3", "sources": ["INV-1"],
         "violating_scenario": "story", "violating_scenario_smt": "(assert cancelled) (assert charged)"}
    p.update(kw)
    return p


_UPSTREAM = ("# Upstream changes\n\n"
             "- **INV-7 — Limit:** The payment service shall not exceed the limit. (from A-001)\n")


def test_step3_valid_fixture(task_repo):
    r = check3(*task_repo[:2])
    assert r.ok, r.errors


def test_s3_uncovered(task_repo):
    def fn(d):
        for p in d["properties"]:
            p["sources"] = [s for s in p["sources"] if s != "E01-REQ-05"]
    _edit_reg(task_repo[0], fn)
    assert _errors(task_repo) == ["S3-UNCOVERED E01-REQ-05"]


def test_s3_uncovered_assumption(task_repo):
    _edit_reg(task_repo[0], lambda d: d["non_properties"].pop())  # A-010
    assert _errors(task_repo) == ["S3-UNCOVERED A-010"]


def test_s3_unknown_source(task_repo):
    _edit_reg(task_repo[0], lambda d: _prop(d, "INV-1")["sources"].append("REQ-99"))
    assert _errors(task_repo) == ["S3-UNKNOWN-SOURCE INV-1 REQ-99"]


def test_s3_no_paraphrase(task_repo):
    _edit_reg(task_repo[0], lambda d: _prop(d, "INV-1").update(paraphrase=""))
    assert _errors(task_repo) == ["S3-NO-PARAPHRASE INV-1"]


def test_s3_no_scenario(task_repo):
    _edit_reg(task_repo[0], lambda d: _prop(d, "E01-REQ-03").update(violating_scenario=""))
    assert _errors(task_repo) == ["S3-NO-SCENARIO E01-REQ-03"]


def test_s3_no_scenario_smt_for_z3(task_repo):
    _edit_reg(task_repo[0], lambda d: _prop(d, "INV-2").update(violating_scenario_smt=""))
    assert _errors(task_repo) == ["S3-NO-SCENARIO INV-2"]


def test_s3_unsat_against_other_task(task_repo):
    _edit_reg(task_repo[0], lambda d: d["properties"].append(
        _new_prop("INV-5", task="epic-other", formal="(assert (and cancelled charged))",
                  sources=["INV-5"])))
    assert _errors(task_repo) == ["S3-UNSAT epic-order-payment:INV-2,epic-other:INV-5"]


def test_s3_scenario_not_violating(task_repo):
    _edit_reg(task_repo[0], lambda d: _prop(d, "INV-2").update(
        violating_scenario_smt="(assert cancelled) (assert (not charged))"))
    assert _errors(task_repo) == [
        "S3-SCENARIO INV-2: scenario does not violate the invariant"]


def test_s3_not_declared(task_repo):
    _edit_reg(task_repo[0], lambda d: d["properties"].append(_new_prop("INV-7")))
    assert _errors(task_repo) == ["S3-NOT-DECLARED INV-7"]


def test_s3_not_declared_points_at_upstream_file(task_repo):
    repo, task_dir, _ = task_repo
    _edit_reg(repo, lambda d: d["properties"].append(_new_prop("INV-7")))
    (task_dir / "upstream-changes.md").write_text(_UPSTREAM, encoding="utf-8")
    assert _errors(task_repo) == [
        "S3-NOT-DECLARED INV-7 — add it to the PRD, then roll back to step 0"]


def test_s3_sub_id_of_declared_is_fine(task_repo):
    _edit_reg(task_repo[0], lambda d: d["properties"].append(_new_prop("E01-REQ-03.2")))
    r = check3(*task_repo[:2])
    assert r.ok, r.errors


def test_s3_upstream_format(task_repo):
    _, task_dir, _ = task_repo
    (task_dir / "upstream-changes.md").write_text(
        "# Upstream changes\n\n- INV-7: no handle, no source\n", encoding="utf-8")
    errs = _errors(task_repo)
    assert len(errs) == 1 and errs[0].startswith("S3-UPSTREAM-FORMAT")


def test_s3_upstream_format_valid(task_repo):
    _, task_dir, _ = task_repo
    (task_dir / "upstream-changes.md").write_text(_UPSTREAM, encoding="utf-8")
    assert check3(*task_repo[:2]).ok


def test_s3_passes_schema_errors_through(task_repo):
    _edit_reg(task_repo[0], lambda d: _prop(d, "E01-REQ-03").update(sources=[]))
    assert "REG-NO-SOURCE E01-REQ-03" in _errors(task_repo)
    assert registry.validate_schema(registry.load_registry(task_repo[0]))
