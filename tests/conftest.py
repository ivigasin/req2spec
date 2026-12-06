import os
import shutil
import sys
from pathlib import Path

import pytest

# No bytecode under plugins/.../scripts/: every file there must be declared in bmod.toml.
# Set before any r2s import, and in the environment for subprocesses the tests start.
sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

ROOT = Path(__file__).resolve().parent.parent


def pytest_configure(config):
    """Point the tool wrappers at the dev copies unless the caller already did."""
    os.environ.setdefault("REQ2SPEC_ALLOY_JAR", str(ROOT / "vendor" / "alloy.jar"))
    os.environ.setdefault("REQ2SPEC_SOUFFLE", "souffle")


@pytest.fixture
def project(tmp_path):
    """A BMAD project root with one epic container; returns (repo, container)."""
    (tmp_path / "_bmad").mkdir()
    (tmp_path / "_bmad" / "config.toml").write_text(
        '[core]\noutput_folder = "{project-root}/out"\n')
    container = tmp_path / "out" / "initiative-shop" / "tickets" / "epic-order-payment"
    container.mkdir(parents=True)
    return tmp_path, container


SHOP = ROOT / "tests" / "fixtures" / "shop"
SHOP_CONTAINER = Path("out/initiative-shop/tickets/epic-order-payment")


@pytest.fixture
def shop(tmp_path):
    """A copy of tests/fixtures/shop (a BMAD tree valid for steps 0-2); returns (repo, container)."""
    repo = tmp_path / "shop"
    shutil.copytree(SHOP, repo)
    return repo, repo / SHOP_CONTAINER


@pytest.fixture
def shop_copy(shop):
    return shop


@pytest.fixture
def task(shop):
    """The shop copy's task dir; returns (repo, task_dir)."""
    from r2s import paths
    repo, container = shop
    return repo, paths.run_dir(container)


@pytest.fixture
def reg_repo(project):
    """`project` with the fixture registry copied into its registry dir."""
    repo, _ = project
    dest = repo / "out" / "req2spec-registry"
    dest.mkdir(parents=True)
    shutil.copyfile(ROOT / "tests" / "fixtures" / "registry" / "properties.yaml",
                    dest / "properties.yaml")
    return repo


@pytest.fixture
def task_repo(reg_repo, project):
    """`reg_repo` plus a task dir with steps 0-1 verified; returns (repo, task_dir, state)."""
    from r2s import fm, hashing, paths, state as st

    repo, container = project
    epic = container / "epic-order-payment.md"
    epic.write_text("# Epic\n\n- **INV-1 — Once:** The system shall charge once.\n")
    task_dir = paths.run_dir(container)
    task_dir.mkdir(parents=True)
    (task_dir / "00-requirements.md").write_text(
        fm.join({"sources": [paths.rel(repo, epic)]}, "# Requirements\n"))
    (task_dir / "01-glossary.md").write_text("# Glossary\n")
    state = st.new_state(paths.task_name(container), paths.rel(repo, container))
    for step in st.STEPS[:2]:
        state.steps[step.id].status = st.Status.VERIFIED
        state.steps[step.id].fingerprint = hashing.step_fingerprint(repo, task_dir, step)
    st.save_state(task_dir, state)
    return repo, task_dir, state


class CliHelper:
    """Runs `main` against one project/container and captures its output."""

    def __init__(self, repo, container, capsys):
        from r2s import paths
        self.repo, self.container, self.capsys = repo, container, capsys
        self.task_dir = paths.run_dir(container)
        self.args = ["--project-root", str(repo), "--container", paths.rel(repo, container)]
        self.out = self.err = ""

    def __call__(self, *argv):
        from r2s.cli import main
        self.capsys.readouterr()
        code = main([*self.args, *argv])
        cap = self.capsys.readouterr()
        self.out, self.err = cap.out, cap.err
        return code

    def write(self, name, text):
        f = self.task_dir / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")

    @property
    def state(self):
        from r2s import state
        return state.load_state(self.task_dir)

    @property
    def journal(self):
        from r2s import journal
        return journal.read(self.task_dir)


