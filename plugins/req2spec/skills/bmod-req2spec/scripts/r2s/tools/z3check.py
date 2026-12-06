"""Z3 wrapper: satisfiability of state invariants and violating scenarios (design spec 8.6)."""
from __future__ import annotations

import z3

from r2s.errors import ToolError


def _parse(declarations: str, text: str) -> list:
    try:
        return list(z3.parse_smt2_string(f"{declarations}\n{text}"))
    except z3.Z3Exception as e:
        raise ToolError(f"Z3: cannot parse SMT-LIB: {str(e).strip().splitlines()[0] if str(e).strip() else e!r}") from None


def _check(solver: z3.Solver) -> z3.CheckSatResult:
    res = solver.check()
    if res == z3.unknown:
        raise ToolError(f"Z3: result unknown ({solver.reason_unknown()})")
    return res


def invariants_satisfiable(declarations: str, invariants: dict[str, str]) -> tuple[bool, list[str]]:
    """(True, []) when all invariants hold together, else (False, sorted unsat-core keys)."""
    solver = z3.Solver()
    names = {}
    for key, text in invariants.items():
        lit = z3.Bool(f"track!{len(names)}")
        names[lit.decl().name()] = key
        for assertion in _parse(declarations, text):
            solver.assert_and_track(assertion, lit)
    if _check(solver) == z3.sat:
        return True, []
    return False, sorted(names[str(lit)] for lit in solver.unsat_core())


def scenario_violates(declarations: str, invariant: str, scenario: str) -> tuple[bool, str]:
    """(True, "") when the scenario is sat alone and unsat together with the invariant."""
    inv = _parse(declarations, invariant)
    scn = _parse(declarations, scenario)
    alone = z3.Solver()
    alone.add(*scn)
    if _check(alone) == z3.unsat:
        return False, "scenario is unsatisfiable"
    both = z3.Solver()
    both.add(*scn, *inv)
    if _check(both) == z3.sat:
        return False, "scenario does not violate the invariant"
    return True, ""
