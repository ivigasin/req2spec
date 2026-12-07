---
name: req2spec
description: Use when a BMAD PRD or epic PRD is settled and the architect wants a checked formal specification before architecture and stories, or says 'req2spec', 'formal spec', 'next req2spec step' or 'where is req2spec'. Finds the container, reads the task state and loads the next req2spec step skill; stops at the three architect gates.
---

# req2spec

req2spec turns a settled BMAD PRD container into a formal specification in nine steps (0-8). A
program, the gatekeeper, refuses any step out of order; the architect approves three gates. This
skill finds where the task stands and hands over to the step skill that comes next.

Run req2spec after John, the PM (`bmad-agent-pm`), has settled the PRD or epic PRD, and before
Winston's architecture (`arch-spine`, `arch-epic`) and Sofia's stories. If the PRD is still being
written, send the architect back to John first.

`{project-root}` is the folder that holds `_bmad/`. The gatekeeper is
`uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py"`. Every command needs the container
folder, relative to the project root: insert `--container <container>` right after `req2spec.py`
(for example `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" --container out/initiative-shop/tickets/epic-order-payment status`),
or prefix the whole command with `REQ2SPEC_CONTAINER=<container>`. The commands below are written
without it. When `{project-root}` is not the top of the git repository, also insert
`--project-root "{project-root}"` after `req2spec.py`. Exit codes: 0 ok; 1 refused or check
failed; 2 tool error (stop and report it, never treat it as a pass); 3 usage error.

## 1. Find the container

1. The container is one BMAD folder: an `epic-*` folder, or an `initiative-*` folder that has no
   epics. Take the epic the architect names; otherwise the active BMAD initiative
   (`active_initiative` under `[core]` in `_bmad/config.toml`, `_bmad/custom/config.toml` or
   `_bmad/custom/config.user.toml`, a folder under the output folder). If the active initiative has
   epics, ask the architect which epic, unless they named one.
2. Pass it as `--container` on every command, and tell every step skill which container it is.
3. The task folder is `<container>/formal-spec-<slug>/` (slug: the folder name without its
   `program-`, `initiative-` or `epic-` prefix). If it has no `state.json` yet, run
   `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" init`.

## 2. First run in a project: steer Winston

If `{project-root}/_bmad/custom/bmad-agent-architect.toml` is absent, or has no line containing
`formal-spec-`, show the architect this principle and ask whether to add it to Winston's team
override:

> When the active container has a formal-spec-* companion, read it before anything else; cite its property ids in every AD-n; treat its module boundaries as binding, and ask the architect to reopen req2spec gate 2 to change them.

- On yes, append it, exact text, to `principles` under `[agent]` in
  `{project-root}/_bmad/custom/bmad-agent-architect.toml`. Create the file if it is absent:

  ```toml
  [agent]
  principles = [
    "When the active container has a formal-spec-* companion, read it before anything else; cite its property ids in every AD-n; treat its module boundaries as binding, and ask the architect to reopen req2spec gate 2 to change them.",
  ]
  ```

  If `[agent]` already has `principles`, add the string as a new item of that array; if `[agent]`
  has none, add the `principles` line under it. Change nothing else in the file. BMAD appends
  override principles to Winston's own.
- On no, continue. This file is the only file outside req2spec's own folders that req2spec may
  touch, and only after the architect agrees.

## 3. Load the next step

1. Run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" status`. It prints one line per
   step, `<n> <name> <status>`, with status `not_started`, `draft`, `verified` or `approved`. It
   re-checks fingerprints first, so a changed file (a PRD edit included) shows here as an earlier
   step back in `draft`.
2. Check the gates first. Gate 1 stands after step 3, gate 2 after step 4, gate 3 after step 8.
   Go through steps 3, 4 and 8 in that order. Stop at the first one that is `verified` but not
   `approved` while every step before it is `verified` or `approved`. Do not load a step skill.
   Run that gate's `summary`:
   - step 3 `verified`, not `approved`: `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" summary 1`;
   - step 4 `verified`, not `approved`: `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" summary 2`;
   - step 8 `verified`, not `approved`: `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" summary 3`.

   `summary` prints:
   - what changed;
   - the new assumptions;
   - the irreversible properties next to their paraphrases;
   - `Digest:`.

   Present it, then HALT and ask "Approve gate <G>?" (G is the gate number above). Do not continue until the architect answers.
   When the architect approves, run the line for that gate, with the architect's reply word for word:
   - step 3, gate 1: `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" approve 1 --said '<the architect's reply, word for word; write each ' as '\''>'`;
   - step 4, gate 2: `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" approve 2 --said '<the architect's reply, word for word; write each ' as '\''>'`;
   - step 8, gate 3: `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" approve 3 --said '<the architect's reply, word for word; write each ' as '\''>'`.

   Any other answer is a change request: load that step's skill to rework it, and once its `check` passes, ask the gate again.
3. If no gate stopped you, take the first step that is not `verified` or `approved`, and load that
   step's skill:

   | Step | Skill |
   |---|---|
   | 0 | `req2spec-step-0-intake` |
   | 1 | `req2spec-step-1-glossary` |
   | 2 | `req2spec-step-2-gaps` |
   | 3 | `req2spec-step-3-properties` |
   | 4 | `req2spec-step-4-boundaries` |
   | 5 | `req2spec-step-5-automata` |
   | 6 | `req2spec-step-6-verification` |
   | 7 | `req2spec-step-7-enforcement` |
   | 8 | `req2spec-step-8-assembly` |

4. The task is finished when no step is left and step 8 is `approved`. Approval marks only the
   gate steps 3, 4 and 8 as `approved`; the other steps stay `verified`. After gate 3 the
   specification's frontmatter is `status: final`. Then tell the architect that
   Sofia (`bmad-agent-po`) should list `formal-spec-<slug>.md` in the container's `companions:` and
   in each story's `context:`. When the stories exist, offer `req2spec-trace`.

## Rules

- Never skip a step or start one the gatekeeper refuses. Never set a status: only checks set
  `verified`, and only the architect's approval sets `approved`.
- Never run the approve command unless the architect has just approved in this conversation.
- Never edit state.json, journal.log, 00-requirements.md, 06-verification.md, the formal-spec file, story-binding.md or anything under the registry's facts folder. Never edit a PRD, a ticket, tickets.toml or a plan.
