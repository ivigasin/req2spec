import os
import shutil
from pathlib import Path

import pytest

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
