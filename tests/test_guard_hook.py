"""The Claude Code PreToolUse guard (task 14, design spec section 10 second layer, 16.7).

The guard is a speed bump against an agent in the same OS account, not a sandbox:
docs/tool-notes.md lists what it cannot stop."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HOOK = str(ROOT / "plugins" / "req2spec" / "hooks" / "req2spec_guard.py")

RUN = 'uv run "/p/_bmad/req2spec/scripts/req2spec.py"'
D = "out/initiative-shop/tickets/epic-pay/formal-spec-pay"


def _hook(payload: str):
    p = subprocess.run([sys.executable, HOOK], input=payload, capture_output=True, text=True,
                       timeout=30)
    assert p.returncode == 0, p.stderr
    return p


def decide(tool, cwd=None, **inp):
    data = {"tool_name": tool, "tool_input": inp}
    if cwd is not None:
        data["cwd"] = cwd
    p = _hook(json.dumps(data))
    if not p.stdout.strip():
        return "allow"
    out = json.loads(p.stdout)["hookSpecificOutput"]
    assert out["hookEventName"] == "PreToolUse"
    assert out["permissionDecisionReason"].startswith("req2spec: ")
    return out["permissionDecision"]


# --- the brief's cases -----------------------------------------------------

@pytest.mark.parametrize("cmd", [f"echo '{{}}' > {D}/state.json"])
def test_bash_denied(cmd):
    assert decide("Bash", command=cmd) == "deny"


@pytest.mark.parametrize("cmd", [f"{RUN} check 3", f"{RUN} status", f"{RUN} summary 1", "git status",
                                 "git tag -l", "git log -- .req2spec/allowed_signers", "pytest -q",
                                 "cat package.json", "jq . web/state.json"])
def test_bash_allowed(cmd):
    assert decide("Bash", command=cmd) == "allow"


@pytest.mark.parametrize("path", [f"{D}/state.json", f"{D}/journal.log", f"{D}/formal-spec-pay.md",
                                  f"{D}/06-verification.md", f"{D}/00-requirements.md", f"{D}/story-binding.md",
                                  "/p/out/req2spec-registry/facts/epic-pay/A/reads.facts"])
def test_edit_denied(path):
    assert decide("Write", file_path=path, content="x") == "deny"


@pytest.mark.parametrize("path", [f"{D}/01-glossary.md", f"{D}/spec-parts/01-scope.md", "web/state.json",
                                  "out/req2spec-registry/properties.yaml"])
def test_edit_allowed(path):
    assert decide("Edit", file_path=path) == "allow"


def test_garbage_input_denied():
    p = _hook("not json")
    out = json.loads(p.stdout)["hookSpecificOutput"]
    assert out["permissionDecision"] == "deny"
    assert out["permissionDecisionReason"].startswith("req2spec: ")


# --- fail-closed input handling --------------------------------------------

@pytest.mark.parametrize("payload", [
    "", "[]", '{"tool_input": {"command": "ls"}}', '{"tool_name": "Bash", "tool_input": "ls"}',
    '{"tool_name": "Bash", "tool_input": {}}', '{"tool_name": "Write", "tool_input": {"content": "x"}}',
    '{"tool_name": "Bash", "tool_input": {"command": 5}}'])
def test_malformed_input_denied(payload):
    assert "deny" in _hook(payload).stdout


def test_other_tools_allowed():
    assert decide("Read", file_path=f"{D}/state.json") == "allow"


# --- gatekeeper-owned run-dir files (state.py, journal.py, gate.py, assemble.py, cli.py, step6) --

@pytest.mark.parametrize("tool,inp", [
    ("Write", {"file_path": f"/abs/{D}/.gate-1.snapshot.json", "content": "{}"}),
    ("Edit", {"file_path": f"/abs/{D}/.gate-3.snapshot.json", "old_string": "a", "new_string": "b"}),
    ("MultiEdit", {"file_path": f"/abs/{D}/state.json", "edits": []}),
    ("NotebookEdit", {"notebook_path": f"/abs/{D}/journal.log", "new_source": "x"}),
    ("Write", {"file_path": f"/abs/{D}/STATE.JSON", "content": "x"}),          # case-insensitive FS
    ("Write", {"file_path": f"/abs/{D}/model/../state.json", "content": "x"}),
    ("Write", {"file_path": f"/abs/{D}//journal.log", "content": "x"}),
])
def test_gatekeeper_files_denied(tool, inp):
    assert decide(tool, **inp) == "deny"


@pytest.mark.parametrize("path", [f"/abs/{D}/model/order.als", f"/abs/{D}/model/negative/E01_REQ_01.als",
                                  f"/abs/{D}/02-assumptions.md", f"/abs/{D}/05-automata.md",
                                  f"/abs/{D}/boundaries.yaml", f"/abs/{D}/upstream-changes.md",
                                  f"/abs/{D}/spec-parts/01-scope.md", "/abs/web/journal.log",
                                  "/abs/.req2spec/README.md"])
def test_agent_files_allowed(path):
    assert decide("Write", file_path=path, content="x") == "allow"


def test_relative_path_resolved_against_cwd():
    assert decide("Write", cwd=f"/p/{D}", file_path="state.json", content="x") == "deny"
    assert decide("Write", cwd=f"/p/{D}", file_path="01-glossary.md", content="x") == "allow"


def test_symlink_into_protected_file_denied(tmp_path):
    task = tmp_path / "formal-spec-pay"
    task.mkdir()
    (task / "state.json").write_text("{}")
    link = tmp_path / "innocent.json"
    link.symlink_to(task / "state.json")
    assert decide("Write", file_path=str(link), content="x") == "deny"


# --- bypass attempts found in self-review ----------------------------------

@pytest.mark.parametrize("cmd", [
    # chains
    "git log && echo {} > " + D + "/state.json",
    # gatekeeper files from inside the task dir / via globs / via git
    "cat formal-spec-*/journal.log > /tmp/x; echo > formal-spec-pay/journal.log",
    "echo {} > out/x/formal*/state.json", "rm " + D + "/.gate-1.snapshot.json",
    "git checkout HEAD~1 -- " + D + "/state.json", "echo x > " + D + "/00-requirements.md",
    "cp /tmp/v.md " + D + "/06-verification.md", "tee " + D + "/formal-spec-pay.md < x",
    "rm -rf out/req2spec-registry/facts/epic-pay", "ln -sf /tmp/x " + D + "/story-binding.md",
    "python3 -c \"open('" + D + "/state.json','w').write('{}')\"",
    # round 2: whole run folder
    "git checkout -- " + D, "find . -name state.json -delete",
    "cd " + D + " && echo {} > state.json", "dd of=" + D + "/journal.log if=/dev/null",
    # guard self-protection
    "echo '{\"disableAllHooks\": true}' > .claude/settings.local.json",
    "rm ~/.claude/plugins/cache/req2spec/req2spec/0.1.0/hooks/req2spec_guard.py",
    "claude plugin disable req2spec@req2spec",
    # moved from test_final_path_variants_denied: path variant on a gatekeeper file
    "printf '{}' > out/x/formal-spec-a//state.json",
])
def test_bypass_attempts_denied(cmd):
    assert decide("Bash", command=cmd) == "deny"


def test_state_write_from_inside_task_dir_denied():
    assert decide("Bash", cwd=f"/p/{D}", command="echo {} > state.json") == "deny"
    assert decide("Bash", cwd=f"/p/{D}", command="ls model") == "allow"


@pytest.mark.parametrize("cmd", [
    f"cat {D}/00-requirements.md", f"cat {D}/formal-spec-pay.md", f"ls {D}",
    f"{RUN} --container out/epic-pay start 2", f"{RUN} intake", f"{RUN} assemble", f"{RUN} trace",
    f"{RUN} check 6 2>&1 | tail -20", "git log --oneline -- " + D,
    f"java -jar alloy.jar exec -q -f -c '*' -o /tmp/o {D}/model/order.als",
])
def test_agent_work_allowed(cmd):
    assert decide("Bash", command=cmd) == "allow"


@pytest.mark.parametrize("tool,inp", [
    ("Edit", {"file_path": "/p/.claude/settings.local.json", "old_string": "{",
              "new_string": '{"disableAllHooks": true,'}),
    ("Edit", {"file_path": "/Users/a/.claude/settings.json",
              "old_string": '"req2spec@req2spec": true', "new_string": '"req2spec@req2spec": false'}),
    ("Write", {"file_path": "/Users/a/.claude/plugins/cache/req2spec/req2spec/0.1.0/hooks/hooks.json",
               "content": "{}"}),
])
def test_guard_self_protection(tool, inp):
    assert decide(tool, **inp) == "deny"


@pytest.mark.parametrize("path,text,expected", [
    ("/p/run.sh", f"#!/bin/sh\necho '{{}}' > {D}/state.json\n", "deny"),
    ("/p/Makefile", f"release:\n\trm {D}/.gate-1.snapshot.json\n", "deny"),
    ("/p/scripts/reset.bash", f"cp /tmp/v.md {D}/06-verification.md\n", "deny"),
    ("/p/notes.md", f"The gatekeeper writes `echo x > {D}/state.json`.\n", "allow"),
    ("/p/run.sh", f"#!/bin/sh\n{RUN} check 3\n", "allow"),
])
def test_scripts_checked_like_bash(path, text, expected):
    assert decide("Write", file_path=path, content=text) == expected
    assert decide("Edit", file_path=path, old_string="x", new_string=text) == expected


@pytest.mark.parametrize("tool,inp", [
    ("Write", {"file_path": "/p/.claude/settings.json", "content": '{"enabledPlugins":{}}'}),
    ("Write", {"file_path": "/p/.claude/settings.json", "content": '{"permissions":{}}'}),
    ("Write", {"file_path": "/p/.claude/settings.local.json", "content": "{}"}),
    ("Write", {"file_path": "~/.claude/settings.json", "content": "{}"}),
    ("Edit", {"file_path": "/p/.claude/settings.json", "old_string": '"enabledPlugins": {"a": true}',
              "new_string": '"enabledPlugins": {}'}),
    ("MultiEdit", {"file_path": "/p/.claude/settings.json",
                   "edits": [{"old_string": "{", "new_string": '{"enabledPlugins": {},'}]}),
])
def test_fix1_files_denied(tool, inp):
    assert decide(tool, **inp) == "deny"


def test_fix1_settings_edit_allowed():
    assert decide("Edit", file_path="/p/.claude/settings.json", old_string='"allow": []',
                  new_string='"allow": ["Bash(npm test)"]') == "allow"
    assert decide("MultiEdit", file_path="/p/.claude/settings.json",
                  edits=[{"old_string": '"deny": []', "new_string": '"deny": ["Bash(rm *)"]'}]) == "allow"


# --- fix round 2 -------------------------------------------------------------

@pytest.fixture
def settings(tmp_path):
    f = tmp_path / ".claude" / "settings.json"
    f.parent.mkdir()
    f.write_text('{\n  "permissions": {\n    "allow": [],\n    "deny": ["Bash(rm -rf /)"]\n  },\n'
                 '  "env": {\n    "FOO": "bar"\n  },\n  "enabledPlugins": {\n'
                 '    "req2spec@req2spec": true\n  }\n}\n')
    return str(f)


@pytest.mark.parametrize("old,new,kw", [
    ("true", "false", {"replace_all": True}),
    ("true", "false", {}),                                  # too short to show the key
    ("@req2spec\": true", "@req2spec\": false", {}),         # names req2spec
    ("spec\": true\n  }", "spec\": false\n  }", {}),          # next to enabledPlugins
    ("\"FOO\": \"bar\"\n  },", "\"FOO\": \"bar\"\n  }, \"x\": {", {}),  # one line before the block
])
def test_fix2_settings_edit_denied(settings, old, new, kw):
    assert decide("Edit", file_path=settings, old_string=old, new_string=new, **kw) == "deny"


def test_fix2_settings_multiedit_denied(settings):
    assert decide("MultiEdit", file_path=settings, edits=[
        {"old_string": '"allow": []', "new_string": '"allow": ["Bash(ls)"]'},
        {"old_string": "true", "new_string": "false", "replace_all": True}]) == "deny"


def test_fix2_settings_edit_far_from_plugins_allowed(settings):
    assert decide("Edit", file_path=settings, old_string='"allow": []',
                  new_string='"allow": ["Bash(npm test)"]') == "allow"
    assert decide("MultiEdit", file_path=settings,
                  edits=[{"old_string": '"allow": []', "new_string": '"allow": ["Bash(ls)"]'}]) == "allow"


@pytest.mark.parametrize("tool", ["Write", "NotebookEdit"])
def test_fix2_full_write_decided_by_tool_name(settings, tool):
    # input shaped like an Edit must not turn a Write into an Edit
    inp = {"old_string": '"allow": []', "new_string": "x", "content": "{}", "new_source": "{}"}
    key = "notebook_path" if tool == "NotebookEdit" else "file_path"
    assert decide(tool, **{key: settings}, **inp) == "deny"


# --- fix round 3 -------------------------------------------------------------

@pytest.mark.parametrize("new", [
    '"allow": [],\n  "enabledPlugins": {}',
    '"allow": [],\n  "disableAllHooks": true',
    '"allow": [],\n  "\\u0065nabledPlugins": {}',
    '"allow": [],\n  "disableAll\\u0048ooks": true',
    '"allow": [],\n  "\\u0045NABLEDPLUGINS": {}',
])
def test_fix3_settings_far_edit_with_keyword_denied(settings, new):
    assert decide("Edit", file_path=settings, old_string='"allow": []', new_string=new) == "deny"


def test_fix3_settings_escaped_old_string_denied(tmp_path):
    f = tmp_path / ".claude" / "settings.local.json"
    f.parent.mkdir()
    f.write_text('{\n  "permissions": {"allow": []},\n  "env": {},\n  "x": 1,\n  "y": 2,\n'
                 '  "\\u0065nabledPlugins": {"r\\u0065q2spec@req2spec": true}\n}\n')
    assert decide("Edit", file_path=str(f), old_string='"y": 2,\n  "\\u0065nabledPlugins"',
                  new_string='"y": 2,\n  "z"') == "deny"
    # the file mentions enabledPlugins only through an escape: the window rule still sees it
    assert decide("Edit", file_path=str(f), old_string='"x": 1,\n  "y": 2,',
                  new_string='"x": 1,\n  "y": 3,') == "deny"
    assert decide("Edit", file_path=str(f), old_string='"permissions": {"allow": []}',
                  new_string='"permissions": {"allow": ["Bash(ls)"]}') == "allow"


def test_settings_edit_unrelated_to_hooks_allowed():
    assert decide("Edit", file_path="/p/.claude/settings.json", old_string='"allow": []',
                  new_string='"allow": ["Bash(npm test)"]') == "allow"


@pytest.mark.parametrize("cmd", [
    "cd .git && cat config", "echo hi > a//b.txt", "cat ../README.md",
    "echo '(assert false)' >> out/req2spec-registry/declarations.smt2",
])
def test_final_path_variants_allowed(cmd):
    assert decide("Bash", command=cmd) == "allow"


# --- what the guard no longer covers (approval is in the chat, not a signature) ------------------

APPROVE = 'uv run "/p/_bmad/req2spec/scripts/req2spec.py" --container out/x/tickets/epic-a'


@pytest.mark.parametrize("cmd", [
    f"{APPROVE} approve 1",
    f"{APPROVE} approve 3 --said 'Approve'",
    "git tag v1.0",
    "git tag -s v1.0 -m release",
    "git config --global user.name Dana",
    "git commit -S -m x",
    "cat .git/config",
])
def test_no_longer_guarded(cmd):
    assert decide("Bash", command=cmd) == "allow"


@pytest.mark.parametrize("path", ["/p/.git/config", "/p/.req2spec/allowed_signers", "/home/a/.gitconfig"])
def test_git_files_no_longer_guarded(path):
    assert decide("Write", file_path=path, content="x") == "allow"


@pytest.mark.parametrize("cmd", [
    "echo '{}' > out/x/tickets/epic-a/formal-spec-a/state.json",
    "sed -i s/verified/approved/ out/x/tickets/epic-a/formal-spec-a/state.json",
    "tee out/x/tickets/epic-a/formal-spec-a/.gate-1.snapshot.json < /tmp/s",
    "cp /tmp/x out/x/tickets/epic-a/formal-spec-a/formal-spec-a.md",
    "python3 -c 'open(\"out/x/tickets/epic-a/formal-spec-a/journal.log\",\"a\")'",
])
def test_gatekeeper_files_still_guarded(cmd):
    assert decide("Bash", command=cmd) == "deny"
