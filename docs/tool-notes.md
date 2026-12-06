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
