"""Throwaway git repos with SSH-signing keys for gate tests. Never touches ~/.gitconfig or ~/.ssh."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

def isolate(monkeypatch, global_config: Path) -> None:
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(global_config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


class SignedRepo:
    def __init__(self, root: Path, keys: dict[str, Path], global_config: Path, home: Path):
        self.root = root
        self.keys = keys
        self.global_config = global_config
        self.home = home
        self.fingerprints: dict[str, str] = {}

    def set_trusted_key(self, fingerprint: str | None) -> None:
        text = f"[req2spec]\n\ttrustedKey = {fingerprint}\n" if fingerprint else ""
        (self.home / ".gitconfig").write_text(text)

    def run(self, *git_args: str, check: bool = True) -> str:
        p = subprocess.run(["git", "-C", str(self.root), *git_args], capture_output=True,
                           text=True, env={**os.environ, "GIT_CONFIG_GLOBAL": str(self.global_config),
                                "GIT_CONFIG_NOSYSTEM": "1"})
        if check and p.returncode != 0:
            raise RuntimeError(f"git {' '.join(git_args)} failed: {p.stderr}")
        return p.stdout

    def _sign_args(self, key: str) -> list[str]:
        return ["-c", f"user.signingkey={self.keys[key]}"]

    def sign_tag(self, name: str, message: str, key: str = "architect") -> None:
        self.run(*self._sign_args(key), "tag", "-s", name, "-m", message)

    def commit_all(self, msg: str, key: str | None = None) -> None:
        self.run("add", "-A")
        if key:
            self.run(*self._sign_args(key), "commit", "-S", "-m", msg)
        else:
            self.run("commit", "--no-gpg-sign", "-m", msg)


def _keygen(path: Path) -> str:
    p = subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", path.name,
                        "-f", str(path)], capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"ssh-keygen failed: {p.stderr}")
    return Path(f"{path}.pub").read_text().strip()


def _fingerprint(path: Path) -> str:
    p = subprocess.run(["ssh-keygen", "-lf", f"{path}.pub"], capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"ssh-keygen -l failed: {p.stderr}")
    return p.stdout.split()[1]


def make_repo(tmp_path: Path, monkeypatch=None) -> SignedRepo:
    global_config = tmp_path / "gitconfig-global"
    global_config.write_text("")
    home = tmp_path / "account-home"
    home.mkdir()
    if monkeypatch is not None:
        isolate(monkeypatch, global_config)
        monkeypatch.setattr("r2s.gate._account_home", lambda: home)
    root = tmp_path / "proj"
    root.mkdir()
    keydir = tmp_path / "keys"
    keydir.mkdir()
    keys = {name: keydir / name for name in ("architect", "stranger")}
    pubs = {name: _keygen(path) for name, path in keys.items()}
    repo = SignedRepo(root, keys, global_config, home)
    repo.fingerprints = {name: _fingerprint(path) for name, path in keys.items()}
    repo.set_trusted_key(repo.fingerprints["architect"])
    repo.pubs = pubs
    repo.run("init", "-q", "-b", "main")
    repo.run("config", "user.name", "Test")
    repo.run("config", "user.email", "test@example.com")
    repo.run("config", "gpg.format", "ssh")
    (root / ".req2spec").mkdir()
    (root / ".req2spec" / "allowed_signers").write_text(f"architect {pubs['architect']}\n")
    repo.commit_all("allowed signers", key="architect")
    return repo
