# req2spec: install and use

This guide takes you from nothing installed to an approved formal specification for one epic. It
covers the common path on macOS. The [README](../README.md) has the full reference: what every
check does, how an approval is kept, and what the guard does and does not protect.

There are two roles:

- **You, the architect.** You answer the gap questions, read each gate summary, and
  approve each gate in the chat.
- **The agent (Claude Code).** It writes the documents and runs the checks. It records an
  approval only after you give it (nothing technical enforces this; see the README).

## 1. Install the tools

| Tool | Why | macOS install |
|---|---|---|
| Claude Code | runs the req2spec skills and the guard hook | see claude.com/claude-code |
| uv | runs the gatekeeper `req2spec.py` (Python 3.11+, deps fetched automatically) | `brew install uv` |
| Java 17+ | runs Alloy | `brew install openjdk@21` |
| Soufflé 2.5 | Datalog checks at steps 4 and 8 | `brew install souffle` |

`openjdk@21` is keg-only: follow the `brew info openjdk@21` hint to put `java` on your `PATH`,
then check with `java -version`.

## 2. Install BMAD and req2spec in Claude Code

req2spec is a module for BMAD v7.2, so BMAD comes first. In Claude Code, inside your project:

```
/plugin marketplace add bmad-code-org/bmad-plugins
/plugin install bmad-core-tools@bmad
/plugin install bmad-method@bmad
```

Set BMAD up in the project if it has no `_bmad/` folder yet: type `/bmad setup`.

Then add req2spec from GitHub (a path to a local clone works too):

```
/plugin marketplace add ivigasin/req2spec
/plugin install req2spec@req2spec
```

Restart Claude Code so the plugin's skills and guard hook load, then ask the BMad agent:

> run `bmad setup req2spec`

It copies the gatekeeper to `_bmad/req2spec/scripts/` and asks two questions: where the Alloy jar
is, and which Soufflé to run. Accepting both defaults is fine if you then put the jar where the
default expects it:

```sh
mkdir -p _bmad/req2spec/vendor
curl -fsSL -o _bmad/req2spec/vendor/alloy.jar \
  https://github.com/AlloyTools/org.alloytools.alloy/releases/download/v6.2.0/org.alloytools.alloy.dist.jar
shasum -a 256 _bmad/req2spec/vendor/alloy.jar
# expect 6b8c1cb5bc93bedfc7c61435c4e1ab6e688a242dc702a394628d9a9801edb78d
```

The environment variables `REQ2SPEC_ALLOY_JAR` and `REQ2SPEC_SOUFFLE` override both answers.

## 3. Run req2spec on an epic

The project must be a git repository. For convenience, define a shell function for the gatekeeper.
Replace the container with your epic folder:

```sh
r2s() { uv run _bmad/req2spec/scripts/req2spec.py --container out/<initiative>/tickets/<epic> "$@"; }
```

Run it from the project root. Instead of `--container` you can export `REQ2SPEC_CONTAINER`.

Start when John's PRD (and the epic PRD, if there is one) is settled. In Claude Code, say:

> req2spec for epic-order-payment

The `req2spec` skill finds the epic folder, runs `init` the first time, offers to add one principle
to Winston's architect override, and loads the next step. It moves through nine steps:

| Step | What happens | Your part |
|---|---|---|
| 0 Intake | requirements copied from the PRD tree | none |
| 1 Glossary | commands, entities and states named | review |
| 2 Gaps | eight questions per command: repeat, cancel, concurrent, failure, bounds, permission, deadline, irreversible | **answer each question**; the agent records your words |
| 3 Properties | each requirement as a checked formula (Z3) | **gate 1** |
| 4 Boundaries | module variants compared by a Datalog check | choose a variant; **gate 2** |
| 5 State machines | Alloy model, one negative model per property | review |
| 6 Verification | Alloy and Z3 run; results logged | none |
| 7 Enforcement | how strictly each property is checked in code | review |
| 8 Assembly | the formal specification is assembled | **gate 3** |

Between steps, say "next req2spec step". You can ask where things stand at any time, or run:

```sh
r2s status
```

## 4. Approve a gate

At steps 3, 4 and 8 the agent shows you the gate summary: what changed since the last approval,
new assumptions, each irreversible property next to a plain-language paraphrase, and requirements
that were not formalized. Then it asks "Approve gate N?". Answer "Approve", or say what to change:
the agent makes the change, runs the checks, and asks again.

