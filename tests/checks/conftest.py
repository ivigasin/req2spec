import shutil
from pathlib import Path

import pytest

SHOP = Path(__file__).resolve().parent.parent / "fixtures" / "shop"
SHOP_CONTAINER = Path("out/initiative-shop/tickets/epic-order-payment")


@pytest.fixture
def task_repo(tmp_path):
    """A copy of the shop fixture valid for step 3; returns (repo, task_dir, state-or-None)."""
    from r2s import paths
    repo = tmp_path / "shop3"
    shutil.copytree(SHOP, repo)
    return repo, paths.run_dir(repo / SHOP_CONTAINER), None
