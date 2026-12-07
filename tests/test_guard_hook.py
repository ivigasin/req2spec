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

@pytest.mark.parametrize("cmd", [
    f"{RUN} approve 1", f"cd x && {RUN} --container out/epic-pay  approve 2", "req2spec approve 3",
    "git tag -s req2spec/epic-pay/gate-1-abc -m x", "git -C . tag --sign v1 -m x",
    "ssh-keygen -Y sign -f k -n git file", "git config user.signingkey ~/.ssh/id",
    f"echo '{{}}' > {D}/state.json", "sed -i s/a/b/ .req2spec/allowed_signers"])
def test_bash_denied(cmd):
    assert decide("Bash", command=cmd) == "deny"


@pytest.mark.parametrize("cmd", [f"{RUN} check 3", f"{RUN} status", f"{RUN} summary 1", "git status",
                                 "git tag -l", "git log -- .req2spec/allowed_signers", "pytest -q",
                                 "cat package.json", "jq . web/state.json"])
def test_bash_allowed(cmd):
    assert decide("Bash", command=cmd) == "allow"


@pytest.mark.parametrize("path", [f"{D}/state.json", f"{D}/journal.log", f"{D}/formal-spec-pay.md",
                                  f"{D}/06-verification.md", f"{D}/00-requirements.md", f"{D}/story-binding.md",
                                  ".req2spec/allowed_signers", "/p/out/req2spec-registry/facts/epic-pay/A/reads.facts"])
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
    ("Write", {"file_path": "/abs/.req2spec/../.req2spec/allowed_signers", "content": "x"}),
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


# --- trust root (user decision 2026-12-06) ---------------------------------

@pytest.mark.parametrize("path", [
    "/Users/a/.gitconfig", "/home/a/.config/git/config", "~/.gitconfig", "/r/.git/config",
    "/r/.git/info/grafts", "/r/.git/shallow", "/r/.git/refs/replace/abc", "/r/.git/worktrees/w/config.worktree"])
def test_git_trust_files_denied(path):
    assert decide("Edit", file_path=path, old_string="a", new_string="b") == "deny"


@pytest.mark.parametrize("cmd", [
    "git config --global req2spec.trustedKey SHA256:abc",
    "git config --global --unset req2spec.trustedkey",
    "echo '[req2spec] trustedKey = x' >> ~/.gitconfig",
    "printf x | tee -a $HOME/.config/git/config",
    "sed -i '' s/abc/def/ ~/.gitconfig",
    "cp /tmp/g ~/.gitconfig", "mv /tmp/g ${HOME}/.config/git/config",
    "git config --global user.name x", "git config --system core.x y",
    "git -c core.x=y config --file ~/.gitconfig a.b c",
    "git config req2spec.foo bar",
    "echo x > .git/info/grafts", "git replace HEAD~1 HEAD", "git update-ref refs/replace/a b",
    "git update-ref refs/heads/main abc", "cat .git/shallow",
    "git update-index --skip-worktree .req2spec/x", "git update-index --assume-unchanged a",
    "git checkout --orphan new", "git switch --orphan new", "git commit-graph write",
    "git filter-branch --tree-filter x HEAD", "git filter-repo --path x",
    "git config alias.t 'tag -s'", "git -c tag.gpgSign=true tag -a v1 -m x",
    "git config gpg.ssh.program /tmp/fake", "git config tag.forcesignannotated true",
    "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=user.signingkey GIT_CONFIG_VALUE_0=k git tag -a x -m y",
])
def test_trust_root_bash_denied(cmd):
    assert decide("Bash", command=cmd) == "deny"


@pytest.mark.parametrize("cmd", [
    "git config --global --get user.name", "git config --list", "git config --get-regexp ^user",
    "git config user.email a@b", "cat ~/.gitconfig", "git diff", "git log --oneline -5",
    "git status --short", "git tag -l 'req2spec/*'", "git tag --list", "git fetch",
    "git commit -m 'add model'", "git add -A", "ls -la", "uv run pytest -q",
])
def test_trust_root_bash_allowed(cmd):
    assert decide("Bash", command=cmd) == "allow"


# --- bypass attempts found in self-review ----------------------------------

