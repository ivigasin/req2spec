---
name: req2spec-trace
description: Use when Sofia has sliced stories for a container whose req2spec formal specification is approved (gate 3), or before a build starts on it. Runs req2spec trace and checks that every property is bound to a live story that lists the specification in its context.
---

# req2spec story trace

After gate 3, Sofia (`bmad-agent-po`) slices the container into stories. `trace` checks that every
property of the task is carried by at least one story that is not dropped, and that each such story
lists the specification in `context:`. It writes the binding table to `story-binding.md` in the task
folder. It does not replace BMAD's own `tickets.py trace`: both must be clean before a build starts.

## How to run it

`{project-root}` is the folder that holds `_bmad/`. The container is the epic (or initiative with no
epics) the formal specification belongs to, relative to the project root. Insert
`--container <container>` right after `req2spec.py` in the command below, or prefix it with
`REQ2SPEC_CONTAINER=<container>`; when `{project-root}` is not the top of the git repository, also
insert `--project-root "{project-root}"` after `req2spec.py`.

1. Run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" trace`. Exit 0 prints
   `trace clean: <n> properties, <m> stories`. Exit 1 prints one finding per line,
   `<code> <subject>: <detail>`; add `--json` after `trace` for a JSON list of
   `{code, subject, detail}`. Exit 2 is a tool error: stop and report it.
2. Run BMAD's own trace on the same container:
   `uv run "{project-root}/_bmad/method/scripts/tickets.py" --project-root "{project-root}" trace <container>`.
   Its JSON must show `"clean": true`.
3. Report both results to the architect.

## How tickets are read

`trace` reads `<container>/tickets/tickets.toml` and the story files beside it the way BMAD v7.2's
`tickets.py` does:

- A leaf story file's `covers`, `invariants` and `context` replace the `[[entry]]` lists; they are
  not added to them. When the entry and the leaf both list `covers` and they differ, that is
  `TR-COVERS-DRIFT`.
- A plan's status wins over the leaf's status, and `tracker_status: dropped` drops a story. A
  dropped story binds nothing.
- A story covering `X.n` covers `X`: a property `E01-REQ-03.2` is bound by a story that covers
  `E01-REQ-03` or `E01-REQ-03.1`.
- An `INV-N` property is bound through a story's `invariants`; any other id through `covers`.
- Every story that binds a property must list the specification file
  (`<container>/formal-spec-<slug>/formal-spec-<slug>.md`, project-relative) in `context:`.

## Findings

- On `TR-UNBOUND` or `TR-NO-CONTEXT` list the findings for the architect and say that Sofia fixes them in the tickets. `TR-UNBOUND <id>`: no live story covers that property's base id. `TR-NO-CONTEXT <story>: <ids>`: the story binds those properties but does not list the specification in `context:`.
- `TR-COVERS-DRIFT <story>: entry: ...; leaf: ...`: the entry and the leaf disagree; Sofia fixes it.
- `TR-NO-TICKETS`: the container has no stories yet; Sofia slices them first.
- `TR-BAD-TICKETS <container>: <reason>`: BMAD itself would refuse the tickets; Sofia fixes them.
- `TR-NOT-LEAF`: the container holds child epics; run trace on the epic that owns the specification.
- `TR-STALE <task>: <detail>`: the specification is not approved, a gate's signed tag was refused, or a step went stale (a PRD or task file changed). Go back to the `req2spec` skill, which picks up the step to redo.
- `TR-STALE <task>: gate N cannot be verified here: <why>; …`: the approval may well be valid, but this machine cannot check it. `trace` needs `req2spec.trustedKey` in this account's global git config, `ssh-keygen`, full (not shallow) history and the gate tags (`git fetch --tags`). Tell the user what is missing; do not roll anything back.

## Rules

- Never edit tickets: req2spec reports, Sofia changes stories, `tickets.toml` and plans.
- Never edit `story-binding.md`; `trace` rewrites it on every run.
- Never run or suggest running the approve command yourself.
- Never edit state.json, journal.log, 00-requirements.md, 06-verification.md, the formal-spec file, story-binding.md or anything under the registry's facts folder. Never edit a PRD, a ticket, tickets.toml or a plan.
