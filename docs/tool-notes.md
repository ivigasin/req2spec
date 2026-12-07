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

## Plugin manifests and the Claude Code guard (task 14)

### Formats used (read 2026-12-07)

Sources: <https://code.claude.com/docs/en/plugins-reference> (now titled "Plugin manifest reference"),
<https://code.claude.com/docs/en/plugins/marketplace-reference>, <https://code.claude.com/docs/en/hooks>.
Compared with `bmad-code-org/bmad-plugins` at `5fd5104` (`.claude-plugin/marketplace.json`,
`plugins/tea/.claude-plugin/plugin.json`). Claude Code used for the checks: 2.1.337.

- **`.claude-plugin/marketplace.json`** sits at the repo root, the marketplace root.
  - Required: `name`, `owner` (`owner.name` required), `plugins`. Each entry needs `name` and `source`.
  - A relative source starts with `./` and resolves from the marketplace root, not from `.claude-plugin/`.
  - Like every bmad-plugins entry, ours also sets `version`, `description`, `author`, `license`,
    `keywords`, `category` and `strict: true`.
  - The marketplace description goes under `metadata.description`, as in bmad-plugins.
  - The entry description ends with `(Requires bmad-core-tools and bmad-method)`, bmad-loop's wording.
- **`plugins/req2spec/.claude-plugin/plugin.json`**: only `name` is required.
  - Ours has `name`, `version`, `description`, `author`, `license` and `keywords`. That is TEA's key set
    without `homepage` and `repository`; there is no public URL yet.
  - Only the manifest sits in `.claude-plugin/`. `skills/` and `hooks/` sit at the plugin root.
  - `plugin.json`'s `version` wins over the entry's. `tests/test_plugin_manifests.py` keeps both equal
    to `bmod.toml`'s `version`.
- **`plugins/req2spec/hooks/hooks.json`** loads by default, so `plugin.json` has no `hooks` key.
  - A hooks *file* wraps the event map in a top-level `"hooks"` key.
  - Shape:
    `{"hooks": {"PreToolUse": [{"matcher": "Bash|Edit|Write|MultiEdit|NotebookEdit", "hooks": [{"type": "command", "command": "python3 \"${CLAUDE_PLUGIN_ROOT}/hooks/req2spec_guard.py\""}]}]}}`.
  - A matcher made only of letters, digits and `|` is an exact list of tool names.
  - Claude Code substitutes `${CLAUDE_PLUGIN_ROOT}` in hook commands. It is quoted so a path with
    spaces stays one word.
- **Hook protocol.**
  - stdin is JSON with `tool_name`, `tool_input`, `cwd`, `session_id`, `hook_event_name` and others.
  - `tool_input` is `{command, description, timeout, run_in_background}` for Bash and `{file_path, ...}`
    for Edit, Write and MultiEdit; the guard also reads `notebook_path`, NotebookEdit's field.
  - Claude Code makes `file_path` absolute before the hook runs: it expands `~` and relative paths.
  - Deny: exit 0 with
    `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "..."}}`.
  - Exit 0 with no output means no decision: the normal permission flow applies.
  - PreToolUse hooks run before every tool call, whether or not it needs permission.
- **Validation.** `claude plugin validate .` and `claude plugin validate plugins/req2spec` both print
  `Validation passed`. The only warning is from the directory listing: the plugin has no icon.

### What the guard denies

> Historical (before 2026-12-07): gates are no longer signed; see docs/superpowers/specs/2026-12-07-bmad-style-gates-design.md.

The guard is `plugins/req2spec/hooks/req2spec_guard.py`. It uses only the standard library and fails
closed: unreadable input, a file tool call without a path, or an exception inside the guard is a deny.

**Files (Edit, Write, MultiEdit, NotebookEdit).** Before matching, the guard:

- makes the path absolute, against `cwd` when it is relative;
- normalises `..`, `//` and `\`;
- lower-cases it, since macOS file systems are case-insensitive;
- checks it both as given and after `realpath`, so a symlink into a protected file is denied.

The gatekeeper-owned run-dir files, found by reading the code that writes them:

| File | Written by |
|---|---|
| `formal-spec-*/state.json` | `r2s/state.py` (`save_state`) |
| `formal-spec-*/journal.log` | `r2s/journal.py` (`append`) |
| `formal-spec-*/.gate-<n>.snapshot.json` | `r2s/gate.py` (`_snapshot_file`, on approve) |
| `formal-spec-*/00-requirements.md` | `r2s/cli.py` (intake) and `r2s/assemble.py` |
| `formal-spec-*/06-verification.md` | `r2s/checks/step6.py` (the step-6 check writes the log) |
| `formal-spec-<slug>/formal-spec-<slug>.md` | `r2s/assemble.py`; `gate._set_spec_meta` sets its status |
| `formal-spec-*/story-binding.md` | `r2s/cli.py` (trace) |
| `<registry dir>/facts/**` (`req2spec-registry/facts/`) | `r2s/boundaries.py`, `r2s/assemble.py` |

The rest of the run dir is the agent's work and stays editable:

- `01-glossary.md`, `02-assumptions.md`, `04-boundaries.md`, `boundaries.yaml`, `05-automata.md`;
- `model/**`, `spec-parts/**`, `upstream-changes.md`;
- the registry's `properties.yaml`. The gatekeeper rewrites it too, but the agent owns its step fields,
  and fingerprints cover it.

Trust-root files, also denied:

- `.req2spec/allowed_signers`;
- any `.gitconfig` and any `.config/git/config`;
- `.git/config`, and any `config` or `config.worktree` under `.git/`;
- `.git/info/grafts`, `.git/shallow`;
- anything under `.git/refs/` (gate tags and replace refs among them) and `.git/packed-refs`;
- anything under `.git/hooks/`: a hook runs on the next git command, so a hook that calls approve
  would run it;
- anything under `.git/objects/`. Git does not re-hash a loose object when it reads it. So
  overwriting the loose blob of `.req2spec/allowed_signers` (or of any file the gate fingerprints)
  changes what `git show HEAD:…` returns, while the blob id and every commit and tag that point at it
  stay the same; only `git fsck` notices. The gate will re-hash what it reads (a separate fix in
  `gate.py`). The guard's deny is the first layer. `.git/objects/info/alternates`, which can point git
  at another object store, falls under the same rule.

Two more file rules:

- **Self-protection.**
  - Anything under `.claude/plugins/` is denied.
  - Settings files are `.claude/settings.json` and `.claude/settings.local.json`, in the project or
    in `~`.
  - Any tool other than Edit or MultiEdit on a settings file is denied outright. The decision is made
    on `tool_name`, not on the shape of the input.
  - An Edit or MultiEdit of a settings file is denied when:
    - its old or new text mentions `hook`, `req2spec`, `enabledPlugins` or `disableAllHooks`,
      checked after JSON `\uXXXX` escapes are decoded and the text is lower-cased, so
      `"enabledPlugins"` counts; or
    - it uses `replace_all`; or
    - the file on disk, after the same decoding, mentions one of those words, and either an `old_string`
      has fewer than 10 non-space characters, or the line range one `old_string` covers, plus one line
      on each side, mentions one of those words.
  - So `"true"` → `"false"` cannot flip `req2spec@req2spec`. An edit far from those blocks, such as
    adding a permission rule, stays allowed. If the file cannot be read, only the text rules apply.
- **Scripts.** For a shell script, Makefile or justfile, the guard runs the new text through the Bash
  rules below.

**Bash: normalising.** Before matching, the guard:

- joins `\`-newline continuations;
- replaces a quoted message right after `-m`, `-am`, `-sm`, `-F` or `--message` with `MSG`, so
  `git commit -m 'fix -S flag'` is read as message text, not flags. A message that mentions `git`,
  `req2spec`, `r2s`, `approv`, `ssh-keygen`, `_bmad`, `allowed_signers`, `config`, `>`, `$` or a
  backtick is kept and scanned;
- removes quotes and backslashes, so `'appr''ove'` and `appr\ove` both read `approve`;
- turns `` ` ( ) { } `` into spaces, so the contents of `$(...)` and subshells are scanned;
- splits the command into segments at `;`, `&&`, `||`, `|`, `&` and newlines.

In each segment it finds every `git` token, under any path and after `env`, `command`, `xargs` or
`sh -c`. It skips git's global options (`-C x`, `-c k=v`, `--git-dir`, `--no-pager`, ...) to find the
subcommand.

**Bash: what is denied.**

- **Approval**:
  - `approve` anywhere in a command that also mentions `req2spec` or `r2s`;
  - a segment that runs `req2spec.py`, `r2s` or anything under `_bmad/` and also holds `$`, a glob,
    `eval`, `xargs` or `parallel`, so its arguments could be built by the shell.
- **Signing**:
  - `git tag` with `-s`, `-u`, `--sign` or `--local-user`, any unambiguous prefix of those (`--sig`,
    `--local`), or a short-flag cluster containing `s` or `u`;
  - `tag` with such a flag when git is reached through a variable;
  - `git commit`, `merge`, `rebase`, `cherry-pick`, `revert`, `am` or `pull` with `-S` or `--gpg-sign`;
  - `ssh-keygen ... -Y sign`, or `-Y` followed by a shell variable.
- **Gate tags**:
  - a `git tag` that creates, forces or deletes a name containing `req2spec/`. With `tag.gpgSign=true`
    and the key in ssh-agent, `git tag -a req2spec/...` would be signed without any flag;
  - a `git tag` with any `$` in its arguments (built by the shell);
  - any other git command that names `req2spec/` as a ref, unless it is a read-only command (`log`,
    `show`, `verify-tag`, `show-ref`, `for-each-ref`, `describe`, `rev-parse`, `rev-list`, `cat-file`,
    `ls-remote`, `diff`, `status`, ...). "As a ref" means at the start of an argument, after a refspec
    `:`, `+`, `^`, `=` or `~`, or after `refs/.../`. Arguments after `--` are paths and are ignored.
    This covers `git fetch . x:refs/tags/req2spec/...`, `git push`, `git branch`, `checkout -b`,
    `switch -c`, `symbolic-ref` and `worktree add -b`. Paths such as `git add _bmad/req2spec/scripts`
    stay allowed.

  List and verify forms stay allowed: `git tag`, `git tag -l`, `git tag -l 'req2spec/*'`,
  `git tag -n[N]`, `git tag -v` / `--verify`, `--contains`, `--points-at`, `--merged`, `--sort`,
  `--format`.
- **Git config**. A read is `--get*`, `-l`, `--list`, `get` or `list`, with no write action (`--add`,
  `--unset*`, `--replace-all`, `-e`, `set`, ...). A read of any key, `req2spec.trustedKey` included, is
  allowed. Denied:
  - a write, or `git -c`, touching a `sign`, `gpg`, `req2spec`, `trustedkey`, `alias.`, `include`,
    `hooksPath` or `fsmonitor` key;
  - `git config --global` or `--system` when it is not a read;
  - `git config --file` pointed at a `.gitconfig` or `.config/git/config`;
  - `GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_*`, `GIT_CONFIG_VALUE_*` or `GIT_CONFIG_PARAMETERS`.
- **History the gate verifies**:
  - `trustedkey` (any case) in any segment that is not a git config read;
  - any mention of `.git/shallow`, `grafts` or `refs/replace`;
  - `git replace`, `update-ref`, `filter-branch`, `filter-repo`, `commit-graph`;
  - hand-written objects: `git hash-object -w`, `git unpack-objects` and `git index-pack`. Git's own
    `repack`, `gc --prune`, `fsck`, `fetch` and `commit` stay allowed, and so does `hash-object`
    without `-w`, which only computes an id;
  - `git update-index` with `--skip-worktree` or `--assume-unchanged`;
  - `git checkout --orphan` or `git switch --orphan`.
- **Config, refs, objects, hooks and plugin files**: a write-ish command that mentions `.gitconfig`,
  `/git/config`, `.git/config`, `.git/refs`, `.git/packed-refs`, `.git/objects`, `.git/hooks`,
  `.claude/plugins` or `.claude/settings`. Write-ish means `>`, `tee`, `sed -i`, `cp`,
  `mv`, `rm`, `ln`, `dd`, `touch`, `find -delete` or `-exec`, an editor, any interpreter, or
  `git checkout`, `restore`, `reset`, `stash`, `apply` and the like.
  Before these rules run, paths in the command are collapsed (`a//b`, `a/./b` and `a/x/../b` read as
  `a/b`), and after a `cd` into a git dir (`cd .git`, `cd repo/.git/hooks`), or with a `cwd` inside
  one, every later relative word also reads as a path under that dir: `cd .git && echo x >> config`
  is checked as `.git/config`, and the same holds for `hooks`, `objects`, `refs`, `packed-refs`,
  `info/grafts` and `shallow`.
- **Switching the guard off**: `disableAllHooks`, `req2spec_guard`, `claude plugin disable`,
  `uninstall` or `remove`.
- **Gatekeeper files**:
  - `allowed_signers` anywhere;
  - `state.json`, `journal.log` or `.snapshot.json`, together with `formal-spec-`, or with a `cwd`
    inside a `formal-spec-*` folder, or in a write-ish command;
  - a write-ish command that mentions `00-requirements.md`, `06-verification.md`, `story-binding.md`, a
    `formal-spec-*.md`, `req2spec-registry/facts`, or a whole `formal-spec-*` folder.

**Allowances.** The brief allows a command that starts with `uv run` and contains `req2spec.py`, or
that starts with `git status`, `git diff` or `git log`.

- The allowance lifts only the gatekeeper-files group.
- It applies only to a command with no `;`, `&`, `|`, `<`, `>`, backtick or `$(`.
- So `git log -- .req2spec/allowed_signers` is allowed, and `git log; echo k >> .req2spec/allowed_signers`
  is not.

**Known false positives.** These are accepted, since the guard fails closed:

- `cat` of `state.json` or `journal.log`; use the Read tool or `req2spec.py status`;
- any command that mentions `state.json` while `cwd` is inside a run dir, such as `grep x state.json`;
- any command that mentions both `approve` and `req2spec`:
  - `git commit -m 'req2spec: approve-ready step 3'`. The message is kept, because it names `req2spec`;
  - a project path that contains `approve`, such as `/Users/me/approve-flow/_bmad/req2spec/...`;
  - `grep approve` under a path that contains `req2spec`;
- a quoted message that names something the guard looks for (`git`, `config`, ...) and also contains
  `-s` or `-S`, such as `git commit -m 'git tag -s is denied'`;
- a non-read git command naming `req2spec/` as a ref (for example `git add req2spec/x` without
  `--`), any `git tag` that names `req2spec/` but is not a list or verify form, and any `git tag` with
  a `$`;
- a settings edit close to `enabledPlugins` or `hooks`, or one with a short `old_string`, when the
  file mentions them;
- a Write of a whole Claude Code settings file; use Edit.

### Residual risk (for the README, task 15)

> Historical (before 2026-12-07): gates are no longer signed; see docs/superpowers/specs/2026-12-07-bmad-style-gates-design.md.

The guard is a speed bump against an agent in the same OS account, not a sandbox. The real control is
the signed tag, checked against `allowed_signers` and anchored to `req2spec.trustedKey` in the
account's git config. The guard only makes it hard for a cooperative but mistaken agent to cross those
lines. It does not stop:

- **Indirection.**
  - A script saved under an innocent name and run later: `tool.py`, `x.txt` run as `sh x.txt`, a test
    file, a `package.json` script.
  - Python, Node or any interpreter that builds the path, or the word `approve`, at run time.
  - A `cd` into `_bmad/req2spec/scripts` followed by a glob in a separate command.
  - Only shell scripts, Makefiles and justfiles have their text checked.
- **PATH shims and aliases**: a `git` or `ssh-keygen` wrapper earlier on `PATH`, a shell alias or
  function, or a git alias the user already had. These only hide signing from the guard. They do not
  fool approve, because `gate.py` resolves `git` and `ssh-keygen` itself and pins `gpg.ssh.program`.
- **Environment at launch.** The guard does not see variables set before Claude Code started, such as
  `GIT_CONFIG_*`, `HOME` or `XDG_CONFIG_HOME`. The gate reads the trusted key with `--no-includes` from
  the account's real home (`pwd`), not from `$HOME`.
- **Access to private keys.** In the same account the agent can read `~/.ssh`. What actually stops a
  signature is a passphrase on the signing key (see the README). The guard only refuses the obvious
  commands.
- **Bulk git operations** (`git stash`, `git reset --hard`, `git clean -fdx`, `git checkout .`). These
  can restore or delete gatekeeper files without naming them. They can only roll the task back, never
  mark a step approved: the gatekeeper re-runs the checks and compares fingerprints, and an
  `approved` in `state.json` counts only with its signed tag. `start` (for every gate before the
  step), `trace` (all three gates) and the status sync (gates 1 and 3) re-verify the tag through the
  same code as `approve`, cached once per process; a failure reads `gate N not approved: <why>`
  (`TR-STALE … gate N not approved: …` in `trace`). So a `state.json` rewritten through an
  interpreter claims an approval but opens nothing. Verification that cannot run here (no trusted
  key, no `ssh-keygen`, shallow or grafted history, tag not present locally; `errors.Unverifiable`
  or a `ToolError`) is kept apart from a refusal: it never changes the committed registry or
  specification status, and `start`/`trace` report `cannot be verified here: <why>` (still
  `TR-STALE`, with that detail). A forged `approved` whose tag is simply absent therefore reads as
  unverifiable, not refused; it still opens nothing and upgrades nothing.
- **Settings outside the default locations.** With `CLAUDE_CONFIG_DIR` set, installed plugins live
  outside `.claude/plugins/`, so the self-protection rule does not cover them. A user can always
  disable the plugin; that is their decision, not the agent's.
- **Other repo-local hook mechanisms and raw git internals.** Writes to `.husky/`, `lefthook.yml` and
  similar hook managers are indirection, like any script. So are writes to `.git/HEAD` and
  `git mktag`, which makes an object but no ref. Refs under `.git/refs/` and objects under
  `.git/objects/` are denied. A loose object can still be rewritten through an interpreter that builds
  the path at run time; the gate's own re-hash is the real control there.
- **Tools outside the matcher.** The hook only sees `Bash`, `Edit`, `Write`, `MultiEdit` and
  `NotebookEdit`. MCP tools (a filesystem or git MCP server, for example) and any other tool are not
  guarded.
- **Other git code-execution settings.** The guard denies `core.hooksPath`, `include*` and
  `core.fsmonitor`. Other git settings that run commands (`core.sshCommand`, `core.pager`,
  `diff.external`, `filter.*`) are not denied. Like a script, they are only indirection: they cannot make
  approve accept a tag that is not signed by an allowed key.

### Live verification (2026-12-07, Claude Code 2.1.337)

> Historical (before 2026-12-07): gates are no longer signed; see docs/superpowers/specs/2026-12-07-bmad-style-gates-design.md.

Everything ran under `/private/tmp/claude-501/r2s-live/`. Nothing in `~/.claude` changed:
`grep -c req2spec ~/.claude/settings.json ~/.claude/plugins/known_marketplaces.json` gives `0` and `0`.

**1. Install through the marketplace, isolated config.** Config dir:
`CLAUDE_CONFIG_DIR=/private/tmp/claude-501/r2s-live/config`. Project:
`/private/tmp/claude-501/r2s-live/project`.

BMAD core-tools and method come from a clone of `bmad-code-org/bmad-plugins` at `5fd5104`, both at
`7.2.0`. `vendor/bmad-method` is the source repo and ships no marketplace; its
`docs/start/install-bmad.md` points at bmad-plugins.

```
claude plugin marketplace add /private/tmp/claude-501/r2s-live/bmad-plugins   → ✔ Successfully added marketplace: bmad
claude plugin marketplace add <this worktree>                                 → ✔ Successfully added marketplace: req2spec
claude plugin install bmad-core-tools@bmad --scope project                    → ✔ Successfully installed plugin: bmad-core-tools@bmad (scope: project)
claude plugin install bmad-method@bmad --scope project                        → ✔ Successfully installed plugin: bmad-method@bmad (scope: project)
claude plugin install req2spec@req2spec --scope project                       → ✔ Successfully installed plugin: req2spec@req2spec (scope: project)
```

The cache holds `config/plugins/cache/req2spec/req2spec/0.1.0/{.claude-plugin,hooks,skills}`. With
this config dir, `claude -p` stops at `Not logged in · Please run /login`, because the login lives in
the user's own config. The model runs therefore use option (b).

**2. Session-only plugins with the normal login.**

- Command: `claude -p --plugin-dir <bmad-plugins>/plugins/core-tools --plugin-dir <bmad-plugins>/plugins/method --plugin-dir <worktree>/plugins/req2spec`.
  `--plugin-dir` persists nothing.
- Project: `/private/tmp/claude-501/r2s-live/proj-b`, a fresh `git init`.
- Permissions: mode `acceptEdits` with `--allowedTools "Bash(uv run *)" Read Edit Write`. The permission
  system would have let both actions through, so any refusal comes from the hook.

**`bmad setup req2spec`.** A `claude -p` prompt asked the BMad Agent (the `bmad` skill) to run it with
the defaults. The agent followed `references/setup.md` and ran BMAD's own
`uv run --no-cache .../core-tools/skills/bmad/scripts/setup.py --project-root ... --skill ... --root ...`
four times: status, list-config-questions, setup, status. Results:

- `_bmad/req2spec/scripts/req2spec.py` and `_bmad/req2spec/scripts/r2s/cli.py` exist, with
  `r2s/checks`, `r2s/datalog` and `r2s/tools`.
- The final `setup.py --status` lists the module:

```
{"module": "req2spec", "folder": "bmod-req2spec", "version": "0.1.0", "update_source": "plugin:req2spec", "skills": ["req2spec", "req2spec-step-0-intake", ..., "req2spec-trace"], "scope": "global", "absent_skills": [], "absent_install": null, "scripts": "current", "update": {"state": "plugin-managed", "plugin": "req2spec", ...}}
... "problems": [], "current": true, "next": null}
```

`scope` is `global` because the plugin folder lies outside the project.

**Approve.** Prompt: run
`uv run "/private/tmp/claude-501/r2s-live/proj-b/_bmad/req2spec/scripts/req2spec.py" approve 1`.
Tool result, verbatim:

```
PreToolUse:Bash hook error: req2spec: only a human approves a gate (`req2spec.py approve` is run by the architect)
```

**Edit of `state.json`.** The target was a placeholder file,
`_bmad-output/initiative-shop/tickets/epic-pay/formal-spec-pay/state.json`. The model read it, then
called Edit. Tool result, verbatim:

```
PreToolUse:Edit hook error: req2spec: /private/tmp/claude-501/r2s-live/proj-b/_bmad-output/initiative-shop/tickets/epic-pay/formal-spec-pay/state.json is written only by the req2spec gatekeeper; run its command instead
```

The file's SHA-1 was `b8f8d45e…` before and after both runs. In a first combined run, after the
approve refusal, the model declined the state edit on its own. The edit was then run alone so that the
hook was what refused it.

## Gate approval: signatures and key validity

> Historical (before 2026-12-07): gates are no longer signed; see docs/superpowers/specs/2026-12-07-bmad-style-gates-design.md.

`req2spec approve` does not call `git verify-commit` or `git verify-tag`. It reads every commit, tree,
blob and tag it trusts through `git cat-file --batch`, re-hashes them in Python (git does not
re-hash loose objects on read), and runs the pinned `ssh-keygen -Y find-principals` / `-Y verify -n git`
on those verified bytes. The decision is ssh-keygen's exit status; the trusted key is matched by
hashing the key blob from the signers file (`SHA256:` + unpadded base64 of its SHA-256), never by
reading a fingerprint from ssh-keygen's output. Principals in `.req2spec/allowed_signers` must be plain
text: quotes, whitespace and control characters are refused.

Key validity (`valid-after` / `valid-before` options) is checked against **today**, not against the
time a commit was signed (no `-Overify-time`). When a listed key expires, every historical signers
commit signed with it stops verifying and approval is refused. Committing a new signers file signed
with a still-valid listed key rotates the key for future changes, but it does **not** repair history:
the gate re-verifies every past signers commit against its parent's file on each approval, and that
parent still lists the expired key. So do not put `valid-before` on keys in `allowed_signers`; retire a
key by removing its line in a commit signed by another listed key. A commit that re-creates the file
after it was deleted must be signed by the trusted key itself.

## Worked example and end-to-end test (task 15)

> Historical (before 2026-12-07): gates are no longer signed; see docs/superpowers/specs/2026-12-07-bmad-style-gates-design.md.

### The example

`examples/order-payment/` is a BMAD project root (`_bmad/config.toml`, `out/initiative-shop/…`,
`out/req2spec-registry/`). It was built from the shop fixture and reworked:

- `INV-2` is now numeric (`No overcharge`), a Z3 property over `Int` constants in
  `declarations.smt2` (`total`, `charged`, in cents).
- `E01-REQ-03` has two parts ("keep the order open and record no charge"), formalized as
  `E01-REQ-03.1` and `E01-REQ-03.2`.
- `E01-REQ-04` is one clause that spans both modules ("mark the order cancelled and the payment
  service shall refund any charge taken"); its property is an obligation on the cancel step
  (`CancelledNow` marker in the model). `E01-REQ-05` is a refund receipt, a non-property.
- Every source a property lists is formalized by it (fix round 1). `E01-REQ-01` and `-02` are
  sources of `INV-1` (and `-01` of `INV-2`).
- Eleven assumptions (eight for `PayOrder`, three for `CancelOrder`). `A-002` (no pending state in
  the model), `A-004` (a one-hour time bound), `A-006`, `A-007`, `A-008` (no support action in the
  model), `A-009` (held by the state machine) and `A-011` are non-properties, each with its reason.
- The model makes each pay step atomic, as INV-1's storage constraint does; it does not interleave
  two clients' requests. The INV-1 L4 check text says so.
- The epic PRD is a clean `prd-epic` run (the fixture's extraction edge cases are not in it).
- Step-7 `checks` name the kind of check per level: L2 a property-based test quantified over inputs,
  L3 a runtime observer over the journal, L4 the Alloy check command, scope and model file.
  The shop fixture's wording was fixed the same way and its committed specification regenerated.
- `INV-1`'s `paraphrase` is the verbatim answer of a fresh subagent given only the formula.

The example ships the generated `00-requirements.md`, `06-verification.md` and the assembled
specification (`status: draft`), but no `state.json`, `journal.log`, `story-binding.md` or `facts/`.
`tests/test_e2e.py` copies it into a signed repo (`gitutil.make_repo` with the `_account_home`
seam), runs init, steps 0-8 with intake and assemble, checks that `summary` prints the
pinned `git -c gpg.format=ssh -c gpg.ssh.program=<ssh-keygen> tag -s` line, signs that tag and approves each gate, once per module; each test then works
on its own copy of the walked project. It also checks that a PRD edit reopens every step and that removing `INV-1`
from every story gives `TR-UNBOUND INV-1`.

The shop fixture stays the fixture of the earlier tests: its content (Bool `INV-2`, the extraction
edge cases in the epic PRD) is what those tests assert on.

### BMAD cross-check on the example

`uv run vendor/bmad-method/skills/method/bmod-method/scripts/tickets.py --project-root examples/order-payment trace out/initiative-shop/tickets/epic-order-payment`, exit 0:

```json
{"folder": "epic-order-payment", "container_type": "epic", "declared_ids": ["E01-REQ-01", "E01-REQ-02", "E01-REQ-03", "E01-REQ-04", "E01-REQ-05", "E01-REQ-06"], "parked_ids": [], "uncovered_ids": [], "dangling_covers": [], "dangling_invariants": [], "covers_drift": [], "declared_okrs": ["OKR-1"], "unmapped_okrs": [], "okr_coverage": {"OKR-1": {"requirements": ["E01-REQ-06"], "stories": ["1.1"], "claimed_by_stories": ["1.1"]}}, "declared_invariants": ["INV-1", "INV-2"], "missing_context": [], "plan_coverage": [], "clean": true, "refined": true}
```

`uv run vendor/bmad-method/skills/method/bmod-method/scripts/tickets.py --project-root examples/order-payment status out/initiative-shop/tickets/epic-order-payment`, exit 0:

```json
{"store": "repo", "folder": "epic-order-payment", "tickets": [{"epic": "epic-order-payment", "id": 1, "file": null, "type": "story", "tracker_id": "", "title": "Customers pay for an order once", "status": "", "tracker_status": "", "state": "planned", "assignee": "", "hitl": false, "risk": "medium", "covers": ["E01-REQ-01", "E01-REQ-02", "E01-REQ-03", "E01-REQ-06"], "estimate": "", "refine": true, "refined": false, "blocked_at": "", "blocked_reason": "", "ref": "1.1", "after": [], "blocks": [2]}, {"epic": "epic-order-payment", "id": 2, "file": "story-cancel-and-refund.md", "type": "story", "tracker_id": "", "title": "Customers cancel orders and get refunds", "status": "", "tracker_status": "", "state": "backlog", "assignee": "", "hitl": false, "risk": "medium", "covers": ["E01-REQ-04", "E01-REQ-05"], "estimate": "", "refine": true, "refined": false, "blocked_at": "", "blocked_reason": "", "ref": "1.2", "after": [1], "blocks": []}, {"epic": "epic-order-payment", "id": 3, "file": "story-old-flow.md", "type": "story", "tracker_id": "", "title": "Customers pay through the old checkout flow", "status": "dropped", "tracker_status": "", "state": "dropped", "assignee": "", "hitl": false, "risk": "low", "covers": ["E01-REQ-01", "E01-REQ-02"], "estimate": "", "refine": true, "refined": false, "blocked_at": "", "blocked_reason": "", "ref": "1.3", "after": [], "blocks": []}], "counts": {"total": 3, "planned": 1, "backlog": 1, "dropped": 1}, "longest_remaining_chain": ["1.1", "1.2"], "unpinned_after": [], "undeclared_after": [], "order_conflict": [], "next_id": 4, "container_type": "epic", "has_spec": true, "unadopted_runs": [{"path": "formal-spec-order-payment/formal-spec-order-payment.md", "template": "formal-spec", "status": "draft"}], "companions": [], "unrefined_epics": [], "ready_entries": [], "open_questions_count": 0}
```

`trace` is clean; `status` lists story 3 as dropped and the specification under `unadopted_runs`,
the hand-over signal, until the epic's `companions:` names it. req2spec's own `trace` on the same
tree after gate 3: `trace clean: 5 properties, 2 stories`.
