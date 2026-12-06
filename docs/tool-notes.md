# Tool notes

## Alloy

- Version: Alloy 6.2.0 (`Bundle-Version: 6.2.0.202501090817`), jar `org.alloytools.alloy.dist.jar` from the AlloyTools GitHub release `v6.2.0`, fetched by `scripts/fetch_alloy.sh` into `vendor/alloy.jar` (SHA-256 `6b8c1cb5bc93bedfc7c61435c4e1ab6e688a242dc702a394628d9a9801edb78d`). Needs Java 17+ (tested with Java 21).
- The jar has a built-in headless `exec` subcommand, so no custom Java runner is needed. It runs the commands and writes `receipt.json` into the output directory.
- Exact command line used by `r2s.tools.alloy.run_alloy` (run in a temp dir that is deleted afterwards):

  ```
  java -jar alloy.jar exec -q -f -c '*' -o <tmp>/out <model.als>
  ```

  `-c '*'` runs every command; `-f` recreates the output dir; `-q` suppresses progress. Exit code is non-zero on a syntax or type error (message on stderr).
- Parsing: `receipt.json` -> `commands` is an object in file order. Each entry has `type` (`check`|`run`), `source` (the command text as written, from which the scope is cut) and, only when the solver found an instance, a non-empty `solution` array. So `satisfiable = bool(solution)`: for `check`, SAT means a counterexample exists; for `run`, an instance exists. Anonymous commands are named `run$N`.
- Fixture note: the brief's `pred witness { some next }` is rejected by Alloy 6.2.0 ("This name is ambiguous": `integer/next` vs the field `next`), so the fixtures use `some this/next`.

Raw `receipt.json` (trimmed to the `commands` object; `sigs`/`solver` metadata omitted) for `tests/fixtures/alloy/clean.als`:

```json
{"commands":{"NoSelfLoop":{"bitwidth":4,"expects":-1,"name":"NoSelfLoop","overall":4,"source":"check NoSelfLoop for 4","type":"check"},"witness":{"bitwidth":4,"expects":-1,"name":"witness","overall":4,"solution":[{"duration":5,"incremental":true,"instances":[{"values":{"0":{},"1":{},"2":{},"3":{}}}]}],"source":"run witness for 4","type":"run"}}}
```

and for `tests/fixtures/alloy/broken.als` (counterexample found, `solution` present):

```json
{"commands":{"NoSelfLoop":{"bitwidth":4,"expects":-1,"name":"NoSelfLoop","overall":4,"solution":[{"duration":24,"incremental":true,"instances":[{"skolems":{"$NoSelfLoop_n":{"arity":1,"data":[["Node$0"]]}},"values":{"0":{},"1":{},"2":{},"3":{},"Node$3":{"next":[]}}}]}],"source":"check NoSelfLoop for 4","type":"check"}}}
```

## Soufflé

- Version 2.5 (`/opt/homebrew/bin/souffle`).
- Command line used by `run_souffle`: `souffle -F <facts_dir> -D <tmp> <program.dl>`; each `.output` relation lands in `<tmp>/<relation>.csv`, tab-separated, one row per line.

## Tool locations

Env `REQ2SPEC_ALLOY_JAR` / `REQ2SPEC_SOUFFLE` win. Without the env var the wrapper uses `{project-root}/_bmad/req2spec/vendor/alloy.jar` (derived from the installed script location) and `souffle` on PATH. BMAD-config lookup (`modules.req2spec.*`) is added by the paths module in a later task. `tests/conftest.py` sets both env vars to the dev copies when unset.

## BMAD sources (step 0)

BMAD v7.2.0, clone at `vendor/bmad-method`, commit `c978bf8` (`chore(release): v7.2.0`).

### Where the fixture formats come from

`tests/fixtures/shop/` follows these BMAD files:

