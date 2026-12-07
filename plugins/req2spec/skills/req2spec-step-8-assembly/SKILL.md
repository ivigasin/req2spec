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
  frontmatter (`title`, `template: formal-spec`, `status: draft | final`, `sources`, `created`,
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
- Never edit the formal-spec file. `status: final` is written only by the gatekeeper when gate 3 is approved; never write `status` or `updated` yourself.
- `S8-PARTS`: the scope part is missing or empty. `S8-HEADINGS`: run assemble again. `S8-FORMULA-IN-MAIN <id>`: a property's formula appears in sections 1-9; take it out of the scope part.
- `S8-UNTRACED <id>`, `S8-UNOWNED <id>` and `S8-UNENFORCED <id>` name a gap in an earlier step (a source no property covers, a property with no module, a property with no mechanism). Tell the architect and, with their agreement, roll back to that step: `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" rollback 3` (untraced), `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" rollback 4` (unowned) or `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" rollback 7` (unenforced).
- After gate 3 tell the architect: Sofia (`bmad-agent-po`) should list the file in the container's `companions:` and in each story's `context:`. Until it is a companion, BMAD's `tickets.py status` lists it under `unadopted_runs`. req2spec never edits the container file or a story.
- Never edit state.json, journal.log, 00-requirements.md, 06-verification.md, the formal-spec file, story-binding.md or anything under the registry's facts folder. Never edit a PRD, a ticket, tickets.toml or a plan.

## Finish

1. Run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" check 8`.
2. Fix every reported code and run the check again until it passes (exit 0).
3. Gate 3. Run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" summary 3` (with the
   container, as above). Present the summary, then HALT and ask: "Approve gate 3?" Do not continue
   until the architect answers.
4. When the architect approves, run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" approve 3 --said '<the architect's reply, word for word; write each ' as '\''>'`. Any other answer is a change request: go back into the step. Once `check` passes again, ask the gate again.

Never run the approve command unless the architect has just approved in this conversation.
