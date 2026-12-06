import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def pytest_configure(config):
    """Point the tool wrappers at the dev copies unless the caller already did."""
    os.environ.setdefault("REQ2SPEC_ALLOY_JAR", str(ROOT / "vendor" / "alloy.jar"))
    os.environ.setdefault("REQ2SPEC_SOUFFLE", "souffle")
