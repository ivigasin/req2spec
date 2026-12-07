# req2spec

req2spec is a [BMAD](https://github.com/bmad-code-org/BMAD-METHOD) v7.2 module, shipped as a
Claude Code plugin. It takes a settled PRD and turns it into a checked formal specification
before anyone designs the architecture or slices stories.

BMAD already numbers requirements (`INV-N`, `E01-REQ-xx`, `CAP-N`) and traces them to stories.
It does not look for contradictions, missing cases, ordering bugs or module boundaries that split
an invariant, and it does not check the specification itself. req2spec adds:

- a **gap list**: eight questions per command (repeat, cancel, concurrent, failure, bounds,
  permission, deadline, irreversible), answered by the architect, never by the agent;
- **properties** in words and as formulas, checked by **Z3** (state invariants and numbers) and
  **Alloy 6** (ordering and obligations over transitions), each with a witness run and a negative
  model, so a property that can never fail is caught;
- **module boundaries** compared by a **Datalog** (Soufflé) check that lists the properties each
  variant splits across modules;
- **rigor levels** (example test, property-based test, runtime observer, model check) with a
  minimum for irreversible and concurrent actions;
- **three architect gates**, approved in the chat as in BMAD; an approval is tied to the files it
  covered and goes stale when any of them changes;
- a **story trace** that fails unless every property is carried by a live story that lists the
  specification in its context.

As in BMAD, an approval is the architect's answer recorded by the agent: nothing technical stops an
agent from running `approve` by itself. What req2spec guarantees is that the gap answers are the
architect's, every check is run by the gatekeeper, and an approval no longer counts once the files
it covered change.

A program, the gatekeeper (`req2spec.py`), runs every check and refuses any step out of order. The
agent writes the documents; the gatekeeper and the architect decide whether they pass.

New here? [docs/install-and-use.md](docs/install-and-use.md) walks through installing req2spec and
taking one epic through all three gates. The rest of this README is the reference.

## Where it sits in the BMAD flow

```
John: prd / prd-epic  ->  req2spec (steps 0-8, gates 1-3)  ->  Winston: arch-spine / arch-epic
                                                           ->  Sofia: stories  ->  req2spec trace
```

One req2spec task is one BMAD container: an `epic-*` folder, or an `initiative-*` folder that has
no epics. Its files live in `<container>/formal-spec-<slug>/`; the property registry is shared by
the whole project in `{output_folder}/req2spec-registry/`. req2spec never edits a PRD, a ticket or
`tickets.toml`. With the architect's consent it adds one principle to Winston's team override
(`_bmad/custom/bmad-agent-architect.toml`) so that the architecture cites property ids and keeps
the chosen module boundaries.

| # | Step | The agent writes | The gatekeeper checks | Gate |
|---|---|---|---|---|
| 0 | Intake | nothing: `intake` generates `00-requirements.md` | ids and texts equal the PRD tree; source hashes recorded | |
| 1 | Glossary | `01-glossary.md` | every requirement linked to a term | |
| 2 | Gaps | `02-assumptions.md`, the architect's answers | every gap question answered or n/a | |
| 3 | Properties | registry `properties.yaml` | every requirement and answer covered; Z3 satisfiability; violating scenarios | **1** |
| 4 | Boundaries | `boundaries.yaml`, `04-boundaries.md`, footprints | Datalog: cross-cutting properties per variant, a mechanism for each | **2** |
| 5 | State machines | `05-automata.md`, `model/*.als`, negative models | one assertion, check, witness and negative model per Alloy property | |
| 6 | Verification | nothing: the check writes `06-verification.md` | Alloy 6 and Z3 runs | |
| 7 | Enforcement | registry `enforced_by`, `levels`, `checks` | minimum levels, one described check per level | |
| 8 | Assembly | `spec-parts/01-scope.md`; `assemble` writes the spec | the spec is current, complete and traced (Datalog) | **3** |

A changed file, a PRD edit included, drops that step and every later one back to draft, and a
gate approved on old content no longer counts.

## Prerequisites

| Tool | Version | Used for |
|---|---|---|
| Claude Code | with plugin support (tested with 2.1.337) | runs the skills and the guard hook |
| BMAD core-tools and method | 7.2.0 or later, as plugins (`bmad-code-org/bmad-plugins`) | the PRD tree, tickets, `bmad setup` |
| uv | any recent (tested with 0.13) | runs `req2spec.py`; Python deps (PyYAML, z3-solver) are declared inline |
| Java | 17 or later (tested with 21) | runs Alloy |
| Alloy 6 jar | 6.2.0 (`org.alloytools.alloy.dist.jar`) | steps 5-6 |
| Soufflé | 2.5 | steps 4 and 8 |
| git | any recent | the repository; your `user.name` is recorded with each approval |

## Install

BMAD core-tools and method come first, from BMAD's plugin marketplace:

```
/plugin marketplace add bmad-code-org/bmad-plugins
/plugin install bmad-core-tools@bmad
/plugin install bmad-method@bmad
```

Then set up BMAD in the project: in Claude Code, ask the BMad Agent (the `bmad` skill) to run
`bmad setup`, or type `/bmad setup`. This creates `_bmad/config.toml` and BMAD's helper scripts,
`_bmad/method/scripts/tickets.py` among them, which the story trace uses. Skip it if the project
already has `_bmad/`.

Then req2spec:

1. `/plugin marketplace add ivigasin/req2spec` (or the path to a local clone)
2. `/plugin install req2spec@req2spec`
3. Ask the BMad Agent: "run `bmad setup req2spec`". It copies the scripts to
   `{project-root}/_bmad/req2spec/scripts/` and asks two questions: where the Alloy jar is, and
   which Soufflé to run.

The default Alloy location is `{project-root}/_bmad/req2spec/vendor/alloy.jar`. To put it there:

```sh
mkdir -p _bmad/req2spec/vendor
curl -fsSL -o _bmad/req2spec/vendor/alloy.jar \
  https://github.com/AlloyTools/org.alloytools.alloy/releases/download/v6.2.0/org.alloytools.alloy.dist.jar
shasum -a 256 _bmad/req2spec/vendor/alloy.jar   # 6b8c1cb5bc93bedfc7c61435c4e1ab6e688a242dc702a394628d9a9801edb78d
```

The environment variables `REQ2SPEC_ALLOY_JAR` and `REQ2SPEC_SOUFFLE` override both answers.

## Running a task

When John's PRD or epic PRD is settled, ask Claude Code for "req2spec" (or "next req2spec step")
and name the epic. The `req2spec` skill finds the container, runs `init` the first time, offers to
add the principle to Winston's override, reads `status`, and loads the skill of the next step. Each
step skill runs `start`, writes its files, and runs `check` until it passes. In step 2 the agent asks
you the gap questions one at a time; your answers are recorded in your words. At steps 3, 4 and 8
the agent shows the gate summary and asks you to approve.

## Approving a gate

At steps 3, 4 and 8 the agent runs `summary N` and presents it, then asks "Approve gate N?". You
answer in the chat. `summary` prints what changed since the last approval, the sources, new
assumptions, each irreversible property next to a paraphrase written by a fresh subagent that saw
only the formula, the requirements that were not formalized (with the reason for each), the
cross-cutting properties (gates 2 and 3), and the digest of everything the gate covers. "Changed
since last approval" lists the changed properties and, from the previous approval of the same gate,
each step whose outputs changed (boundaries, automata, model files...). It ends with
`To approve, answer "Approve" when the agent asks.`

Any other answer is a change request: the agent makes the change, runs `check`, and asks again.
When you approve, the agent runs:

```sh
uv run _bmad/req2spec/scripts/req2spec.py --container out/initiative-shop/tickets/epic-order-payment approve 1 --said '<your reply>'
```

The agent wraps your reply in single quotes and writes each `'` in it as `'\''`, so quotes, `$` and
backticks reach the journal as you typed them.

It prints `approved gate 1 (digest <12 hex>)` and writes the digest, your git `user.name` (or
`architect` if none is set), the time and your words to `journal.log`.

An approval counts while the files it covered still match the digest saved in
`.gate-N.snapshot.json`; `start`, `trace` and the status sync check this each time. A refusal reads
`gate N not approved: <why>`, where why is `step <n> is <status>`, `no approval record` or
`files changed since approval`. A changed file drops that step and every later one back to draft.
The registry's property statuses (`draft` or `final`) follow gate 1, and the specification's
frontmatter (`status: final`) follows gate 3. If state.json says a gate step is `approved` but the
approval record is missing or does not match, the next command steps it back to `verified` and
journals an `invalidate` entry; run `summary`, ask and `approve` again. To reopen a step on purpose, run `rollback <step>`.

Projects that still have `.req2spec/allowed_signers` or `req2spec/...` gate tags from the signed
version: both are ignored.

Every gatekeeper action goes to `journal.log`, including invalidations found on refresh
(`"actor": "gatekeeper", "action": "invalidate"`, with the steps, the reason and the new
fingerprint) and refused approvals (`"action": "approve-refused"`, with the error).

## Walk-through: the worked example

`examples/order-payment/` is a complete BMAD project root for one epic: a shop initiative PRD with
three invariants, an epic PRD with six EARS requirements, the epic's tickets (two live stories and
one dropped), and every file an agent following the req2spec skills writes for it:

