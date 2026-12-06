import subprocess
import sys
from pathlib import Path

S = Path(__file__).resolve().parent.parent / "plugins/req2spec/skills/bmod-req2spec/scripts"


def test_entry_script_runs_standalone(project):
    p = subprocess.run([sys.executable, str(S / "req2spec.py"), "--project-root", str(project[0]), "status"],
                       capture_output=True, text=True, env={"PATH": "/usr/bin:/bin"})
    assert p.returncode == 3
    assert "Traceback" not in p.stderr
