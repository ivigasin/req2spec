import pytest

from r2s import paths
from r2s.bmad_ids import ID_RE, collect, declared_items, discover_sources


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
                                     "E01-REQ-04", "E01-REQ-05", "E01-REQ-06", "INV-3"]
    assert next(d for d in items if d.id == "INV-3").path == "out/initiative-shop/prd-shop/prd-shop.md"


def test_collect_conflict_leaves_id_out(shop):
    repo, c = shop
    prd = repo / "out/initiative-shop/prd-shop/prd-shop.md"
    prd.write_text(prd.read_text().replace("charged at most once", "charged once at most"))
    items, conflicts = collect(repo, c)
    assert "INV-1" not in [d.id for d in items]
    assert conflicts == ["INV-1: out/initiative-shop/tickets/epic-order-payment/epic-order-payment.md"
                         " | out/initiative-shop/prd-shop/prd-shop.md"]