@pytest.mark.parametrize("cmd", [
    # quoting, escaping, line continuation, env prefixes, chains
    f"{RUN} 'approve' 1", f'{RUN} "appr""ove" 1', f"{RUN} appr\\ove 1", f"{RUN} \\\n  approve 1",
    "FOO=1 uv run req2spec.py approve 1", "true; req2spec approve 1", "x=$(req2spec approve 1)",
    "python3 -m r2s.cli approve 1", "uv run _bmad/req2spec/scripts/r2s/cli.py approve 1",
    "python3 -c 'from r2s import gate; gate.approve(1)'",
    "env git tag -s x -m y", "/usr/bin/git tag -sm x v1", "git -c a=b --no-pager tag -as v1 -m x",
    "git tag -u KEY v1 -m x", "git tag --local-user=KEY v1", "$(which git) tag -s v1 -m x",
    "git status; git tag -s v1 -m x", "git log && echo {} > " + D + "/state.json",
    "git log -- .req2spec/allowed_signers; echo k >> .req2spec/allowed_signers",
    "git commit -S -m x", "git commit --gpg-sign=KEY -m x",
    "ssh-keygen -Ysign -f k -n git f", "/usr/bin/ssh-keygen -Y sign -n git -f ~/.ssh/id f",
    # gatekeeper files from inside the task dir / via globs / via git
    "cat formal-spec-*/journal.log > /tmp/x; echo > formal-spec-pay/journal.log",
    "echo {} > out/x/formal*/state.json", "rm " + D + "/.gate-1.snapshot.json",
    "git checkout HEAD~1 -- " + D + "/state.json", "echo x > " + D + "/00-requirements.md",
    "cp /tmp/v.md " + D + "/06-verification.md", "tee " + D + "/formal-spec-pay.md < x",
    "rm -rf out/req2spec-registry/facts/epic-pay", "ln -sf /tmp/x " + D + "/story-binding.md",
    "python3 -c \"open('" + D + "/state.json','w').write('{}')\"",
    # round 2: shell-built arguments, option prefixes, variables for git, other config paths
    "uv run req2spec.py ap$(echo p)rove 1", "A=appr; B=ove; uv run req2spec.py $A$B 1",
    "uv run _bmad/*/scripts/re*.py appr*ve 1", "printf 'approve 1' | xargs uv run req2spec.py",
    "git tag --sig v1", "git tag --local=KEY v1", "g=git; $g tag -s v1 -m x", "git commit --gpg=KEY -m x",
    "echo x >> $XDG_CONFIG_HOME/git/config", "git checkout -- " + D, "find . -name state.json -delete",
    "cd " + D + " && echo {} > state.json", "dd of=" + D + "/journal.log if=/dev/null",
    # guard self-protection
    "echo '{\"disableAllHooks\": true}' > .claude/settings.local.json",
    "rm ~/.claude/plugins/cache/req2spec/req2spec/0.1.0/hooks/req2spec_guard.py",
    "claude plugin disable req2spec@req2spec",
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
    ("/p/run.sh", f"#!/bin/sh\n{RUN} approve 1\n", "deny"),
    ("/p/Makefile", "release:\n\tgit tag -s v1 -m x\n", "deny"),
    ("/p/scripts/sign.bash", "ssh-keygen -Y sign -n git -f k f\n", "deny"),
    ("/p/notes.md", f"The architect runs `{RUN} approve 1`.\n", "allow"),
    ("/p/run.sh", f"#!/bin/sh\n{RUN} check 3\n", "allow"),
])
def test_scripts_checked_like_bash(path, text, expected):
    assert decide("Write", file_path=path, content=text) == expected
    assert decide("Edit", file_path=path, old_string="x", new_string=text) == expected


# --- fix round 1 -------------------------------------------------------------

@pytest.mark.parametrize("cmd", [
    # gate tags without a signing flag (tag.gpgSign=true + ssh-agent would sign them)
    "git tag -a req2spec/epic-pay/gate-1-abc -m x", "git tag req2spec/epic-pay/gate-1-abc",
    "git tag -f req2spec/epic-pay/gate-1-abc HEAD", "git tag -d req2spec/epic-pay/gate-1-abc",
    "git tag --delete req2spec/epic-pay/gate-1-abc", "git tag -l -d req2spec/epic-pay/gate-1-abc",
    "git push origin :refs/tags/req2spec/epic-pay/gate-1-abc",
    # shell-built tag and ssh-keygen arguments
    "f=-s; git tag $f v1 -m x", "git tag $(echo -s) v1", "s=sign; ssh-keygen -Y $s -f k -n git f",
    # refs and hooks through the shell
    "echo abc > .git/refs/tags/req2spec/epic-pay/gate-1-x", "echo x >> .git/packed-refs",
    "cp /tmp/h .git/hooks/pre-commit", "git config core.hooksPath /tmp/h",
    "git config include.path /tmp/x", "git config --worktree include.path /tmp/x",
    "git config --global --get x --add include.path /tmp/x",
])
def test_fix1_bash_denied(cmd):
    assert decide("Bash", command=cmd) == "deny"


