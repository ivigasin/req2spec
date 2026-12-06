---
name: req2spec-step-2-gaps
description: Use when the req2spec orchestrator reaches step 2 (gaps) of a formal-spec task, or a counterexample was accepted as a new assumption in step 6. Walks the mandatory gap list for every glossary command with the architect and records the answers in 02-assumptions.md.
---

# req2spec step 2: gaps

The requirements never answer every question. Step 2 asks the architect, one question at a time,
what happens in the eight situations of the gap list, for every command in the glossary. Each
answer becomes a numbered assumption, kept apart from the PM's words.

## Before you start

`{project-root}` is the folder that holds `_bmad/`. Every req2spec command needs the container
folder, relative to the project root, that the `req2spec` skill named. The commands below are
written without it: insert `--container <container>` right after `req2spec.py`, or prefix the whole
command with `REQ2SPEC_CONTAINER=<container>`. When `{project-root}` is not the top of the git
repository, also insert `--project-root "{project-root}"` after `req2spec.py`.

Exit codes: 0 ok; 1 refused or check failed; 2 tool error (stop and report it to the architect,
never treat it as a pass); 3 usage error (fix the command line).

1. Run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" start 2`.
2. If it refuses, stop and report the reason to the architect.

The task folder is `<container>/formal-spec-<slug>/`.

## Inputs

- `01-glossary.md`: every term under `## Commands` gets a section here.
- `00-requirements.md`: a requirement that already answers a key makes it `n/a`, citing the id.
- `02-assumptions.md` if it exists: keep every answer already recorded.

## What to produce

`02-assumptions.md` in the task folder, copied from `template-02-assumptions.md` beside this skill:

```
# Assumptions: <task>

## PayOrder

- repeat: A-001
- cancel: n/a — reason
- concurrent: A-002
- failure: A-003
- bounds: n/a — reason
- permission: A-004
- deadline: n/a — reason
- irreversible: A-005

## Answers

- **A-001** [PayOrder/repeat]: Q: <story> — A: <architect's answer>
```

One `## <Command>` section per glossary command, named exactly like the term, each with all eight
keys. A value is an A-id (`A-` and three digits) or `n/a — <reason>` with an em dash. Every A-id is
defined exactly once under `## Answers`, with a non-empty Q and A, separated by ` — A: `. The tag is
`[<Command>/<key>]`; an assumption accepted in step 6 is tagged `[verification/<property id>]`.

## Rules

- For every command walk all eight keys: `repeat` (the action is repeated), `cancel` (it is cancelled at each stage), `concurrent` (two actions at once), `failure` (a failure midway), `bounds` (zero, maximum, negative), `permission` (who may do it), `deadline` (a time limit, and what happens at expiry), `irreversible` (which action cannot be undone).
- A key is `n/a` only when the requirements already answer it or it cannot apply; the reason says which requirement answers it or why it cannot apply. Never use `n/a` to skip a question you could ask.
- Ask the architect one question per message, as a story ending with "Is that allowed?". A story names the situation and what happened: "The customer pressed Pay twice and was charged twice. Is that allowed?"
- Record the answer in the architect's words. Do not reword, shorten or strengthen it; you may only join it into one line.
- Never answer a gap question yourself, and never fill an answer from what seems obvious. Do not ask the PM: gaps are answered by the architect only.
- Number new assumptions after the highest A-id in the file, and never reuse a number.
- When step 6 sends you here with an accepted counterexample, add its assumption with the tag `[verification/<property id>]`, the story as Q and the architect's decision as A. Reference it under the command key it belongs to if there is one; otherwise it stands only under `## Answers`.
- Check codes: `S2-MISSING-COMMAND`, `S2-MISSING-KEY <Command>/<key>`, `S2-BAD-VALUE`, `S2-UNDEFINED <A-id>`, `S2-DUPLICATE`, `S2-EMPTY-ANSWER`, `S2-BAD-LINE`.
- Never edit state.json, journal.log, 00-requirements.md, 06-verification.md, the formal-spec file, story-binding.md or anything under the registry's facts folder. Never edit a PRD, a ticket, tickets.toml or a plan.

## Finish

1. Run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" check 2`.
2. Fix every reported code and run the check again until it passes (exit 0). A missing answer is
   fixed by asking the architect, never by writing one.
3. Go back to the `req2spec` skill, which loads step 3.

Never run or suggest running the approve command yourself.
