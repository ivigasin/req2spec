#!/usr/bin/env python3
"""req2spec guard: Claude Code PreToolUse hook (design spec section 10, second layer; 16.7).

Reads the hook JSON from stdin (`tool_name`, `tool_input`, optional `cwd`). To deny, prints

    {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                            "permissionDecisionReason": "req2spec: <reason>"}}

and exits 0. To allow, prints nothing and exits 0. Unreadable input, or any error in the guard
itself, is a deny. Standard library only.

What it stops: the agent approving a gate, signing anything, writing a file the gatekeeper owns,
and touching the gate's trust root (the account's git config, grafts, shallow, replace refs).
It is a speed bump against an agent in the same OS account, not a sandbox: an agent that writes
a script with an innocent name and runs it is not stopped. docs/tool-notes.md lists the residual
risk.
"""
from __future__ import annotations

import json
import os
import posixpath
import re
import sys

EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")


def _emit_deny(reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": f"req2spec: {reason}",
    }}))


# --- files -----------------------------------------------------------------
# Run-dir files the gatekeeper writes (r2s/state.py, journal.py, gate.py, cli.py, assemble.py,
# checks/step6.py); the agent writes everything else in the run dir, model/ included.

GATEKEEPER = "is written only by the req2spec gatekeeper; run its command instead"
TRUST = "is part of the req2spec gate trust root; only the architect changes it, outside the agent"

PATH_RULES = [
    (re.compile(r"/formal-spec-[^/]+/(state\.json|journal\.log|00-requirements\.md"
                r"|06-verification\.md|story-binding\.md)$"), GATEKEEPER),
    (re.compile(r"/formal-spec-[^/]+/\.gate-[^/]*\.snapshot\.json$"), GATEKEEPER),
    (re.compile(r"/formal-spec-([^/]+)/formal-spec-\1\.md$"),
     "the specification file is assembled by `req2spec.py assemble`; edit spec-parts/ instead"),
    (re.compile(r"/req2spec-registry/facts/"), GATEKEEPER),
    (re.compile(r"/\.req2spec/allowed_signers$"), TRUST),
    (re.compile(r"/\.gitconfig$"), TRUST),
    (re.compile(r"/\.config/git/config$"), TRUST),
    (re.compile(r"/\.git/(.+/)?config(\.worktree)?$"), TRUST),
    (re.compile(r"/\.git/info/grafts$"), TRUST),
    (re.compile(r"/\.git/shallow$"), TRUST),
    (re.compile(r"/\.git/refs(/|$)"), "git refs (gate tags among them) are changed by git commands, not by the agent"),
    (re.compile(r"/\.git/packed-refs$"), "git refs (gate tags among them) are changed by git commands, not by the agent"),
    (re.compile(r"/\.git/objects(/|$)"),
     "git objects are written by git itself; a rewritten loose object changes history without changing its id"),
    (re.compile(r"/\.git/hooks(/|$)"), "git hooks run on the next git command; the agent does not install them"),
    (re.compile(r"/\.claude/plugins/"), "installed Claude Code plugins (the req2spec guard among them) are not edited by the agent"),
]
SETTINGS_RE = re.compile(r"/\.claude/settings(\.local)?\.json$")


def _norm_path(raw: str, cwd: str | None) -> list[str]:
    p = os.path.expanduser(raw.replace("\\", "/"))
    if not p.startswith("/"):
        p = posixpath.join(cwd, p) if cwd and cwd.startswith("/") else "/" + p
    p = posixpath.normpath(p)
    out = [p.lower()]
    try:
        out.append(os.path.realpath(p).replace("\\", "/").lower())
    except (OSError, ValueError):
        pass
    return out


def _norm_path_cased(raw: str, cwd: str | None) -> str:
    p = os.path.expanduser(raw.replace("\\", "/"))
    if not p.startswith("/"):
        p = posixpath.join(cwd, p) if cwd and cwd.startswith("/") else "/" + p
    return posixpath.normpath(p)


