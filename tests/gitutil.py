"""Throwaway git repos for gate tests. Never touches ~/.gitconfig."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path


class Repo:
    def __init__(self, root: Path, global_config: Path):
        self.root = root
        self.global_config = global_config

    def run(self, *git_args: str, check: bool = True) -> str:
        p = subprocess.run(["git", "-C", str(self.root), *git_args], capture_output=True,
                           text=True, env={**os.environ, "GIT_CONFIG_GLOBAL": str(self.global_config),
                                           "GIT_CONFIG_NOSYSTEM": "1"})
        if check and p.returncode != 0:
            raise RuntimeError(f"git {' '.join(git_args)} failed: {p.stderr}")
        return p.stdout

    def commit_all(self, msg: str) -> None:
        self.run("add", "-A")
        self.run("commit", "--no-gpg-sign", "-q", "-m", msg)


def make_repo(tmp_path: Path, monkeypatch=None, user: str = "Dana Lead") -> Repo:
    global_config = tmp_path / "gitconfig-global"
    global_config.write_text("")
    if monkeypatch is not None:
        monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(global_config))
        monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    root = tmp_path / "proj"
    root.mkdir()
    repo = Repo(root, global_config)
    repo.run("init", "-q", "-b", "main")
    repo.run("config", "user.name", user)
    repo.run("config", "user.email", "test@example.com")
    return repo
