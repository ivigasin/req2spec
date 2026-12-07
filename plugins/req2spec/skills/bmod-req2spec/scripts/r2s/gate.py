"""Architect gates: summary text and approval through a signed git tag (design spec sections 10-11)."""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import pwd
import re
import shlex
import shutil
import subprocess
import tempfile
from datetime import date
from pathlib import Path

import yaml

from . import documents, fm, journal, paths, registry, state as st
from .errors import GateError, ToolError, Unverifiable
from .hashing import step_fingerprint

GATES: dict[int, int] = {1: 3, 2: 4, 3: 8}
SIGNERS = ".req2spec/allowed_signers"

# ssh-keygen's success line; like git, the principal runs up to the LAST " with ". Only a sanity
# check: decisions come from exit status, and no fingerprint is ever taken from this text.
_GOOD_SIG = re.compile(r'^Good "git" signature for (.+) with (\S+) key (\S+)$', re.M)
TRUSTED_PRINCIPAL = "req2spec-trusted"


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

    def run(self, *args: str, env: dict | None = None, data: bytes | None = None):
        """Run git; text in and out, or bytes in and out when `data` is given."""
        cfg = ["gpg.format=ssh", f"gpg.ssh.program={self.keygen}", "gpg.program=false",
               "gpg.x509.program=false", "core.commitGraph=false"]
        cmd = [self.git, "--no-replace-objects", "-C", str(self.repo)]
        for c in cfg:
            cmd += ["-c", c]
        try:
            return subprocess.run([*cmd, *args], capture_output=True, text=data is None,
                                  input=data, env=_env() if env is None else env)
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


def _changed_steps(repo: Path, task_dir: Path, gate: int, snap: dict | None) -> list[str]:
    """Steps up to the gate whose outputs differ from the last approval's snapshot."""
    old = (snap or {}).get("steps")
    if not isinstance(old, dict):
        return []
    out = []
    for step in st.STEPS[:GATES[gate] + 1]:
        if old.get(str(step.id)) != step_fingerprint(repo, task_dir, step):
            out.append(f"- step {step.id} {step.name}: " + ", ".join(map(_output_label, step.outputs)))
    return out


def _output_label(out: str) -> str:
    if out.startswith("@registry:"):
        return f"registry (step {out.split(':')[1]} fields)"
    return {"@sources": "BMAD sources", "@declarations": "declarations.smt2",
            "@spec": "specification file"}.get(out, out.rstrip("?"))


def _non_properties(repo: Path, task: str) -> list[str]:
    reg = registry.load_registry(repo)
    mine = sorted((n for n in reg.non_properties if n.get("task") == task),
                  key=lambda n: str(n.get("id")))
    return [f"- {n.get('id')}: {n.get('reason') or '(no reason)'}" for n in mine]


def tag_command(keygen: str, tag: str, msg: str) -> str:
    """The command the architect types. Signing is pinned to SSH and to this ssh-keygen, so a
    repo-local `gpg.format` or `gpg.ssh.program` cannot take the signature over."""
    return f'git -c gpg.format=ssh -c gpg.ssh.program={shlex.quote(keygen)} tag -s {tag} -m "{msg}"'


def summary(repo: Path, task_dir: Path, gate: int) -> str:
    task = paths.task_name(task_dir.parent)
    digest = gate_digest(repo, task_dir, gate)
    props = _step3_properties(repo, task)
    snap = _load_snapshot(task_dir, gate)
    old = {p["id"]: p for p in snap["properties"]} if snap else {}
    changed = [p["id"] for p in props if old.get(p["id"]) != p]
    changed_steps = _changed_steps(repo, task_dir, gate, snap)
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
        _block("Changed since last approval:", [f"- {i}" for i in changed] + changed_steps),
        _block("Sources:", [f"- {s}" for s in sources]),
        _block("New assumptions:", [f"- {a}" for a in new_assumptions]),
        _block("Irreversible properties:", irreversible),
        _block("Not formalized:", _non_properties(repo, task)),
    ]
    if gate in (2, 3):
        blocks.append(_block("Cross-cutting properties:", [f"- {k}" for k in _crosscutting(task_dir)]))
    tag, msg = tag_name(task, gate, digest), tag_message(gate, digest)
    g = _Git(repo)
    trusted = _read_trusted_key(g) or f"not set \u2014 run {TRUST_HINT}"
    blocks.append(f"Trusted key: {trusted}\n")
    blocks.append(f"Digest: {digest}\n")
    blocks.append(f"To approve:\n{tag_command(g.keygen, tag, msg)}\n")
    return "\n".join(blocks)


