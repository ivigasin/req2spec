import json
from pathlib import Path
import shutil

import pytest

from r2s import journal
from r2s import gate as gate_mod
from r2s.errors import GateError, ToolError
from r2s.gate import (SIGNERS, approve, gate_digest, summary, tag_message, tag_name)
from r2s.state import Status, load_state
from r2s import registry

pytestmark = pytest.mark.tool


def _tag(gated, gate=1, key="architect"):
    d = gate_digest(gated.repo, gated.task_dir, gate)
    gated.git.sign_tag(tag_name(gated.task, gate, d), tag_message(gate, d), key=key)
    return d


def _reverify(gated, steps=range(4)):
    for n in steps:
        assert gated.cli("start", str(n)) == 0, gated.cli.err
        assert gated.cli("check", str(n)) == 0, gated.cli.err


def test_approve_with_valid_tag(gated):
    _tag(gated)
    assert approve(gated.repo, gated.task_dir, 1) == "architect"
    assert load_state(gated.task_dir).steps[3].status is Status.APPROVED
    assert journal.read(gated.task_dir)[-1]["actor"] == "architect"
    snap = json.loads((gated.task_dir / ".gate-1.snapshot.json").read_text())
    assert snap["assumptions"] == ["A-001"]
    assert {p["id"] for p in snap["properties"]} == {"INV-1", "INV-2"}


def test_no_tag(gated):
    with pytest.raises(GateError, match="no approval tag"):
        approve(gated.repo, gated.task_dir, 1)


def test_unsigned_tag_refused(gated):
    d = gate_digest(gated.repo, gated.task_dir, 1)
    gated.git.run("tag", "-a", tag_name(gated.task, 1, d), "-m", tag_message(1, d))
    with pytest.raises(GateError, match="signature not valid"):
        approve(gated.repo, gated.task_dir, 1)


def test_stranger_signature_refused(gated):
    _tag(gated, key="stranger")
    with pytest.raises(GateError, match="signature not valid or signer not allowed"):
        approve(gated.repo, gated.task_dir, 1)
    assert load_state(gated.task_dir).steps[3].status is Status.VERIFIED


def test_approve_refuses_after_edit(gated):
    _tag(gated)
    (gated.task_dir / "02-assumptions.md").write_text("edited")
    with pytest.raises(GateError, match="step 3 is"):
        approve(gated.repo, gated.task_dir, 1)
    assert load_state(gated.task_dir).steps[3].status is not Status.APPROVED


def test_old_tag_not_accepted_after_rollback(gated):
    _tag(gated)
    approve(gated.repo, gated.task_dir, 1)
    (gated.task_dir / "02-assumptions.md").write_text(
        "# Assumptions\n\n## Answers\n\n- **A-001** Payments are final.\n- **A-002** New.\n")
    assert gated.cli("status") == 0
    _reverify(gated, range(2, 4))
    with pytest.raises(GateError, match="no approval tag"):
        approve(gated.repo, gated.task_dir, 1)


def test_wrong_message_is_stale_digest(gated):
    d = gate_digest(gated.repo, gated.task_dir, 1)
    gated.git.sign_tag(tag_name(gated.task, 1, d), tag_message(1, "0" * 64))
    with pytest.raises(GateError, match="stale digest"):
        approve(gated.repo, gated.task_dir, 1)


def test_step_not_verified(gated):
    assert gated.cli("rollback", "3") == 0
    with pytest.raises(GateError, match="step 3 is draft"):
        approve(gated.repo, gated.task_dir, 1)


def _signers(gated):
    return gated.repo / SIGNERS


def test_signers_uncommitted_change_refused(gated):
    _tag(gated)
    f = _signers(gated)
    f.write_text(f.read_text() + f"stranger {gated.git.pubs['stranger']}\n")
    with pytest.raises(GateError, match="allowed_signers has uncommitted changes"):
        approve(gated.repo, gated.task_dir, 1)


def test_signers_changed_by_unsigned_commit_refused(gated):
    f = _signers(gated)
    f.write_text(f.read_text() + f"stranger {gated.git.pubs['stranger']}\n")
    gated.git.commit_all("add stranger")
    _tag(gated)
    with pytest.raises(GateError, match="allowed_signers changed by unsigned or unauthorized commit"):
        approve(gated.repo, gated.task_dir, 1)


