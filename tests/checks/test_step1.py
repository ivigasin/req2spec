from r2s import documents
from r2s.checks.step1 import check1


def _edit(task_dir, old, new):
    f = task_dir / "01-glossary.md"
    text = f.read_text(encoding="utf-8")
    assert old in text
    f.write_text(text.replace(old, new), encoding="utf-8")


def _errors(task):
    repo, task_dir = task
    r = check1(repo, task_dir)
    assert not r.ok
    return list(r.errors)


def test_parse_glossary(task):
    _, task_dir = task
    g = documents.parse_glossary(task_dir)
    assert g.sections_in_order == documents.GLOSSARY_SECTIONS
    assert g.terms["Commands"] == {"PayOrder": ["E01-REQ-01", "E01-REQ-02", "E01-REQ-03", "INV-1"],
                                   "CancelOrder": ["E01-REQ-04", "E01-REQ-05", "INV-2"]}
    assert g.lifecycle_entities == frozenset({"Order"})
    assert g.terms["Entities"] == {"Order": ["INV-1", "INV-2", "INV-3"]}
    assert g.not_domain == {"E01-REQ-06": "telemetry for OKR-1, not domain behaviour.",
                            "CAP-1": "a capability label; its behaviour is stated by E01-REQ-01 to E01-REQ-06."}
    assert g.bad_lines == ()


def test_s1_sections_wrong_order(task):
    actors = "## Actors\n\n- **Customer** (E01-REQ-01): a person who buys from the shop.\n\n"
    _edit(task[1], actors, "")
    _edit(task[1], "## Entities", actors + "## Entities")  # Actors now before Entities
    assert [e.split()[0] for e in _errors(task)] == ["S1-SECTIONS"]


def test_s1_missing_section(task):
    _edit(task[1], "## Values\n", "")
    assert "S1-SECTIONS" in [e.split()[0] for e in _errors(task)]


def test_s1_missing_file(task):
    (task[1] / "01-glossary.md").unlink()
    assert [e.split()[0] for e in _errors(task)] == ["S1-SECTIONS"]


def test_s1_no_ref(task):
    _edit(task[1], "- **Customer** (E01-REQ-01):", "- **Customer**:")
    assert _errors(task) == ["S1-NO-REF Customer"]


def test_s1_unlinked_requirement(task):
    _edit(task[1], "(E01-REQ-04, E01-REQ-05, INV-2)", "(E01-REQ-05, INV-2)")
    assert _errors(task) == ["S1-UNLINKED E01-REQ-04"]


def test_s1_unknown_ref(task):
    _edit(task[1], "- **Customer** (E01-REQ-01)", "- **Customer** (E01-REQ-01, E01-REQ-99)")
    assert _errors(task) == ["S1-UNKNOWN-REF Customer E01-REQ-99"]


def test_s1_irreversible_not_command(task):
    _edit(task[1], "## Not domain statements",
          "- **Refund** (E01-REQ-05): money returned to the customer.\n\n## Not domain statements")
    assert _errors(task) == ["S1-IRREVERSIBLE-NOT-COMMAND Refund"]


def test_s1_not_domain_counts_as_link(task):
    _edit(task[1], "- E01-REQ-06: telemetry for OKR-1, not domain behaviour.\n", "")
    assert _errors(task) == ["S1-UNLINKED E01-REQ-06"]


def test_s1_bad_line_unbolded_command(task):
    _edit(task[1], "- **CancelOrder** (E01-REQ-04, E01-REQ-05, INV-2): a customer cancels an order.",
          "- CancelOrder (E01-REQ-04, E01-REQ-05, INV-2): a customer cancels an order.")
    errs = _errors(task)
    assert errs[0] == "S1-BAD-LINE - CancelOrder (E01-REQ-04, E01-REQ-05, INV-2): a customer cancels an order."
    assert "S1-UNLINKED E01-REQ-04" in errs


def test_s1_bad_line_star_marker(task):
    _edit(task[1], "- **CancelOrder** (E01-REQ-04, E01-REQ-05, INV-2): a customer cancels an order.",
          "* **CancelOrder** (E01-REQ-04, E01-REQ-05, INV-2): a customer cancels an order.")
    errs = _errors(task)
    assert errs[0] == "S1-BAD-LINE * **CancelOrder** (E01-REQ-04, E01-REQ-05, INV-2): a customer cancels an order."


def test_s1_bad_line_plus_marker(task):
    _edit(task[1], "- **Customer** (E01-REQ-01):", "+ **Customer** (E01-REQ-01):")
    assert _errors(task)[0].startswith("S1-BAD-LINE + **Customer**")