def _path_reason(raw: str, cwd: str | None) -> str | None:
    for p in _norm_path(raw, cwd):
        for rx, why in PATH_RULES:
            if rx.search(p):
                return f"{raw} {why}"
    return None


def _edit_texts(inp: dict) -> str:
    parts = [inp.get(k) for k in ("content", "old_string", "new_string", "new_source")]
    for e in inp.get("edits") or []:
        if isinstance(e, dict):
            parts += [e.get("old_string"), e.get("new_string")]
    return _json_unescape(" ".join(str(x) for x in parts if x is not None)).lower()


def _json_unescape(text: str) -> str:
    """Decode JSON \\uXXXX escapes, so `\\u0065nabledPlugins` reads `enabledPlugins`."""
    return re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), text)


SETTINGS_WORDS_RE = re.compile(r"hook|req2spec|enabledplugins|disableallhooks")


def _settings_edit_reason(raw: str, inp: dict, paths: list[str]) -> str | None:
    """Edit/MultiEdit of a Claude Code settings file: only edits that clearly stay away from hooks and
    enabled plugins. The file on disk is read to see what the edited text sits next to."""
    edits = inp.get("edits") if isinstance(inp.get("edits"), list) else [inp]
    edits = [e for e in edits if isinstance(e, dict)]
    if not edits:
        return f"{raw}: unreadable settings edit"
    if SETTINGS_WORDS_RE.search(_edit_texts(inp)):
        return f"{raw}: changing hooks or enabled plugins in Claude Code settings is for the user, not the agent"
    if any(e.get("replace_all") for e in edits):
        return f"{raw}: replace_all on Claude Code settings is not used by the agent"
    current = None
    for p in paths:
        try:
            with open(p, encoding="utf-8", errors="replace") as fh:
                current = fh.read()
            break
        except OSError:
            continue
    if current is None or not SETTINGS_WORDS_RE.search(_json_unescape(current).lower()):
        return None
    lines = current.lower().split("\n")
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line) + 1)
    text = current.lower()
    for e in edits:
        old = str(e.get("old_string") or "").lower()
        if len(re.sub(r"\s", "", old)) < 10:
            return f"{raw}: settings that mention hooks or plugins are edited only with an unambiguous old_string"
        at = text.find(old)
        while at >= 0:
            first = max(0, next(i for i in range(len(starts)) if starts[i + 1] > at) - 1)
            last = min(len(lines) - 1, next(i for i in range(len(starts)) if starts[i + 1] > at + len(old) - 1) + 1)
            if SETTINGS_WORDS_RE.search(_json_unescape("\n".join(lines[first:last + 1])).lower()):
                return f"{raw}: that edit is next to hooks or enabled plugins in Claude Code settings; that is for the user"
            at = text.find(old, at + 1)
    return None


def decide_edit(tool: str, inp: dict, cwd: str | None) -> str | None:
    raw = inp.get("file_path", inp.get("notebook_path"))
    if not isinstance(raw, str) or not raw.strip():
        return "file tool call without a file path"
    why = _path_reason(raw, cwd)
    if why:
        return why
    norm = _norm_path(raw, cwd)
    if any(SETTINGS_RE.search(p) for p in norm):
        if tool not in ("Edit", "MultiEdit"):
            return f"{raw}: Claude Code settings are not rewritten whole by the agent"
        why = _settings_edit_reason(raw, inp, [_norm_path_cased(raw, cwd)])
        if why:
            return why
    if SCRIPT_RE.search(raw.lower()):
        new = [inp.get("content"), inp.get("new_string")]
        new += [e.get("new_string") for e in inp.get("edits") or [] if isinstance(e, dict)]
        for text in new:
            if isinstance(text, str) and text.strip():
                why = decide_bash(text, cwd)
                if why:
                    return f"{raw} would run what the guard refuses in Bash: {why}"
    return None


# shell scripts and make/just recipes: their new text is checked like a Bash command
SCRIPT_RE = re.compile(r"(\.(sh|bash|zsh|ksh|fish|command|mk)|(^|/)(gnu)?makefile|(^|/)justfile)$")


