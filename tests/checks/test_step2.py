from r2s import documents
from r2s.checks.step2 import check2


def _edit(task_dir, old, new):
    f = task_dir / "02-assumptions.md"
    text = f.read_text(encoding="utf-8")
    assert old in text
    f.write_text(text.replace(old, new, 1), encoding="utf-8")


def _errors(task):
    repo, task_dir = task
    r = check2(repo, task_dir)
    assert not r.ok
    return list(r.errors)


def test_parse_assumptions(task):
    _, task_dir = task
    commands, answers = documents.parse_assumptions(task_dir)
    assert list(commands) == ["PayOrder", "CancelOrder"]
    assert list(commands["PayOrder"]) == list(documents.GAP_KEYS)
    assert commands["PayOrder"]["repeat"] == "A-001"
    assert commands["PayOrder"]["bounds"] == "n/a — the order total is fixed before payment"
    a = answers["A-001"]
    assert len(a) == 1
    assert a[0] == documents.Assumption(
        "A-001", "PayOrder/repeat",
        "The customer pressed Pay twice and was charged twice. Is that allowed?",
        "No. The second payment is rejected.")


def test_s2_missing_key(task):
    _edit(task[1], "- deadline: A-006\n", "")
    assert _errors(task) == ["S2-MISSING-KEY PayOrder/deadline"]


def test_s2_missing_command(task):
    _, task_dir = task
    f = task_dir / "02-assumptions.md"
    text = f.read_text(encoding="utf-8")
    start = text.index("## CancelOrder")
    end = text.index("## Answers")
    f.write_text(text[:start] + text[end:], encoding="utf-8")
    assert _errors(task) == ["S2-MISSING-COMMAND CancelOrder"]


def test_s2_bad_value(task):
    _edit(task[1], "- repeat: A-001", "- repeat: maybe")
    assert _errors(task) == ["S2-BAD-VALUE PayOrder/repeat"]


def test_s2_bad_value_na_without_reason(task):
    _edit(task[1], "- bounds: n/a — the order total is fixed before payment", "- bounds: n/a")
    assert _errors(task) == ["S2-BAD-VALUE PayOrder/bounds"]


def test_s2_undefined_and_duplicate(task):
    _edit(task[1], "- repeat: A-001", "- repeat: A-099")
    _edit(task[1], "- **A-010**", "- **A-001** [PayOrder/repeat]: Q: Again? — A: No.\n- **A-010**")
    errs = _errors(task)
    assert sorted(errs) == ["S2-DUPLICATE A-001", "S2-UNDEFINED A-099"]


def test_s2_empty_answer(task):
    _edit(task[1], "— A: No. The second payment is rejected.", "— A: ")
    assert _errors(task) == ["S2-EMPTY-ANSWER A-001"]


def test_s2_empty_question(task):
    _edit(task[1], "Q: The customer pressed Pay twice and was charged twice. Is that allowed? — A:", "Q: — A:")
    assert _errors(task) == ["S2-EMPTY-ANSWER A-001"]


def test_verification_tagged_assumption_needs_no_command(task):
    repo, task_dir = task
    f = task_dir / "02-assumptions.md"
    f.write_text(f.read_text(encoding="utf-8")
                 + "- **A-011** [verification/INV-1]: Q: Alloy found a refund racing a charge. "
                   "Is that allowed? — A: No. A refund waits for the charge to settle.\n",
                 encoding="utf-8")
    r = check2(repo, task_dir)
    assert r.ok, r.errors
    assert documents.parse_assumptions(task_dir)[1]["A-011"][0].tag == "verification/INV-1"


def test_missing_file(task):
    (task[1] / "02-assumptions.md").unlink()
    assert sorted(_errors(task)) == ["S2-MISSING-COMMAND CancelOrder", "S2-MISSING-COMMAND PayOrder"]


def test_s2_na_needs_em_dash(task):
    _edit(task[1], "- bounds: n/a — the order total is fixed before payment",
          "- bounds: n/a - the order total is fixed before payment")
    assert _errors(task) == ["S2-BAD-VALUE PayOrder/bounds"]


def test_s2_bad_line_in_command_section(task):
    _edit(task[1], "- repeat: A-008", "- repeat A-008")
    errs = _errors(task)
    assert errs == ["S2-BAD-LINE - repeat A-008", "S2-MISSING-KEY CancelOrder/repeat"]


def test_s2_bad_line_in_answers(task):
    _edit(task[1], "- **A-010** [CancelOrder/permission]:", "- A-010 [CancelOrder/permission]:")
    errs = _errors(task)
    assert errs[0].startswith("S2-BAD-LINE - A-010 [CancelOrder/permission]:")
    assert "S2-UNDEFINED A-010" in errs


def test_s2_bad_line_star_and_plus_markers(task):
    _edit(task[1], "- repeat: A-008", "* repeat: A-008")
    _edit(task[1], "- **A-010** [CancelOrder/permission]:", "+ **A-010** [CancelOrder/permission]:")
    errs = _errors(task)
    assert errs[0] == "S2-BAD-LINE * repeat: A-008"
    assert errs[1].startswith("S2-BAD-LINE + **A-010** [CancelOrder/permission]:")