- `out/initiative-shop/initiative-shop.md`: `skills/method/bmad-agent-po/assets/initiative-template.md`.
- `out/initiative-shop/prd-shop/prd-shop.md`: `skills/method/bmod-method/doc-templates/template-prd.md` (`template: prd`).
- `out/initiative-shop/tickets/tickets.toml`: the `[[epic]]` table of `skills/method/bmad-agent-po/assets/tickets-template.toml`.
- `out/initiative-shop/tickets/epic-order-payment/epic-order-payment.md`: `skills/method/bmad-agent-po/assets/epic-template.md`.
- `.../prd-epic-order-payment/prd-epic-order-payment.md`: `skills/method/bmod-method/doc-templates/template-prd-epic.md` (`template: prd-epic`).
- Folder layout (container file at the top, breakdown in `tickets/`): `tools/ticket-tree-rules.md`.

`formal-spec-order-payment/00-requirements.md` is generated: it is the output of
`documents.render_requirements` on the fixture, committed as is. Regenerate it whenever a
source file of the fixture changes (`test_committed_requirements_match_render` fails until then).

### What is copied from `tickets.py`

`r2s/bmad_ids.py` copies these from `skills/method/bmod-method/scripts/tickets.py` at v7.2.0:

- `DECLARED_ID_RE` (lines 87-89), as `ID_RE`.
- `COMMENT_RE` (83).
- `FENCE_OPEN_RE` and `FENCE_CLOSE_RE` (84-85).
- `LEGACY_CONSTRAINT_RE` (90).
- `TABLE_SEP_RE` (95).

It mirrors `section_lines`, `_strip_fenced_lines`, `_match_declared_id` (2088-2096) and
`_section_declared_items` line by line. It also mirrors `body_of` (143-148) together with
`frontmatter.py` `split` (lines 12, 15-24):

- The body is the text after the closing `---` fence; the YAML is not parsed.
- With no frontmatter, or one that is never closed, the whole text is the body.
- So a container file with broken YAML still declares its items, as in BMAD.

Files are read as `utf-8-sig`, like tickets.py `read_text` (line 189). A run file whose
frontmatter is not valid YAML has no `template`, so it is not a source.

### Section set (customer decision, fix round 1)

`SOURCE_SECTIONS = ("Requirements", "Capabilities", "Capabilities Matrix", "Invariants",
"Constraints")`. That is tickets.py `SPEC_SECTIONS` (line 86, read by `declared_spec_items`)
plus the two sections of `_container_invariants` (lines 2167-2170).

Both places use the same function, `_section_declared_items`. The only difference is
`allow_constraint=True` for Invariants and Constraints: there a legacy `C<n>` id
(`LEGACY_CONSTRAINT_RE`) also counts. req2spec does the same (`CONSTRAINT_SECTIONS`). Tables in
Capabilities sections use the general table-row rule: the first cell counts, header and
separator rows are skipped.

**Resolved:** the earlier divergence is gone. req2spec used to read only Requirements and
Invariants, so BMAD counted `CAP-1` and req2spec did not. The shop fixture now yields `CAP-1`
from the initiative's `## Capabilities`. The PRD's `## Capabilities Matrix` has the same text,
so it is one item.

### Remaining differences from BMAD (none changes which ids are found)

- **Separator.** `tickets.py` `DECL_SEP_RE` (line 91) also accepts `--`, and a `-` with no space
  before it, after the id. req2spec accepts only `:`, `(`, `—`, `–` or ` - `, as the plan says.
  The fixture uses neither extra form.
- **Clause text.** `tickets.py` keeps the cleaned line. req2spec keeps the line without the list
  marker, id and separator, with `**` and backticks removed and whitespace normalized. A table
  row gives the rest of its first cell and the other cells, joined by ` | `. Rows in
  `Capabilities` and `Capabilities Matrix` are the exception: see "Capability rows" below.
- **Order.** req2spec lists items in document order; BMAD lists them section by section.
- **Invariants + Constraints.** `_container_invariants` joins the lines of both sections and
  makes one `_section_declared_items` pass; req2spec makes one pass per section. The results
  differ in one case only: the last line of Invariants is a table row and the first line of
  Constraints is a table separator. BMAD then treats that row as a header.

### Capability rows and conflicts (controller decision, fix round 2)

BMAD never compares clause texts, so none of the rules below changes which ids are found.

