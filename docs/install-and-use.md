# req2spec: install and use

This guide takes you from nothing installed to an approved formal specification for one epic. It
covers the common path on macOS. The [README](../README.md) has the full reference: what every
check does, how the gates are verified, and what the guard does and does not protect.

There are two roles:

- **You, the architect.** You answer the gap questions, read each gate summary, and sign the gates.
  Only you can approve a gate.
- **The agent (Claude Code).** It writes the documents and runs the checks. It cannot approve
  anything.

## 1. Install the tools

| Tool | Why | macOS install |
|---|---|---|
| Claude Code | runs the req2spec skills and the guard hook | see claude.com/claude-code |
| uv | runs the gatekeeper `req2spec.py` (Python 3.11+, deps fetched automatically) | `brew install uv` |
| Java 17+ | runs Alloy | `brew install openjdk@21` |
| Soufflé 2.5 | Datalog checks at steps 4 and 8 | `brew install souffle` |
| git 2.34+ | SSH-signed gate tags | ships with Xcode tools, or `brew install git` |
| OpenSSH 8.2+ | `ssh-keygen -Y sign/verify` | ships with macOS |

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

## 3. Set up your signing key (once, by hand)

Gates are approved with an SSH-signed git tag. Do this in your own terminal, not through the agent.

**Create a dedicated key with a passphrase:**

```sh
ssh-keygen -t ed25519 -C "req2spec gate signing" -f ~/.ssh/req2spec_signing
```

Do not add it to `ssh-agent` while an agent session is running. As long as it needs the
passphrase, nothing running as your user can sign with it.

**Pin it as the trust root (once per machine):**

```sh
ssh-keygen -lf ~/.ssh/req2spec_signing.pub      # copy the SHA256:... part
git config --global req2spec.trustedKey SHA256:...
```

**Turn on SSH signing in your global config:**

```sh
git config --global gpg.format ssh
git config --global user.signingkey ~/.ssh/req2spec_signing
```

This makes SSH the signing format for all your repositories. If you sign commits elsewhere with GPG,
set these two per repository you use for GPG instead. Never set `tag.gpgSign` or `commit.gpgSign`.

## 4. Prepare the project (once per repository)

The project must be a git repository with full history. Commit the list of people allowed to sign
gates, in a commit signed by the key you just pinned:

```sh
mkdir -p .req2spec
echo "architect $(cat ~/.ssh/req2spec_signing.pub)" > .req2spec/allowed_signers
git add .req2spec/allowed_signers
git commit -S -m "req2spec: allowed signers"
```

The name before the key (`architect`) is the principal that appears in approvals. Use plain ASCII
with no spaces. Do not add `valid-before` to the line. To add a colleague later, append their line
in a commit signed by a key already in the file.

For convenience, define a shell function for the gatekeeper. Replace the container with your epic
folder:

```sh
r2s() { uv run _bmad/req2spec/scripts/req2spec.py --container out/<initiative>/tickets/<epic> "$@"; }
```

Run it from the project root. Instead of `--container` you can export `REQ2SPEC_CONTAINER`.

## 5. Run req2spec on an epic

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

## 6. Approve a gate

At steps 3, 4 and 8 the agent stops and asks you to approve. In your own terminal:

**1. Read the summary.** It lists what changed since the last approval, new assumptions, each
irreversible property next to a plain-language paraphrase, and requirements that were not
formalized:

```sh
r2s summary 1
```

**2. Check that your signing settings come from your global config**, not the repository:

```sh
git config --show-origin --get-regexp '^(gpg|user\.signingkey|core\.hookspath|tag\.gpgsign)'
```

Every line should name your `~/.gitconfig`. A line from `.git/config` that you did not add is a
reason to stop.

**3. Sign.** Copy the `git -c gpg.format=ssh ... tag -s ...` line that `summary` printed at the
end, run it, and enter your passphrase.

**4. Approve:**

```sh
r2s approve 1      # prints: approved by architect
```

Then tell the agent to continue. Gates 2 and 3 work the same way with `summary 2` / `approve 2` and
`summary 3` / `approve 3`. After gate 3 the specification's frontmatter says `status: approved`.

If anything a gate covers changes later (a PRD edit, a property, a model file), that step and every
later one fall back to draft and the gate must be approved again. To redo a step deliberately, run
`r2s rollback <step>`.

## 7. Stories and trace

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
- `TR-STALE`: the specification is not approved, or something changed after a gate.

In CI or on another machine, `trace` needs your trusted key in that account's git config,
`ssh-keygen`, full history and the gate tags (`git fetch --tags`). Without them it reports
`cannot be verified here` instead of passing.

## 8. Try it first on the worked example

`examples/order-payment/` is a complete BMAD project with every file already written, so you can
walk the gates without an agent. Do the signing setup in section 3 first, then clone the repository
and fetch the Alloy jar into it:

```sh
git clone https://github.com/ivigasin/req2spec ~/req2spec
~/req2spec/scripts/fetch_alloy.sh               # writes ~/req2spec/vendor/alloy.jar
```

Then, in a scratch folder:

```sh
mkdir /tmp/order-payment && cd /tmp/order-payment && git init -q
cp -R ~/req2spec/examples/order-payment/. .
mkdir .req2spec && echo "architect $(cat ~/.ssh/req2spec_signing.pub)" > .req2spec/allowed_signers
git add -A && git commit -S -m "worked example"

export REQ2SPEC_ALLOY_JAR=~/req2spec/vendor/alloy.jar
r2s() { uv run ~/req2spec/plugins/req2spec/skills/bmod-req2spec/scripts/req2spec.py \
          --container out/initiative-shop/tickets/epic-order-payment "$@"; }

r2s init
r2s start 0 && r2s intake && r2s check 0
r2s start 1 && r2s check 1
r2s start 2 && r2s check 2
r2s start 3 && r2s check 3
r2s summary 1        # then run the `git -c ... tag -s` line it prints
r2s approve 1        # approved by architect
r2s start 4 && r2s check 4
r2s summary 2        # then the tag line it prints
r2s approve 2
r2s start 5 && r2s check 5
r2s start 6 && r2s check 6     # runs Alloy and Z3
r2s start 7 && r2s check 7
r2s start 8 && r2s assemble && r2s check 8
r2s summary 3        # then the tag line it prints
r2s approve 3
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
| `summary G` | what gate G covers, and the exact tag command to sign |
| `approve G` | verifies your signed tag and approves gate G |
| `trace [--json]` | checks that live stories carry every property |

## Troubleshooting

| Message | Cause and fix |
|---|---|
| `Trusted key: not set` in `summary` | `req2spec.trustedKey` is not in `~/.gitconfig` of your account. Set it with `git config --global`, and check that `GIT_CONFIG_GLOBAL` or `XDG_CONFIG_HOME` is not redirecting it. |
| `gate N not approved: ...` on `start` | sign and approve the gate, or approve it again if something changed since. |
| `cannot be verified here` | missing trusted key, `ssh-keygen`, full history or gate tags in this environment. Run `git fetch --tags`, or `git fetch --unshallow` in CI. |
| `req2spec: ...` refusal in Claude Code | the guard hook blocked the agent from approving, signing, or writing a file only the gatekeeper writes. This is intended. |
| Alloy or Soufflé not found | set `REQ2SPEC_ALLOY_JAR` / `REQ2SPEC_SOUFFLE`, or rerun `bmad setup req2spec`. |