def test_signers_changed_by_signed_commit_accepted(gated):
    f = _signers(gated)
    f.write_text(f.read_text() + f"stranger {gated.git.pubs['stranger']}\n")
    gated.git.commit_all("add stranger", key="architect")
    _tag(gated)
    assert approve(gated.repo, gated.task_dir, 1) == "architect"


def test_summary_contains_command_and_paraphrase(gated):
    s = summary(gated.repo, gated.task_dir, 1)
    d = gate_digest(gated.repo, gated.task_dir, 1)
    assert f'tag -s {tag_name(gated.task, 1, d)} -m "{tag_message(1, d)}"' in s
    assert "To approve:\ngit -c gpg.format=ssh -c gpg.ssh.program=/" in s
    assert "An order is charged at most once." in s and "Irreversible properties:" in s
    assert "Paying the same order twice must never take money twice." in s
    assert f"Digest: {d}" in s
    assert f"Gate 1 — {gated.task}" in s
    assert "New assumptions:\n- A-001" in s
    heads = ["Changed since last approval:", "Sources:", "New assumptions:",
             "Irreversible properties:", "Digest:", "To approve:"]
    assert [s.index(h) for h in heads] == sorted(s.index(h) for h in heads)
    assert "Cross-cutting" not in s


def test_summary_changed_vs_snapshot(gated):
    _tag(gated)
    approve(gated.repo, gated.task_dir, 1)
    reg = registry.load_registry(gated.repo)
    reg.properties[0].statement = "An order is charged exactly once."
    registry.save_registry(gated.repo, reg)
    s = summary(gated.repo, gated.task_dir, 1)
    changed = s.split("Changed since last approval:")[1].split("Sources:")[0]
    assert "INV-1" in changed and "INV-2" not in changed
    assert "New assumptions:\nnone" in s


def test_cross_cutting_listed_for_gate_2(gated):
    (gated.task_dir / "04-boundaries.md").write_text("# Boundaries\n")
    (gated.task_dir / "boundaries.yaml").write_text("crosscutting_mechanisms:\n  saga: {}\n")
    s = summary(gated.repo, gated.task_dir, 2)
    assert "Cross-cutting properties:" in s and "saga" in s


def test_cli_summary_and_approve_exit_codes(gated):
    assert gated.cli("summary", "1") == 0
    assert "Digest:" in gated.cli.out
    assert gated.cli("approve", "1") == 1
    assert "no approval tag" in gated.cli.err
    _tag(gated)
    assert gated.cli("approve", "1") == 0
    assert "approved by architect" in gated.cli.out
    assert gated.cli("approve", "9") == 3


def test_registry_status_follows_gate_1(gated):
    def statuses():
        return {p.status for p in registry.load_registry(gated.repo).properties}
    assert statuses() == {"draft"}
    _tag(gated)
    assert gated.cli("approve", "1") == 0
    assert statuses() == {"approved"}
    assert gated.cli("rollback", "3") == 0
    assert statuses() == {"draft"}


def test_cross_cutting_none_without_boundaries(gated):
    (gated.task_dir / "04-boundaries.md").write_text("# Boundaries\n")
    (gated.task_dir / "boundaries.yaml").write_text("crosscutting_mechanisms: {}\n")
    s = summary(gated.repo, gated.task_dir, 2)
    assert "Cross-cutting properties:\nnone" in s


# --- forgery paths -----------------------------------------------------------

def _stranger_in_signers(gated):
    f = _signers(gated)
    f.write_text(f.read_text() + f"stranger {gated.git.pubs['stranger']}\n")


def test_c1_ref_ambiguity_replay_refused(gated):
    d = gate_digest(gated.repo, gated.task_dir, 1)
    name, msg = tag_name(gated.task, 1, d), tag_message(1, d)
    gated.git.sign_tag("old-approval", msg)
    old = gated.git.run("rev-parse", "refs/tags/old-approval^{tag}").strip()
    gated.git.run("tag", "-a", name, "-m", msg)
    gated.git.run("update-ref", f"refs/{name}", old)
    with pytest.raises(GateError, match="signature not valid"):
        approve(gated.repo, gated.task_dir, 1)


def test_c1_lightweight_tag_refused(gated):
    d = gate_digest(gated.repo, gated.task_dir, 1)
    gated.git.run("tag", tag_name(gated.task, 1, d))
    with pytest.raises(GateError, match="no approval tag"):
        approve(gated.repo, gated.task_dir, 1)