- **Why.** The capability columns differ by template. The initiative's `## Capabilities` has
  `| ID | Capability / Workstream | Owning Children | OKRs Moved |`
  (`skills/method/bmad-agent-po/assets/initiative-template.md`, lines 39-41). The PRD's
  `## Capabilities Matrix` has `| ID | Capability | Owning Epics | OKRs Moved |`
  (`skills/method/bmod-method/doc-templates/template-prd.md`, line 54). With whole-row text, the
  same `CAP-N` gets different text in every real tree, and intake refused with `S0-CONFLICT`.
- **Text.** A table row in `Capabilities` or `Capabilities Matrix` gives only its second cell
  (the capability), with `**` and backticks removed and whitespace normalized. A list item in
  those sections keeps the general rule.
- **Nearest wins.** The first occurrence of an id wins: nearest source first, then document
  order within a file. When either occurrence comes from a capability section, a later
  occurrence with other text is silently ignored. Test:
  `test_capability_rows_nearest_wins_without_conflict` (rows that differ in every cell but the
  id) and `test_intake_capability_rows_differ_everywhere_but_id`.
- **Strict sections.** In `Requirements`, `Invariants` and `Constraints` a later occurrence
  with other text is `S0-CONFLICT {id}: {first path} | {path}`. This holds inside one file too,
  where the same path appears twice (for example `INV-1` under both Invariants and Constraints
  with different words). Identical text is always one item.

### Cross-check (plan step 5, redone in fix rounds 1 and 2)

Command:

```
uv run vendor/bmad-method/skills/method/bmod-method/scripts/tickets.py --project-root tests/fixtures/shop trace out/initiative-shop/tickets/epic-order-payment
```

Exit 0. Output (full):

```json
{"folder": "epic-order-payment", "container_type": "epic", "declared_ids": ["E01-REQ-01", "E01-REQ-02", "E01-REQ-03", "E01-REQ-04", "E01-REQ-05", "E01-REQ-06"], "parked_ids": [], "uncovered_ids": ["E01-REQ-01", "E01-REQ-02", "E01-REQ-03", "E01-REQ-04", "E01-REQ-05", "E01-REQ-06"], "dangling_covers": [], "dangling_invariants": [], "covers_drift": [], "declared_okrs": ["OKR-1"], "unmapped_okrs": ["OKR-1"], "okr_coverage": {"OKR-1": {"requirements": ["E01-REQ-06"], "stories": [], "claimed_by_stories": []}}, "declared_invariants": ["INV-1", "INV-2"], "missing_context": [], "plan_coverage": [], "clean": false, "refined": true}
```

`clean: false` only because the fixture has no stories; it has nothing to do with extraction.

req2spec `collect(repo, container)`, items whose `path` is the epic file:

```json
{"collect_epic_file": ["INV-1", "INV-2", "E01-REQ-01", "E01-REQ-02", "E01-REQ-03", "E01-REQ-04", "E01-REQ-05", "E01-REQ-06"], "conflicts": []}
```

Result: identical to `declared_ids` + `declared_invariants`.

The same comparison was run on all four sources and on a synthetic sample, against BMAD's own
`declared_spec_items` and `_container_invariants` (after `load_shared`). The synthetic sample
contains:

- broken YAML frontmatter;
- bold and backticked ids in table rows;
- a Capabilities Matrix;
- a `SHA-256` sub-bullet;
- an id inside an HTML comment;
- `C<n>` ids both inside and outside Constraints;
- an id inside a fenced block;
- numbered and `*` bullets.