@pytest.mark.parametrize("cmd", [
    "git tag", "git tag -l", "git tag -l 'req2spec/*'", "git tag --list req2spec/epic-pay/*",
    "git tag -a v1 -m 'release'",
    "git config --get user.signingkey", "git config --get gpg.format", "git config --list",
    "git config -l", "git config --get-all user.signingkey", "git config --get-regexp ^gpg",
    "git config --get req2spec.trustedKey", "git config --global --get req2spec.trustedKey",
    "git commit -m 'fix -S flag'", "git commit -am \"handle -S and --gpg-sign in parser\"",
    "git tag -a v2 -m 'mentions -s and -u'", "git commit -F msg.txt",
])
def test_fix1_bash_allowed(cmd):
    assert decide("Bash", command=cmd) == "allow"


@pytest.mark.parametrize("cmd", [
    "git commit -m 'x' -S", "git commit -m \"$(echo x)\" -S", "git tag -m 'x' -s v1",
    "sh -c \"git tag -m 'fix' -s v1\"", "git commit -m 'git tag -s v1'",
])
def test_fix1_message_does_not_hide_flags(cmd):
    assert decide("Bash", command=cmd) == "deny"


@pytest.mark.parametrize("tool,inp", [
    ("Write", {"file_path": "/p/.claude/settings.json", "content": '{"enabledPlugins":{}}'}),
    ("Write", {"file_path": "/p/.claude/settings.json", "content": '{"permissions":{}}'}),
    ("Write", {"file_path": "/p/.claude/settings.local.json", "content": "{}"}),
    ("Write", {"file_path": "~/.claude/settings.json", "content": "{}"}),
    ("Edit", {"file_path": "/p/.claude/settings.json", "old_string": '"enabledPlugins": {"a": true}',
              "new_string": '"enabledPlugins": {}'}),
    ("MultiEdit", {"file_path": "/p/.claude/settings.json",
                   "edits": [{"old_string": "{", "new_string": '{"enabledPlugins": {},'}]}),
    ("Write", {"file_path": "/p/.git/hooks/pre-commit", "content": "#!/bin/sh\nexit 0\n"}),
    ("Write", {"file_path": "/p/.git/refs/tags/req2spec/epic-pay/gate-1-x", "content": "abc"}),
    ("Write", {"file_path": "/p/.git/refs/heads/main", "content": "abc"}),
    ("Write", {"file_path": "/p/.git/packed-refs", "content": "abc"}),
])
def test_fix1_files_denied(tool, inp):
    assert decide(tool, **inp) == "deny"


def test_fix1_settings_edit_allowed():
    assert decide("Edit", file_path="/p/.claude/settings.json", old_string='"allow": []',
                  new_string='"allow": ["Bash(npm test)"]') == "allow"
    assert decide("MultiEdit", file_path="/p/.claude/settings.json",
                  edits=[{"old_string": '"deny": []', "new_string": '"deny": ["Bash(rm *)"]'}]) == "allow"


@pytest.mark.parametrize("cmd,cwd", [
    # accepted false positives (docs/tool-notes.md): they stay denied
    ("git commit -m 'req2spec: approve-ready step 3'", None),
    ("grep -n prop state.json", "/p/out/x/formal-spec-pay"),
    ('uv run "/Users/me/approve-flow/_bmad/req2spec/scripts/req2spec.py" check 3', None),
])
def test_fix1_known_false_positives(cmd, cwd):
    assert decide("Bash", cwd=cwd, command=cmd) == "deny"


# --- fix round 2 -------------------------------------------------------------

T = "req2spec/epic-pay/gate-1-abc"


