import pytest

from r2s.errors import ToolError
from r2s.tools.z3check import invariants_satisfiable, scenario_violates

DECL = "(declare-const balance Int) (declare-const limit Int)"


def test_compatible_invariants():
    assert invariants_satisfiable(DECL, {"INV-2": "(assert (>= balance 0))",
                                         "INV-3": "(assert (<= balance limit))"}) == (True, [])


def test_conflicting_invariants_name_the_core():
    ok, core = invariants_satisfiable(DECL, {"INV-2": "(assert (>= balance 0))",
                                             "INV-9": "(assert (< balance 0))"})
    assert (ok, core) == (False, ["INV-2", "INV-9"])


def test_core_excludes_unrelated_invariants():
    ok, core = invariants_satisfiable(DECL, {"INV-2": "(assert (>= balance 0))",
                                             "INV-3": "(assert (<= balance limit))",
                                             "INV-9": "(assert (< balance 0))"})
    assert (ok, core) == (False, ["INV-2", "INV-9"])


def test_scenario_violates():
    assert scenario_violates(DECL, "(assert (>= balance 0))", "(assert (= balance (- 5)))") == (True, "")


def test_scenario_that_does_not_violate():
    assert scenario_violates(DECL, "(assert (>= balance 0))", "(assert (= balance 5))") == (
        False, "scenario does not violate the invariant")


def test_unsatisfiable_scenario():
    assert scenario_violates(DECL, "(assert (>= balance 0))",
                             "(assert (> balance 1)) (assert (< balance 1))") == (
        False, "scenario is unsatisfiable")


def test_bad_smt_is_tool_error():
    with pytest.raises(ToolError, match="Z3"):
        invariants_satisfiable("", {"INV-1": "(assert (>= x"})


def test_bad_scenario_is_tool_error():
    with pytest.raises(ToolError, match="Z3"):
        scenario_violates(DECL, "(assert (>= balance 0))", "(assert (>= nope 0))")