# --- approval --------------------------------------------------------------

_SSH_SIG = "-----BEGIN SSH SIGNATURE-----"


def _require_full_history(g: _Git) -> None:
    if g.ok("rev-parse", "--is-shallow-repository").strip() == "true":
        raise Unverifiable("repository is shallow; approval needs full history")
    common = Path(g.ok("rev-parse", "--git-common-dir").strip())
    if not common.is_absolute():
        common = g.repo / common
    if (common / "info" / "grafts").exists():
        raise Unverifiable("repository uses grafts; approval needs real history")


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
        raise Unverifiable(f"no trusted key; run `{TRUST_HINT}` once")
    return key


# --- git objects, re-hashed ------------------------------------------------
#
# git does not re-hash a loose object when it reads one: an object file rewritten under the same id
# is served as is by `show` and `cat-file`. Signatures protect commit and tag bytes, but trees and
# blobs are bound only by their ids. So every object the gate trusts is read raw through
# `cat-file --batch` (loose or packed alike) and its id is recomputed here before use.

_BATCH = 1000
_REGULAR = (b"100644", b"100755")


class _Objects:
    """Hash-verified reads of git objects, cached by id."""

    def __init__(self, g: _Git):
        self.g = g
        fmt = g.ok("rev-parse", "--show-object-format").strip()
        if fmt not in ("sha1", "sha256"):
            raise ToolError(f"git: unknown object format {fmt!r}")
        self.algo = fmt
        self.rawlen = hashlib.new(fmt).digest_size
        self.cache: dict[str, tuple[str, bytes]] = {}

    def oid(self, text: str | bytes) -> str:
        s = text.decode("ascii", "replace") if isinstance(text, bytes) else text
        if len(s) != 2 * self.rawlen or not re.fullmatch(r"[0-9a-f]+", s):
            raise GateError(f"malformed object id {s[:80]!r}")
        return s

    def fetch(self, oids) -> None:
        """Read and verify every id not yet cached, in batches through one `cat-file --batch` each."""
        todo = sorted({self.oid(o) for o in oids} - self.cache.keys())
        for i in range(0, len(todo), _BATCH):
            chunk = todo[i:i + _BATCH]
            p = self.g.run("cat-file", "--batch", data="".join(f"{o}\n" for o in chunk).encode())
            if p.returncode != 0:
                raise ToolError(f"git cat-file failed: {p.stderr.decode(errors='replace').strip()}")
            out, pos = p.stdout, 0
            for oid in chunk:
                nl = out.find(b"\n", pos)
                head = out[pos:nl].decode("ascii", "replace").split() if nl >= 0 else []
                if head[1:] == ["missing"]:
                    raise GateError(f"object {oid[:12]} is missing")
                if len(head) != 3 or head[0] != oid or not head[2].isdigit():
                    raise ToolError("git cat-file: unexpected output")
                typ, size = head[1], int(head[2])
                raw, end = out[nl + 1:nl + 1 + size], nl + 1 + size
                if len(raw) != size or out[end:end + 1] != b"\n":
                    raise ToolError("git cat-file: truncated output")
                pos = end + 1
                actual = hashlib.new(self.algo, typ.encode() + b" %d\0" % size + raw).hexdigest()
                if actual != oid:
                    raise GateError(f"object {oid[:12]} hash mismatch (content hashes to {actual[:12]}); "
                                    "the repository is corrupt or was tampered with")
                self.cache[oid] = (typ, raw)

    def type(self, oid: str) -> str:
        self.fetch([oid])
        return self.cache[oid][0]

    def read(self, oid: str, typ: str) -> bytes:
        actual = self.type(oid)
        if actual != typ:
            raise GateError(f"object {oid[:12]} is a {actual}, expected a {typ}")
        return self.cache[oid][1]

    def entry(self, tree: str, name: bytes) -> tuple[bytes, str] | None:
        """(mode, id) of `name` in a verified tree, parsed from its binary entries."""
        raw, i, found = self.read(tree, "tree"), 0, None
        while i < len(raw):
            sp = raw.find(b" ", i)
            nul = raw.find(b"\0", sp + 1) if sp >= 0 else -1
            if nul < 0 or nul + 1 + self.rawlen > len(raw):
                raise GateError(f"object {tree[:12]} is a malformed tree")
            if not re.fullmatch(rb"[0-7]{5,6}", raw[i:sp]):
                raise GateError(f"object {tree[:12]} is a malformed tree (bad mode)")
            if raw[sp + 1:nul] == name:
                if found:
                    raise GateError(f"object {tree[:12]} is a malformed tree (duplicate entry)")
                found = (raw[i:sp], raw[nul + 1:nul + 1 + self.rawlen].hex())
            i = nul + 1 + self.rawlen
        return found

    def commit(self, oid: str) -> tuple[str, list[str]]:
        """(tree, parents) of a verified commit."""
        lines = self.read(oid, "commit").partition(b"\n\n")[0].split(b"\n")
        if not lines[0].startswith(b"tree "):
            raise GateError(f"object {oid[:12]} is a malformed commit")
        parents = []
        for ln in lines[1:]:
            if not ln.startswith(b"parent "):
                break
            parents.append(self.oid(ln[7:]))
        return self.oid(lines[0][5:]), parents

    def signers_entry(self, commit: str) -> tuple[bytes, str] | None:
        """(mode, id) of `.req2spec/allowed_signers` in a commit, resolved through verified trees."""
        d = self.entry(self.commit(commit)[0], b".req2spec")
        if d is None or d[0] != b"40000":
            return None
        return self.entry(d[1], b"allowed_signers")

    def content(self, entry: tuple[bytes, str], commit: str) -> bytes:
        if entry[0] not in _REGULAR:
            raise GateError(f"allowed_signers in commit {commit[:8]} is not a regular file")
        content = self.read(entry[1], "blob")
        _check_principals(content, commit)
        return content

    def signers(self, commit: str) -> bytes:
        e = self.signers_entry(commit)
        if e is None:
            raise GateError("allowed_signers is not committed")
        return self.content(e, commit)