# --- shell -----------------------------------------------------------------

SEP_RE = re.compile(r"&&|\|\||[;&|\n]")
META_RE = re.compile(r"[;&|<>`\n]|\$\(")
# write-ish: redirection, in-place editors, file movers, git commands that rewrite the work tree,
# and any interpreter (which can write anything)
WRITE_RE = re.compile(
    r">|\btee\b|\bsed\b[^;&|]*\s-[a-z]*i|\b(cp|mv|rm|rmdir|ln|install|rsync|dd|truncate|touch"
    r"|chmod|chown|chflags|xattr|patch|unlink|rename|ed|ex|vi|vim|nvim|nano|emacs|perl|ruby|node"
    r"|deno|bun|osascript|php|lua|tclsh|python[0-9.]*)\b"
    r"|\bgit\b[^;&|]*\b(checkout|restore|reset|stash|apply|am|mv|rm|clean|pull|merge|rebase)\b"
    r"|\bwrite|\bopen\b|\s-delete\b|\s-exec(dir)?\b")
NULL_REDIRECT_RE = re.compile(r"\d*>&\d|\d*>\s*/dev/null")

GIT_OPT_WITH_ARG = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env",
                    "--super-prefix", "--exec-path", "--attr-source"}
SENSITIVE_KEY_RE = re.compile(r"sign|gpg|req2spec|trustedkey|alias\.|include|hookspath|fsmonitor")
CONFIG_READ = {"--get", "--get-all", "--get-regexp", "--get-urlmatch", "-l", "--list", "get", "list",
               "--get-color", "--get-colorbool"}
CONFIG_WRITE = {"--add", "--unset", "--unset-all", "--replace-all", "--rename-section", "--remove-section",
                "-e", "--edit", "set", "unset", "rename-section", "remove-section", "edit"}
TAG_LIST_LONG = ("--list", "--verify", "--contains", "--no-contains", "--points-at", "--merged",
                 "--no-merged", "--sort", "--format", "--column")
# read-only git commands may name a gate tag; any other git command naming req2spec/ as a ref is denied
GIT_READ_ONLY = {"log", "show", "verify-tag", "show-ref", "for-each-ref", "describe", "rev-parse",
                 "rev-list", "cat-file", "ls-remote", "diff", "status", "name-rev", "shortlog", "ls-tree",
                 "grep", "blame", "merge-base", "cherry"}
# req2spec/ at the start of an argument, after a refspec ':' '+' '^' '=', or after refs/(tags|heads|...)/
GATE_REF_RE = re.compile(r"(^|[:+^=~])req2spec/|refs/(\S+/)?req2spec/")
TAG_MODE_LONG = ("--delete", "--force", "--annotate", "--message", "--file", "--sign", "--local-user",
                 "--create-reflog", "--edit", "--no-sign")
# a quoted commit/tag message right after -m/-am/-sm/-F/--message is text, not flags; it is kept when it
# names anything the guard looks for
MSG_RE = re.compile(r"""(\s(?:-[A-Za-z]*m|-F|--message)(?:=|\s+))('[^']*'|"[^"]*")""")
MSG_KEEP_RE = re.compile(r"git|req2spec|r2s|approv|ssh-keygen|_bmad|allowed_signers|config|[>$`]")
FORBIDDEN_GIT = {"replace": "git replace changes what history the gate sees",
                 "update-ref": "git update-ref can rewrite refs the gate reads",
                 "filter-branch": "history rewriting is not done by the agent",
                 "filter-repo": "history rewriting is not done by the agent",
                 "commit-graph": "git commit-graph is not run by the agent",
                 "unpack-objects": "git objects are written by git itself, not unpacked by hand",
                 "index-pack": "git objects are written by git itself, not indexed by hand"}


def _blank_message(m: re.Match) -> str:
    return m.group(0) if MSG_KEEP_RE.search(m.group(2).lower()) else m.group(1) + "MSG"


