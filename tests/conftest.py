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