def test_c1_message_compared_exactly(gated):
    d = gate_digest(gated.repo, gated.task_dir, 1)
    gated.git.sign_tag(tag_name(gated.task, 1, d), tag_message(1, d) + "\n\nextra line")
    with pytest.raises(GateError, match="stale digest"):
        approve(gated.repo, gated.task_dir, 1)


@pytest.mark.parametrize("flag", ["--skip-worktree", "--assume-unchanged"])
def test_c2_hidden_worktree_change_refused(gated, flag):
    gated.git.run("update-index", flag, SIGNERS)
    _stranger_in_signers(gated)
    _tag(gated, key="stranger")
    with pytest.raises(GateError, match="uncommitted changes"):
        approve(gated.repo, gated.task_dir, 1)


def test_signers_never_committed(gated):
    gated.git.run("rm", "--cached", "-q", SIGNERS)
    _tag(gated)
    with pytest.raises(GateError, match="allowed_signers is not committed"):
        approve(gated.repo, gated.task_dir, 1)


def test_c3a_fake_ssh_program_ignored(gated, tmp_path):
    fake = tmp_path / "fake.sh"
    fake.write_text('#!/bin/sh\ncase "$*" in *find-principals*) echo architect;; '
                    '*) echo \'Good "git" signature for architect with ED25519 key SHA256:x\';; esac\n')
    fake.chmod(0o755)
    _tag(gated, key="stranger")
    gated.git.run("config", "gpg.ssh.program", str(fake))
    with pytest.raises(GateError, match="signature not valid"):
        approve(gated.repo, gated.task_dir, 1)


@pytest.mark.skipif(shutil.which("gpg") is None, reason="gpg not installed (attack-path test only)")
def test_c3b_openpgp_signed_signers_commit_refused(gated, tmp_path, monkeypatch):
    import subprocess
    import tempfile
    home = tmp_path / "gnupg"
    home.mkdir(mode=0o700)
    # gpg-agent sockets live under GNUPGHOME and macOS limits socket paths to ~104 chars,
    # so reach the tmp_path home through a short symlink.
    short = Path(tempfile.mkdtemp(prefix="g", dir="/tmp"))
    link = short / "h"
    link.symlink_to(home)
    monkeypatch.setenv("GNUPGHOME", str(link))
    try:
        subprocess.run(["gpg", "--batch", "--passphrase", "", "--quick-generate-key",
                        "attacker <a@example.com>", "ed25519", "sign", "never"],
                       check=True, capture_output=True)
        _stranger_in_signers(gated)
        gated.git.run("add", SIGNERS)
        gated.git.run("-c", "gpg.format=openpgp", "-c", "user.signingkey=attacker", "commit", "-S",
                      "-m", "pgp signed")
        _tag(gated, key="stranger")
        gated.git.run("config", "gpg.format", "openpgp")
        with pytest.raises(GateError,
                           match="allowed_signers changed by unsigned or unauthorized commit"):
            approve(gated.repo, gated.task_dir, 1)
    finally:
        subprocess.run(["gpgconf", "--kill", "gpg-agent"], capture_output=True)
        link.unlink()
        short.rmdir()


def test_c4_shallow_repository_refused(gated):
    head = gated.git.run("rev-parse", "HEAD").strip()
    (gated.repo / ".git" / "shallow").write_text(head + "\n")
    _tag(gated)
    with pytest.raises(GateError, match="repository is shallow"):
        approve(gated.repo, gated.task_dir, 1)


def test_c4_replace_object_ignored(gated):
    key = str(gated.git.keys["architect"])
    gated.git.run("checkout", "-q", "-b", "side")
    _stranger_in_signers(gated)
    gated.git.run("add", SIGNERS)
    gated.git.run("-c", f"user.signingkey={key}", "commit", "-S", "-m", "signed")
    signed = gated.git.run("rev-parse", "HEAD").strip()
    gated.git.run("checkout", "-q", "main")
    _stranger_in_signers(gated)
    gated.git.run("add", SIGNERS)
    gated.git.run("commit", "--no-gpg-sign", "-m", "unsigned")
    unsigned = gated.git.run("rev-parse", "HEAD").strip()
    gated.git.run("replace", unsigned, signed)
    _tag(gated, key="stranger")
    with pytest.raises(GateError, match="unsigned or unauthorized commit"):
        approve(gated.repo, gated.task_dir, 1)


