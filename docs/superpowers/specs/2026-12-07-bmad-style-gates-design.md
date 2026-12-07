# req2spec: gates approved the BMAD way

Date: 2026-12-07. Status: draft for review.

This design changes how req2spec's three gates are approved. It overrides the gate, signing and
guard parts of `2026-12-06-req2spec-design.md` (and that spec's section 16). Everything not named
here stays as it is.

## 1. Why

Gate approval today needs a one-time manual setup outside BMAD: an SSH signing key, a
`req2spec.trustedKey` fingerprint in the global git config, and a signed commit of
`.req2spec/allowed_signers`. Each gate then needs a signed git tag typed by hand. The architect wants
gates to work like every other approval in the BMAD flow, with no setup.

In BMAD v7.2 an approval is a conversation. The agent presents the result, halts before the menu
(validator rule STEP-04: "must explicitly HALT and wait for user response"), and asks for approval.
The user answers "Approve" in the chat. The agent then sets `status: final` and `updated` in the
document's frontmatter (`bmad-facilitate/references/finalize.md`). There are no keys and no tags, and
committing is left to the user.

## 2. Trade-off, stated plainly

An approval now means "the agent recorded that the architect approved in the chat". Nothing
technical stops an agent from running `approve` on its own, as in BMAD itself. req2spec's value
moves to what it still guarantees:

- the gap questions are answered by the architect, in the architect's words;
- every check (Z3, Alloy, Datalog, trace) is run by the gatekeeper, not judged by the agent;
- an approval is tied to the exact files it covered: a later change makes it stale, and the
  steps after it cannot start or pass `trace`;
- every approval is journaled with who, when and the architect's reply.

The README's opening claim "nothing stops an agent from approving its own work" is rewritten to
match.

## 3. Gate flow

At steps 3, 4 and 8 (gates 1, 2 and 3), after `check N` passes and the step is `verified`:

1. The step skill runs `r2s summary <gate>` and presents its content to the architect: changes
   since the last approval, sources, new assumptions, each irreversible property next to the fresh
   subagent's paraphrase, requirements not formalized, cross-cutting properties (gates 2 and 3), and
   the digest.
2. The skill halts and asks, with BMAD's halt-before-menu wording: "Approve gate <G>?" It must not
   continue until the architect answers.
3. If the architect approves, the agent runs `r2s approve <G> --said "<the architect's reply, word
   for word>"`.
4. Any other answer is a change request: the agent goes back into the step, and the gate is asked
   again after `check` passes.

The orchestrator skill (`req2spec`) no longer tells the architect to run `summary` in a terminal.
It routes a `verified` gate step to the same summary, halt and approve flow.

## 4. Gatekeeper changes

### `approve <gate> [--said TEXT]`

1. Refresh the state (as today), so changed files invalidate first.
2. Refuse unless the gate's step is `verified` (as today).
3. Compute the gate digest (unchanged `gate_digest`).
4. Set the step to `approved`, write the gate snapshot `.gate-<G>.snapshot.json` (unchanged
   content: digest, properties, assumptions, step fingerprints).
5. Sync statuses (section 5).
6. Append to the journal: actor = git `user.name` of the repository (fallback `architect`),
   action `approve`, step, gate, digest, and `said` when given.
7. Print `approved gate <G> (digest <first 12 chars>)`.

No tag, no signature, no allowed signers, no trusted key.

### Approval validity

A gate counts as approved when both hold:

- its step is `approved` in `state.json`, and
- `.gate-<G>.snapshot.json` exists and its `digest` equals the current `gate_digest`.

This replaces `approval_check` / `approval_problem`. It is used by `start` (a step after a gate),
`trace`, and the status sync, as today. There is no "cannot be verified here" state any more: the
check needs only the files, so `trace` works in CI and for teammates without setup. A refused
check reports `gate <G> not approved: <why>`, where why is `step <n> is <status>`, `no approval
record`, or `files changed since approval`.

### `summary <gate>`

Unchanged except: no trusted-key line and no tag command. It ends with
`To approve, answer "Approve" when the agent asks.`

### Removed from `gate.py`

Everything that exists only for signing: `_Git` object re-hashing (`_Objects`), the history walk,
commit and tag signature parsing, `ssh-keygen` calls, allowed-signers and principal checks,
trusted-key lookup (`_account_home`, `_read_trusted_key`, `TRUST_HINT`), `tag_name`,
`tag_message`, `tag_command`, `_verify_*`, `verify_signers_file`, the `_VERIFIED` cache,
`UNVERIFIABLE`, and `errors.Unverifiable` if nothing else uses it. `approve-refused` journaling
stays for refusals that remain (step not verified).

## 5. Statuses, as BMAD names them

- The specification's frontmatter: `status: draft` until gate 3 is approved and valid, then
  `status: final` with `updated: <date>`. It drops back to `draft` when the approval stops being
  valid. This replaces `approved`, so Sofia and `tickets.py` read it as a finished companion like
  every other BMAD document.
- The registry's property `status`: `draft` until gate 1 is approved and valid, then `final`; back
  to `draft` when it stops being valid. `registry.py` accepts `draft | final`; `approved` is read as
  `final` so existing registries load.
- `state.json` step statuses are internal and unchanged: `not_started | draft | verified |
  approved`.

The sync now always has a definite answer (valid or not), so it always writes.

## 6. Guard hook

The guard keeps one job: the agent cannot hand-edit what only the gatekeeper writes, so an
approval can only come from `approve`. It keeps:

- the gatekeeper files: `state.json`, `journal.log`, `00-requirements.md`, `06-verification.md`,
  `story-binding.md`, `.gate-*.snapshot.json`, the specification file, the registry's `facts/`;
- shell writes to those paths (redirection, `tee`, `cp`, `mv`, `sed -i` and the existing forms);
- self-protection: the plugin's files and hook settings (`.claude/plugins/`, settings edits that
  touch hooks, `req2spec`, `enabledPlugins` or `disableAllHooks`).

