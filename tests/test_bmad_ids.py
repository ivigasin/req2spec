import pytest

from r2s import paths
from r2s.bmad_ids import ID_RE, body_of, collect, declared_items, discover_sources


@pytest.mark.parametrize("tok,ok", [("INV-1", True), ("E01-REQ-03", True), ("REQ-12", True), ("CAP-2", True),
                                    ("OKR-1", True), ("E2E", False), ("SHA-256", True), ("inv-1", False)])
def test_id_re(tok, ok):
    assert bool(ID_RE.match(tok)) is ok


def test_declared_items_list_table_and_fence():
    md = ("## Requirements\n\n- **E01-REQ-01 — Pay:** WHEN x, the system shall y.\n"
          "  - SHA-256 is used\n\n| ID | Clause |\n| --- | --- |\n| E01-REQ-02 | The system shall z. |\n\n"
          "```\n- **E01-REQ-99 — fenced:** ignored\n```\n\n## Notes\n\n- **E01-REQ-98 — outside:** ignored\n")
    assert [i for i, _ in declared_items(md)] == ["E01-REQ-01", "E01-REQ-02"]
    assert declared_items(md)[0][1] == "Pay: WHEN x, the system shall y."
    assert declared_items(md)[1][1] == "The system shall z."


def test_declared_items_comments_separators_and_order():
    md = ("---\ntemplate: prd\n---\n## Invariants\n<!-- - **INV-9 — hidden:** in a comment -->\n"
          "- **INV-1 — Once:** Each   order shall be\tcharged once.\n"
          "- INV-2: plain `code` text.\n"
          "- INV-3 - dash separated.\n"
          "- INV-4 (OKR-1) — with a tag.\n"
          "- INV-5 no separator, not declared.\n"
          "1. INV-6: numbered item.\n"
          "## Requirements\n\n- **REQ-01 — First:** The system shall a.\n")
    assert declared_items(md) == [
        ("INV-1", "Once: Each order shall be charged once."),
        ("INV-2", "plain code text."),
        ("INV-3", "dash separated."),
        ("INV-4", "(OKR-1) — with a tag."),
        ("INV-6", "numbered item."),
        ("REQ-01", "First: The system shall a."),
    ]


def test_declared_items_document_order_and_first_section_only():
    md = ("## Requirements\n- REQ-01: a.\n## Invariants\n- INV-1: b.\n"
          "## Requirements\n- REQ-02: ignored, BMAD reads the first section of a name only.\n")
    assert [i for i, _ in declared_items(md)] == ["REQ-01", "INV-1"]


def test_discover_sources_walks_up(shop):
    repo, c = shop
    assert [paths.rel(repo, p) for p in discover_sources(repo, c)] == [
        "out/initiative-shop/tickets/epic-order-payment/epic-order-payment.md",
        "out/initiative-shop/tickets/epic-order-payment/prd-epic-order-payment/prd-epic-order-payment.md",
        "out/initiative-shop/initiative-shop.md",
        "out/initiative-shop/prd-shop/prd-shop.md"]


def test_discover_sources_ignores_other_templates(shop):
    repo, c = shop
    other = c / "arch-epic-order-payment"
    other.mkdir()
    (other / "arch-epic-order-payment.md").write_text("---\ntemplate: arch-epic\n---\n## Invariants\n- INV-7: x.\n")
    assert all("arch-epic" not in str(p) for p in discover_sources(repo, c))


def test_same_id_same_text_is_one(shop):
    items, conflicts = collect(*shop)
    assert [d.id for d in items].count("INV-1") == 1 and conflicts == []
    assert next(d for d in items if d.id == "INV-1").path.endswith("epic-order-payment.md")
    assert [d.id for d in items] == ["INV-1", "INV-2", "E01-REQ-01", "E01-REQ-02", "E01-REQ-03",
                                     "E01-REQ-04", "E01-REQ-05", "E01-REQ-06", "CAP-1", "INV-3"]
    cap = next(d for d in items if d.id == "CAP-1")
    assert (cap.path, cap.text) == ("out/initiative-shop/initiative-shop.md", "Order payment")
    assert next(d for d in items if d.id == "INV-3").path == "out/initiative-shop/prd-shop/prd-shop.md"


def test_collect_conflict_leaves_id_out(shop):
    repo, c = shop
    prd = repo / "out/initiative-shop/prd-shop/prd-shop.md"
    prd.write_text(prd.read_text().replace("charged at most once", "charged once at most"))
    items, conflicts = collect(repo, c)
    assert "INV-1" not in [d.id for d in items]
    assert conflicts == ["INV-1: out/initiative-shop/tickets/epic-order-payment/epic-order-payment.md"
                         " | out/initiative-shop/prd-shop/prd-shop.md"]


def test_declared_items_capabilities_and_constraints():
    md = ("## Capabilities\n\n| ID | Capability | Owning Children | OKRs Moved |\n| --- | --- | --- | --- |\n"
          "| CAP-1 | Order payment | E01 | OKR-1 |\n\n"
          "## Capabilities Matrix\n\n| ID | Capability | Owning Epics | OKRs Moved |\n| --- | --- | --- | --- |\n"
          "| CAP-2 | Refunds | E02 | OKR-1 |\n\n"
          "## Constraints\n\n- C1: Prices are in euro.\n- **INV-4 — Audit:** The shop shall log.\n\n"
          "## Requirements\n\n- C2: legacy constraint ids count only in Invariants and Constraints.\n"
          "- REQ-01: The system shall a.\n")
    assert declared_items(md) == [
        ("CAP-1", "Order payment"),
        ("CAP-2", "Refunds"),
        ("C1", "Prices are in euro."),
        ("INV-4", "Audit: The shop shall log."),
        ("REQ-01", "The system shall a."),
    ]