```json
{"file": "out/initiative-shop/tickets/epic-order-payment/epic-order-payment.md", "bmad_declared_spec_items": ["E01-REQ-01", "E01-REQ-02", "E01-REQ-03", "E01-REQ-04", "E01-REQ-05", "E01-REQ-06"], "bmad_container_invariants": ["INV-1", "INV-2"], "r2s_declared_items": ["INV-1", "INV-2", "E01-REQ-01", "E01-REQ-02", "E01-REQ-03", "E01-REQ-04", "E01-REQ-05", "E01-REQ-06"], "identical_id_sets": true}
{"file": "out/initiative-shop/tickets/epic-order-payment/prd-epic-order-payment/prd-epic-order-payment.md", "bmad_declared_spec_items": ["E01-REQ-01", "E01-REQ-02", "E01-REQ-03", "E01-REQ-04", "E01-REQ-05", "E01-REQ-06"], "bmad_container_invariants": [], "r2s_declared_items": ["E01-REQ-01", "E01-REQ-02", "E01-REQ-03", "E01-REQ-04", "E01-REQ-05", "E01-REQ-06"], "identical_id_sets": true}
{"file": "out/initiative-shop/initiative-shop.md", "bmad_declared_spec_items": ["CAP-1"], "bmad_container_invariants": ["INV-1", "INV-2"], "r2s_declared_items": ["CAP-1", "INV-1", "INV-2"], "identical_id_sets": true}
{"file": "out/initiative-shop/prd-shop/prd-shop.md", "bmad_declared_spec_items": ["CAP-1"], "bmad_container_invariants": ["INV-1", "INV-2", "INV-3"], "r2s_declared_items": ["INV-1", "INV-2", "INV-3", "CAP-1"], "identical_id_sets": true}
{"file": "<synthetic sample>", "bmad_declared_spec_items": ["REQ-01", "REQ-02", "CAP-1", "CAP-2", "CAP-3"], "bmad_container_invariants": ["INV-1", "C1", "C2", "INV-2"], "r2s_declared_items": ["CAP-1", "CAP-2", "CAP-3", "INV-1", "C1", "C2", "INV-2", "REQ-01", "REQ-02"], "identical_id_sets": true}
```

Result: every file yields the same ids, `CAP-1` included. Only the order differs (see "Order").

Fix round 2 (capability text and conflict rule) did not change these outputs. The trace output,
the epic-file `collect` (`conflicts: []`) and all five per-file comparisons
(`identical_id_sets: true`) were re-run and are the same as above.

The frontmatter of 00-requirements.md also carries `source_sha256`, as design spec 16.3 asks. It
maps each source path to the SHA-256 of that file's bytes, in discovery order, and comes right
after `sources`.

## Story trace (`req2spec.py trace`, task 12)

### Ticket semantics: mirrors BMAD v7.2.0 `tickets.py` (customer decision)

The brief said leaf lists are added to the entry's, and that a leaf `status: dropped` always drops
the story. The customer decided to mirror BMAD exactly instead.

`r2s/trace.py` cites a line for each copied rule, written `T` for `tickets.py` and `F` for
`frontmatter.py`. Every line number below was checked against `vendor/bmad-method` at c978bf8.

**Leaf lists replace entry lists** (`load_folder` 395-419: `covers` 408-409, `okrs`, `invariants`
and `context` 410-412; `_override_str_list` 167-170).

- `covers` is replaced whenever the leaf has a `covers` list, even an empty one.
- `invariants` and `context` are replaced unless the leaf key is absent, null or `""`.
  `parse_frontmatter` turns null into `""` (T 140).

**`TR-COVERS-DRIFT {story id}`** is req2spec's own code. It mirrors BMAD's `covers_drift`
(T 2314-2318): the entry and the leaf both have `covers`, and the sorted lists differ. The detail is
`entry: …; leaf: …`.

**Dropped** means `state == "dropped"` (T 2292). The state is `tracker_status or STATE_OF[status]`:

- from the leaf (T 403);
- a joined plan then overwrites it with `tracker_status or STATE_OF[plan status]` (T 457);
- an unknown plan status reads as `blocked` (T 452-456);
- so the plan's status wins over the leaf's, and a leaf `tracker_status` wins over both.

**Plans**

- A plan is any `*.md` in `tickets/` (glob T 356) that is not a leaf type and has a `ticket` key
  (T 361-363).
- `ticket` names the entry id (T 436-438), or else a leaf file stem (T 439-440).
- A plan that names nothing is skipped (T 441-445).

**Leaf stories with no `[[entry]]`** are tickets too (T 373-391). They come in this order (T 421):
entries, then unlisted leaves by id, then leaves without an id. Duplicate leaf ids are refused
(T 367-371).

**Frontmatter is read the way BMAD reads it**:

- fences as in F `split` (12, 15-24);
- the typed loader of F 27-36, where only null, `true`/`false` and whole numbers are typed, so
  `1.10` and `yes` stay text;
- `parse_frontmatter` (T 122-140).

