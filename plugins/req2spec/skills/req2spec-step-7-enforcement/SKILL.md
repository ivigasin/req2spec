---
name: req2spec-step-7-enforcement
description: Use when the req2spec orchestrator reaches step 7 (enforcement and rigor) of a formal-spec task. Assigns every property of the task its enforcement mechanism, rigor levels L1-L4 and one described check per level in the registry.
---

# req2spec step 7: enforcement and rigor

Step 7 says how each property is kept true in the built system and how that is tested. The
specification lists these as the required checks; developers build them.

## Before you start

`{project-root}` is the folder that holds `_bmad/`. Every req2spec command needs the container
folder, relative to the project root, that the `req2spec` skill named. The commands below are
written without it: insert `--container <container>` right after `req2spec.py`, or prefix the whole
command with `REQ2SPEC_CONTAINER=<container>`. When `{project-root}` is not the top of the git
repository, also insert `--project-root "{project-root}"` after `req2spec.py`.

Exit codes: 0 ok; 1 refused or check failed; 2 tool error (stop and report it to the architect,
never treat it as a pass); 3 usage error (fix the command line).

1. Run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" start 7`.
2. If it refuses, stop and report the reason to the architect.

The registry is `{output_folder}/req2spec-registry/properties.yaml` (or the module's configured
`registry_dir`).

## Inputs

- Your task's properties in the registry: `irreversible`, `concurrent`, `formal_lang`, `footprint`,
  `owner_module`.
- `boundaries.yaml`: the chosen variant and the cross-cutting mechanisms.
- `05-automata.md`, the model and `06-verification.md`: the Alloy check of each Alloy property.

## What to produce

Three fields of each of your task's properties in the registry. Step 7 owns only these; changing any
other field reopens an earlier step.

```yaml
    enforced_by: storage_constraint      # one mechanism
    levels: [L2, L3, L4]
    checks:
      - "L2: property-based test: for any sequence of pay requests with one idempotency key, the order is charged once"
      - "L3: runtime observer over the payment journal flags a second charge for one order"
      - "L4: Alloy check INV_1 for 4 but 10 steps (model/order.als)"
```

## Rules

- Choose the most reliable available mechanism in the order of the spec: `type`, `storage_constraint`, `transition`, `pre_action_check`, `journal_observer`, `reconciliation`. Take a later one only when the earlier ones cannot hold the property, and be ready to say why. A cross-cutting property uses the mechanism recorded for it in `boundaries.yaml` where that fits (`reconciliation` there is `reconciliation` here).
- Levels are `L1` (example-based test), `L2` (property-based test), `L3` (runtime observer over the event log) and `L4` (Alloy 6 model check). `L5` (proof) is not available in v1; the check rejects it.
- Respect the minimum levels. A property with `irreversible: true` gets at least `L2` and `L3`; one with `irreversible: true` and `concurrent: true` also gets `L4`. Add more levels where the risk asks for them.
- One `checks` entry per declared level, prefixed `L2: ` (the level, a colon and a space: `L1: `, `L2: `, `L3: `, `L4: `). Each entry describes a check of that kind: `L1` an example-based test with its example; `L2` a property-based test quantified over generated inputs ("for any ..."), not a single example; `L3` an observer over the event log or journal and what it flags; `L4` the property's Alloy assertion, named with its check command, scope and model file.
- `L4` exists only for a property with an Alloy assertion. If a Z3 property needs `L4`, tell the architect: it needs an Alloy formula, which is a step-3 change.
- Check codes: `S7-NO-ENFORCEMENT`, `S7-BAD-ENFORCEMENT`, `S7-NO-LEVELS`, `S7-BAD-LEVEL`, `S7-MIN-LEVEL <id> needs ...`, `S7-NO-CHECKS`, `S7-CHECK-LEVEL <id> <level>` (a level with no `checks` entry prefixed by it).
- Never edit state.json, journal.log, 00-requirements.md, 06-verification.md, the formal-spec file, story-binding.md or anything under the registry's facts folder. Never edit a PRD, a ticket, tickets.toml or a plan.

## Finish

1. Run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" check 7`.
2. Fix every reported code and run the check again until it passes (exit 0).
3. Go back to the `req2spec` skill, which loads step 8.

Never run or suggest running the approve command yourself.
