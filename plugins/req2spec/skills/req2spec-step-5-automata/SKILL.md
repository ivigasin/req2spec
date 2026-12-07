---
name: req2spec-step-5-automata
description: Use when the req2spec orchestrator reaches step 5 (state machines) of a formal-spec task, or step 6 sent the task back to change a state machine. Writes 05-automata.md and the Alloy 6 model with one assertion, check, witness run and negative model per Alloy property.
---

# req2spec step 5: state machines

Step 5 builds a state machine for every entity with a lifecycle, in a table a developer reads and in
an Alloy 6 model the checker runs. Every Alloy property of the registry becomes an assertion of that
model with the same name; step 6 runs them.

## Before you start

`{project-root}` is the folder that holds `_bmad/`. Every req2spec command needs the container
folder, relative to the project root, that the `req2spec` skill named. The commands below are
written without it: insert `--container <container>` right after `req2spec.py`, or prefix the whole
command with `REQ2SPEC_CONTAINER=<container>`. When `{project-root}` is not the top of the git
repository, also insert `--project-root "{project-root}"` after `req2spec.py`.

Exit codes: 0 ok; 1 refused or check failed; 2 tool error (stop and report it to the architect,
never treat it as a pass); 3 usage error (fix the command line).

1. Run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" start 5`.
2. If it refuses, stop and report the reason to the architect.

The task folder is `<container>/formal-spec-<slug>/`.

## Inputs

- `01-glossary.md`: the `[lifecycle]` entities, commands and events.
- `02-assumptions.md`: what the architect allowed and forbade.
- Your task's properties in the registry with `formal_lang: alloy`: their `formal` is the assertion.
- `04-boundaries.md`: the chosen modules.

## What to produce

- `05-automata.md` in the task folder, from `template-05-automata.md` beside this skill: one
  `## <Entity>` section per `[lifecycle]` entity, named exactly like the glossary term, with this
  table (at least one row) and a `Forbidden:` list:

```
## Order

| From | Command/Event | Guard | To |
|---|---|---|---|
| Open | PayOrder / OrderPaid | the order is Open | Paid |

Forbidden:
- Paid to Paid: a paid order is never charged again
```

- The model, `model/<name>.als` in the task folder (one or more files), from `template-model.als`
  beside this skill. For each Alloy property, in exactly one model file:

```
assert INV_1 { always (all o: Order | lone o.charges) }
check INV_1 for 4 but 10 steps
run witness_INV_1 { eventually some o: Order | o.state = Paid } for 4 but 10 steps
```

- A negative model per Alloy property, `model/negative/<Alloy name>.als` (`model/negative/INV_1.als`):
  a copy of the model file with the guard that protects the property removed. It runs its own
  `check <Alloy name> for 4 but 10 steps`, which must find a counterexample.

## Rules

- One state machine per `[lifecycle]` entity. Every row of the table is one predicate of the model; the guard column is the predicate's precondition. Every command in the glossary that changes the entity appears in a row.
- Each Alloy property gets `assert <alloy name>`, `check <alloy name> for 4 but 10 steps`, `run witness_<alloy name>` and a negative model. The Alloy name is the property id with `-` and `.` replaced by `_` (`E01-REQ-03.2` becomes `E01_REQ_03_2`). No other assertions: an assert with no property of your task behind it fails the check.
- The assertion text is the property's `formal`, character for character. If the model needs a different formula, stop and ask the architect: changing `formal` means `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" rollback 3` and gate 1 again.
- An assertion states the effect over transitions (what holds after a step, or in every reachable state), never the guard itself. An assertion that restates a guard cannot fail, and its negative model proves nothing.
- The witness run shows the situation the property talks about is reachable, so the check is not vacuous. It must be satisfiable.
- The negative model, `model/negative/<alloy name>.als`, is a copy of the model file that removes the guard (or the effect) the property depends on, keeps everything else, and keeps the property's own `check`. Step 6 requires that check to find a counterexample; a negative model that still passes means the property is empty.
- Use Alloy 6 mutable state (`var` fields, `always`, `eventually`, primed fields) and the default scope `for 4 but 10 steps` on every command.
- Check codes: `S5-NO-AUTOMATON`, `S5-TABLE`, `S5-FORBIDDEN`, `S5-NO-ASSERT`, `S5-DUP-ASSERT`, `S5-NO-CHECK`, `S5-NO-WITNESS`, `S5-NO-NEGATIVE`, `S5-EXTRA-ASSERT`, `S5-HIDDEN` (a file under `model/` whose name or folder starts with a dot; rename it, or delete it if it is not part of the model). Check 5 is static; step 6 runs the models.
- Never edit state.json, journal.log, 00-requirements.md, 06-verification.md, the formal-spec file, story-binding.md or anything under the registry's facts folder. Never edit a PRD, a ticket, tickets.toml or a plan.

## Finish

1. Run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" check 5`.
2. Fix every reported code and run the check again until it passes (exit 0).
3. Go back to the `req2spec` skill, which loads step 6.

Never run or suggest running the approve command yourself.
