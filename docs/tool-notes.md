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

`r2s/bmad_ids.py` copies, from `skills/method/bmod-method/scripts/tickets.py` at v7.2.0:
`DECLARED_ID_RE` (lines 87-89, as `ID_RE`), `COMMENT_RE` (83), `FENCE_OPEN_RE` and
`FENCE_CLOSE_RE` (84-85), `TABLE_SEP_RE` (95), and mirrors `section_lines`,
`_strip_fenced_lines` and `_section_declared_items` line by line.

### Differences from BMAD, by the plan's rules

- **Section set.** `tickets.py` reads requirement ids from `SPEC_SECTIONS = ("Requirements",
  "Capabilities", "Capabilities Matrix")` (`declared_spec_items`) and invariants from
  `Invariants` **and** `Constraints` (`_container_invariants`, line 2167, which also accepts
  legacy `C<n>` ids there). req2spec reads only `SOURCE_SECTIONS = ("Requirements",
  "Invariants")`, as the plan says. So `CAP-N` rows and `## Constraints` are not requirements
  for req2spec. The shop fixture's epic file has neither section, so the trace comparison below
  is not affected; the per-file comparison shows the difference on the initiative and PRD files
  (`CAP-1`).
- **Separator.** `tickets.py` `DECL_SEP_RE` (line 91) also accepts `--` and a `-` with no space
  before it after the id. req2spec accepts only `:`, `(`, `—`, `–` or ` - `, as the plan says.
  The fixture uses none of the extra forms.
- **Clause text.** `tickets.py` keeps the cleaned line; req2spec keeps the line without list
  marker, id and separator, with `**` and backticks removed, whitespace-normalized. A table row
  gives the rest of its first cell and the other cells, joined by ` | `.
- **Sections are read in document order** (BMAD concatenates them section by section). Both
  read only the first section of a given name.

### Cross-check (plan step 5)

Command:

```
uv run vendor/bmad-method/skills/method/bmod-method/scripts/tickets.py --project-root tests/fixtures/shop trace out/initiative-shop/tickets/epic-order-payment
```

Exit 0. Output (full):

```json
{"folder": "epic-order-payment", "container_type": "epic", "declared_ids": ["E01-REQ-01", "E01-REQ-02", "E01-REQ-03", "E01-REQ-04", "E01-REQ-05", "E01-REQ-06"], "parked_ids": [], "uncovered_ids": ["E01-REQ-01", "E01-REQ-02", "E01-REQ-03", "E01-REQ-04", "E01-REQ-05", "E01-REQ-06"], "dangling_covers": [], "dangling_invariants": [], "covers_drift": [], "declared_okrs": ["OKR-1"], "unmapped_okrs": ["OKR-1"], "okr_coverage": {"OKR-1": {"requirements": ["E01-REQ-06"], "stories": [], "claimed_by_stories": []}}, "declared_invariants": ["INV-1", "INV-2"], "missing_context": [], "plan_coverage": [], "clean": false, "refined": true}
```

(`clean: false` only because the fixture has no stories; it is not about extraction.)

req2spec `collect(repo, container)` restricted to items whose `path` is the epic file, and
`declared_items` of that file per section:

```json
{"collect_epic_file": ["INV-1", "INV-2", "E01-REQ-01", "E01-REQ-02", "E01-REQ-03", "E01-REQ-04", "E01-REQ-05", "E01-REQ-06"], "Requirements": ["E01-REQ-01", "E01-REQ-02", "E01-REQ-03", "E01-REQ-04", "E01-REQ-05", "E01-REQ-06"], "Invariants": ["INV-1", "INV-2"]}
```

Result: identical. `declared_ids` = the epic file's `Requirements` items, `declared_invariants`
= its `Invariants` items.

Per-file comparison (supplementary, because `trace` reads only the container's own file and so
never sees the prd-epic's table row, fenced example and `SHA-256` sub-bullet): BMAD's own
functions (`section_lines` + `_section_declared_items`, `declared_spec_items`,
`_container_invariants`, after `load_shared`) against `bmad_ids.declared_items` on each source:

```json
{"file": "out/initiative-shop/tickets/epic-order-payment/epic-order-payment.md", "bmad_requirements_section": ["E01-REQ-01", "E01-REQ-02", "E01-REQ-03", "E01-REQ-04", "E01-REQ-05", "E01-REQ-06"], "bmad_invariants_section": ["INV-1", "INV-2"], "bmad_declared_spec_items": ["E01-REQ-01", "E01-REQ-02", "E01-REQ-03", "E01-REQ-04", "E01-REQ-05", "E01-REQ-06"], "bmad_container_invariants": ["INV-1", "INV-2"], "r2s_declared_items": ["INV-1", "INV-2", "E01-REQ-01", "E01-REQ-02", "E01-REQ-03", "E01-REQ-04", "E01-REQ-05", "E01-REQ-06"], "same_id_set": true}
{"file": "out/initiative-shop/tickets/epic-order-payment/prd-epic-order-payment/prd-epic-order-payment.md", "bmad_requirements_section": ["E01-REQ-01", "E01-REQ-02", "E01-REQ-03", "E01-REQ-04", "E01-REQ-05", "E01-REQ-06"], "bmad_invariants_section": [], "bmad_declared_spec_items": ["E01-REQ-01", "E01-REQ-02", "E01-REQ-03", "E01-REQ-04", "E01-REQ-05", "E01-REQ-06"], "bmad_container_invariants": [], "r2s_declared_items": ["E01-REQ-01", "E01-REQ-02", "E01-REQ-03", "E01-REQ-04", "E01-REQ-05", "E01-REQ-06"], "same_id_set": true}
{"file": "out/initiative-shop/initiative-shop.md", "bmad_requirements_section": [], "bmad_invariants_section": ["INV-1", "INV-2"], "bmad_declared_spec_items": ["CAP-1"], "bmad_container_invariants": ["INV-1", "INV-2"], "r2s_declared_items": ["INV-1", "INV-2"], "same_id_set": true}
{"file": "out/initiative-shop/prd-shop/prd-shop.md", "bmad_requirements_section": [], "bmad_invariants_section": ["INV-1", "INV-2", "INV-3"], "bmad_declared_spec_items": ["CAP-1"], "bmad_container_invariants": ["INV-1", "INV-2", "INV-3"], "r2s_declared_items": ["INV-1", "INV-2", "INV-3"], "same_id_set": true}
```

Section by section the ids are the same in every file. The only difference is `CAP-1`
(`Capabilities` / `Capabilities Matrix`), which BMAD counts as a declared id and the plan's
`SOURCE_SECTIONS` leaves out (see "Section set" above).
