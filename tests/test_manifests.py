"""The BMAD module record and member manifests (task 13, design spec 16.7)."""
import re
import tomllib
from pathlib import Path

from r2s import fm

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / "plugins" / "req2spec" / "skills"
RECORD = SKILLS / "bmod-req2spec"
SCRIPTS = RECORD / "scripts"


def _record() -> dict:
    return tomllib.loads((RECORD / "bmod.toml").read_text(encoding="utf-8"))["bmod"]


def test_module_record():
    b = _record()
    assert b["code"] == "req2spec" and re.fullmatch(r"\d+\.\d+\.\d+", b["version"])
    assert b["update_source"] == "plugin:req2spec"
    members = sorted(d.name for d in SKILLS.iterdir() if d.is_dir() and d.name != "bmod-req2spec")
    assert sorted(b["skills"]) == members and all(m.startswith("req2spec") for m in members)
    assert b["skills"][0] == "req2spec"
    assert len(b["skills"]) == 11  # the eleven members; the record stub is the twelfth SKILL.md


def test_record_requirements_and_config():
    b = _record()
    assert b["required_skills"] == [
        {"skill": "bmad", "version": "7.2.0", "source": "plugin:bmad-core-tools"},
        {"skill": "bmad-agent-po", "version": "7.2.0", "source": "plugin:bmad-method"},
    ]
    assert b["pre_install_message"] == ""
    assert "Java 17+" in b["post_install_message"] and "Soufflé" in b["post_install_message"]
    assert [(q["key"], q["default"]) for q in b["config_questions"]] == [
        ("alloy_jar", "{project-root}/_bmad/req2spec/vendor/alloy.jar"), ("souffle", "souffle")]
    assert b["config_defaults"] == {"registry_dir": "{output_folder}/req2spec-registry"}


def test_every_script_is_declared_and_exists():
    b = _record()
    on_disk = sorted(p.relative_to(RECORD).as_posix()
                     for p in SCRIPTS.rglob("*")
                     if p.is_file() and "__pycache__" not in p.parts)
    assert sorted(b["scripts"]) == on_disk
    assert b["scripts"] == sorted(b["scripts"])


def test_no_generated_files_under_scripts():
    """Installed copies may be read-only and only declared files are installed: no caches here.
    The entry script and tests/conftest.py both set sys.dont_write_bytecode."""
    assert not [p for p in SCRIPTS.rglob("*") if p.name == "__pycache__" or p.suffix in (".pyc", ".class")]


def test_member_manifests():
    for d in SKILLS.iterdir():
        if d.name == "bmod-req2spec" or not d.is_dir():
            continue
        m = tomllib.loads((d / "bmod.toml").read_text(encoding="utf-8"))
        assert m["skill"]["bmod"] == "bmod-req2spec" and m["skill"]["source"] == "plugin:req2spec"
        h = m["skill"]["help"]
        assert h["phase"] == "plan" and h["when"]
        for key in ("summary", "not_when", "writes"):
            assert isinstance(h[key], str) and h[key].strip(), (d.name, key)
        if d.name == "req2spec":
            assert "after" not in h  # BMAD validate_manifests.py: after names must ship here


def test_routing_has_method_slot():
    r = tomllib.loads((RECORD / "help" / "routing.toml").read_text(encoding="utf-8"))
    assert any(s["module"] == "method" and s["recommend"] == "req2spec" for s in r["slots"])
    assert any(x["kind"] == "state" and x["recommend"] == "req2spec" for x in r["routes"])
    assert r["module"]["role"] and r["module"]["not_for"] and r["module"]["rules"]


def test_help_topic():
    meta, body = fm.split((RECORD / "help" / "req2spec.md").read_text(encoding="utf-8"))
    assert meta["title"] and meta["when"] and meta["tags"]
    for word in ("Gate 1", "Gate 2", "Gate 3", "formal-spec-", "summary", "Approve"):
        assert word in body, word