- a glossary with two commands (`PayOrder`, `CancelOrder`) and one lifecycle entity (`Order`);
- eleven architect answers to the gap list;
- five properties: `INV-1` (charge once; irreversible and concurrent, so it carries L2, L3 and L4),
  `INV-2` (never more than the order total; a Z3 property over integers), `E01-REQ-03.1` and
  `E01-REQ-03.2` (two properties from one clause), and `E01-REQ-04` (cross-cutting in the chosen
  variant, handled by a saga);
- two boundary variants, the Alloy model with four negative models, and the scope part.

It ships without `state.json`, so you can walk it through every gate yourself. In a scratch folder,
with a clone of this repository in `~/req2spec`:

```sh
git clone https://github.com/ivigasin/req2spec ~/req2spec
~/req2spec/scripts/fetch_alloy.sh                    # writes ~/req2spec/vendor/alloy.jar

mkdir order-payment && cd order-payment && git init -q
cp -R ~/req2spec/examples/order-payment/. .
git add -A && git commit -m "worked example"

export REQ2SPEC_ALLOY_JAR=~/req2spec/vendor/alloy.jar  # the example has no installed copy
# a shell function works in bash and zsh alike
r2s() { uv run ~/req2spec/plugins/req2spec/skills/bmod-req2spec/scripts/req2spec.py --container out/initiative-shop/tickets/epic-order-payment "$@"; }
```

