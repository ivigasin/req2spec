---
name: req2spec-step-8-assembly
description: Use when the req2spec orchestrator reaches step 8 (assembly) of a formal-spec task. Writes the scope part, generates the formal specification with the req2spec assemble command, checks its traceability, and stops at gate 3.
---

# req2spec step 8: assembly

Step 8 produces the file developers read: `formal-spec-<slug>.md`. You write one part of it, the
scope; the `assemble` command generates the whole file from the task's files and the registry.
Gate 3 stands after this step.

## Before you start

`{project-root}` is the folder that holds `_bmad/`. Every req2spec command needs the container
folder, relative to the project root, that the `req2spec` skill named. The commands below are
written without it: insert `--container <container>` right after `req2spec.py`, or prefix the whole
command with `REQ2SPEC_CONTAINER=<container>`. When `{project-root}` is not the top of the git
repository, also insert `--project-root "{project-root}"` after `req2spec.py`.

Exit codes: 0 ok; 1 refused or check failed; 2 tool error (Soufflé missing or broken: stop and
report it to the architect, never treat it as a pass); 3 usage error (fix the command line).

1. Run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" start 8`.
2. If it refuses, stop and report the reason to the architect.

The task folder is `<container>/formal-spec-<slug>/`.

## Inputs

- `00-requirements.md` and its sources: what the PRD asks for.
- `01-glossary.md`, `04-boundaries.md`: the terms and modules the scope names.

## What to produce

- `spec-parts/01-scope.md` in the task folder, from `template-01-scope.md` beside this skill: plain
  paragraphs, no heading, no formula. Say what the task covers, what is in scope and what is out
  of scope, in the glossary's words.
- `formal-spec-<slug>.md` in the task folder, written by `assemble`, never by you. It carries BMAD
  frontmatter (`title`, `template: formal-spec`, `status: draft | approved`, `sources`, `created`,
  `updated`) and these headings, in order:

```
## 1. Task and scope              <- spec-parts/01-scope.md
## 2. Glossary
## 3. Modules
## 4. State machines
## 5. Properties by module
## 6. Cross-cutting properties
## 7. Architect assumptions
## 8. Required checks
## 9. Story binding               <- a fixed pointer to story-binding.md
## Appendix A. Traceability
## Appendix B. Formal part
```

Only section 1 comes from your part; everything else is generated. The main text, sections 1 to 9,
holds no formula; formulas live in Appendix B.

## Rules

- Write `spec-parts/01-scope.md`. It is the only part of the specification you write by hand.
- Run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" assemble`. It prints the path of the file. Run it again after any change to a task file or to the registry; `S8-STALE` means the file is behind its inputs.
- Never edit the formal-spec file. `status: approved` is written only by the gatekeeper when gate 3 is approved; never write `status` or `updated` yourself.
- `S8-PARTS`: the scope part is missing or empty. `S8-HEADINGS`: run assemble again. `S8-FORMULA-IN-MAIN <id>`: a property's formula appears in sections 1-9; take it out of the scope part.
- `S8-UNTRACED <id>`, `S8-UNOWNED <id>` and `S8-UNENFORCED <id>` name a gap in an earlier step (a source no property covers, a property with no module, a property with no mechanism). Tell the architect and, with their agreement, roll back to that step: `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" rollback 3` (untraced), `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" rollback 4` (unowned) or `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" rollback 7` (unenforced).
- After gate 3 tell the architect: Sofia (`bmad-agent-po`) should list the file in the container's `companions:` and in each story's `context:`. Until it is a companion, BMAD's `tickets.py status` lists it under `unadopted_runs`. req2spec never edits the container file or a story.
- Never edit state.json, journal.log, 00-requirements.md, 06-verification.md, the formal-spec file, story-binding.md or anything under the registry's facts folder. Never edit a PRD, a ticket, tickets.toml or a plan.

## Finish

1. Run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" check 8`.
2. Fix every reported code and run the check again until it passes (exit 0).
3. Stop at gate 3. Tell the architect to run
   `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" summary 3` (with the container, as
   above), read the specification, and approve the gate if it is right. Then stop.
4. Tell the architect how approval works; every part of it is a human action:
   - once per machine, `git config --global req2spec.trustedKey <SHA256 fingerprint>`, with the
     `SHA256:...` fingerprint of their SSH signing key (`ssh-keygen -lf <key>.pub`); `summary`
     prints it as `Trusted key:`, before `Digest:`;
   - once per repository, a committed `.req2spec/allowed_signers`; the first commit that touches it
     must be signed by that trusted key;
   - for the gate, the signed tag: the exact `git -c gpg.format=ssh -c gpg.ssh.program=... tag -s ...` command `summary` prints (SSH-signed
     tags only), and then the approval itself, as described in the module's help topic
     (`bmod-req2spec/help/req2spec.md`).

Never run the approve command, never create a git tag, never edit `.req2spec/allowed_signers`, and
never run `git config` on a `req2spec.*` key or edit `~/.gitconfig`: these are the architect's
actions. Never run or suggest running the approve command yourself.
