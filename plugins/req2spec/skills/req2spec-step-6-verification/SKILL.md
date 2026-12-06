---
name: req2spec-step-6-verification
description: Use when the req2spec orchestrator reaches step 6 (design verification) of a formal-spec task. Runs Alloy 6 and Z3 through the step-6 check, retells each counterexample to the architect as a story, and rolls the task back to the step the architect chooses.
---

# req2spec step 6: design verification

Step 6 runs every check of the model and the registry. A counterexample is a story the design
allows and a property forbids; the architect decides what gives way. The check itself writes
`06-verification.md`, the log of every command, its scope and its result.

## Before you start

`{project-root}` is the folder that holds `_bmad/`. Every req2spec command needs the container
folder, relative to the project root, that the `req2spec` skill named. The commands below are
written without it: insert `--container <container>` right after `req2spec.py`, or prefix the whole
command with `REQ2SPEC_CONTAINER=<container>`. When `{project-root}` is not the top of the git
repository, also insert `--project-root "{project-root}"` after `req2spec.py`.

Exit codes: 0 ok; 1 refused or check failed; 2 tool error (Java, the Alloy jar or Z3 missing or
broken: stop and report it to the architect, never treat it as a pass); 3 usage error.

1. Run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" start 6`.
2. If it refuses, stop and report the reason to the architect.

The task folder is `<container>/formal-spec-<slug>/`.

## Inputs

- `model/*.als` and `model/negative/*.als` from step 5.
- Your task's properties in the registry, and `declarations.smt2` beside it.
- `05-automata.md` and `02-assumptions.md`, to tell the stories.

## What to produce

Nothing by hand. `06-verification.md` in the task folder is written by the check:

```
# Verification log: <task>

| Property | Tool | Command | Scope | Result |
|---|---|---|---|---|
| INV-1 | Alloy | check INV_1 (model/order.als) | for 4 but 10 steps | no counterexample |
| INV-1 | Alloy | negative: check INV_1 (model/negative/INV_1.als) | for 4 but 10 steps | counterexample |
| INV-1 | Alloy | run witness_INV_1 (model/order.als) | for 4 but 10 steps | satisfiable |
| INV-2 | Z3 | scenario | — | satisfiable |
```

"No counterexample" always stands next to its scope: it holds only within that scope.

## Rules

- Run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" check 6`; it runs Alloy on every model and negative model and Z3 on every Z3 property, then writes the log.
- On `S6-COUNTEREXAMPLE <id> <model> <scope>` retell the counterexample as a story and ask the architect to choose: change the property (`uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" rollback 3`), change the state machine (`uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" rollback 5`), or accept it as an assumption (`uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" rollback 2`). Run the rollback the architect chose, then go back to the `req2spec` skill.
- To see the counterexample, run Alloy on the model the finding names, yourself, with exactly this command (Java 17+):
  `java -jar "<alloy jar>" exec -q -f -c <Alloy name> -o "<scratch folder>" "<task folder>/<model>"`
  For example, for `S6-COUNTEREXAMPLE INV-1 model/order.als for 4 but 10 steps`:
  `java -jar "{project-root}/_bmad/req2spec/vendor/alloy.jar" exec -q -f -c INV_1 -o "/tmp/req2spec-cex" "<task folder>/model/order.als"`.
  `<alloy jar>` is `$REQ2SPEC_ALLOY_JAR` when set, else `alloy_jar` under `[modules.req2spec]` in the BMAD config (`_bmad/config.toml`, then `_bmad/custom/config.toml`, then `_bmad/custom/config.user.toml`; a later file wins), else `{project-root}/_bmad/req2spec/vendor/alloy.jar`. The scratch folder must be outside the task folder; `-f` recreates it.
  Then read `<scratch folder>/receipt.json`: the counterexample is in `commands.<Alloy name>.solution` (`commands.INV_1.solution` in the example), whose `instances` are the states of the trace in order. Each instance's `values` show which atoms exist and what their fields hold, and `skolems` name the atoms the assertion is about. No `solution` key means no counterexample.
- The story uses the glossary's words, not Alloy's: who did what, in which order, and what state the entity ended in. It ends with "Is that allowed?", like the gap questions of step 2.
- An accepted counterexample becomes an assumption tagged `[verification/<property id>]` in step 2, in the architect's words.
- On `S6-VACUOUS <id>` the witness found no instance: the model never reaches the situation the property talks about. On `S6-NEGATIVE-PASSES <id>` the negative model finds no counterexample: the property or its negative model is empty. Tell the architect which, and roll back to step 5 (`uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" rollback 5`) to fix the model; if the formula itself is empty, the property changes, which is the architect's call (`uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" rollback 3`).
- On `S6-Z3 <id>: <reason>` the violating scenario does not violate the Z3 property: show the architect and ask whether the property or the scenario is wrong; both live in step 3.
- Never weaken a property on your own. Never edit a model, a property or an assumption in this step: every change goes through the rollback the architect chose.
- Never edit state.json, journal.log, 00-requirements.md, 06-verification.md, the formal-spec file, story-binding.md or anything under the registry's facts folder. Never edit a PRD, a ticket, tickets.toml or a plan.

## Finish

1. Run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" check 6`.
2. Act on every reported code as the rules say, and run the check again until it passes (exit 0)
   or a rollback sends you back to the orchestrator. The loop ends on a clean run.
3. Go back to the `req2spec` skill, which loads step 7.

Never run or suggest running the approve command yourself.