def _history(objs: _Objects, head: str):
    """Every commit reachable from `head` through verified parent lines (newest first), each
    commit's parents, and each commit's signers entry. `rev-list` only pre-fetches objects: the
    walk itself trusts nothing git parsed. All reachable commits are walked (fine for v1 repos)."""
    hint = objs.g.run("rev-list", head)
    if hint.returncode == 0:
        try:
            objs.fetch(hint.stdout.split())
        except GateError:
            pass  # a bad object off the verified walk is irrelevant; one on it is reported below
    order: list[str] = []
    parents: dict[str, list[str]] = {}
    seen, frontier = {head}, [head]
    while frontier:
        objs.fetch(frontier)
        nxt = []
        for c in frontier:
            order.append(c)
            parents[c] = objs.commit(c)[1]
            for q in parents[c]:
                if q not in seen:
                    seen.add(q)
                    nxt.append(q)
        frontier = nxt
    roots = {c: objs.commit(c)[0] for c in order}
    objs.fetch(roots.values())
    subs = {}
    for c, t in roots.items():
        d = objs.entry(t, b".req2spec")
        subs[c] = d[1] if d and d[0] == b"40000" else None
    objs.fetch(s for s in subs.values() if s)
    entries = {c: objs.entry(s, b"allowed_signers") if s else None for c, s in subs.items()}
    for t in set(roots.values()):  # root trees can be large; keep only what later checks read
        objs.cache.pop(t, None)
    return order, parents, entries


