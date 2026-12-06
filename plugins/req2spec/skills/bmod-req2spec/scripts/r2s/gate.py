"""Architect gates: summary text and approval through a signed git tag (design spec sections 10-11)."""
from __future__ import annotations

import hashlib
import json
import os
import pwd
import re
import shutil
import subprocess
import tempfile
from datetime import date
from pathlib import Path

import yaml

from . import documents, fm, journal, paths, registry, state as st
from .errors import GateError, ToolError
from .hashing import step_fingerprint

GATES: dict[int, int] = {1: 3, 2: 4, 3: 8}
SIGNERS = ".req2spec/allowed_signers"

_GOOD_SIG = re.compile(r'Good "git" signature for (\S+) with \S+ key (\S+)')


def _which(name: str) -> str | None:
    return shutil.which(name)


def _ssh_keygen() -> str:
    """Absolute path of a runnable ssh-keygen."""
    path = _which("ssh-keygen")
    if not path:
        raise ToolError("ssh-keygen: not found")
    try:
        subprocess.run([path, "-?"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as e:
        raise ToolError(f"ssh-keygen: not usable: {e}") from e
    return str(Path(path).resolve())


NO_GRAFTS = "/nonexistent/req2spec-no-grafts"


def _env() -> dict[str, str]:
    keep = ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM")
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") or k in keep}
    env["GIT_NO_REPLACE_OBJECTS"] = "1"
    env["GIT_GRAFT_FILE"] = NO_GRAFTS
    return env


class _Git:
    """git with signing pinned to ssh-keygen, no replace objects/grafts/commit-graph, scrubbed env.

    git and ssh-keygen are resolved and sanity-checked once, when this object is built.
    """

    def __init__(self, repo: Path):
        self.repo = repo
        self.git = _which("git")
        if not self.git:
            raise ToolError("git: not found")
        self.keygen = _ssh_keygen()

    def run(self, *args: str, allowed: Path | None = None, env: dict | None = None):
        cfg = ["gpg.format=ssh", f"gpg.ssh.program={self.keygen}", "gpg.program=false",
               "gpg.x509.program=false", "core.commitGraph=false"]
        if allowed is not None:
            cfg.append(f"gpg.ssh.allowedSignersFile={allowed}")
        cmd = [self.git, "--no-replace-objects", "-C", str(self.repo)]
        for c in cfg:
            cmd += ["-c", c]
        try:
            return subprocess.run([*cmd, *args], capture_output=True, text=True,
                                  env=_env() if env is None else env)
        except OSError as e:
            raise ToolError(f"git: not usable: {e}") from e

    def ok(self, *args: str) -> str:
        p = self.run(*args)
        if p.returncode != 0:
            raise ToolError(f"git {args[0]} failed: {p.stderr.strip()}")
        return p.stdout


def gate_digest(repo: Path, task_dir: Path, gate: int) -> str:
    lines = []
    for step in st.STEPS[:GATES[gate] + 1]:
        fp = step_fingerprint(repo, task_dir, step)
        if fp is None:
            raise GateError(f"step {step.id} has no outputs")
        lines.append(f"{step.id}\t{fp}")
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def tag_name(task: str, gate: int, digest: str) -> str:
    return f"req2spec/{task}/gate-{gate}-{digest[:12]}"


def tag_message(gate: int, digest: str) -> str:
    return f"gate={gate} digest={digest}"


# --- summary ---------------------------------------------------------------

def _assumption_ids(task_dir: Path) -> list[str]:
    """A-ids defined under `## Answers` in 02-assumptions.md."""
    return sorted(documents.parse_assumptions(task_dir)[1])


def _step3_properties(repo: Path, task: str) -> list[dict]:
    reg = registry.load_registry(repo)
    return json.loads(registry.projection(reg, task, 3))["properties"]


def _snapshot_file(task_dir: Path, gate: int) -> Path:
    return task_dir / f".gate-{gate}.snapshot.json"


def _load_snapshot(task_dir: Path, gate: int) -> dict | None:
    f = _snapshot_file(task_dir, gate)
    if not f.is_file():
        return None
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except ValueError:
        return None


def _crosscutting(task_dir: Path) -> list[str]:
    f = task_dir / "boundaries.yaml"
    if not f.is_file():
        return []
    data = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
    mech = data.get("crosscutting_mechanisms") if isinstance(data, dict) else None
    return sorted(mech) if isinstance(mech, (dict, list)) else []


def _block(title: str, lines: list[str]) -> str:
    return "\n".join([title, *(lines or ["none"]), ""])


def summary(repo: Path, task_dir: Path, gate: int) -> str:
    task = paths.task_name(task_dir.parent)
    digest = gate_digest(repo, task_dir, gate)
    props = _step3_properties(repo, task)
    snap = _load_snapshot(task_dir, gate)
    old = {p["id"]: p for p in snap["properties"]} if snap else {}
    changed = [p["id"] for p in props if old.get(p["id"]) != p]
    req = task_dir / "00-requirements.md"
    sources = (fm.split(req.read_text(encoding="utf-8"))[0].get("sources") or []) if req.is_file() else []
    known = set(snap["assumptions"]) if snap else set()
    new_assumptions = [a for a in _assumption_ids(task_dir) if a not in known]
    reg = registry.load_registry(repo)
    irreversible: list[str] = []
    for p in sorted((p for p in reg.properties if p.task == task and p.irreversible),
                    key=lambda p: p.id):
        irreversible += [f"- {p.id}: {p.statement}", f"  {p.paraphrase or '(no paraphrase)'}"]
    blocks = [
        f"Gate {gate} — {task}\n",
        _block("Changed since last approval:", [f"- {i}" for i in changed]),
        _block("Sources:", [f"- {s}" for s in sources]),
        _block("New assumptions:", [f"- {a}" for a in new_assumptions]),
        _block("Irreversible properties:", irreversible),
    ]
    if gate in (2, 3):
        blocks.append(_block("Cross-cutting properties:", [f"- {k}" for k in _crosscutting(task_dir)]))
    tag, msg = tag_name(task, gate, digest), tag_message(gate, digest)
    trusted = _read_trusted_key(_Git(repo)) or f"not set \u2014 run {TRUST_HINT}"
    blocks.append(f"Trusted key: {trusted}\n")
    blocks.append(f"Digest: {digest}\n")
    blocks.append(f'To approve:\ngit tag -s {tag} -m "{msg}"\n')
    return "\n".join(blocks)


# --- approval --------------------------------------------------------------

_SSH_SIG = "-----BEGIN SSH SIGNATURE-----"


def _require_full_history(g: _Git) -> None:
    if g.ok("rev-parse", "--is-shallow-repository").strip() == "true":
        raise GateError("repository is shallow; approval needs full history")
    common = Path(g.ok("rev-parse", "--git-common-dir").strip())
    if not common.is_absolute():
        common = g.repo / common
    if (common / "info" / "grafts").exists():
        raise GateError("repository uses grafts; approval needs real history")


def _account_home() -> Path:
    """The account's real home directory (never $HOME). Tests monkeypatch this function."""
    return Path(pwd.getpwuid(os.getuid()).pw_dir)


TRUST_HINT = "git config --global req2spec.trustedKey <fingerprint>"


def _read_trusted_key(g: _Git) -> str:
    """First non-empty req2spec.trustedKey from the account's own git config files."""
    clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k != "HOME"}
    home = _account_home()
    for f in (home / ".gitconfig", home / ".config" / "git" / "config"):
        if not f.is_file():
            continue
        p = g.run("config", "--file", str(f), "--no-includes", "--get", "req2spec.trustedKey",
                  env=clean)
        if p.returncode not in (0, 1):
            raise ToolError(f"git config failed: {p.stderr.strip()}")
        if p.stdout.strip():
            return p.stdout.strip()
    return ""


def _trusted_key(g: _Git) -> str:
    key = _read_trusted_key(g)
    if not key:
        raise GateError(f"no trusted key; run `{TRUST_HINT}` once")
    return key


def _head_signers(g: _Git) -> str:
    p = g.run("show", f"HEAD:{SIGNERS}")
    if p.returncode != 0:
        raise GateError("allowed_signers is not committed")
    return p.stdout


def _verify_root(g: _Git, sha: str, trusted: str) -> None:
    bad = GateError(f"allowed_signers root commit {sha[:8]} not signed by the trusted key")
    own = g.run("show", f"{sha}:{SIGNERS}")
    if own.returncode != 0 or _SSH_SIG not in g.ok("cat-file", "commit", sha):
        raise bad
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / "allowed_signers"
        tmp.write_text(own.stdout, encoding="utf-8")
        r = g.run("verify-commit", sha, allowed=tmp)
    m = _GOOD_SIG.search(r.stdout + r.stderr)
    if r.returncode != 0 or not m or m.group(2) != trusted:
        raise bad


def verify_signers_file(repo: Path, g: _Git | None = None) -> None:
    g = g or _Git(repo)
    f = repo / SIGNERS
    if not f.is_file():
        raise GateError(f"{SIGNERS} not found")
    _require_full_history(g)
    listed = g.ok("ls-files", "-v", "--", SIGNERS).strip()
    if not listed:
        raise GateError("allowed_signers is not committed")
    flag = listed[0]
    if flag == "S" or flag.islower():
        raise GateError("allowed_signers has uncommitted changes")
    if g.ok("status", "--porcelain", "--", SIGNERS).strip():
        raise GateError("allowed_signers has uncommitted changes")
    head = _head_signers(g)
    if f.read_text(encoding="utf-8") != head:
        raise GateError("allowed_signers has uncommitted changes")
    commits = g.ok("log", "--full-history", "--reverse", "--format=%H", "--", SIGNERS).split()
    if not commits:
        raise GateError("allowed_signers is not committed")
    trusted = _trusted_key(g)
    for i, sha in enumerate(commits):
        if i == 0:
            _verify_root(g, sha, trusted)
            continue
        bad = GateError(f"allowed_signers changed by unsigned or unauthorized commit {sha[:8]}")
        parent = g.run("show", f"{sha}^:{SIGNERS}")
        if parent.returncode != 0:
            raise bad
        raw = g.ok("cat-file", "commit", sha)
        if _SSH_SIG not in raw:
            raise bad
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td) / "allowed_signers"
            tmp.write_text(parent.stdout, encoding="utf-8")
            r = g.run("verify-commit", sha, allowed=tmp)
        if r.returncode != 0 or not _GOOD_SIG.search(r.stdout + r.stderr):
            raise bad


