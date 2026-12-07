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


def _fake_souffle(tmp_path, monkeypatch, body="exit 0"):
    exe = tmp_path / "fake-souffle"
    exe.write_text(f"#!/bin/sh\n{body}\n")
    exe.chmod(0o755)
    monkeypatch.setenv("REQ2SPEC_SOUFFLE", str(exe))


def test_souffle_writing_nothing_is_tool_error(tmp_path, monkeypatch):
    """A Soufflé that exits 0 but writes no output relation must not read as 'no findings'."""
    _fake_souffle(tmp_path, monkeypatch)
    with pytest.raises(ToolError, match="no output for relation"):
        run_souffle(FIX / "reach.dl", FIX / "facts")


def test_souffle_missing_one_declared_output_is_tool_error(tmp_path, monkeypatch):
    prog = tmp_path / "two.dl"
    prog.write_text('.decl a(x:symbol)\n.output a\n.decl b(x:symbol)\n.output b\na("1").\n')
    _fake_souffle(tmp_path, monkeypatch, body=': > "$4/a.csv"')   # $4 is the -D directory
    with pytest.raises(ToolError, match="no output for relation b"):
        run_souffle(prog, FIX / "facts")


def test_souffle_empty_outputs_are_written(tmp_path):
    prog = tmp_path / "empty.dl"
    prog.write_text('.decl a(x:symbol)\n.output a\n.decl b(x:symbol)\n.output b\na("1").\n')
    assert run_souffle(prog, FIX / "facts") == {"a": [("1",)], "b": []}


def test_shipped_programs_declare_outputs():
    from r2s.boundaries import PROGRAM as CROSS
    from r2s.checks.step8 import PROGRAM as TRACE
    from r2s.tools.souffle import output_relations
    assert output_relations(CROSS) == ["crosscutting", "multi_owned", "unowned"]
    assert output_relations(TRACE) == ["unenforced_property", "unowned_property", "untraced_source"]