def _commit_signature(raw: bytes, algo: str) -> tuple[bytes, bytes] | None:
    """(signed payload, SSH signature) of verified commit bytes, split as git splits them."""
    want = b"gpgsig" if algo == "sha1" else b"gpgsig-sha256"
    head, sep, body = raw.partition(b"\n\n")
    keep: list[bytes] = []
    sigs: dict[bytes, list[bytes]] = {}
    cur = None
    for ln in head.split(b"\n"):
        if ln.startswith(b" ") and cur is not None:
            sigs[cur].append(ln[1:])
            continue
        cur = None
        name = ln.split(b" ", 1)[0]
        if name in (b"gpgsig", b"gpgsig-sha256"):
            if name in sigs:
                return None
            cur, sigs[name] = name, [ln[len(name) + 1:]]
            continue
        keep.append(ln)
    if want not in sigs or sigs[want][0] != _SSH_SIG.encode():
        return None
    return b"\n".join(keep) + sep + body, b"\n".join(sigs[want]) + b"\n"


_OTHER_SIGS = (b"-----BEGIN PGP SIGNATURE-----", b"-----BEGIN PGP MESSAGE-----",
               b"-----BEGIN SIGNED MESSAGE-----")


def _tag_signature(raw: bytes) -> tuple[bytes, bytes] | None:
    """(signed payload, SSH signature) of verified tag bytes: exactly one SSH signature block and
    no other signature marker anywhere (git would split at a later marker of any kind)."""
    marker = b"\n" + _SSH_SIG.encode()
    i = raw.find(marker)
    if i < 0 or raw.find(marker, i + 1) >= 0 or any(m in raw for m in _OTHER_SIGS):
        return None
    return raw[:i + 1], raw[i + 1:]


# --- allowed_signers lines ----------------------------------------------------

_KEY_TYPE = re.compile(r"(ssh-(ed25519|rsa|dss)|ecdsa-sha2-nistp(256|384|521)"
                       r"|sk-(ssh-ed25519|ecdsa-sha2-nistp256)@openssh\.com)(-cert-v01@openssh\.com)?")
_PRINCIPALS = re.compile(r"[\x21-\x7e]+")


def _key_lines(content: bytes):
    """(line number, text) of every non-blank, non-comment line of an allowed_signers file."""
    for n, line in enumerate(content.decode("utf-8", "replace").split("\n"), 1):
        text = line.strip(" \t\r")
        if text and not text.startswith("#"):
            yield n, text


def _check_principals(content: bytes, commit: str) -> None:
    """Principals may not contain quotes, whitespace or control characters: ssh-keygen echoes them
    into its output, and a quoted principal was used to forge a fingerprint there."""
    for n, text in _key_lines(content):
        principals = re.split(r"[ \t]", text, maxsplit=1)[0]
        if (not _PRINCIPALS.fullmatch(principals) or '"' in principals or "'" in principals
                or any(ord(c) < 0x20 or ord(c) == 0x7f for c in text if c != "\t")):
            raise GateError(f"allowed_signers in commit {commit[:8]} line {n}: principals must be "
                            "plain text without quotes, whitespace or control characters")


def _fingerprint(b64: str) -> str | None:
    try:
        blob = base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError):
        return None
    return "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip("=")