def _tag_body(raw: str) -> str:
    body = raw.partition("\n\n")[2]
    return body.split(_SSH_SIG)[0].rstrip("\n")


def approve(repo: Path, task_dir: Path, gate: int) -> str:
    state = st.load_state(task_dir)
    st.refresh(repo, task_dir, state)
    st.save_state(task_dir, state)
    n = GATES[gate]
    status = state.steps[n].status
    if status is not st.Status.VERIFIED:
        raise GateError(f"step {n} is {status.value}")
    g = _Git(repo)
    verify_signers_file(repo, g)
    digest = gate_digest(repo, task_dir, gate)
    tag = tag_name(state.task, gate, digest)
    ref = g.run("rev-parse", "--verify", "-q", f"refs/tags/{tag}^{{tag}}")
    if ref.returncode != 0 or not ref.stdout.strip():
        raise GateError(f"no approval tag {tag}; run `req2spec summary {gate}`")
    oid = ref.stdout.strip()
    raw = g.ok("cat-file", "tag", oid)
    with tempfile.TemporaryDirectory() as td:
        allowed = Path(td) / "allowed_signers"
        allowed.write_text(_head_signers(g), encoding="utf-8")
        r = g.run("verify-tag", oid, allowed=allowed)
    m = _GOOD_SIG.search(r.stdout + r.stderr)
    if r.returncode != 0 or not m or _SSH_SIG not in raw:
        raise GateError("signature not valid or signer not allowed")
    principal = m.group(1)
    if _tag_body(raw) != tag_message(gate, digest):
        raise GateError(f"stale digest; run `req2spec summary {gate}` again")
    state.steps[n].status = st.Status.APPROVED
    snap = {"gate": gate, "digest": digest,
            "properties": _step3_properties(repo, state.task),
            "assumptions": _assumption_ids(task_dir)}
    _snapshot_file(task_dir, gate).write_text(json.dumps(snap, indent=2) + "\n", encoding="utf-8")
    st.save_state(task_dir, state)
    if gate == 3:
        _set_spec_meta(task_dir, status="approved", updated=date.today().isoformat())
    journal.append(task_dir, principal, "approve", step=n, gate=gate, fingerprint=digest)
    return principal


