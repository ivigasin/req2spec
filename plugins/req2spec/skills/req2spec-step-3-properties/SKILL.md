---
name: req2spec-step-3-properties
description: Use when the req2spec orchestrator reaches step 3 (properties) of a formal-spec task. Writes the task's properties into the req2spec registry, each in words and as an Alloy or Z3 formula, with a violating scenario; stops at gate 1.
---

# req2spec step 3: properties

Step 3 turns requirements and assumptions into properties: one sentence a developer reads, and one
formula a checker runs. Gate 1 stands after this step: the architect approves the registry and the
assumption list.

## Before you start

`{project-root}` is the folder that holds `_bmad/`. Every req2spec command needs the container
folder, relative to the project root, that the `req2spec` skill named. The commands below are
written without it: insert `--container <container>` right after `req2spec.py`, or prefix the whole
command with `REQ2SPEC_CONTAINER=<container>`. When `{project-root}` is not the top of the git
repository, also insert `--project-root "{project-root}"` after `req2spec.py`.

Exit codes: 0 ok; 1 refused or check failed; 2 tool error (Z3 missing or broken: stop and report
it to the architect, never treat it as a pass); 3 usage error (fix the command line).

1. Run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" start 3`.
2. If it refuses, stop and report the reason to the architect.

The task folder is `<container>/formal-spec-<slug>/`. The task name is the container folder name
(`epic-order-payment`). The registry is `{output_folder}/req2spec-registry/properties.yaml` (or the
`registry_dir` set for the module in BMAD config), shared by every task of the project.

## Inputs

- `00-requirements.md`: the BMAD ids and their clauses.
- `02-assumptions.md`: the A-ids and the architect's answers.
- `01-glossary.md`: the names to use in statements and formulas.
- The registry: other tasks' properties, which yours must not contradict; Z3 checks all state
  invariants of the registry together.
- `declarations.smt2` in the registry folder: the shared SMT-LIB declarations for Z3 properties.

## What to produce

Your task's entries in the registry `properties.yaml`, and `upstream-changes.md` in the task folder
only when a property comes from an assumption alone. Step 3 owns these fields of each of your
properties; leave `footprint`, `owner_module` (step 4), `enforced_by`, `levels`, `checks` (step 7)
and `status` (the gatekeeper) alone.

```yaml
properties:
  - id: INV-1                  # a BMAD id, or <BMAD id>.<n>
    task: epic-order-payment   # the container folder name
    statement: An order is charged at most once.
    kind: invariant            # invariant | ordering | obligation
    formal: "assert INV_1 { always (all o: Order | lone o.charges) }"
    formal_lang: alloy         # alloy | z3
    sources: [INV-1, A-001, A-002]
    irreversible: true
    concurrent: true
    paraphrase: "..."          # required when irreversible; from a fresh subagent
    violating_scenario: "..."  # a story that breaks the property
    violating_scenario_smt: "" # z3 only
non_properties:
  - {id: E01-REQ-06, task: epic-order-payment, reason: telemetry, not domain behaviour}
```

For `formal_lang: alloy`, `formal` is the exact `assert <Alloy name> { ... }` that step 5 puts in the
model; the Alloy name is the id with `-` and `.` replaced by `_` (`E01-REQ-03.2` becomes
`E01_REQ_03_2`). Choose the signature and field names now, from the glossary: changing `formal`
later reopens gate 1. For `formal_lang: z3`, `formal` holds SMT-LIB 2 `(assert ...)` forms of a
state invariant, and `violating_scenario_smt` holds assertions describing one state that is
satisfiable on its own and unsatisfiable together with the invariant; add any constant they use to
`declarations.smt2`.

`upstream-changes.md`, from `template-upstream-changes.md` beside this skill:

```
# Upstream changes: <task>

- **INV-7 — <short title>:** <EARS clause>. (from A-003)
```

## Rules

- A property's id is the BMAD id it formalizes, or that id plus `.n` when one clause yields several properties (`E01-REQ-03.1`, `E01-REQ-03.2`). Never invent an id: the base id must be declared in `00-requirements.md`. Ids are unique within your task.
- One sentence per statement, in plain words with no formula; it goes into the specification a developer reads.
- `sources` lists every requirement id and A-id the property rests on. Every requirement id and every A-id of the task is a source of some property, or is listed under `non_properties` with your task name and a reason.
- Use Z3 for state invariants and numeric properties, Alloy for ordering and obligations over transitions. An Alloy formula states the effect over a transition or over all reachable states; never restate a guard, or the property is empty.
- For every irreversible property obtain `paraphrase` from a fresh subagent that is given only `formal`: start a new subagent, give it the formula text and nothing else (no statement, no id meaning, no requirement), ask it to say in one plain sentence what the formula requires, and copy its answer verbatim. At gate 1 the architect reads it next to the statement.
- Give every property a violating scenario: a short story in which the property breaks. A Z3 property also gets `violating_scenario_smt`; the check proves it violates the invariant. An Alloy property's scenario is checked by its negative model in step 5.
- Set `irreversible: true` when the property is about an action under "Irreversible actions" in the glossary, and `concurrent: true` when two actions at once can break it.
- Do not touch other tasks' properties or non-properties, even to fix them. If yours contradict them (`S3-UNSAT`), show the architect the property ids listed and ask which one changes.
- When a property comes only from an assumption, write it to `upstream-changes.md` with the next free `INV-N` and an EARS clause, tell the architect to have it added to the PRD, and stop; after it is added run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" rollback 0` and start again from step 0. The next free `INV-N` is one above the highest `INV-` number anywhere in the BMAD tree under the output folder. The line ends with `(from A-NNN)` listing its assumptions. The person adds it through John (`bmad-agent-pm`) or Sofia (`bmad-agent-po`); you never edit the PRD. Until then check 3 reports `S3-NOT-DECLARED <id> — add it to the PRD, then roll back to step 0`.
- Check codes: `REG-*` (schema), `S3-UNKNOWN-SOURCE`, `S3-UNCOVERED <id>`, `S3-NO-SCENARIO`, `S3-NO-PARAPHRASE`, `S3-NOT-DECLARED`, `S3-UPSTREAM-FORMAT`, `S3-UNSAT <task:id,...>`, `S3-SCENARIO <id>: <reason>`.
- Never edit state.json, journal.log, 00-requirements.md, 06-verification.md, the formal-spec file, story-binding.md or anything under the registry's facts folder. Never edit a PRD, a ticket, tickets.toml or a plan.

## Finish

1. Run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" check 3`.
2. Fix every reported code and run the check again until it passes (exit 0).
3. Stop at gate 1. Tell the architect to run
   `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" summary 1` (with the container, as
   above), read the properties, assumptions and paraphrases it lists, and approve the gate if they
   are right. Then stop: the next step cannot start until the gate is approved.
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