Then the steps. In a real task the agent writes each step's files between `start` and `check`; in
the example they are already there.

```sh
r2s init
r2s start 0 && r2s intake && r2s check 0     # 10 requirements from 4 sources
r2s start 1 && r2s check 1
r2s start 2 && r2s check 2
r2s start 3 && r2s check 3
r2s start 4                                 # refused: gate 1 not approved
r2s summary 1                               # read it
r2s approve 1 --said Approve                # approved gate 1 (digest ...)
r2s start 4 && r2s check 4                   # variant A: cross-cutting E01-REQ-04 / variant B: none
r2s summary 2
r2s approve 2 --said Approve
r2s start 5 && r2s check 5
r2s start 6 && r2s check 6                   # runs Alloy and Z3, writes 06-verification.md
r2s start 7 && r2s check 7
r2s start 8 && r2s assemble && r2s check 8
r2s summary 3
r2s approve 3 --said Approve                # the spec's frontmatter becomes status: final
r2s status
```

Read the result in
`out/initiative-shop/tickets/epic-order-payment/formal-spec-order-payment/formal-spec-order-payment.md`.
To see the pipeline react, append a requirement to the epic PRD and run `r2s status`: step 0 is back
in draft and every later step is `not_started`.

`tests/test_e2e.py` runs these steps with the real tools in a throwaway repository.