@pytest.fixture
def cli(project, capsys):
    helper = CliHelper(*project, capsys)
    assert helper("init") == 0
    return helper


@pytest.fixture
def gated_registry():
    """The registry file `gated` copies into its project; test modules may override this fixture."""
    return ROOT / "tests" / "fixtures" / "registry" / "properties.yaml"


@pytest.fixture
def gated(tmp_path, monkeypatch, capsys, passing, gated_registry):
    """A signed git repo that is also the project root, with steps 0-3 verified through the CLI."""
    import types

    import gitutil
    from r2s import fm, paths

    git = gitutil.make_repo(tmp_path, monkeypatch)
    repo = git.root
    (repo / "_bmad").mkdir()
    (repo / "_bmad" / "config.toml").write_text('[core]\noutput_folder = "{project-root}/out"\n')
    container = repo / "out" / "initiative-shop" / "tickets" / "epic-order-payment"
    container.mkdir(parents=True)
    reg = repo / "out" / "req2spec-registry"
    reg.mkdir(parents=True)
    shutil.copyfile(gated_registry, reg / "properties.yaml")
    epic = container / "epic-order-payment.md"
    epic.write_text("# Epic\n\n- **INV-1 — Once:** The system shall charge once.\n")
    helper = CliHelper(repo, container, capsys)
    assert helper("init") == 0
    helper.write("00-requirements.md", fm.join({"sources": [paths.rel(repo, epic)]}, "# Requirements\n"))
    helper.write("01-glossary.md", "# Glossary\n")
    helper.write("02-assumptions.md", "# Assumptions\n\n## Answers\n\n- **A-001** Payments are final.\n")
    git.commit_all("project files")
    for n in range(4):
        assert helper("start", str(n)) == 0, helper.err
        assert helper("check", str(n)) == 0, helper.err
    return types.SimpleNamespace(repo=repo, task_dir=helper.task_dir, git=git, cli=helper,
                                 task=paths.task_name(container), container=container)


@pytest.fixture
def gated3(gated):
    """`gated` carried through steps 0-8 verified (fake passing checks) with gates 1 and 2 approved,
    a specification file written by hand and a signed gate-3 tag present (not yet approved)."""
    from r2s import fm, paths
    from r2s.gate import approve, gate_digest, tag_message, tag_name

    repo, task_dir, git, cli, task = gated.repo, gated.task_dir, gated.git, gated.cli, gated.task

    def tag(g):
        d = gate_digest(repo, task_dir, g)
        git.sign_tag(tag_name(task, g, d), tag_message(g, d), key="architect")

    def verify(n):
        assert cli("start", str(n)) == 0, cli.err
        assert cli("check", str(n)) == 0, cli.err

    tag(1)
    approve(repo, task_dir, 1)
    cli.write("04-boundaries.md", "# Boundaries\n")
    cli.write("boundaries.yaml", "chosen: A\n")
    verify(4)
    tag(2)
    approve(repo, task_dir, 2)
    cli.write("05-automata.md", "# State machines\n")
    cli.write("model/order.als", "sig Order {}\n")
    verify(5)
    cli.write("06-verification.md", "# Verification log\n")
    verify(6)
    verify(7)
    cli.write("spec-parts/01-scope.md", "Scope.\n")
    sources = fm.split((task_dir / "00-requirements.md").read_text())[0]["sources"]
    cli.write(paths.spec_path(task_dir).name,
              fm.join({"title": f"Formal specification: {task}", "template": "formal-spec",
                       "status": "draft", "sources": sources, "created": "2026-12-06",
                       "updated": "2026-12-06"}, "## 1. Task and scope\n\nScope.\n"))
    verify(8)
    tag(3)
    return gated


@pytest.fixture
def passing(monkeypatch):
    """Every registered check (steps 0-8) returns ok."""
    from r2s.checks import CHECKS, CheckResult
    for n in range(9):
        monkeypatch.setitem(CHECKS, n, lambda repo, task_dir: CheckResult(True))
