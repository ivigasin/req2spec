# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "z3-solver>=4.12"]
# ///
"""req2spec gatekeeper entry point."""
import sys
from pathlib import Path

# Installed copies may be read-only, and every file under scripts/ must be declared in bmod.toml.
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from r2s.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