## Story trace

After gate 3, Sofia (`bmad-agent-po`) lists the specification in the container's `companions:` and
in each story's `context:`, and slices the stories. Then:

```sh
r2s trace                   # trace clean: 5 properties, 2 stories
uv run _bmad/method/scripts/tickets.py --project-root . trace out/initiative-shop/tickets/epic-order-payment
```

The second command is BMAD's own trace, installed by `bmad setup`. The example folder has no
`_bmad/method/`; there, run `tickets.py` from a BMAD-METHOD checkout
(`skills/method/bmod-method/scripts/tickets.py`) with `--project-root` pointing at the example.

req2spec's `trace` reads `tickets.toml` and the story files the way BMAD's `tickets.py` does. It
fails with `TR-UNBOUND <id>` when no live story covers a property, `TR-NO-CONTEXT` when a binding
story does not list the specification, and `TR-STALE` when step 8 is not approved, a
gate's approval no longer matches the files (`gate N not approved: <why>`), or a step went stale.
`trace` needs no keys or tags, so it works in CI and for teammates, provided `state.json` and the
`.gate-*.snapshot.json` files are committed. It writes the binding table to
`story-binding.md`. BMAD's own `trace` must be clean too; until the specification is a companion, BMAD's `status` lists it under
`unadopted_runs`.

## What the guard protects, and what it does not

The plugin installs a Claude Code `PreToolUse` hook (`plugins/req2spec/hooks/req2spec_guard.py`)
on `Bash`, `Edit`, `Write`, `MultiEdit` and `NotebookEdit`. It refuses, with a `req2spec:` reason:

- writing the gatekeeper's files by hand: `state.json`, `journal.log`, `00-requirements.md`,
  `06-verification.md`, `story-binding.md`, `.gate-*.snapshot.json`, the specification file and the
  registry's `facts/`;
- switching itself off (plugin files, hook settings, `disableAllHooks`).

It does not block `approve`, signing or git commands. Its one job is to keep the agent from
hand-editing what only the gatekeeper writes, so that an approval can only come from `approve`.

The guard is a **speed bump** for a cooperative agent that makes a mistake. It is not a sandbox.
An agent running as the same OS user can in principle get around it: through another interpreter
or a script saved under an innocent name, the environment Claude Code was launched with, or a tool
outside the hook's matcher (an MCP filesystem server, for example). `docs/tool-notes.md` lists
these residual risks and the known false positives; its signing and trust-root sections are
historical.

## Limits of v1

- BMAD v7.2 only; the v6.12 line is not supported.
- Claude Code plugin channel only. The skills are plain text and portable, but there are no plugin
  manifests for Codex, Cursor or Copilot, and no Skills CLI (`npx skills add`) build.
- Winston's architecture document is not checked against the model.
- `trace` reads the repository ticket store only, not Jira or Linear.
- Rigor level L5 (proof) is not available; TLA+ and Lean are not supported.
- Alloy results hold within the scope (`for 4 but 10 steps` by default); the log always states it.
- Onboarding an existing system without a registry is not covered.
- Approval is not unforgeable (see the opening section).

## Development

```sh
uv run pytest                    # everything; tests marked `tool` need Java, Alloy, Soufflé
uv run pytest -m "not tool"      # the quick loop
scripts/fetch_alloy.sh           # downloads the Alloy jar into vendor/alloy.jar for the tests
```

The design is in `docs/superpowers/specs/2026-12-06-req2spec-design.md`; tool versions, BMAD
cross-checks and the guard's details are in `docs/tool-notes.md`.

## License

MIT, see `LICENSE`.
