from pathlib import Path

import pytest

from r2s.errors import ToolError
from r2s.tools.alloy import run_alloy

pytestmark = pytest.mark.tool
FIX = Path(__file__).parent.parent / "fixtures" / "alloy"


def test_clean_model():
    r = run_alloy(FIX / "clean.als")
    assert [(c.name, c.kind, c.satisfiable) for c in r] == [
        ("NoSelfLoop", "check", False), ("witness", "run", True)]
    assert r[0].scope == "for 4"


def test_broken_model_reports_counterexample():
    assert run_alloy(FIX / "broken.als")[0].satisfiable is True


def test_missing_jar_raises_tool_error(monkeypatch):
    monkeypatch.setenv("REQ2SPEC_ALLOY_JAR", "/nonexistent.jar")
    with pytest.raises(ToolError, match="Alloy"):
        run_alloy(FIX / "clean.als")


def test_syntax_error_raises_tool_error(tmp_path):
    bad = tmp_path / "bad.als"
    bad.write_text("sig {")
    with pytest.raises(ToolError, match="Alloy"):
        run_alloy(bad)


def test_command_order_and_scopes(tmp_path):
    m = tmp_path / "m.als"
    m.write_text("sig A {}\npred zebra { some A }\npred alpha { no A }\n"
                 "run zebra for 3\nrun alpha for 3 but 2 A\nrun { some A } for 2\n")
    r = run_alloy(m)
    assert [(c.name, c.scope) for c in r] == [
        ("zebra", "for 3"), ("alpha", "for 3 but 2 A"), ("run$3", "for 2")]
