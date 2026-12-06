# req2spec — Design

**Status:** sections 1–16 approved by the customer on 2026-12-06. Where section 16 (BMAD plugin) contradicts an earlier section, section 16 wins. Items 9–10 of section 16.9 were added while planning and confirmed by the customer the same day.
**Source:** Russian design document "Проект: фреймворк «от требований к спецификации»"
(https://claude.ai/artifact/RLAVpn5hiApLyMtcphkpAY). This file is its English working copy.
Parts marked **[planning]** were fixed while writing the implementation plan and are
listed again in section 15 for the customer to confirm.

## 1. Purpose

req2spec takes free-text requirements from a non-technical PM and produces a
specification developers can work from without asking "what was meant".
Architecture decisions are derived from system properties, not from opinion:
every decision cites a property, every property cites a PM requirement or an
architect assumption. Gaps and contradictions in requirements are found before code.

## 2. Roles

| Role | Does | Does not |
|---|---|---|
| PM | hands over requirements as free text | take part after hand-over |
| Agent | runs the steps, drafts artifacts, questions the architect | approve gates, skip steps |
| Checkers | find contradictions and counterexamples in drafts | make decisions |
| Architect | answers gaps, chooses boundaries, approves gates | write drafts by hand |
| Developer | reads the final specification | read formulas or models |

## 3. Gates

The architect approves exactly three things; the agent does everything else.

| Gate | Approves | Stands after step |
|---|---|---|
| 1 | property registry and assumption list | 3 |
| 2 | module boundaries | 4 |
| 3 | final specification | 8 |

## 4. Assumption rule

When the requirements do not answer a question, the agent asks the architect.
The answer is recorded as a numbered assumption, stored separately from the PM's
words, and collected in its own section of the specification.

## 5. Goals, non-goals, failure signs

Goals:
- A developer works from the specification without returning to PM or architect about meaning.
- Every decision is traceable: requirement or assumption → property → module → check.
- Gaps and contradictions are found before code.
- Step order cannot be violated: skipping is refused by a program, not by agreement.

Non-goals for v1: technology choice, estimates, UI, performance; code generation;
existing systems without a registry; concurrent protocols (TLA+) and proofs (Lean) —
extension points are left in step 6.

Failure even if formally complete:
- the architect approves a gate without reading;
- the agent invents a property with no requirement or assumption behind it;
- the registry grows until nobody reads it;
- a developer cannot understand the specification without Alloy or formulas.

## 6. Constraints

- Input is free text; no mandatory format for the PM.
- Agent proposes, a program checks, the architect decides. Agent-written text reaches
  the specification only after a program check or human approval.
- The agent cannot approve a gate.
- All state is files in the repository, under version control.
- Step instructions are plain text so the framework does not depend on one agent.
- Language of step instructions and all output documents: **English**.
- Alloy checks within a bounded scope; the specification must name the scope of every check.
- The property registry is permanent: the first task creates it, each later task extends
  it and is checked against the existing properties.

## 7. Pipeline

Nine steps in strict order.

| # | Step | Agent does | Checked by | Output | Gate |
|---|---|---|---|---|---|
| 0 | Intake | numbers the PM's statements without changing words | script: no source text is lost | `00-requirements.md` | — |
| 1 | Glossary | lists events, commands, entities, actors, values, irreversible actions | script: every requirement is linked to a term | `01-glossary.md` | — |
| 2 | Gaps | walks the mandatory gap list, asks the architect one question at a time | script: every question answered or marked n/a | `02-assumptions.md` | — |
| 3 | Properties | writes each property in words and as a formula | coverage script; Z3 satisfiability of state invariants incl. existing registry | `registry/properties.yaml` | **1** |
| 4 | Footprint and boundaries | fills each property's footprint; proposes 2–3 boundary variants | Datalog computes cross-cutting properties per variant | `04-boundaries.md`, `boundaries.yaml` | **2** |
| 5 | State machines | builds a state machine per lifecycle entity and the Alloy 6 model | script: registry property ↔ same-named assertion | `05-automata.md`, `model/*.als` | — |
| 6 | Design verification | runs Alloy 6 and Z3, retells counterexamples as stories | the tools themselves | `06-verification.md` | — |
| 7 | Enforcement and rigor | assigns each property its enforcement mechanism and check level | script: no empty fields, minimum level respected | registry columns | — |
| 8 | Assembly | assembles the specification from files by template | traceability script | `specification.md` | **3** |

### Step 2 — mandatory gap list (per command in the glossary)

Keys: `repeat` (action repeated), `cancel` (cancelled at each stage), `concurrent`
(two actions at once), `failure` (failure midway), `bounds` (zero, maximum, negative),
`permission` (who may do it), `deadline` (time limit and what happens at expiry),
`irreversible` (which action cannot be undone).

Questions to the architect are stories: situation, what happened, "is that allowed?".
Example: "The customer pressed Pay twice and was charged twice. Is that allowed?"

### Step 4 — choosing boundaries

Rule: data bound by one invariant lives in one module and changes in one transaction.
For each variant the tool lists cross-cutting properties. The architect chooses a
variant and names a mechanism for every remaining cross-cutting property:
`shared_transaction`, `saga` (steps with compensation) or `reconciliation`.

### Step 6 — verification loop

1. Agent runs the check.
2. The tool returns a counterexample or reports none within scope.
3. Agent retells the counterexample as a story.
4. Architect decides: change a property, change a state machine, or accept as assumption.
5. Changing a property returns the pipeline to step 3; changing a state machine to step 5;
   a new assumption to step 2. **[planning]**
6. The loop ends on a clean run; scope and run count go to the log.

### Step 7 — rigor levels

| Level | Check |
|---|---|
| L1 | example-based test |
| L2 | property-based test |
| L3 | runtime observer over the event log |
| L4 | Alloy 6 model check |
| L5 | proof (not available in v1) |

Minimum: a property about an irreversible action gets at least L2 and L3 together;
irreversible plus concurrent also requires L4.
Enforcement mechanism, most reliable first: `type`, `storage_constraint`, `transition`,
`pre_action_check`, `journal_observer`, `reconciliation`.

## 8. Layout and document formats **[planning]**

```
registry/
  properties.yaml        all properties of the system, permanent
  declarations.smt2      shared SMT-LIB declarations for Z3 properties
  facts/                 generated Soufflé fact files, never edited by hand
tasks/<task>/
  input/source.md        PM text, never edited
  00-requirements.md
  01-glossary.md
  02-assumptions.md
  04-boundaries.md
  boundaries.yaml
  05-automata.md
  model/*.als
  model/negative/P_NNN.als
  06-verification.md     generated by `req2spec check 6`
  spec-parts/01-scope.md
  spec-parts/09-tasks.md
  specification.md       generated by `req2spec assemble`
  state.json
  journal.log
.req2spec/allowed_signers
```

Identifiers: requirements `R-001`, assumptions `A-001`, properties `P-001`, tasks in
the specification `T-01`. Numbers are zero-padded and never reused. `P-` ids are unique
across the whole registry.

### 8.1 `00-requirements.md`

```
# Requirements: <task>
- **R-001**: <verbatim text>
```

Rule: the whitespace-normalized concatenation of all requirement texts, in order,
equals the whitespace-normalized content of `input/source.md`. Nothing is dropped,
including headings and list markers.

### 8.2 `01-glossary.md`

Exactly these sections in this order: `## Events`, `## Commands`, `## Entities`,
`## Actors`, `## Values`, `## Irreversible actions`, `## Not domain statements`.

```
- **PayOrder** (R-002, R-003): definition
- **Order** [lifecycle] (R-001): definition      # entity with a lifecycle
- R-007: reason                                   # under "Not domain statements"
```

Rules: every term line cites at least one existing R-id; every R-id appears in a term
line or under "Not domain statements"; every term under "Irreversible actions" is also
a term under "Commands".

### 8.3 `02-assumptions.md`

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

Rules: one `## <Command>` section per glossary command, each with all eight keys; a
value is an existing A-id or `n/a — <reason>`; every A-id is defined exactly once under
`## Answers` with non-empty Q and A. Assumptions accepted in step 6 use the tag
`[verification/<P-id>]`.

### 8.4 `boundaries.yaml` and `04-boundaries.md`

```yaml
variants:
  - name: A
    modules:
      payments: [order.status, payment.amount]
      shipping: [shipment.status]
chosen: A
crosscutting_mechanisms:
  P-004: saga
```

A footprint item is `entity.field` or an event name. In every variant each footprint
item used by the task's properties belongs to exactly one module. A property is
cross-cutting in a variant when its footprint items belong to two or more modules.
`04-boundaries.md` has one `## Variant <name>` section per variant and a `## Decision`
section naming the chosen variant.

### 8.5 `05-automata.md`

One `## <Entity>` section per `[lifecycle]` entity, containing a table with the header
`| From | Command/Event | Guard | To |` (at least one row) and a `Forbidden:` list.

### 8.6 Models

Alloy: a property `P-00N` with `formal_lang: alloy` has, in exactly one `model/*.als`
file, `assert P_00N { … }` with a `check P_00N` command and a non-vacuity command
`run witness_P_00N` that must be satisfiable. No other `assert` is allowed. Default
scope is `for 4 but 10 steps`. `model/negative/P_00N.als` is a copy of the model with
the guard removed, where `check P_00N` must find a counterexample.

Z3: `formal` holds SMT-LIB 2 `(assert …)` forms of the invariant;
`violating_scenario_smt` holds assertions describing one state that is satisfiable on
its own and unsatisfiable together with the invariant. `registry/declarations.smt2`
is prepended to both.

### 8.7 `specification.md`

Headings, in order: `## 1. Task and scope`, `## 2. Glossary`, `## 3. Modules`,
`## 4. State machines`, `## 5. Properties by module`, `## 6. Cross-cutting properties`,
`## 7. Architect assumptions`, `## 8. Required checks`, `## 9. Tasks`,
`## Appendix A. Traceability`, `## Appendix B. Formal part`.

Sections 1 and 9 come from `spec-parts/`; everything else is generated. Task line
format in section 9: `- **T-01** <title> — closes: P-001, P-002; depends: T-00`.
The main text (sections 1–9) contains no formulas; they live in Appendix B.

## 9. Registry schema

`registry/properties.yaml`:

```yaml
properties:
  - id: P-001
    task: order-payment
    statement: An order is charged at most once.
    kind: invariant            # invariant | ordering | obligation
    formal: "..."
    formal_lang: alloy         # alloy | z3
    sources: [R-003, A-001]
    irreversible: true
    concurrent: true
    paraphrase: "..."          # required when irreversible; written in a fresh session
    violating_scenario: "..."  # story that breaks the property
    violating_scenario_smt: "" # z3 only
    footprint: [order.status, payment.amount]   # step 4
    owner_module: payments                       # step 4
    enforced_by: storage_constraint              # step 7
    levels: [L2, L3, L4]                         # step 7
    checks: ["L2: paying twice with one idempotency key charges once"]  # step 7
    status: draft              # draft | approved, set by the gatekeeper
non_properties:
  - {id: R-007, task: order-payment, reason: UI wish}
```

A property without a source is rejected. A requirement or assumption that yields no
property is listed under `non_properties` with a reason.

## 10. Gatekeeper

A script through which every transition between steps goes.

| Status | Set by | When |
|---|---|---|
| `not_started` | gatekeeper | task created |
| `draft` | gatekeeper | agent started the step |
| `verified` | the step's check | check passed |
| `approved` | a human only | architect passed the gate |

Rules:
1. A step may start only if the previous one is `verified`; if a gate stands after the
   previous step, it must be `approved`.
2. Only the check sets `verified`. The gatekeeper never trusts a stored status: before
   starting step N it re-runs the check of step N−1. **[planning]**
3. Only a human sets `approved`; the agent is technically unable to.
4. On check and approval the gatekeeper stores fingerprints of the step's outputs. If an
   output later changes, that step and all later ones drop to `draft` / `not_started`.
   Registry fingerprints cover only the fields a step owns, and only the task's own
   properties. **[planning]**
5. Going back from the step-6 loop is an explicit command and resets all later steps.
6. Every gatekeeper action is appended to the journal: who, when, step, fingerprints.

Commands: `init <task>`, `status`, `start <step>`, `check <step>`, `rollback <step>`,
`assemble`, `summary <gate>`, `approve <gate>` (human only).

Before each gate the gatekeeper prints a short summary: what changed since the last
approval, new assumptions, properties about irreversible actions (statement next to
paraphrase), cross-cutting properties.

## 11. Gate approval

The architect approves a gate with a signed git tag. The gatekeeper accepts it only if
the signature is from a key in the allowed-signers list. The agent has no private key,
so this does not depend on which agent is used.

1. `summary <gate>` prints the summary, the gate digest and the exact tag command.
2. The architect creates the signed tag; its name carries the gate and digest.
3. `approve <gate>` verifies the signature against `.req2spec/allowed_signers` and
   compares the digest with the current files.
4. On match the step becomes `approved`.

Conditions: the key requires a human action for every signature (passphrase or hardware
touch); the allowed-signers file is protected — a change to it is accepted only in a
commit signed by an already allowed key. SSH signing only. **[planning]**

Second layer, in the agent (first agent: **Claude Code**): deny rules for the approval
command and for creating signed tags, plus a `PreToolUse` hook rejecting such commands
and edits to `state.json`, `journal.log` and the allowed-signers file.

## 12. Measure of success on trial runs

On two or three real requirement texts: the framework found gaps the architect missed
on a normal read, and a developer who read the specification asked no more than three
questions about meaning.

## 13. Safeguards against AI errors

1. **Source required.** A property without an R-/A- id fails the step-3 check.
2. **Name parity.** Every registry property has a same-named assertion in the model;
   assertions absent from the registry are forbidden.
3. **Planted scenario.** For each property the agent supplies a scenario that violates
   it; a script confirms the checker catches it. A property nothing can violate is empty.
4. **Back-translation.** For a property about an irreversible action the agent, in a
   fresh session without the original statement, retells the formula in words; at gate 1
   the architect sees both side by side.
5. **Agent does not approve.**
6. **Scope is named.** "No counterexample" is always written together with the scope.

## 14. Checking tools

| Tool | Steps | Checks |
|---|---|---|
| Datalog (Soufflé) | 4, 8 | cross-cutting properties per boundary variant; traceability |
| Z3 | 3, 6 | satisfiability of state invariants; numeric properties |
| Alloy 6 | 5, 6 | state machines, ordering and obligation properties within scope |

At step 3 Z3 checks state invariants only; contradictions between ordering properties
surface at step 6.

## 15. Decisions and planning refinements

Author decisions (changeable without rebuilding the rest): Python for scripts; formal
notation in Alloy 6 syntax, numeric properties in Z3; registry in YAML with Datalog
facts generated from it; Soufflé as the Datalog engine; default Alloy scope of 4 objects
per entity and 10 steps; one instruction file per step; gate summary shows only changes
and risky items.

Refinements made during planning — **to be confirmed by the customer**:
1. Soufflé facts are generated as `.facts` files in `registry/facts/`, not one `facts.dl`.
2. Rule 2 is enforced by re-running the previous step's check, not by comparing the
   state file with the journal. The journal stays as an audit trail.
3. Registry fingerprints are per field group and per task (rule 4); otherwise filling
   step-4 and step-7 columns would invalidate gate 1.
4. English identifiers and file names: `R-`, `A-`, `P-`, `T-`.
5. Approval uses SSH signing only (git ≥ 2.34).
6. The planted scenario is a negative Alloy model or a violating SMT state.
7. The chosen boundary variant is recorded in `boundaries.yaml` before gate 2.
8. A new assumption accepted in step 6 returns the pipeline to step 2.
9. Sections 1 and 9 of the specification are written by the agent in `spec-parts/`;
   the rest is generated by `req2spec assemble`.

## 16. BMAD plugin

The customer asked for req2spec to be delivered as a plugin to BMAD, as a separate
module between the PRD and the architecture, without changing BMAD's stock skills.
Target: **BMAD v7.2** (module record `bmod.toml`, plugin channel). The legacy v6.12
line is not supported. Facts below were read from `bmad-code-org/BMAD-METHOD` at
commit `c978bf8` (v7.2.0, 2026-12-03) and `bmad-code-org/bmad-plugins`.

### 16.1 What BMAD already does, and what it does not

| Need | BMAD v7.2 | req2spec |
|---|---|---|
| Turn PM wishes into numbered requirements | John (`bmad-agent-pm`) writes `prd` / `prd-epic` with `INV-N`, `E0X-REQ-xx`, `CAP-N`, `OKR-N` | reads them, does not redo them |
| Shared vocabulary | `prd` section "Shared nouns and seams" | seeds the glossary from it |
| Requirement covered by a story | `tickets.py trace` (deterministic) | relies on it |
| Every invariant bound to a story | prose rule for the agent only; `trace` reports only dangling ids | deterministic check (16.6) |
| Contradictions, ordering, state machines | nothing | Z3, Alloy 6, Datalog (steps 3–6) |
| Gap questions per command | free-form coaching | mandatory gap list (step 2) |
| Human approval the agent cannot forge | none | signed tags (section 11) |

### 16.2 Position in the BMAD flow

```
John: prd / prd-epic  ->  req2spec (steps 0-8, gates 1-3)  ->  Winston: arch-spine / arch-epic
                                                           ->  Sofia: stories  ->  req2spec trace
```

- One req2spec task = one BMAD container (an `epic-*` folder, or an `initiative-*`
  folder that has no epics). The task slug is the container folder name.
- The `bmad` help agent learns the position from a `[[slots]]` entry
  (`module = "method"`) in the module's `help/routing.toml`. No stock file is edited.
- Winston is told to use the result by one appended principle in the team override
  `{project-root}/_bmad/custom/bmad-agent-architect.toml`, written by the
  `req2spec` skill only after the architect agrees: *read the container's
  `formal-spec-*` companion first; cite property ids in every `AD-n`; module
  boundaries in it are binding — to change them, ask the architect to reopen gate 2.*

### 16.3 Input (replaces step 0 "Intake" and section 8.1)

- Sources: the container's own file, its `prd-epic` run (if any), and every parent
  `prd` / `prd-program` up the tree. Paths and SHA-256 of each source are recorded in
  `00-requirements.md` frontmatter.
- `00-requirements.md` is generated by the command `req2spec intake`, never written by
  the agent. It lists every id declared in the sources' `Requirements` and `Invariants`
  sections, with its clause text verbatim: `- **E01-REQ-03**: <text>`. The same id with
  the same text in several files is one requirement; different text is a conflict and
  intake refuses.
- Check 0: the set of ids and their texts equals what the sources declare (same
  extraction rules as `tickets.py`: sections `Requirements`, `Invariants`; table rows
  and list items; fenced code skipped). Nothing added, nothing dropped.
- If a source file changes later, its hash no longer matches and step 0 becomes stale
  (gatekeeper rule 4). This is how a PRD edit reopens the pipeline.
- The PM no longer hands text to req2spec directly: PM -> John -> PRD -> req2spec.
  The assumption rule (section 4) is unchanged: gaps are answered by the architect.

### 16.4 Identifiers (replaces the `R-`, `P-`, `T-` rules of section 8)

- Requirement ids: BMAD ids verbatim (`INV-2`, `E01-REQ-03`, `REQ-03`). No `R-` ids.
- Property id = the BMAD id it formalizes, or `<BMAD id>.<n>` when one clause yields
  several properties (`E01-REQ-03.2`). BMAD resolves `X.n` to `X` itself. No `P-` ids.
  Alloy assertion name: id with `-` and `.` replaced by `_` (`E01_REQ_03_2`).
- Assumption ids stay `A-001` (local to the task).
- A property id is unique within its task. Several epics may each formalize the same
  inherited `INV-N` against their own model.
- Every property's base id must be declared in the sources. A property that comes only
  from an assumption has no upstream id yet: at step 3 the agent writes it to
  `upstream-changes.md` with the next free `INV-N` (above the highest in the tree) and an
  EARS clause, and check 3 fails until that id is declared. req2spec never edits a PRD or
  ticket file; a person applies the list through John or Sofia. The PRD edit makes step 0
  stale, so the pipeline restarts from intake. This happens before gate 1, so no gate is
  approved twice.
- No `T-` ids: tasks are BMAD stories.

### 16.5 Files (replaces the tree in section 8)

```
{output_folder}/req2spec-registry/        permanent, project-wide
  properties.yaml  declarations.smt2  facts/
<container>/formal-spec-<slug>/           one run folder per task
  formal-spec-<slug>.md                   the specification (was specification.md)
  00-requirements.md  01-glossary.md  02-assumptions.md
  04-boundaries.md  boundaries.yaml  05-automata.md
  model/*.als  model/negative/*.als  06-verification.md
  spec-parts/01-scope.md
  upstream-changes.md                     optional, step 3
  story-binding.md                        written by `req2spec trace`
  state.json  journal.log
.req2spec/allowed_signers
```

- `formal-spec-<slug>.md` carries BMAD frontmatter: `title`, `template: formal-spec`,
  `status: draft | approved`, `sources:` (the files of 16.3), `created`, `updated`.
  `status: approved` is written only by `req2spec approve 3`. The gate-3 digest and the
  step-8 fingerprint ignore the frontmatter keys `status` and `updated`, so writing them
  does not make the step stale.
- Registry field `task` holds the container folder name.
- Until Sofia lists the file in the container's `companions:`, BMAD's own
  `tickets.py status` reports it under `unadopted_runs`. That is the hand-over signal.
- Specification headings: as in 8.7 but **without `## 9. Tasks`**; section 9 becomes
  `## 9. Story binding`, a fixed sentence pointing to `story-binding.md`. The binding
  table is not in the specification: rewriting the specification after gate 3 would
  invalidate the gate. Only section 1 comes from `spec-parts/`.

### 16.6 Story trace (new command, outside the nine steps)

`req2spec trace <container>` runs after Sofia has sliced stories. It reads
`<container>/tickets/tickets.toml` and leaf story frontmatter and fails unless, for
every property of the task:
1. its base id is in `invariants` (for `INV-N`) or `covers` (for requirement ids) of
   at least one story that is not dropped;
2. every such story lists `formal-spec-<slug>.md` in `context:`;
3. the specification is `approved` and no step is stale.

Exit 0 clean, 1 findings (JSON list with codes `TR-UNBOUND`, `TR-NO-CONTEXT`,
`TR-STALE`). It writes the binding table to `story-binding.md`. It does not replace
`tickets.py trace`; both must be clean before a build starts.

### 16.7 Packaging

```
<repo>/
  .claude-plugin/marketplace.json
  plugins/req2spec/
    .claude-plugin/plugin.json
    hooks/hooks.json  hooks/req2spec_guard.py      (section 10, second layer)
    skills/
      bmod-req2spec/     SKILL.md (stub)  bmod.toml  help/routing.toml  help/*.md
                         scripts/req2spec.py  scripts/r2s/*.py  templates/
      req2spec/                    orchestrator: reads state, starts the next step
      req2spec-step-0-intake/ ... req2spec-step-8-assembly/
      req2spec-trace/
  tests/  examples/
```

- Module code `req2spec`; every skill name starts with it; the `bmad-` prefix is not
  used (reserved for official modules).
- `bmod-req2spec/bmod.toml`: `update_source = "plugin:req2spec"`; `skills` lists all
  members; `scripts` lists every file under `scripts/`; dependencies on BMAD
  core-tools and method >= 7.2.0; `[[bmod.config_questions]]` for `alloy_jar` and
  `souffle` paths; `[bmod.config_defaults]` for `registry_dir`.
- Each member skill has its own `bmod.toml` with `[skill]` (`bmod = "bmod-req2spec"`,
  `source = "plugin:req2spec"`) and `[skill.help]` (`phase = "plan"`,
  `after = ["bmad-agent-pm"]`).
- `bmad setup req2spec` copies the scripts to `{project-root}/_bmad/req2spec/scripts/`.
  Skills call `uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py" ...`.
  Python dependencies are declared inline (PEP 723), as BMAD's own scripts do.
- The module must pass BMAD's `validate_manifests.py`.
- Install: `/plugin marketplace add <owner>/<repo>`, `/plugin install req2spec@<name>`,
  then ask the BMad Agent to run `bmad setup req2spec`.

### 16.8 Not in v1

- BMAD v6.12. Distribution through the Skills CLI (`npx skills add`) — needs a second
  build with a `github:` update source.
- Checking Winston's architecture document against the model.
- Tracker stores (Jira, Linear): `req2spec trace` reads the repo store only.
- Plugin manifests for Codex, Cursor, Copilot. Skills are plain text and portable;
  only the Claude Code hook is tool-specific.

### 16.9 Author decisions in this section (confirmed 2026-12-06)

1. Target is BMAD v7.2 only.
2. Property ids reuse BMAD ids with an optional `.n` suffix.
3. req2spec never edits PRD or ticket files; it emits `upstream-changes.md` at step 3,
   and missing ids are resolved before gate 1.
4. One task per container; run folder name `formal-spec-<slug>`.
5. The registry lives in `{output_folder}/req2spec-registry/`.
6. `req2spec trace` parses `tickets.toml` directly (coupled to the v7.2 ticket format).
7. Winston is steered by one principle in the team override file, added with consent.
8. Plugin channel only; Claude Code only.
9. A property id is unique within its task, not across the registry.
10. `00-requirements.md` is generated by a command; the binding table lives in
    `story-binding.md`, outside the specification.
