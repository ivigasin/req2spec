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


def test_java_not_executable_is_tool_error(tmp_path, monkeypatch):
    """A `java` on PATH that cannot be executed (PermissionError) is a ToolError, not a crash."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "java").write_text("not a program")
    (bindir / "java").chmod(0o644)
    jar = tmp_path / "alloy.jar"
    jar.write_text("x")
    monkeypatch.setenv("REQ2SPEC_ALLOY_JAR", str(jar))
    monkeypatch.setattr("r2s.tools.alloy.JAVA", str(bindir / "java"))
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


TEMPLATE = (Path(__file__).parent.parent.parent / "plugins" / "req2spec" / "skills"
            / "req2spec-step-5-automata" / "template-model.als")


def test_step5_template_model_parses_and_runs():
    """The model template the step-5 skill hands the agent is valid Alloy 6: every check is clean
    and every witness is satisfiable, all at the default scope."""
    r = run_alloy(TEMPLATE)
    assert [(c.name, c.kind, c.satisfiable) for c in r] == [
        ("INV_1", "check", False), ("E01_REQ_04", "check", False),
        ("witness_INV_1", "run", True), ("witness_E01_REQ_04", "run", True)]
    assert all(c.scope.endswith("for 4 but 10 steps") for c in r)


def test_step5_template_negative_model_finds_counterexample(tmp_path):
    """Removing the guard of `pay`, as the template's negative-model note says, breaks INV_1."""
    neg = tmp_path / "INV_1.als"
    text = TEMPLATE.read_text(encoding="utf-8")
    guard = "  o.state = Open                                   // guard\n"
    assert guard in text
    neg.write_text(text.replace(guard, "", 1), encoding="utf-8")
    own = [c for c in run_alloy(neg) if c.kind == "check" and c.name == "INV_1"]
    assert len(own) == 1 and own[0].satisfiable is True