**Context paths** are compared after `_norm_ctx_path` (T 2248-2254).

**`X.n` resolves to `X`**: `SUB_ID_RE` (T 92) and `_resolve_declared_id` (T 2193-2199).

Ruling (fix round 1): a story covering `E01-REQ-03.1` binds property `E01-REQ-03.2`. The brief,
`_resolve_declared_id` and the customer decision agree on this.

#### Refusals: every one is `TR-BAD-TICKETS`, none fails open

Where `tickets.py` raises `TicketError`, `load_stories` raises `TicketsError`. The CLI prints
`TR-BAD-TICKETS <container>: <reason>` on one line and exits 1. The refusals mirrored:

- `tickets_dir`, earlier layout (T 192-204).
- `load_breakdown` (T 221-263):
  - bad TOML;
  - `next_id` not a whole number;
  - two kinds of table;
  - tables that are not tables;
  - a non-list `covers`, `after`, `references`, `notes`, `okrs`, `invariants` or `context` (240-243);
  - an entry without an `id`;
  - a bad entry `after`.
- `load_folder`:
  - an entry type that is not `story`, `spike` or `bug` (T 316-317);
  - two entries with one id (T 318-319);
  - an unclosed frontmatter on a `story-*`, `spike-*` or `bug-*` file (T 359-360);
  - an unknown leaf `status` (T 364) or `tracker_status` (T 365);
  - duplicate leaf ids (T 367-371);
  - a non-string-list `okrs`, `invariants` or `context` (T 410-412);
  - a bad leaf `after` (T 420).
- `parse_frontmatter`: invalid YAML, or a frontmatter that is not a mapping (T 128-139), in any
  `.md` of `tickets/`.
- `join_plans`: two plans for one ticket (T 446-447).

Not mirrored, because none of these changes a binding:

- the `after` graph (`_resolve` 558-645, `_check_cycles` 647-672);
- sibling epic folders, which `load_tree` also loads;
- the container file (`load_container` 278-299).

`tickets.py trace` reports those itself, and it must be clean too (design spec 16.6).

The reviewer's 22-tree harness (`/private/tmp/claude-501/trace-review/cmp.py`) gives the same
outcome on every tree, fix round 1: the same stories, or a refusal on both sides. Only the message
prefix differs: BMAD writes `epic-x/tickets/…`, req2spec writes the file name.

#### Order of findings

1. `TR-NOT-LEAF` comes first. It does not parse TOML. It scans `tickets.toml` for an `[[epic]]` or
   `[[initiative]]` line, and `tickets/` for a child container folder (like `load_tree` T 518 with
   `epic_folders` T 461-469). So a broken `tickets.toml` cannot hide it.
2. `TR-STALE` comes next, before `tickets/` is parsed, so it is still returned alone when the
   tickets are broken too.
3. Then `TR-BAD-TICKETS`, or the story checks: `TR-NO-TICKETS`, `TR-COVERS-DRIFT`, `TR-UNBOUND`,
   `TR-NO-CONTEXT`.

The CLI handles two cases without loading the task state: `TR-NOT-LEAF`, and `TR-STALE … not
initialised` (there is no `state.json`). It prints them, or the JSON, exits 1, and writes no
`story-binding.md`.

`TR-NO-TICKETS` is reported when the epic has no stories at all: no `[[entry]]` and no leaf files.
BMAD counts leaf files with no entry, so an epic with only leaf files is valid there.

### Fixture

The shop epic now has:

- `tickets/tickets.toml` with three `[[entry]]` tables;
- leaf `story-cancel-and-refund.md` (story 2), with no list keys, so it keeps the entry's lists;
- leaf `story-old-flow.md` (story 3), whose lists equal the entry's, so there is no drift;
- `story-old-flow-plan.md` (`ticket: 3`, `status: dropped`).

It also commits a fresh `assemble` output, `formal-spec-order-payment/formal-spec-order-payment.md`.
Stories 1 and 2 list that file in `context`, and BMAD's `missing_context` (`_context_exists`,
2257-2272) needs the file to exist. `test_committed_spec_is_current` keeps it in step with check 8.

### Cross-check