def test_i5_missing_git_is_tool_error(gated, monkeypatch):
    real = shutil.which
    monkeypatch.setattr(gate_mod, "_which", lambda n: None if n == "git" else real(n))
    with pytest.raises(ToolError, match="git: not found"):
        approve(gated.repo, gated.task_dir, 1)
    assert gated.cli("approve", "1") == 2
    assert "git" in gated.cli.err


def test_i5_missing_ssh_keygen_is_tool_error(gated, monkeypatch):
    _tag(gated)
    real = shutil.which
    monkeypatch.setattr(gate_mod, "_which", lambda n: None if n == "ssh-keygen" else real(n))
    with pytest.raises(ToolError, match="ssh-keygen: not found"):
        approve(gated.repo, gated.task_dir, 1)
    assert gated.cli("approve", "1") == 2


def test_i5_broken_ssh_keygen_is_tool_error(gated, tmp_path, monkeypatch):
    _tag(gated)
    broken = tmp_path / "ssh-keygen"
    broken.write_text("not executable")
    real = shutil.which
    monkeypatch.setattr(gate_mod, "_which", lambda n: str(broken) if n == "ssh-keygen" else real(n))
    with pytest.raises(ToolError, match="ssh-keygen"):
        approve(gated.repo, gated.task_dir, 1)


def test_git_failure_is_tool_error_not_clean(gated):
    (gated.repo / ".git" / "index").write_bytes(b"garbage")
    with pytest.raises(ToolError):
        approve(gated.repo, gated.task_dir, 1)


def test_n1_grafts_file_refused(gated):
    _stranger_in_signers(gated)
    gated.git.commit_all("add stranger")
    unsigned = gated.git.run("rev-parse", "HEAD").strip()
    (gated.repo / ".git" / "info").mkdir(exist_ok=True)
    (gated.repo / ".git" / "info" / "grafts").write_text(unsigned + "\n")
    _tag(gated, key="stranger")
    with pytest.raises(GateError, match="repository uses grafts"):
        approve(gated.repo, gated.task_dir, 1)


def test_n1_n2_every_git_call_is_pinned(gated, monkeypatch):
    """A hand-patched commit-graph is too brittle to build; assert every git call disables it."""
    calls = []
    real = gate_mod.subprocess.run

    def spy(cmd, *a, **kw):
        if str(cmd[0]).endswith("git"):
            calls.append((cmd, kw.get("env") or {}))
        return real(cmd, *a, **kw)

    _tag(gated)
    monkeypatch.setattr(gate_mod.subprocess, "run", spy)
    monkeypatch.setenv("GIT_GRAFT_FILE", "/tmp/attacker-grafts")
    monkeypatch.setenv("GIT_DIR", "/tmp/elsewhere")
    approve(gated.repo, gated.task_dir, 1)
    assert calls
    for cmd, env in calls:
        assert "core.commitGraph=false" in cmd and "--no-replace-objects" in cmd
        assert any(c.startswith("gpg.ssh.program=/") for c in cmd) and "gpg.program=false" in cmd
        if "--file" in cmd:  # trusted-key read: no GIT_* at all, no HOME
            assert not [k for k in env if k.startswith("GIT_")] and "HOME" not in env
            continue
        assert env["GIT_GRAFT_FILE"] == gate_mod.NO_GRAFTS
        assert env["GIT_NO_REPLACE_OBJECTS"] == "1" and "GIT_DIR" not in env


def test_d1_orphan_root_signed_by_stranger_refused(gated):
    gated.git.run("checkout", "-q", "--orphan", "evil")
    (_signers(gated)).write_text(f"stranger {gated.git.pubs['stranger']}\n")
    gated.git.commit_all("fresh root", key="stranger")
    _tag(gated, key="stranger")
    with pytest.raises(GateError, match="allowed_signers root commit .* not signed by the trusted key"):
        approve(gated.repo, gated.task_dir, 1)


def test_d1_no_trusted_key_refused(gated):
    gated.git.set_trusted_key(None)
    _tag(gated)
    with pytest.raises(GateError, match="no trusted key; run `git config --global req2spec.trustedKey"):
        approve(gated.repo, gated.task_dir, 1)


def test_d1_repo_local_trusted_key_does_not_count(gated):
    gated.git.set_trusted_key(None)
    gated.git.run("config", "req2spec.trustedKey", gated.git.fingerprints["architect"])
    _tag(gated)
    with pytest.raises(GateError, match="no trusted key"):
        approve(gated.repo, gated.task_dir, 1)