def _normalise(cmd: str) -> str:
    s = cmd.replace("\\\r\n", "").replace("\\\n", "")
    s = MSG_RE.sub(_blank_message, s)
    s = re.sub(r"[\"'\\]", "", s)            # quotes and escapes only split words; drop them
    s = re.sub(r"[`(){}]", " ", s)            # subshells and brace groups: scan their content too
    return s


def _collapse_paths(s: str) -> str:
    """`a//b`, `a/./b` and `a/x/../b` read as `a/b`, so path rules see the path git would open."""
    prev = None
    while prev != s:
        prev = s
        s = re.sub(r"/{2,}", "/", s)
        s = re.sub(r"/\.(?=/)", "", s)
        s = re.sub(r"(^|[\s/=])(?!\.\.(?:/|\s|$))[^\s/]+/\.\.(?:/|(?=\s|$))", r"\1", s)
    return s


# `cd <...>.git[/sub]`: relative paths after it name files inside the git dir
GIT_DIR_CD_RE = re.compile(r"\bcd\s+(?:\S*/)?(\.git(?:/\S*)?)(?=\s|$|[;&|])")


def _git_dir_paths(s: str, cwd: str | None) -> str:
    """For each `cd` into a git dir (or a cwd inside one), the later relative words as
    `.git/<sub>/<word>`, so `cd .git && echo x >> config` reads like `.git/config`."""
    starts = [(m.group(1), m.end()) for m in GIT_DIR_CD_RE.finditer(s)]
    m = re.search(r"/(\.git(?:/.*)?)$", (cwd or "").replace("\\", "/"))
    if m:
        starts.insert(0, (m.group(1), 0))
    extra = []
    for sub, at in starts:
        base = sub.rstrip("/") + "/"
        for w in re.split(r"[\s;&|<>()]+", s[at:]):
            if w and not w.startswith(("/", "-", "$", "~")):
                extra.append(_collapse_paths(base + w.removeprefix("./")))
    return " ".join(extra)


def _long_prefix(arg: str, option: str, shortest: int) -> bool:
    """git accepts any unambiguous prefix of a long option (`--sig` for `--sign`)."""
    name = arg.split("=", 1)[0]
    return len(name) >= shortest and option.startswith(name)


def _tag_sign_flag(a: str) -> bool:
    return (_long_prefix(a, "--sign", 4) or _long_prefix(a, "--local-user", 4)
            or (a.startswith("-u") and not a.startswith("--"))
            or bool(re.fullmatch(r"-[A-Za-z]+", a) and ("s" in a or "u" in a)))