def _trusted_only(content: bytes, trusted: str) -> bytes:
    """A fresh allowed_signers holding only the trusted key (by its own hash) under a fixed principal."""
    for _, text in _key_lines(content):
        tokens = text.split()
        for i, t in enumerate(tokens[:-1]):
            if _KEY_TYPE.fullmatch(t) and "cert" not in t and _fingerprint(tokens[i + 1]) == trusted:
                return f"{TRUSTED_PRINCIPAL} {t} {tokens[i + 1]}\n".encode()
    return b""


def _ssh_keygen_run(cmd: list[str], data: bytes | None = None):
    try:
        return subprocess.run(cmd, input=data, capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        raise ToolError(f"ssh-keygen: not usable: {e}") from e


def _ssh_check(keygen: str, payload: bytes, sig: bytes, allowed: bytes,
               principal: str | None = None) -> str | None:
    """The principal `sig` over `payload` is good for, per `allowed`, or None.

    Runs ssh-keygen the way git does (find-principals, then verify in namespace "git") on the
    hash-verified bytes the gate read itself. The decision is ssh-keygen's exit status; the
    principal comes from find-principals (or is given), never parsed out of the "Good" line."""
    with tempfile.TemporaryDirectory() as td:
        a, s = Path(td) / "allowed_signers", Path(td) / "payload.sig"
        a.write_bytes(allowed)
        s.write_bytes(sig)
        if principal is None:
            found = _ssh_keygen_run([keygen, "-Y", "find-principals", "-f", str(a), "-s", str(s)])
            if found.returncode != 0:
                return None
            candidates = [p.strip() for p in found.stdout.decode(errors="replace").splitlines()]
        else:
            candidates = [principal]
        for p in filter(None, candidates):
            r = _ssh_keygen_run([keygen, "-Y", "verify", "-n", "git", "-f", str(a), "-I", p,
                                 "-s", str(s)], payload)
            m = _GOOD_SIG.search((r.stdout + r.stderr).decode(errors="replace"))
            if r.returncode == 0 and m and m.group(1) == p:
                return p
    return None


def _verify_commit(g: _Git, objs: _Objects, sha: str, allowed: bytes,
                   principal: str | None = None) -> str | None:
    split = _commit_signature(objs.read(sha, "commit"), objs.algo)
    return _ssh_check(g.keygen, *split, allowed, principal) if split and allowed else None


def _verify_root(g: _Git, objs: _Objects, sha: str, entry, trusted: str) -> None:
    bad = GateError(f"allowed_signers root commit {sha[:8]} not signed by the trusted key")
    if entry is None:
        raise bad
    allowed = _trusted_only(objs.content(entry, sha), trusted)
    if not allowed or _verify_commit(g, objs, sha, allowed, TRUSTED_PRINCIPAL) != TRUSTED_PRINCIPAL:
        raise bad


def _verify_history(g: _Git, objs: _Objects, head: str, trusted: str) -> None:
    """Every commit whose signers entry differs from a parent's (what `git log --full-history`
    lists, recomputed from verified objects) is authorized: by a key listed in its first parent's
    signers file, or, when that parent has none, by the trusted key with its own signers file."""
    order, parents, entries = _history(objs, head)
    if entries[head] is None:
        raise GateError("allowed_signers is not committed")
    for c in reversed(order):
        e, ps = entries[c], parents[c]
        changed = any(entries[p] != e for p in ps) if ps else e is not None
        if not changed:
            continue
        base = entries[ps[0]] if ps else None
        if base is None and e is not None:
            _verify_root(g, objs, c, e, trusted)
            continue
        if base is None:
            raise GateError(f"allowed_signers changed by unauthorized commit {c[:8]}: a merge that "
                            "drops the file while its first parent has none")
        if not _verify_commit(g, objs, c, objs.content(base, ps[0])):
            raise GateError(f"allowed_signers changed by unsigned or unauthorized commit {c[:8]}")


def verify_signers_file(repo: Path, g: _Git | None = None) -> bytes:
    """Check the signers file's history; return its verified content at HEAD."""
    return _verify_signers(repo, g or _Git(repo))[1]


def _verify_signers(repo: Path, g: _Git) -> tuple[_Objects, bytes]:
    f = repo / SIGNERS
    if not f.is_file():
        raise GateError(f"{SIGNERS} not found")
    _require_full_history(g)
    objs = _Objects(g)
    h = g.run("rev-parse", "--verify", "-q", "HEAD")
    if h.returncode != 0 or not h.stdout.strip():
        raise GateError("allowed_signers is not committed")
    head = objs.oid(h.stdout.strip())
    trusted = _trusted_key(g)
    _verify_history(g, objs, head, trusted)
    content = objs.signers(head)
    listed = g.ok("ls-files", "-v", "--", SIGNERS).strip()
    if not listed:
        raise GateError("allowed_signers is not committed")
    flag = listed[0]
    if flag == "S" or flag.islower():
        raise GateError("allowed_signers has uncommitted changes")
    if g.ok("status", "--porcelain", "--", SIGNERS).strip():
        raise GateError("allowed_signers has uncommitted changes")
    if f.read_bytes() != content:
        raise GateError("allowed_signers has uncommitted changes")
    return objs, content


def _verify_tag(g: _Git, objs: _Objects, tag: str, gate: int, digest: str, allowed: bytes) -> str:
    """Principal of the signed tag `tag`, read and hash-verified by the gate itself."""
    ref = g.run("rev-parse", "--verify", "-q", f"refs/tags/{tag}")
    oid = ref.stdout.strip() if ref.returncode == 0 else ""
    if not oid:  # absent here: never signed, or not fetched (`git fetch --tags`)
        raise Unverifiable(f"no approval tag {tag}; run `req2spec summary {gate}`")
    if objs.type(objs.oid(oid)) != "tag":
        raise GateError(f"no approval tag {tag}; run `req2spec summary {gate}`")
    raw = objs.read(oid, "tag")
    split = _tag_signature(raw)
    principal = _ssh_check(g.keygen, *split, allowed) if split else None
    if not principal:
        raise GateError("signature not valid or signer not allowed")
    headers, _, body = split[0].partition(b"\n\n")
    if f"tag {tag}".encode() not in headers.split(b"\n"):
        raise GateError(f"tag object is not named {tag}")
    if body.rstrip(b"\n") != tag_message(gate, digest).encode():
        raise GateError(f"stale digest; run `req2spec summary {gate}` again")
    return principal


def approve(repo: Path, task_dir: Path, gate: int) -> str:
    """Approve the gate through its signed tag; a refusal is journaled before it is raised."""
    try:
        return _approve(repo, task_dir, gate)
    except (GateError, ToolError) as e:
        journal.append(task_dir, "gatekeeper", "approve-refused", step=GATES[gate], gate=gate,
                       error=str(e))
        raise


def _approve(repo: Path, task_dir: Path, gate: int) -> str:
    state = st.load_state(task_dir)
    st.refresh_logged(repo, task_dir, state)
    st.save_state(task_dir, state)
    n = GATES[gate]
    status = state.steps[n].status
    if status is not st.Status.VERIFIED:
        raise GateError(f"step {n} is {status.value}")
    g = _Git(repo)
    objs, allowed = _verify_signers(repo, g)
    digest = gate_digest(repo, task_dir, gate)
    principal = _verify_tag(g, objs, tag_name(state.task, gate, digest), gate, digest, allowed)
    state.steps[n].status = st.Status.APPROVED
    snap = {"gate": gate, "digest": digest,
            "properties": _step3_properties(repo, state.task),
            "assumptions": _assumption_ids(task_dir),
            "steps": {str(s.id): step_fingerprint(repo, task_dir, s) for s in st.STEPS[:n + 1]}}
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


def sync_status(repo: Path, task: str, state: st.TaskState, task_dir: Path) -> None:
    """Registry property status follows gate 1; the specification's `status` follows gate 3.

    `approved` is written only after a positive verification of the signed tag, `draft` only when
    state.json says the gate is not approved or verification refused it. When verification cannot
    run here (no trusted key, no ssh-keygen, shallow history, tag not fetched), nothing is written."""
    want = _synced_status(repo, task_dir, state, 1)
    reg = registry.load_registry(repo)
    mine = [p for p in reg.properties if p.task == task]
    if want and not all(p.status == want for p in mine):
        for p in mine:
            p.status = want
        registry.save_registry(repo, reg)
    spec = _synced_status(repo, task_dir, state, 3)
    if spec:
        _set_spec_meta(task_dir, status=spec)


def _synced_status(repo: Path, task_dir: Path, state: st.TaskState, gate: int) -> str | None:
    if state.steps[GATES[gate]].status is not st.Status.APPROVED:
        return "draft"
    verdict, _ = approval_check(repo, task_dir, state.task, gate)
    return {OK: "approved", REFUSED: "draft"}.get(verdict)


# --- approvals in use --------------------------------------------------------
#
# state.json is a file in the agent's work tree: an `approved` there is a claim, not a fact. Wherever
# an approval opens something (a later step, the trace, `status: approved`), the gate's signed tag
# over the current digest is verified again, through the same path `approve` uses.

_VERIFIED: set[tuple] = set()


def clear_cache() -> None:
    _VERIFIED.clear()


OK, REFUSED, UNVERIFIABLE = "ok", "refused", "unverifiable"
UNVERIFIABLE_NOTE = ("cannot be verified here: {why}; this needs req2spec.trustedKey in this "
                     "account's git config, ssh-keygen, full history and the gate tags (git fetch --tags)")


def approval_check(repo: Path, task_dir: Path, task: str, gate: int) -> tuple[str, str]:
    """(OK, "") when the gate's signed tag over the files as they are now verifies; (REFUSED, why)
    when verification ran and said no; (UNVERIFIABLE, why) when it could not run here.

    Positive results are cached per process by digest, tag object, HEAD, signers file and trusted key."""
    try:
        digest = gate_digest(repo, task_dir, gate)
        name = tag_name(task, gate, digest)
        g = _Git(repo)
        ref = g.run("rev-parse", "--verify", "-q", f"refs/tags/{name}").stdout.strip()
        head = g.run("rev-parse", "--verify", "-q", "HEAD").stdout.strip()
        f = repo / SIGNERS
        signers = hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else ""
        key = (str(repo), name, digest, ref, head, signers, _read_trusted_key(g))
        if key in _VERIFIED:
            return OK, ""
        objs, allowed = _verify_signers(repo, g)
        _verify_tag(g, objs, name, gate, digest, allowed)
        _VERIFIED.add(key)
        return OK, ""
    except Unverifiable as e:
        return UNVERIFIABLE, str(e)
    except (ToolError, OSError) as e:
        return UNVERIFIABLE, str(e) or type(e).__name__
    except GateError as e:
        return REFUSED, str(e)


def approval_problem(repo: Path, task_dir: Path, task: str, gate: int) -> str | None:
    """None when the gate verifies; else the reason, worded apart when it cannot be checked here."""
    verdict, why = approval_check(repo, task_dir, task, gate)
    if verdict == OK:
        return None
    return UNVERIFIABLE_NOTE.format(why=why) if verdict == UNVERIFIABLE else why


def gate_approved(repo: Path, task_dir: Path, state: st.TaskState, gate: int) -> tuple[bool, str]:
    """(approved, why not): state.json says approved and the signed tag verifies now."""
    n = GATES[gate]
    if state.steps[n].status is not st.Status.APPROVED:
        return False, f"step {n} is {state.steps[n].status.value}"
    why = approval_problem(repo, task_dir, state.task, gate)
    return (False, why) if why else (True, "")
