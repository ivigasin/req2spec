from pathlib import Path

import pytest

from r2s.errors import ToolError
from r2s.tools.souffle import run_souffle

pytestmark = pytest.mark.tool
FIX = Path(__file__).parent.parent / "fixtures" / "souffle"


def test_souffle_reach():
    out = run_souffle(FIX / "reach.dl", FIX / "facts")
    assert sorted(out["reach"]) == [("a", "b"), ("a", "c"), ("b", "c")]


def test_missing_souffle_raises_tool_error(monkeypatch):
    monkeypatch.setenv("REQ2SPEC_SOUFFLE", "/nonexistent")
    with pytest.raises(ToolError, match="Souffl"):
        run_souffle(FIX / "reach.dl", FIX / "facts")


def test_souffle_bad_program_raises_tool_error(tmp_path):
    bad = tmp_path / "bad.dl"
    bad.write_text("this is not datalog")
    with pytest.raises(ToolError, match="Souffl"):
        run_souffle(bad, FIX / "facts")