def _orphan_stranger_root(gated):
    gated.git.run("checkout", "-q", "--orphan", "evil")
    _signers(gated).write_text(f"stranger {gated.git.pubs['stranger']}\n")
    gated.git.commit_all("fresh root", key="stranger")
    _tag(gated, key="stranger")


def test_r3_git_config_global_env_ignored(gated, tmp_path, monkeypatch):
    evil = tmp_path / "evil-global"
    evil.write_text(f"[req2spec]\n\ttrustedKey = {gated.git.fingerprints['stranger']}\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(evil))
    _orphan_stranger_root(gated)
    with pytest.raises(GateError, match="root commit .* not signed by the trusted key"):
        approve(gated.repo, gated.task_dir, 1)


def test_r3_git_config_global_env_does_not_break_happy_path(gated, tmp_path, monkeypatch):
    evil = tmp_path / "evil-global"
    evil.write_text(f"[req2spec]\n\ttrustedKey = {gated.git.fingerprints['stranger']}\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(evil))
    _tag(gated)
    assert approve(gated.repo, gated.task_dir, 1) == "architect"


def test_r3_home_env_ignored(gated, tmp_path, monkeypatch):
    fake_home = tmp_path / "fake-home"
    fake_home.mkdir()
    (fake_home / ".gitconfig").write_text(
        f"[req2spec]\n\ttrustedKey = {gated.git.fingerprints['stranger']}\n")
    monkeypatch.setenv("HOME", str(fake_home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(fake_home))
    _orphan_stranger_root(gated)
    with pytest.raises(GateError, match="root commit .* not signed by the trusted key"):
        approve(gated.repo, gated.task_dir, 1)


def test_r3_xdg_config_file_in_account_home_is_read(gated):
    gated.git.set_trusted_key(None)
    cfg = gated.git.home / ".config" / "git"
    cfg.mkdir(parents=True)
    (cfg / "config").write_text(
        f"[req2spec]\n\ttrustedKey = {gated.git.fingerprints['architect']}\n")
    _tag(gated)
    assert approve(gated.repo, gated.task_dir, 1) == "architect"


def test_r3_summary_shows_trusted_key(gated):
    s = summary(gated.repo, gated.task_dir, 1)
    assert f"Trusted key: {gated.git.fingerprints['architect']}\n\nDigest:" in s
    gated.git.set_trusted_key(None)
    s = summary(gated.repo, gated.task_dir, 1)
    assert "Trusted key: not set \u2014 run git config --global req2spec.trustedKey <fingerprint>" in s


def test_d1_wrong_trusted_key_refused(gated):
    gated.git.set_trusted_key(gated.git.fingerprints["stranger"])
    _tag(gated)
    with pytest.raises(GateError, match="root commit .* not signed by the trusted key"):
        approve(gated.repo, gated.task_dir, 1)


# --- git objects re-hashed (git does not re-hash loose objects on read) ------

def _oid(gated, rev):
    return gated.git.run("rev-parse", rev).strip()


def _overwrite_loose(gated, oid, typ, content: bytes):
    """Replace a loose object's file with different content under the same id (git makes it 0444)."""
    import os
    import zlib
    p = gated.repo / ".git" / "objects" / oid[:2] / oid[2:]
    assert p.is_file(), f"{oid} is not loose"
    os.chmod(p, 0o644)
    p.write_bytes(zlib.compress(typ.encode() + b" %d\0" % len(content) + content))


def _tree_entries(raw: bytes):
    out, i = [], 0
    while i < len(raw):
        sp, nul = raw.index(b" ", i), raw.index(b"\0", i)
        out.append((raw[i:sp], raw[sp + 1:nul], raw[nul + 1:nul + 21]))
        i = nul + 21
    return out


def _git_bytes(gated, *args, data: bytes | None = None) -> bytes:
    import os
    import subprocess
    return subprocess.run(["git", "-C", str(gated.repo), *args], input=data, capture_output=True,
                          check=True, env={**os.environ, "GIT_CONFIG_GLOBAL": str(gated.git.global_config),
                                           "GIT_CONFIG_NOSYSTEM": "1"}).stdout


def _evil_signers(gated) -> bytes:
    return _signers(gated).read_bytes() + f"stranger {gated.git.pubs['stranger']}\n".encode()


def _checkout_signers_clean(gated):
    """Rewrite the signers worktree file from the index and keep the index stat-clean (not racy)."""
    import os
    import time
    _signers(gated).unlink()
    gated.git.run("checkout", "--", SIGNERS)
    later = time.time() + 5
    os.utime(gated.repo / ".git" / "index", (later, later))


def test_h1_tampered_loose_signers_blob_refused(gated):
    blob = _oid(gated, f"HEAD:{SIGNERS}")
    evil = _evil_signers(gated)
    _overwrite_loose(gated, blob, "blob", evil)
    # index and worktree agree with what git now (wrongly) reads, so only the hash betrays it
    _checkout_signers_clean(gated)
    assert _signers(gated).read_bytes() == evil
    assert gated.git.run("status", "--porcelain", "--", SIGNERS) == ""
    _tag(gated, key="stranger")
    with pytest.raises(GateError, match=f"object {blob[:12]}.*hash mismatch"):
        approve(gated.repo, gated.task_dir, 1)
    assert load_state(gated.task_dir).steps[3].status is Status.VERIFIED


def test_h2_tampered_tree_refused(gated):
    evil = _evil_signers(gated)
    blob = _git_bytes(gated, "hash-object", "-w", "--stdin", data=evil).decode().strip()
    sub = _git_bytes(gated, "mktree", data=f"100644 blob {blob}\tallowed_signers\n".encode())
    sub = bytes.fromhex(sub.decode().strip())
    # every commit's root tree points .req2spec at the evil subtree; commit ids and signatures unchanged
    for t in set(gated.git.run("log", "--format=%T").split()):
        raw = b"".join(m + b" " + n + b"\0" + (sub if n == b".req2spec" else i)
                       for m, n, i in _tree_entries(_git_bytes(gated, "cat-file", "tree", t)))
        _overwrite_loose(gated, t, "tree", raw)
    gated.git.run("update-index", "--cacheinfo", f"100644,{blob},{SIGNERS}")
    _checkout_signers_clean(gated)
    assert _git_bytes(gated, "show", f"HEAD:{SIGNERS}") == evil
    # (this git's `status` happens to re-hash trees and fails; the gate must not rely on that)
    _tag(gated, key="stranger")
    with pytest.raises(GateError, match="hash mismatch"):
        approve(gated.repo, gated.task_dir, 1)


def test_h3_tampered_signed_commit_refused(gated):
    root = gated.git.run("rev-list", "--max-parents=0", "HEAD").strip()
    raw = _git_bytes(gated, "cat-file", "commit", root)
    assert b"-----BEGIN SSH SIGNATURE-----" in raw
    _overwrite_loose(gated, root, "commit", raw.replace(b"allowed signers", b"allowed signerz"))
    _tag(gated)
    with pytest.raises(GateError, match=f"object {root[:12]}.*hash mismatch"):
        approve(gated.repo, gated.task_dir, 1)


def test_h3_tampered_tag_refused(gated):
    _tag(gated)
    d = gate_digest(gated.repo, gated.task_dir, 1)
    oid = _oid(gated, f"refs/tags/{tag_name(gated.task, 1, d)}")
    raw = _git_bytes(gated, "cat-file", "tag", oid)
    _overwrite_loose(gated, oid, "tag", raw.replace(b"tagger Test", b"tagger Tost"))
    with pytest.raises(GateError, match="hash mismatch"):
        approve(gated.repo, gated.task_dir, 1)


def test_h4_packed_objects_approve(gated):
    _stranger_in_signers(gated)
    gated.git.commit_all("add stranger", key="architect")
    _tag(gated, key="stranger")
    gated.git.run("gc", "-q", "--prune=now")
    assert not list((gated.repo / ".git" / "objects").glob("[0-9a-f][0-9a-f]/*"))
    assert approve(gated.repo, gated.task_dir, 1) == "stranger"


def test_h5_signers_change_in_merged_branch_needs_signature(gated):
    """The trusted list comes from the gate's own walk over every parent, not only first parents."""
    gated.git.run("checkout", "-q", "-b", "side")
    _stranger_in_signers(gated)
    gated.git.commit_all("unsigned add")
    gated.git.run("checkout", "-q", "main")
    gated.git.run("merge", "-q", "--no-ff", "--no-gpg-sign", "-m", "merge side", "side")
    _tag(gated, key="stranger")
    with pytest.raises(GateError, match="unsigned or unauthorized commit"):
        approve(gated.repo, gated.task_dir, 1)


# --- principal text cannot forge the trusted fingerprint ----------------------

def _forged_line(gated) -> str:
    """A quoted principal that makes ssh-keygen print the trusted fingerprint before the real one."""
    return f'"x with ED25519 key {gated.git.fingerprints["architect"]}" {gated.git.pubs["stranger"]}\n'


def test_p1_quoted_principal_root_forgery_refused(gated):
    gated.git.run("checkout", "-q", "--orphan", "evil")
    _signers(gated).write_text(_forged_line(gated))
    gated.git.commit_all("forged root", key="stranger")
    _tag(gated, key="stranger")
    with pytest.raises(GateError, match="allowed_signers .*line 1"):
        approve(gated.repo, gated.task_dir, 1)


def test_p1_quoted_principal_recreation_forgery_refused(gated):
    f = _signers(gated)
    f.unlink()
    gated.git.commit_all("drop signers", key="architect")
    f.write_text(_forged_line(gated))
    gated.git.commit_all("re-create signers", key="stranger")
    _tag(gated, key="stranger")
    with pytest.raises(GateError, match="allowed_signers .*line 1"):
        approve(gated.repo, gated.task_dir, 1)


def test_p1_trusted_path_ignores_principal_text_even_without_validation(gated, monkeypatch):
    """Defence in depth: with the principal check disabled, the root is still refused."""
    monkeypatch.setattr(gate_mod, "_check_principals", lambda content, commit: None)
    gated.git.run("checkout", "-q", "--orphan", "evil")
    _signers(gated).write_text(_forged_line(gated))
    gated.git.commit_all("forged root", key="stranger")
    _tag(gated, key="stranger")
    with pytest.raises(GateError, match="root commit .* not signed by the trusted key"):
        approve(gated.repo, gated.task_dir, 1)


@pytest.mark.parametrize("principal", ['"arch itect"', "arch\x01itect", "'architect'"])
def test_p2_bad_principal_refused(gated, principal):
    f = _signers(gated)
    f.write_text(f.read_text() + f"{principal} {gated.git.pubs['stranger']}\n")
    gated.git.commit_all("odd principal", key="architect")
    _tag(gated)
    with pytest.raises(GateError, match="allowed_signers .*line 2"):
        approve(gated.repo, gated.task_dir, 1)


def test_p3_plain_principals_and_comments_still_work(gated):
    f = _signers(gated)
    f.write_text("# signers\n\n" + f.read_text()
                 + f'stranger,s2 namespaces="git" {gated.git.pubs["stranger"]}\n')
    gated.git.commit_all("add stranger", key="architect")
    _tag(gated, key="stranger")
    assert approve(gated.repo, gated.task_dir, 1) == "stranger"


def test_p4_tag_with_extra_signature_marker_refused(gated):
    d = gate_digest(gated.repo, gated.task_dir, 1)
    gated.git.sign_tag(tag_name(gated.task, 1, d),
                       tag_message(1, d) + "\n-----BEGIN SIGNED MESSAGE-----")
    with pytest.raises(GateError, match="signature not valid"):
        approve(gated.repo, gated.task_dir, 1)


def test_h6_sha256_repository_objects_verified(tmp_path, monkeypatch):
    import os
    import subprocess
    repo = tmp_path / "r"
    repo.mkdir()
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "none"))

    def git(*a):
        return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, check=True,
                              env=dict(os.environ)).stdout.decode()

    git("init", "-q", "--object-format=sha256")
    (repo / ".req2spec").mkdir()
    (repo / ".req2spec" / "allowed_signers").write_text("x y\n")
    git("add", "-A")
    git("-c", "user.name=a", "-c", "user.email=a@b", "commit", "-q", "--no-gpg-sign", "-m", "m")
    head = git("rev-parse", "HEAD").strip()
    assert len(head) == 64
    objs = gate_mod._Objects(gate_mod._Git(repo))
    assert objs.signers(head) == b"x y\n"
    blob = git("rev-parse", f"HEAD:{SIGNERS}").strip()
    p = repo / ".git" / "objects" / blob[:2] / blob[2:]
    os.chmod(p, 0o644)
    p.write_bytes(__import__("zlib").compress(b"blob 4\0evil"))
    with pytest.raises(GateError, match="hash mismatch"):
        gate_mod._Objects(gate_mod._Git(repo)).signers(head)