`uv run vendor/bmad-method/skills/method/bmod-method/scripts/tickets.py --project-root tests/fixtures/shop trace out/initiative-shop/tickets/epic-order-payment`, exit 0:

```json
{"folder": "epic-order-payment", "container_type": "epic", "declared_ids": ["E01-REQ-01", "E01-REQ-02", "E01-REQ-03", "E01-REQ-04", "E01-REQ-05", "E01-REQ-06"], "parked_ids": [], "uncovered_ids": [], "dangling_covers": [], "dangling_invariants": [], "covers_drift": [], "declared_okrs": ["OKR-1"], "unmapped_okrs": [], "okr_coverage": {"OKR-1": {"requirements": ["E01-REQ-06"], "stories": ["1.2"], "claimed_by_stories": ["1.2"]}}, "declared_invariants": ["INV-1", "INV-2"], "missing_context": [], "plan_coverage": [], "clean": true, "refined": true}
```

What req2spec reads from the same fixture (`load_stories` and `binds`):

```json
{"stories": [{"id": "1", "dropped": false, "covers": ["E01-REQ-01", "E01-REQ-02"], "invariants": ["INV-1"], "context": ["out/initiative-shop/tickets/epic-order-payment/formal-spec-order-payment/formal-spec-order-payment.md"]}, {"id": "2", "dropped": false, "covers": ["E01-REQ-03", "E01-REQ-04", "E01-REQ-05", "E01-REQ-06"], "invariants": ["INV-2"], "context": ["out/initiative-shop/tickets/epic-order-payment/formal-spec-order-payment/formal-spec-order-payment.md"]}, {"id": "3", "dropped": true, "covers": ["E01-REQ-01", "E01-REQ-02"], "invariants": ["INV-1"], "context": []}]}
{"bindings": {"E01-REQ-01": ["1"], "E01-REQ-03": ["2"], "E01-REQ-04": ["2"], "INV-1": ["1"], "INV-2": ["2"]}, "stories_without_spec_context": []}
```

In `tests/test_trace.py::test_clean`, with gate 3 approved, `trace` returns `[]`. The CLI prints
`trace clean: 5 properties, 2 stories`.

`tickets.py status` on the epic, exit 0. It lists story 3 as `"state": "dropped"`, and shows
`"unadopted_runs": [{"path": "formal-spec-order-payment/formal-spec-order-payment.md", "template":
"formal-spec", "status": "draft"}]` with `"companions": []`. That is the hand-over signal of design
spec 16.5, and it stays until the epic's `companions:` names the file.

**Variant tree** (scratch copy of the step-1 fixture):

- `story-pay.md`: `id: 1`, `invariants: [INV-2]`, `context: [out/initiative-shop/prd-shop/prd-shop.md]`.
- `story-cancel.md`: `id: 2`, `status: dropped`.
- `story-cancel-plan.md`: `ticket: 2`, `status: in-progress`.

BMAD `trace` is still `clean: true`, with the same JSON as above. BMAD `find` for tickets 1-3:

```
{"id": 1, "state": "backlog", "covers": ["E01-REQ-01", "E01-REQ-02"], "invariants": ["INV-2"], "context": ["out/initiative-shop/prd-shop/prd-shop.md"]}
{"id": 2, "state": "in-progress", "covers": ["E01-REQ-03", "E01-REQ-04", "E01-REQ-05", "E01-REQ-06"], "invariants": ["INV-2"], "context": ["out/initiative-shop/tickets/epic-order-payment/formal-spec-order-payment/formal-spec-order-payment.md"]}
{"id": 3, "state": "dropped", "covers": ["E01-REQ-01", "E01-REQ-02"], "invariants": ["INV-1"], "context": []}
```

req2spec on the same tree:

```json
{"stories": [{"id": "1", "dropped": false, "covers": ["E01-REQ-01", "E01-REQ-02"], "invariants": ["INV-2"], "context": ["out/initiative-shop/prd-shop/prd-shop.md"]}, {"id": "2", "dropped": false, "covers": ["E01-REQ-03", "E01-REQ-04", "E01-REQ-05", "E01-REQ-06"], "invariants": ["INV-2"], "context": ["out/initiative-shop/tickets/epic-order-payment/formal-spec-order-payment/formal-spec-order-payment.md"]}, {"id": "3", "dropped": true, "covers": ["E01-REQ-01", "E01-REQ-02"], "invariants": ["INV-1"], "context": []}]}
{"bindings": {"E01-REQ-01": ["1"], "E01-REQ-03": ["2"], "E01-REQ-04": ["2"], "INV-1": [], "INV-2": ["1", "2"]}, "stories_without_spec_context": ["1"]}
```