def test_legacy_constraint_id_in_invariants():
    assert [i for i, _ in declared_items("## Invariants\n- C3: x.\n")] == ["C3"]


def test_body_of_follows_bmad_frontmatter_split():
    assert body_of("---\ntemplate: [prd\n---\n## Invariants\n") == "## Invariants\n"  # YAML not parsed
    assert body_of("---\ntemplate: prd\n## Invariants\n") == "---\ntemplate: prd\n## Invariants\n"
    assert body_of("\ufeff---\na: 1\n---\nbody") == "body"
    assert body_of("no frontmatter") == "no frontmatter"


def test_run_with_broken_frontmatter_is_not_a_source(shop):
    repo, c = shop
    run = c / "prd-epic-broken"
    run.mkdir()
    (run / "prd-epic-broken.md").write_text("---\ntemplate: [prd-epic\n---\n## Invariants\n- INV-8: x.\n")
    before = [paths.rel(repo, p) for p in discover_sources(repo, c)]
    assert all("broken" not in p for p in before) and len(before) == 4
    assert "INV-8" not in [d.id for d in collect(repo, c)[0]]


def test_container_file_with_broken_frontmatter_still_declares(shop):
    repo, c = shop
    own = c / "epic-order-payment.md"
    own.write_text(own.read_text().replace("risk: medium", "risk: [medium"))
    items, conflicts = collect(repo, c)
    assert conflicts == []
    assert next(d for d in items if d.id == "INV-1").path.endswith("epic-order-payment.md")


EPIC = "out/initiative-shop/tickets/epic-order-payment/epic-order-payment.md"


def test_capability_rows_nearest_wins_without_conflict(shop):
    """Initiative and PRD capability rows differ in every cell but the id (as the BMAD templates'
    columns do); the epic's own row is the nearest wording."""
    repo, c = shop
    ini = repo / "out/initiative-shop/initiative-shop.md"
    ini.write_text(ini.read_text().replace("| CAP-1 | Order payment | E01 | OKR-1 |",
                                           "| CAP-1 | Paying for orders | E01 (epic-order-payment) | OKR-1, OKR-2 |"))
    prd = repo / "out/initiative-shop/prd-shop/prd-shop.md"
    prd.write_text(prd.read_text().replace("| CAP-1 | Order payment | E01 | OKR-1 |",
                                           "| **CAP-1** | Checkout payment | E01, E02 | none |"))
    own = c / "epic-order-payment.md"
    own.write_text(own.read_text().replace(
        "## Requirements\n", "## Capabilities\n\n| ID | Capability | Owning Stories |\n| --- | --- | --- |\n"
                             "| CAP-1 | Order payment for one order | S1 |\n\n"
                             "## Capabilities Matrix\n\n| ID | Capability |\n| --- | --- |\n"
                             "| CAP-1 | Third wording in the same file |\n\n## Requirements\n"))
    items, conflicts = collect(repo, c)
    assert conflicts == []
    cap = next(d for d in items if d.id == "CAP-1")
    assert (cap.path, cap.text) == (EPIC, "Order payment for one order")


def test_nearer_capability_row_does_not_hide_strict_conflict(shop):
    """The epic names INV-9 in a capability row; the initiative and the shop PRD declare INV-9 as
    invariants with different text. That strict-vs-strict disagreement is still a conflict."""
    repo, c = shop
    own = c / "epic-order-payment.md"
    own.write_text(own.read_text().replace(
        "## Requirements\n", "## Capabilities\n\n| ID | Capability |\n| --- | --- |\n"
                             "| INV-9 | Refunds |\n\n## Requirements\n"))
    ini = repo / "out/initiative-shop/initiative-shop.md"
    ini.write_text(ini.read_text().replace(
        "## Invariants\n", "## Invariants\n\n- **INV-9 — Refund:** A refund never exceeds the charge.\n"))
    prd = repo / "out/initiative-shop/prd-shop/prd-shop.md"
    prd.write_text(prd.read_text().replace(
        "## Invariants\n", "## Invariants\n\n- **INV-9 — Refund:** A refund is issued within a day.\n"))
    items, conflicts = collect(repo, c)
    assert "INV-9" not in [d.id for d in items]
    assert conflicts == ["INV-9: out/initiative-shop/initiative-shop.md | out/initiative-shop/prd-shop/prd-shop.md"]


def test_same_file_strict_sections_conflict(shop):
    repo, c = shop
    own = c / "epic-order-payment.md"
    own.write_text(own.read_text().replace(
        "## Requirements\n", "## Constraints\n\n- **INV-1 — Charge once:** Each order shall be charged once.\n\n"
                             "## Requirements\n"))
    items, conflicts = collect(repo, c)
    assert "INV-1" not in [d.id for d in items]
    assert conflicts == [f"INV-1: {EPIC} | {EPIC}"]


def test_same_file_identical_text_is_one(shop):
    repo, c = shop
    own = c / "epic-order-payment.md"
    own.write_text(own.read_text().replace(
        "## Requirements\n", "## Constraints\n\n- **INV-1 — Charge once:** Each order shall be charged at most once.\n\n"
                             "## Requirements\n"))
    items, conflicts = collect(repo, c)
    assert conflicts == [] and [d.id for d in items].count("INV-1") == 1
