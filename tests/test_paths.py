import os

import pytest

from r2s.paths import (export_tool_env, registry_dir, run_dir, slug, spec_path,
                       task_name)


def test_paths(project):
    repo, c = project
    assert task_name(c) == "epic-order-payment" and slug(c) == "order-payment"
    assert run_dir(c).name == "formal-spec-order-payment"
    assert spec_path(run_dir(c)).name == "formal-spec-order-payment.md"
    assert registry_dir(repo) == repo / "out" / "req2spec-registry"


def test_slug_rejects_other_folders(tmp_path):
    with pytest.raises(ValueError):
        slug(tmp_path / "prd-shop")


def test_custom_config_overrides(project):
    repo, _ = project
    (repo / "_bmad/custom").mkdir()
    (repo / "_bmad/custom/config.toml").write_text(
        '[modules.req2spec]\nregistry_dir = "{project-root}/reg"\n')
    assert registry_dir(repo) == repo / "reg"


def test_export_tool_env_keeps_existing(project, monkeypatch):
    monkeypatch.setenv("REQ2SPEC_SOUFFLE", "/x/souffle")
    export_tool_env(project[0])
    assert os.environ["REQ2SPEC_SOUFFLE"] == "/x/souffle"


def test_export_tool_env_from_config_then_default(project, monkeypatch):
    repo, _ = project
    monkeypatch.delenv("REQ2SPEC_SOUFFLE")
    monkeypatch.delenv("REQ2SPEC_ALLOY_JAR")
    (repo / "_bmad/custom").mkdir()
    (repo / "_bmad/custom/config.user.toml").write_text(
        '[modules.req2spec]\nsouffle = "/opt/souffle"\n')
    export_tool_env(repo)
    assert os.environ["REQ2SPEC_SOUFFLE"] == "/opt/souffle"
    assert os.environ["REQ2SPEC_ALLOY_JAR"] == str(
        repo / "_bmad/req2spec/vendor/alloy.jar")
    # export_tool_env writes os.environ directly; undo so later tests see the dev defaults
    monkeypatch.setitem(os.environ, "REQ2SPEC_SOUFFLE", "souffle")


def _souffle_cfg(repo, value):
    (repo / "_bmad/custom").mkdir(exist_ok=True)
    (repo / "_bmad/custom/config.toml").write_text(
        f'[modules.req2spec]\nsouffle = "{value}"\n')


def test_souffle_bare_name_is_exported_unchanged(project, monkeypatch):
    repo, _ = project
    monkeypatch.delenv("REQ2SPEC_SOUFFLE")
    _souffle_cfg(repo, "souffle")
    export_tool_env(repo)
    assert os.environ["REQ2SPEC_SOUFFLE"] == "souffle"
    monkeypatch.setitem(os.environ, "REQ2SPEC_SOUFFLE", "souffle")


def test_souffle_relative_path_resolves_against_repo(project, monkeypatch):
    repo, _ = project
    monkeypatch.delenv("REQ2SPEC_SOUFFLE")
    _souffle_cfg(repo, "tools/souffle")
    export_tool_env(repo)
    assert os.environ["REQ2SPEC_SOUFFLE"] == str(repo / "tools/souffle")
    monkeypatch.setitem(os.environ, "REQ2SPEC_SOUFFLE", "souffle")