For every ticket, the effective lists and the dropped flag are identical to BMAD's view.

req2spec would report `TR-UNBOUND INV-1` and `TR-NO-CONTEXT 1` on this tree, while BMAD says
clean. The two tools read the tickets the same way; they check different things. BMAD's `trace`
does not require each invariant to be bound by a story, or the specification to be in `context`.
Those are req2spec's own checks (design spec 16.1, 16.6). Both must be clean before a build starts.

## BMAD module record (task 13)

### Validator

BMAD v7.2.0 (`c978bf8`) ships `skills/core-tools/bmad/scripts/validate_manifests.py`. Its usage
block: `uv run skills/core-tools/bmad/scripts/validate_manifests.py [--project-root <path>]`. It
reads `<project root>/skills/`, so it is pointed at the plugin folder, whose `skills/` holds ours:

```
uv run vendor/bmad-method/skills/core-tools/bmad/scripts/validate_manifests.py --project-root plugins/req2spec
```

Current result, exit 0:

```
bmod files valid: 11 skills, 1 module records, 1 knowledge documents.
```

**`after` is removed for good** (customer decision, task 13). No member manifest carries
`[skill.help].after`, and `tests/test_manifests.py::test_member_manifests` fails if one does. The
"run after the PM" ordering is kept in two places instead:

- the `[[slots]]` entry of `help/routing.toml` (`PRD settled, before architecture`);
- the text of the `req2spec` skill (`after John, the PM (`bmad-agent-pm`)`, checked by
  `test_orchestrator`).

Why `after` had to go. The first run, with `after = ["bmad-agent-pm"]` as the brief and design
spec 16.7 asked, exited 1:

```
bmod file validation failed (1):
  skills/req2spec/bmod.toml: [skill.help].after names 'bmad-agent-pm', which this repository does not ship
```

`skill_help_problems` (validate_manifests.py) requires every `[skill.help].after` name to be a
skill of the repository being checked. `bmad-agent-pm` ships in BMAD's method module, not here. The
runtime itself would not have objected: `knowledge.py` (lines 692-705, 1281-1282) only renders the
names as `after: bmad-agent-pm` in the help index. Design spec 16.7's `after` line is superseded by
this decision.

The clean run also means nothing in the record, the member manifests, `help/routing.toml` or `help/req2spec.md` is
rejected, and the runtime checks (`setup.discover_installation`, `read_module_scripts`,
`knowledge.collect`, `build_index`, the digest budget), which run only on a tree with no other
problem, pass too.

### Comparison with TEA (`bmad-code-org/bmad-plugins`, `plugins/tea/skills/`)

- `bmod-tea/bmod.toml`: `update_source = "plugin:bmad-tea"`, `skills` lists the members,
  `required_skills = [{ skill = "bmad", version = "7.0.2", source = "plugin:bmad-core-tools" }]`,
  both install messages present, `[bmod.config_defaults]`. Ours has the same shape.
- TEA members (`bmad-tea`, `bmad-tea-trace`, `bmad-tea-test-design`) carry only
  `[skill]` `bmod` and `source`, with no `[skill.help]`, so TEA never meets the `after` rule.

### Scripts and bytecode

`scripts` in `bmod-req2spec/bmod.toml` lists every file under `scripts/`, sorted;
`tests/test_manifests.py::test_every_script_is_declared_and_exists` fails when the list and the tree
differ. Bytecode is never written there: the entry script `req2spec.py` sets
`sys.dont_write_bytecode = True` before importing `r2s` (covers installed copies and subprocess
runs), and `tests/conftest.py` sets `sys.dont_write_bytecode = True` and
`PYTHONDONTWRITEBYTECODE=1` before any test imports `r2s`.
`test_no_generated_files_under_scripts` guards it.