When you approve, the agent records it (`approve N --said '<your reply>'`; the agent single-quotes your words and writes each `'` as `'\''`). Gates 1, 2 and 3 work
the same way. After gate 3 the specification's frontmatter says `status: final`.

The approval holds until a file it covered changes (a PRD edit, a property, a model file). Then that
step and every later one fall back to draft and the gate is asked again. To reopen a step on
purpose, run `r2s rollback <step>`.

## 5. Stories and trace

After gate 3, Sofia (`bmad-agent-po`) slices the stories. She lists the specification in the epic's
`companions:` and in each story's `context:`. Then check that every property is carried by a live
story:

```sh
r2s trace                                  # trace clean: N properties, M stories
uv run _bmad/method/scripts/tickets.py --project-root . trace out/<initiative>/tickets/<epic>
```

The first is req2spec's trace. The second is BMAD's own, which must also be clean. Typical
failures:

- `TR-UNBOUND <id>`: no live story covers the property.
- `TR-NO-CONTEXT`: a story covers a property but does not list the specification.
- `TR-STALE`: step 8 is not approved, a gate's approval no longer matches the files, or something
  changed after a gate.

`trace` needs no keys or tags, so it works in CI and on a teammate's machine, provided `state.json`
and the `.gate-*.snapshot.json` files are committed.

## 6. Try it first on the worked example

`examples/order-payment/` is a complete BMAD project with every file already written, so you can
walk the gates without an agent. Clone the repository and fetch the Alloy jar into it:

```sh
git clone https://github.com/ivigasin/req2spec ~/req2spec
~/req2spec/scripts/fetch_alloy.sh               # writes ~/req2spec/vendor/alloy.jar
```

Then, in a scratch folder:

```sh
mkdir /tmp/order-payment && cd /tmp/order-payment && git init -q
cp -R ~/req2spec/examples/order-payment/. .
git add -A && git commit -m "worked example"

export REQ2SPEC_ALLOY_JAR=~/req2spec/vendor/alloy.jar
r2s() { uv run ~/req2spec/plugins/req2spec/skills/bmod-req2spec/scripts/req2spec.py \
          --container out/initiative-shop/tickets/epic-order-payment "$@"; }

r2s init
r2s start 0 && r2s intake && r2s check 0
r2s start 1 && r2s check 1
r2s start 2 && r2s check 2
r2s start 3 && r2s check 3
r2s summary 1        # read it
r2s approve 1 --said Approve      # approved gate 1 (digest ...)
r2s start 4 && r2s check 4
r2s summary 2
r2s approve 2 --said Approve
r2s start 5 && r2s check 5
r2s start 6 && r2s check 6     # runs Alloy and Z3
r2s start 7 && r2s check 7
r2s start 8 && r2s assemble && r2s check 8
r2s summary 3
r2s approve 3 --said Approve
r2s trace            # trace clean: 5 properties, 2 stories
```

The result is
`out/initiative-shop/tickets/epic-order-payment/formal-spec-order-payment/formal-spec-order-payment.md`.
To see the pipeline react, add a requirement to the epic PRD and run `r2s status`.

## Gatekeeper commands

| Command | What it does |
|---|---|
| `init` | creates the task's folder and state |
| `status` | lists each step and its state (not_started, draft, verified, approved) |
| `start N` | opens step N; refused if an earlier step or gate is not done |
| `check N` | runs step N's checks; passes or lists findings |
| `rollback N` | reopens step N as draft; every later step goes back to not started |
| `intake` | step 0: writes `00-requirements.md` from the PRD tree |
| `assemble` | step 8: writes the specification |
| `summary G` | what gate G covers; the agent presents it and asks you to approve |
| `approve G --said "<reply>"` | records your approval of gate G: digest, your git `user.name`, time and your words |
| `trace [--json]` | checks that live stories carry every property |

## Troubleshooting

| Message | Cause and fix |
|---|---|
| `gate N not approved: ...` on `start` or `trace` | `step <n> is <status>`: that step is not finished yet, so finish it. `no approval record`: gate N has no approval on file (never approved, or the `.gate-N.snapshot.json` file is missing or not committed). The next command steps the gate back to `verified`, so show `summary`, ask, and approve it again. `files changed since approval`: a file the gate covered changed, so check the step again and approve it again. |
| `req2spec: ...` refusal in Claude Code | the guard hook blocked the agent from writing a file only the gatekeeper writes, or from switching itself off. This is intended. |
| Alloy or Soufflé not found | set `REQ2SPEC_ALLOY_JAR` / `REQ2SPEC_SOUFFLE`, or rerun `bmad setup req2spec`. |