def _set_spec_meta(task_dir: Path, **changes: str) -> None:
    """Set frontmatter keys of the specification file; write only when a value changes.

    `status` and `updated` are ignored by the `@spec` fingerprint, so this never invalidates step 8."""
    f = paths.spec_path(task_dir)
    if not f.is_file():
        return
    try:
        meta, body = fm.split(f.read_text(encoding="utf-8"))
    except ValueError:
        return  # unparsable frontmatter: leave the file untouched; check 8 reports S8-STALE
    if all(meta.get(k) == v for k, v in changes.items()):
        return
    f.write_text(fm.join({**meta, **changes}, body), encoding="utf-8", newline="\n")


def sync_status(repo: Path, task: str, state: st.TaskState, task_dir: Path | None = None) -> None:
    """Registry property status follows step 3; the specification's `status` follows step 8."""
    want = "approved" if state.steps[3].status is st.Status.APPROVED else "draft"
    reg = registry.load_registry(repo)
    mine = [p for p in reg.properties if p.task == task]
    if not all(p.status == want for p in mine):
        for p in mine:
            p.status = want
        registry.save_registry(repo, reg)
    if task_dir is not None:
        spec = "approved" if state.steps[8].status is st.Status.APPROVED else "draft"
        _set_spec_meta(task_dir, status=spec)