It drops: the `approve` refusal, signing (`git tag -s/-u`, `ssh-keygen -Y sign`), gate tags and
refspecs, `.req2spec/allowed_signers`, git config and trust-root rules, `.git/refs`, `objects`,
`hooks`, `packed-refs`, `shallow`, `grafts`, and the history-rewrite commands (`replace`,
`update-ref`, `checkout --orphan` and the rest). These protected the signature chain, which no
longer exists.

## 7. Prerequisites and setup

- Removed: `ssh-keygen` / OpenSSH 8.2+, git 2.34+ for signing, the whole one-time signing setup,
  the `.req2spec/` folder.
- `bmod.toml` `post_install_message` drops the trusted-key sentence.
- Projects that already have `.req2spec/allowed_signers` or gate tags: both are ignored.

## 8. Skills and docs

- Skills: `req2spec` (orchestrator routing and the finish condition: step 8 `approved`), steps 3,
  4 and 8 (summary, halt, approve with `--said`), step 8 (`status: draft | final`, written only by
  the gatekeeper), `req2spec-trace` (TR-STALE wording), `help/req2spec.md`.
- README: opening claim (section 2), prerequisites, remove "One-time signing setup", rewrite
  "Approving a gate", the walk-through (`approve N` with no tag lines), "Story trace" (no
  verification requirements), "What the guard protects" (section 6), limits.
- `docs/install-and-use.md`: remove sections 3 and 4; section 6 becomes "say Approve when the agent
  asks"; the worked example drops the signing lines; troubleshooting drops trust-root rows.
- `docs/tool-notes.md`: mark the signing and guard-bypass notes as historical or remove them.
- The memory note `req2spec-trust-root` is replaced by a note recording this decision.

## 9. Tests

- Remove: signing, tag, trust-root and object re-hashing tests (`tests/test_gate_hardening.py`,
  the signing parts of `tests/test_gate.py`), signing helpers in `tests/gitutil.py`, guard tests for
  the dropped rules.
- Add or change:
  - `approve` refuses a step that is not `verified`; approves a `verified` one; writes the snapshot;
    journals actor, digest and `said`;
  - validity: approved and matching digest is valid; a hand-edited `state.json` with no snapshot is
    not; a changed covered file after approval is not (and refresh invalidates it);
  - `start` after a gate and `trace` follow validity, with the three `why` texts;
  - spec frontmatter goes `draft` → `final` → `draft`; registry statuses likewise; a registry with
    `approved` loads as `final`;
  - guard: `approve` is allowed; gatekeeper files still refused through edits and shell writes;
    self-protection still holds;
  - e2e: the whole worked example with plain `approve N --said Approve`, no keys, then `trace`
    clean.
- BMAD cross-checks stay: `validate_manifests.py` exits 0, and `tickets.py trace` is clean on the
  example and the fixture, with the spec at `status: final`.

## 10. Out of scope

- A signed or otherwise unforgeable approval as an option. If a team needs one later, it can come
  back as an opt-in mode on top of this flow.
- Committing on approval: as in BMAD, committing stays with the user.
