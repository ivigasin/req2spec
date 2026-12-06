"""Claude Code plugin manifests (task 14, design spec 16.7). Formats: docs/tool-notes.md."""
import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugins" / "req2spec"
SUFFIX = "(Requires bmad-core-tools and bmad-method)"


def _json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _module_version() -> str:
    rec = PLUGIN / "skills" / "bmod-req2spec" / "bmod.toml"
    return tomllib.loads(rec.read_text(encoding="utf-8"))["bmod"]["version"]


def _entry() -> dict:
    market = _json(ROOT / ".claude-plugin" / "marketplace.json")
    assert [p["name"] for p in market["plugins"]] == ["req2spec"]
    return market["plugins"][0]


def test_marketplace():
    market = _json(ROOT / ".claude-plugin" / "marketplace.json")
    assert market["name"] == "req2spec"
    assert market["owner"]["name"].strip()
    e = _entry()
    assert e["source"] == "./plugins/req2spec"
    assert (ROOT / e["source"]).is_dir()
    assert e["description"].endswith(SUFFIX)


def test_plugin_json():
    p = _json(PLUGIN / ".claude-plugin" / "plugin.json")
    assert p["name"] == "req2spec"
    assert p["description"] == _entry()["description"]
    assert p["license"].strip()
    # the plugin root holds only the manifest in .claude-plugin/; components sit at the root
    assert sorted(f.name for f in (PLUGIN / ".claude-plugin").iterdir()) == ["plugin.json"]


def test_versions_agree():
    v = _module_version()
    assert re.fullmatch(r"\d+\.\d+\.\d+", v)
    assert _entry()["version"] == v
    assert _json(PLUGIN / ".claude-plugin" / "plugin.json")["version"] == v


def test_hooks_json_points_at_guard():
    hooks = _json(PLUGIN / "hooks" / "hooks.json")
    assert list(hooks) == ["hooks"]                       # a hooks file wraps the event map
    assert list(hooks["hooks"]) == ["PreToolUse"]
    [group] = hooks["hooks"]["PreToolUse"]
    assert group["matcher"] == "Bash|Edit|Write|MultiEdit|NotebookEdit"
    [h] = group["hooks"]
    assert h["type"] == "command"
    assert h["command"] == 'python3 "${CLAUDE_PLUGIN_ROOT}/hooks/req2spec_guard.py"'
    assert "${CLAUDE_PLUGIN_ROOT}/hooks/req2spec_guard.py" in h["command"]
    assert (PLUGIN / "hooks" / "req2spec_guard.py").is_file()


def test_guard_is_standard_library_only():
    src = (PLUGIN / "hooks" / "req2spec_guard.py").read_text(encoding="utf-8")
    imported = set(re.findall(r"^\s*(?:import|from)\s+([A-Za-z_][\w]*)", src, re.M))
    assert imported <= {"json", "os", "re", "sys", "posixpath", "__future__"}, imported