def _git_reasons(tokens: list[str]) -> str | None:
    if "tag" in tokens and any(_tag_sign_flag(t) for t in tokens) and \
            any(t.startswith("$") or "git" in t.lower() for t in tokens):
        return "signing a tag is the architect's approval; the agent never signs"
    for k, tok in enumerate(tokens):
        if posixpath.basename(tok) != "git":
            continue
        i, cfg = k + 1, []
        while i < len(tokens) and tokens[i].startswith("-"):
            t = tokens[i]
            if t in GIT_OPT_WITH_ARG:
                if t in ("-c", "--config-env") and i + 1 < len(tokens):
                    cfg.append(tokens[i + 1])
                i += 2
                continue
            if t.startswith(("--config-env=", "-c")):
                cfg.append(t.split("=", 1)[-1] if t.startswith("--") else t[2:])
            i += 1
        if any(SENSITIVE_KEY_RE.search(c.lower()) for c in cfg):
            return "git -c with a signing, alias, include, hook or req2spec key is not run by the agent"
        if i >= len(tokens):
            continue
        sub, args = tokens[i].lower(), tokens[i + 1:]
        low = [a.lower() for a in args]
        if sub == "tag":
            if any(_tag_sign_flag(a) for a in args):
                return "signing a tag is the architect's approval; the agent never signs"
            if any("$" in a for a in args):
                return "git tag arguments are not built by the shell"
            listing = any(a in ("-l", "--list", "-v", "--verify") or re.fullmatch(r"-n\d*", a)
                          or any(_long_prefix(a, o, 4) for o in TAG_LIST_LONG) for a in args)
            changing = any(a.startswith("--") and any(_long_prefix(a, o, 4) for o in TAG_MODE_LONG)
                           or re.fullmatch(r"-[A-Za-z]*[dfamFsue][A-Za-z]*", a) for a in args)
            if (changing or not listing) and any("req2spec/" in a for a in low):
                return "gate tags (req2spec/...) are created only by the architect"
        elif sub not in GIT_READ_ONLY:
            refs = low[:low.index("--")] if "--" in low else low
            if any(GATE_REF_RE.search(a) for a in refs):
                return "gate tags and other req2spec/ refs are created, moved or deleted only by the architect"
        if sub in ("commit", "merge", "rebase", "cherry-pick", "revert", "am", "pull"):
            for a in args:
                if _long_prefix(a, "--gpg-sign", 4) or (a.startswith("-") and not a.startswith("--") and "S" in a):
                    return "the agent does not sign commits"
        if sub == "config":
            reading = any(a in CONFIG_READ or a.startswith("--get") for a in low) and \
                not any(a in CONFIG_WRITE for a in low)
            if reading:
                continue
            if any(SENSITIVE_KEY_RE.search(a) for a in low):
                return "git config of signing, alias, include, hook or req2spec keys is not changed by the agent"
            if not reading and any(a in ("--global", "--system") for a in low):
                return "the account's git config holds the gate trust root; the agent does not write it"
            for j, a in enumerate(low):
                target = a.split("=", 1)[1] if a.startswith("--file=") else (
                    low[j + 1] if a in ("-f", "--file") and j + 1 < len(low) else "")
                if not reading and (target.endswith(".gitconfig") or target.endswith(".config/git/config")):
                    return "the account's git config holds the gate trust root; the agent does not write it"
        if sub in FORBIDDEN_GIT:
            return FORBIDDEN_GIT[sub]
        if sub == "hash-object" and any(a == "-w" or re.fullmatch(r"-[A-Za-z]*w[A-Za-z]*", a)
                                        or a.startswith("--w") for a in args):
            return "git hash-object -w writes objects by hand; the agent commits through git add/commit"
        if sub == "update-index" and any(a in ("--skip-worktree", "--assume-unchanged") for a in low):
            return "hiding changes from git is not done by the agent"
        if sub in ("checkout", "switch") and "--orphan" in low:
            return "orphan branches are not created by the agent"
    return None


def _is_config_read(tokens: list[str]) -> bool:
    """A plain `git config` read (`--get*`, `-l`, `--list`, `get`, `list`) and nothing else."""
    gits = [k for k, t in enumerate(tokens) if posixpath.basename(t) == "git"]
    if len(gits) != 1 or "config" not in tokens[gits[0]:]:
        return False
    low = [t.lower() for t in tokens[gits[0]:]]
    return any(a in CONFIG_READ or a.startswith("--get") for a in low) and not any(a in CONFIG_WRITE for a in low)


def _exempt(cmd: str, low: str) -> bool:
    """The brief's read-only allowances; never for a chained, piped or redirected command."""
    if META_RE.search(cmd):
        return False
    s = low.strip()
    return (s.startswith("uv run") and "req2spec.py" in s) or \
        s.startswith(("git status", "git diff", "git log"))


