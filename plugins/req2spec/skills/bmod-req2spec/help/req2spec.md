---
title: "req2spec: from a settled PRD to a checked formal specification"
when: "PRD or epic PRD settled, before arch-spine / arch-epic and before slicing stories; formal properties, gap questions, module boundaries, state machines, architect gates, story trace"
tags: [req2spec, formal-spec, properties, invariants, alloy, z3, datalog, gates, boundaries, trace]
---

# req2spec

req2spec sits between John's PRD and Winston's architecture:

```
John: prd / prd-epic  ->  req2spec (steps 0-8, gates 1-3)  ->  Winston: arch-spine / arch-epic
                                                           ->  Sofia: stories  ->  req2spec trace
```

One req2spec task is one BMAD container: an `epic-*` folder, or an `initiative-*` folder that has
no epics. Start with the `req2spec` skill; it reads the task state and loads the right step skill.

## The nine steps

| # | Skill | The agent does | Checked by |
|---|---|---|---|
| 0 | `req2spec-step-0-intake` | runs `intake`, which generates `00-requirements.md` from the PRD tree | ids and texts equal what the sources declare |
| 1 | `req2spec-step-1-glossary` | writes `01-glossary.md`, seeded from the PRD's shared nouns | every requirement is linked to a term |
| 2 | `req2spec-step-2-gaps` | asks the architect the eight gap questions per command, writes `02-assumptions.md` | every question answered or n/a |
| 3 | `req2spec-step-3-properties` | writes the task's properties into the registry | sources, scenarios, paraphrases, Z3 satisfiability |
| 4 | `req2spec-step-4-boundaries` | fills footprints, proposes 2-3 module variants | Datalog lists cross-cutting properties per variant |
| 5 | `req2spec-step-5-automata` | writes `05-automata.md` and the Alloy 6 model | every property has its assertion, check, witness and negative model |
| 6 | `req2spec-step-6-verification` | runs the check, retells counterexamples as stories | Alloy 6 and Z3; the check writes `06-verification.md` |
| 7 | `req2spec-step-7-enforcement` | assigns each property a mechanism, levels L1-L4 and checks | minimum levels respected |
| 8 | `req2spec-step-8-assembly` | writes `spec-parts/01-scope.md`, runs `assemble` | the file is current, complete and traced |

Steps run in strict order. `start N` refuses unless step N-1 still passes its check; a changed
output (a PRD edit included) drops that step and every later one back to draft.

## The three gates

- Gate 1 stands after step 3: the property registry and the assumption list.
- Gate 2 stands after step 4: the module boundaries.
- Gate 3 stands after step 8: the final specification.

Only the architect approves a gate. At each gate the agent shows the `summary`, HALTs and asks "Approve gate N?"; it records the architect's answer with `approve N --said` and never approves on its own.

## Where files go

```
{output_folder}/req2spec-registry/       properties.yaml  declarations.smt2  facts/
<container>/formal-spec-<slug>/
  formal-spec-<slug>.md                   the specification, written by `assemble`
  00-requirements.md                      written by `intake`
  01-glossary.md  02-assumptions.md  04-boundaries.md  boundaries.yaml  05-automata.md
  model/*.als  model/negative/*.als       06-verification.md (written by check 6)
  spec-parts/01-scope.md  upstream-changes.md (optional)
  story-binding.md                        written by `trace`
  state.json  journal.log                 written by the gatekeeper only
```

The slug is the container folder name without its `program-`, `initiative-` or `epic-` prefix.

## How a gate is approved

1. The agent runs `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" --container <container> summary <gate>` and shows it. It prints what changed, the new assumptions, the irreversible properties next to their paraphrases and the `Digest:`.
2. The agent asks "Approve gate N?" and waits for the architect.
3. When the architect approves, the agent runs `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" --container <container> approve <gate> --said '<the architect's reply, word for word; write each ' as '\''>'`. It prints `approved gate N (digest ...)`. Gate 3 also sets `status: final` in the specification. Any other answer is a change request: the agent goes back into the step.

An approval holds while the files are unchanged; a change to a gated file makes the gate need approval again.

After gate 3, Sofia (`bmad-agent-po`) lists the specification in the container's `companions:` and
in each story's `context:`. When the stories exist, the `req2spec-trace` skill runs `trace`; it and
BMAD's own `tickets.py trace` must both be clean before a build starts.
