---
name: req2spec-step-1-glossary
description: Use when the req2spec orchestrator reaches step 1 (glossary) of a formal-spec task. Writes 01-glossary.md, linking every requirement id of 00-requirements.md to a domain term or to a reason it is not a domain statement.
---

# req2spec step 1: glossary

Step 1 names the domain: events, commands, entities, actors, values and irreversible actions. Every
later step speaks in these terms, and step 2 asks its gap questions per command listed here.

## Before you start

`{project-root}` is the folder that holds `_bmad/`. Every req2spec command needs the container
folder, relative to the project root, that the `req2spec` skill named. The commands below are
written without it: insert `--container <container>` right after `req2spec.py`, or prefix the whole
command with `REQ2SPEC_CONTAINER=<container>`. When `{project-root}` is not the top of the git
repository, also insert `--project-root "{project-root}"` after `req2spec.py`.

Exit codes: 0 ok; 1 refused or check failed; 2 tool error (stop and report it to the architect,
never treat it as a pass); 3 usage error (fix the command line).

1. Run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" start 1`.
2. If it refuses, stop and report the reason to the architect.

The task folder is `<container>/formal-spec-<slug>/`.

## Inputs

- `00-requirements.md` in the task folder: every requirement id and its clause.
- The parent PRD's `## Shared nouns and seams` section (an epic PRD's `## Seams`): the shared
  nouns, their states and who holds their record.
- The sources listed in the frontmatter of `00-requirements.md`, for context only.

## What to produce

`01-glossary.md` in the task folder, copied from `template-01-glossary.md` beside this skill. It has
exactly these sections, in this order: `## Events`, `## Commands`, `## Entities`, `## Actors`,
`## Values`, `## Irreversible actions`, `## Not domain statements`.

```
# Glossary: <task>

## Commands

- **PayOrder** (E01-REQ-02, E01-REQ-03): definition

## Entities

- **Order** [lifecycle] (INV-1): definition

## Not domain statements

- E01-REQ-06: reason
```

A term line is `- **Term** (ids): definition`, with `[lifecycle]` after the term for an entity that
changes state. Under "Not domain statements" a line is `- <id>: <reason>`. A section with no term
stays, empty. List items use `- ` only.

## Rules

- Seed the glossary from the PRD's shared nouns. Use their names; add the terms the requirements need beyond them.
- Every term cites the requirement ids it comes from, in parentheses, and every cited id exists in `00-requirements.md`.
- A requirement that names no domain term goes under "Not domain statements" with a reason. Every requirement id, `CAP-N` included, appears in at least one term line or there.
- Mark entities that change state with `[lifecycle]`. Step 5 builds one state machine per `[lifecycle]` entity.
- Every term under "Irreversible actions" is also a term under "Commands", with the same name.
- Check codes: `S1-SECTIONS` (sections missing or out of order), `S1-BAD-LINE` (a list item that is not a term line), `S1-NO-REF`, `S1-UNKNOWN-REF`, `S1-UNLINKED <id>` (a requirement linked nowhere), `S1-IRREVERSIBLE-NOT-COMMAND`.
- Never edit state.json, journal.log, 00-requirements.md, 06-verification.md, the formal-spec file, story-binding.md or anything under the registry's facts folder. Never edit a PRD, a ticket, tickets.toml or a plan.

## Finish

1. Run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" check 1`.
2. Fix every reported code and run the check again until it passes (exit 0).
3. Go back to the `req2spec` skill, which loads step 2.

Never run or suggest running the approve command yourself.