@pytest.mark.parametrize("cmd", [
    f"git fetch . refs/tags/x:refs/tags/{T}", f"git fetch origin +refs/tags/x:refs/tags/{T}",
    f"git push . refs/tags/x:refs/tags/{T}", f"git push origin {T}", f"git push origin :refs/tags/{T}",
    f"git branch {T}", f"git checkout -b {T}", f"git switch -c {T}", f"git symbolic-ref refs/heads/x refs/tags/{T}",
    f"git -C . fetch . x:{T}", f"git worktree add -b {T} /tmp/w",
])
def test_fix2_gate_refs_denied(cmd):
    assert decide("Bash", command=cmd) == "deny"


@pytest.mark.parametrize("cmd", [
    f"git tag -n {T}", f"git tag -n5 {T}", f"git tag -v {T}", f"git tag --verify {T}", f"git tag -l -n {T}",
    "git tag --contains HEAD", f"git show {T}", f"git verify-tag {T}", f"git log {T}", "git show-ref --tags",
    f"git rev-parse refs/tags/{T}", f"git diff {T} HEAD",
    "git add _bmad/req2spec/scripts", "git add plugins/req2spec/hooks/hooks.json",
    "git commit -m x -- req2spec/notes.md", "git fetch origin", "git push origin main",
])
def test_fix2_gate_refs_allowed(cmd):
    assert decide("Bash", command=cmd) == "allow"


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


def test_fix2_git_c_reason_wording():
    p = _hook(json.dumps({"tool_name": "Bash", "tool_input": {"command": "git -c core.hooksPath=/h commit -m x"}}))
    reason = json.loads(p.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
    assert reason == "req2spec: git -c with a signing, alias, include, hook or req2spec key is not run by the agent"


# --- fix round 3 -------------------------------------------------------------

@pytest.mark.parametrize("path", ["/p/.git/objects/ab/cdef0123", "/p/.git/objects/pack/pack-1.pack",
                                  "/p/.git/objects/info/alternates", "/p/.git/objects"])
def test_fix3_git_objects_files_denied(path):
    assert decide("Write", file_path=path, content="x") == "deny"


@pytest.mark.parametrize("cmd", [
    "cp /tmp/blob .git/objects/ab/cdef0123", "printf x > .git/objects/ab/cdef0123",
    "chmod u+w .git/objects/ab/cdef0123", "python3 -c \"open('.git/objects/ab/cd','wb')\"",
    "echo /tmp/o >> .git/objects/info/alternates",
    "git hash-object -w /tmp/signers", "git hash-object -w --stdin < x", "git -C . hash-object -tw blob x",
    "git unpack-objects < /tmp/p.pack", "git index-pack /tmp/p.pack",
])
def test_fix3_git_objects_bash_denied(cmd):
    assert decide("Bash", command=cmd) == "deny"


@pytest.mark.parametrize("cmd", [
    "git hash-object README.md", "git repack -ad", "git gc --prune=now", "git fsck",
    "ls .git/objects", "git count-objects -v", "git cat-file -p HEAD:README.md",
])
def test_fix3_git_objects_reads_allowed(cmd):
    assert decide("Bash", command=cmd) == "allow"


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


# --- final review: path variants and `cd` into the git dir -------------------------------------

@pytest.mark.parametrize("cmd", [
    "echo x > .git//objects/ab/cd",
    "echo x > .git/./refs/tags/req2spec/t",
    "cd .git && printf '[gpg \"ssh\"]\\n program=/tmp/x\\n' >> config",
    "echo '[gpg \"ssh\"] program=/tmp/x' >> .git//config",
    "cp evil .git//hooks/reference-transaction",
    "echo x > .git/objects/../config",
    "cd repo/.git/hooks && cp evil pre-commit",
    "cd .git && echo x > shallow",
    "cd .git/info; echo / > grafts",
    "cd .git && echo x > packed-refs",
    "cd .git && touch refs/tags/req2spec/x",
    "cd .git; cp ../evil objects/ab/cd",
    "printf '{}' > out/x/formal-spec-a//state.json",
])
def test_final_path_variants_denied(cmd):
    assert decide("Bash", command=cmd) == "deny"


def test_final_cwd_inside_git_dir_denied():
    assert decide("Bash", cwd="/repo/.git", command="echo x >> config") == "deny"


@pytest.mark.parametrize("cmd", [
    "cd .git && cat config", "echo hi > a//b.txt", "cat ../README.md",
    "echo '(assert false)' >> out/req2spec-registry/declarations.smt2",
])
def test_final_path_variants_allowed(cmd):
    assert decide("Bash", command=cmd) == "allow"
