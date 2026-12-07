"""End to end: the worked example in examples/order-payment through all nine steps and three gates,
with the real tools (Alloy, Souffle, Z3), approved in chat as BMAD does, then the story trace.
The walk runs once per module; each test gets its own copy of the walked project."""
import contextlib
import io
import json
import re
import shutil
from pathlib import Path

import pytest

import gitutil
from conftest import ROOT
from r2s import fm, journal
from r2s.assemble import SPEC_HEADINGS
from r2s.cli import main
from r2s.gate import gate_digest
from r2s.state import STEPS, Status, load_state

pytestmark = pytest.mark.tool

EXAMPLE = ROOT / "examples" / "order-payment"
C = "out/initiative-shop/tickets/epic-order-payment"
TASK = "epic-order-payment"


def copy_example(root: Path) -> None:
    shutil.copytree(EXAMPLE, root, dirs_exist_ok=True)


class Runner:
    """Runs the CLI on the example's epic in one project root; keeps the last exit's output."""

    def __init__(self, root: Path):
        self.root, self.task_dir = root, root / C / "formal-spec-order-payment"
        self.out = self.err = ""

    def __call__(self, *argv: str) -> int:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--project-root", str(self.root), "--container", C, *argv])
        self.out, self.err = out.getvalue(), err.getvalue()
        return code


def walk_all_gates(run: Runner) -> None:
    """init, then steps 0-8 with intake and assemble, approving each gate as the architect does."""
    assert run("init") == 0, run.err                  # the example ships without state.json
    for n in range(9):
        assert run("start", str(n)) == 0, (n, run.err)
        if n == 0:
            assert run("intake") == 0, run.err
        if n == 8:
            assert run("assemble") == 0, run.err
        assert run("check", str(n)) == 0, (n, run.out, run.err)
        gate = STEPS[n].gate_after
        if gate:
            if n < 8:
                assert run("start", str(n + 1)) == 1   # blocked by the gate
                assert f"gate {gate} not approved" in run.err
            assert run("summary", str(gate)) == 0, run.err
            assert 'To approve, answer "Approve" when the agent asks.' in run.out
            d = gate_digest(run.root, run.task_dir, gate)
            assert run("approve", str(gate), "--said", "Approve") == 0, run.err
            assert run.out.strip() == f"approved gate {gate} (digest {d[:12]})"


@pytest.fixture(scope="module")
def walked(tmp_path_factory):
    """The example walked through every gate once; yields (project root, global git config)."""
    base = tmp_path_factory.mktemp("e2e")
    with pytest.MonkeyPatch.context() as mp:
        git = gitutil.make_repo(base, mp)
        copy_example(git.root)
        git.commit_all("example")
        walk_all_gates(Runner(git.root))
        yield git.root, git.global_config


@pytest.fixture
def run(walked, tmp_path, monkeypatch):
    """A fresh copy of the walked project (git history included)."""
    root, global_config = walked
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(global_config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    copy = tmp_path / "proj"
    shutil.copytree(root, copy, symlinks=True)
    return Runner(copy)


def test_full_pipeline(run):
    state = load_state(run.task_dir)
    assert [e["said"] for e in journal.read(run.task_dir) if e["action"] == "approve"] == ["Approve"] * 3
    assert state.steps[8].status is Status.APPROVED
    assert [state.steps[n].status for n in (3, 4)] == [Status.APPROVED, Status.APPROVED]
    meta, body = fm.split((run.task_dir / "formal-spec-order-payment.md").read_text())
    assert meta["status"] == "final" and all(h in body for h in SPEC_HEADINGS)
    assert not (run.task_dir / "story-binding.md").exists()
    assert run("trace") == 0, run.out
    assert run.out.strip() == "trace clean: 5 properties, 2 stories"
    assert (run.task_dir / "story-binding.md").exists()


def test_example_shows_what_the_brief_promises(run):
    """The example's content: properties, variants, stories (task 15, step 3)."""
    import yaml
    reg = yaml.safe_load((run.root / "out" / "req2spec-registry" / "properties.yaml").read_text())
    props = {p["id"]: p for p in reg["properties"] if p["task"] == TASK}
    assert sorted(props) == ["E01-REQ-03.1", "E01-REQ-03.2", "E01-REQ-04", "INV-1", "INV-2"]
    assert props["INV-1"]["irreversible"] and props["INV-1"]["concurrent"]
    assert props["INV-2"]["formal_lang"] == "z3" and "Int" in (
        run.root / "out" / "req2spec-registry" / "declarations.smt2").read_text()
    assert all(p["status"] == "final" for p in props.values())
    assert run("check", "4") == 0
    assert "variant A: cross-cutting E01-REQ-04" in run.out
    assert "variant B: cross-cutting none" in run.out
    log = (run.task_dir / "06-verification.md").read_text()
    assert "| INV-1 | Alloy | check INV_1 (model/order.als) | for 4 but 10 steps | no counterexample |" in log
    assert run("trace", "--json") == 0 and json.loads(run.out) == []
    binding = (run.task_dir / "story-binding.md").read_text()
    assert "| E01-REQ-03.2 | A declined charge records no charge for the order. | 1 |" in binding
    assert "| INV-1 | An order is charged at most once. | 1 |" in binding


def test_prd_edit_reopens_everything(run):
    prd = run.root / C / "prd-epic-order-payment" / "prd-epic-order-payment.md"
    text = prd.read_text()
    new = ("- **E01-REQ-07 — Receipt:** WHEN an order is paid, the order service shall send the "
           "customer a receipt.\n")
    prd.write_text(re.sub(r"(- \*\*E01-REQ-06 [^\n]*\n)", lambda m: m.group(1) + new, text, count=1))
    assert "E01-REQ-07" in prd.read_text()
    assert run("status") == 0
    lines = run.out.strip().splitlines()
    assert lines[0].split() == ["0", "intake", "draft"]
    assert all(line.split()[-1] == "not_started" for line in lines[1:]), lines
    assert run("approve", "3") == 1
    assert "step 8 is not_started" in run.err
    assert run("trace") == 1
    assert run.out.startswith("TR-STALE"), run.out


def test_unbound_invariant_fails_trace(run):
    toml = run.root / C / "tickets" / "tickets.toml"
    text = toml.read_text()
    edited = re.sub(r'^invariants = \[[^\]]*\]$',
                    lambda m: m.group(0).replace('"INV-1", ', "").replace(', "INV-1"', "")
                    .replace('"INV-1"', ""), text, flags=re.M)
    assert edited != text and '"INV-1"' not in edited
    toml.write_text(edited)
    assert run("trace") == 1
    assert run.out.splitlines()[0].startswith("TR-UNBOUND INV-1"), run.out


def test_bmad_trace_clean_on_walked_example(run):
    import subprocess
    tickets = ROOT / "vendor" / "bmad-method" / "skills" / "method" / "bmod-method" / "scripts" / "tickets.py"
    p = subprocess.run(["uv", "run", str(tickets), "--project-root", str(run.root), "trace", C],
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr
