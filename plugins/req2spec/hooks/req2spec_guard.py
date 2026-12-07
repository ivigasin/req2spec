#!/usr/bin/env python3
"""req2spec guard: Claude Code PreToolUse hook (design spec section 10, second layer; 16.7).

Reads the hook JSON from stdin (`tool_name`, `tool_input`, optional `cwd`). To deny, prints

    {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                            "permissionDecisionReason": "req2spec: <reason>"}}

and exits 0. To allow, prints nothing and exits 0. Unreadable input, or any error in the guard
itself, is a deny. Standard library only.

What it stops: the agent hand-editing a file the gatekeeper owns (state, journal, snapshots, the
assembled specification, registry facts) and switching the guard off (its plugin files, Claude Code
settings and hooks). Approval of a gate itself happens in the chat, not here.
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

PATH_RULES = [
    (re.compile(r"/formal-spec-[^/]+/(state\.json|journal\.log|00-requirements\.md"
                r"|06-verification\.md|story-binding\.md)$"), GATEKEEPER),
    (re.compile(r"/formal-spec-[^/]+/\.gate-[^/]*\.snapshot\.json$"), GATEKEEPER),
    (re.compile(r"/formal-spec-([^/]+)/formal-spec-\1\.md$"),
     "the specification file is assembled by `req2spec.py assemble`; edit spec-parts/ instead"),
    (re.compile(r"/req2spec-registry/facts/"), GATEKEEPER),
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

# a quoted commit/tag message right after -m/-am/-sm/-F/--message is text, not flags; it is kept when it
# names anything the guard looks for
MSG_RE = re.compile(r"""(\s(?:-[A-Za-z]*m|-F|--message)(?:=|\s+))('[^']*'|"[^"]*")""")
MSG_KEEP_RE = re.compile(r"req2spec|r2s|_bmad|formal-spec-|state\.json|journal\.log|[>$`]")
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


def _exempt(cmd: str, low: str) -> bool:
    """The brief's read-only allowances; never for a chained, piped or redirected command."""
    if META_RE.search(cmd):
        return False
    s = low.strip()
    return (s.startswith("uv run") and "req2spec.py" in s) or \
        s.startswith(("git status", "git diff", "git log"))


def decide_bash(cmd: str, cwd: str | None) -> str | None:
    norm = _collapse_paths(_normalise(cmd))
    low = re.sub(r"[ \t]+", " ", norm.lower()).strip()
    in_task = bool(cwd and "/formal-spec-" in cwd.lower())

    if "disableallhooks" in low or "req2spec_guard" in low or \
            re.search(r"\bclaude\s+plugins?\b.*\b(disable|uninstall|remove|rm)\b", low):
        return "the req2spec guard is not switched off by the agent"

    writes = bool(WRITE_RE.search(NULL_REDIRECT_RE.sub(" ", low)))
    if writes and re.search(r"\.claude/plugins|\.claude/settings|settings\.local\.json", low):
        return "Claude Code plugins and settings are not changed by the agent through the shell"

    if _exempt(cmd, low):
        return None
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
