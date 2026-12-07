---
name: req2spec-step-4-boundaries
description: Use when the req2spec orchestrator reaches step 4 (footprint and boundaries) of a formal-spec task. Fills each property's footprint, proposes two or three module variants, shows the architect which properties cross modules in each, records the chosen variant; stops at gate 2.
---

# req2spec step 4: footprint and boundaries

Rule of the step: data bound by one invariant lives in one module and changes in one transaction.
You propose module variants; a Datalog check computes, per variant, which properties span two or
more modules. The architect chooses. Gate 2 stands after this step.

## Before you start

`{project-root}` is the folder that holds `_bmad/`. Every req2spec command needs the container
folder, relative to the project root, that the `req2spec` skill named. The commands below are
written without it: insert `--container <container>` right after `req2spec.py`, or prefix the whole
command with `REQ2SPEC_CONTAINER=<container>`. When `{project-root}` is not the top of the git
repository, also insert `--project-root "{project-root}"` after `req2spec.py`.

Exit codes: 0 ok; 1 refused or check failed; 2 tool error (Soufflé missing or broken: stop and
report it to the architect, never treat it as a pass); 3 usage error (fix the command line).

1. Run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" start 4`.
2. If it refuses, stop and report the reason to the architect.

The task folder is `<container>/formal-spec-<slug>/`. The registry is
`{output_folder}/req2spec-registry/properties.yaml` (or the module's configured `registry_dir`).

## Inputs

- Your task's properties in the registry (approved at gate 1).
- `01-glossary.md`: entities, their fields and events.
- The PRD's seams: which systems already own which records.

## What to produce

- `footprint` and `owner_module` of each of your task's properties in the registry. Step 4 owns only
  these two fields; changing any step-3 field reopens gate 1.
- `boundaries.yaml` in the task folder, from `template-boundaries.yaml` beside this skill:

```yaml
variants:
  - name: A
    modules:
      payments: [order.status, payment.amount]
      shipping: [shipment.status]
  - name: B
    modules:
      orders: [order.status, payment.amount, shipment.status]
chosen: A
crosscutting_mechanisms:
  INV-1: saga
```

- `04-boundaries.md` in the task folder, from `template-04-boundaries.md` beside this skill: one
  `## Variant <name>` section per variant, in words, and a `## Decision` section naming the chosen
  variant as `Variant <name>` and the mechanism of each cross-cutting property.

A footprint item is `entity.field` or an event name. A variant name is letters, digits, `_` or `-`.

## Rules

- Fill `footprint` for every property: the data items and events it reads or constrains. Use the glossary's names.
- Propose two or three variants. In every variant, each footprint item of your task's properties belongs to exactly one module.
- Run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" check 4` to obtain the cross-cutting list per variant: it prints `variant <name>: cross-cutting <ids>` for each, even while other codes still fail (`S4-NO-CHOICE` before a choice). Show the comparison to the architect: per variant, the modules and the properties that span modules.
- The architect chooses; never choose for them. Record `chosen` in `boundaries.yaml` and the decision in `## Decision`.
- Record a mechanism for every cross-cutting property of the chosen variant under `crosscutting_mechanisms`: `shared_transaction`, `saga` (steps with compensation) or `reconciliation`. The architect names it; you may explain the options.
- Set `owner_module` of every property to a module of the chosen variant: the module that owns its footprint, or for a cross-cutting property the module that coordinates it.
- Check codes: `S4-NO-FOOTPRINT`, `S4-VARIANTS`, `S4-UNOWNED <variant> <id> <item>`, `S4-MULTI-OWNED <variant> <item>`, `S4-NO-CHOICE`, `S4-NO-MECHANISM`, `S4-BAD-MECHANISM`, `S4-OWNER`, `S4-DOC`.
- Never edit state.json, journal.log, 00-requirements.md, 06-verification.md, the formal-spec file, story-binding.md or anything under the registry's facts folder. Never edit a PRD, a ticket, tickets.toml or a plan.

## Finish

1. Run `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" check 4`.
2. Fix every reported code and run the check again until it passes (exit 0).
3. Stop at gate 2. Tell the architect to run
   `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" summary 2` (with the container, as
   above), read the cross-cutting properties it lists, and approve the gate if the boundaries are
   right. Then stop: step 5 cannot start until the gate is approved.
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