def decide_bash(cmd: str, cwd: str | None) -> str | None:
    norm = _collapse_paths(_normalise(cmd))
    inside = _git_dir_paths(norm, cwd)
    if inside:
        norm += "\n" + inside
    low = re.sub(r"[ \t]+", " ", norm.lower()).strip()
    in_task = bool(cwd and "/formal-spec-" in cwd.lower())

    if re.search(r"\bapprove\b", low) and re.search(r"req2spec|\br2s\b", low):
        return "only a human approves a gate (`req2spec.py approve` is run by the architect)"
    if re.search(r"\.git/shallow|\bgrafts\b|refs/replace", low):
        return "grafts, shallow and replace refs change the history the gate verifies"
    if re.search(r"git_config_(count|key|value|parameters)", low):
        return "GIT_CONFIG_* variables inject git config; not used by the agent"
    if "disableallhooks" in low or "req2spec_guard" in low or \
            re.search(r"\bclaude\s+plugins?\b.*\b(disable|uninstall|remove|rm)\b", low):
        return "the req2spec guard is not switched off by the agent"

    for seg in SEP_RE.split(norm):
        tokens = seg.split()
        if re.search(r"req2spec\.py|\br2s\b|_bmad/", seg.lower()) and \
                re.search(r"[$*?\[]|\beval\b|\bxargs\b|\bparallel\b", seg):
            return "req2spec commands are run with literal arguments, never built by the shell"
        if "trustedkey" in seg.lower() and not _is_config_read(tokens):
            return "req2spec.trustedKey is the gate trust root; only the architect sets it"
        why = _git_reasons(tokens)
        if why:
            return why
        if any(posixpath.basename(t) == "ssh-keygen" for t in tokens) and \
                (re.search(r"-y\s*sign\b", seg.lower()) or re.search(r"-y\s*\$", seg.lower())):
            return "ssh-keygen -Y sign is the architect's signature; the agent never signs"

    writes = bool(WRITE_RE.search(NULL_REDIRECT_RE.sub(" ", low)))
    if writes and re.search(r"\.git/(refs|packed-refs|hooks|objects)", low):
        return "git refs, objects and hooks are not written by the agent through the shell"
    if writes and re.search(r"\.gitconfig|/git/config|\.git/config", low):
        return "the account's git config holds the gate trust root; the agent does not write it"
    if writes and re.search(r"\.claude/plugins|\.claude/settings|settings\.local\.json", low):
        return "Claude Code plugins and settings are not changed by the agent through the shell"

    if _exempt(cmd, low):
        return None
    if "allowed_signers" in low:
        return ".req2spec/allowed_signers is the gate trust root; only the architect changes it"
    owned = re.search(r"state\.json|journal\.log|\.snapshot\.json", low)
    if owned and ("formal-spec-" in low or in_task or writes):
        return f"{owned.group(0)} {GATEKEEPER}"
    if writes:
        if re.search(r"00-requirements\.md|06-verification\.md|story-binding\.md"
                     r"|formal-spec-[^\s/]+\.md|req2spec-registry/facts", low):
            return f"that file {GATEKEEPER}"
        if re.search(r"formal-spec-[^\s/]+/?(\s|$)", low):
            return "a formal-spec run folder holds gatekeeper files; the agent does not move, delete or restore it as a whole"
    return None


def decide(data) -> str | None:
    if not isinstance(data, dict):
        return "unreadable hook input"
    tool, inp, cwd = data.get("tool_name"), data.get("tool_input"), data.get("cwd")
    if not isinstance(tool, str) or not isinstance(inp, dict):
        return "unreadable hook input"
    cwd = cwd if isinstance(cwd, str) else None
    if tool == "Bash":
        cmd = inp.get("command")
        if not isinstance(cmd, str) or not cmd.strip():
            return "Bash call without a command"
        return decide_bash(cmd, cwd)
    if tool in EDIT_TOOLS:
        return decide_edit(tool, inp, cwd)
    return None


def main() -> int:
    try:
        data = json.loads(sys.stdin.read())
    except Exception:  # noqa: BLE001 - anything unreadable is a deny
        _emit_deny("unreadable hook input")
        return 0
    try:
        reason = decide(data)
    except Exception as e:  # noqa: BLE001 - the guard fails closed
        reason = f"guard error ({type(e).__name__}); refusing to be safe"
    if reason:
        _emit_deny(reason)
    return 0


if __name__ == "__main__":
    sys.exit(main())
