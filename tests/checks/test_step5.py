import pytest
import yaml

from r2s import registry
from r2s.checks import CHECKS
from r2s.checks.step5 import check5

TASK = "epic-order-payment"


def _edit(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def _errors(task_repo):
    r = check5(*task_repo[:2])
    assert not r.ok
    return list(r.errors)


def test_registered():
    assert CHECKS[5] is check5


def test_step5_valid(task_repo):
    r = check5(*task_repo[:2])
    assert r.ok, r.errors


def test_s5_no_automaton(task_repo):
    _, task_dir, _ = task_repo
    _edit(task_dir / "05-automata.md", "## Order", "## Basket")
    assert _errors(task_repo) == ["S5-NO-AUTOMATON Order"]


def test_s5_no_automata_file(task_repo):
    _, task_dir, _ = task_repo
    (task_dir / "05-automata.md").unlink()
    assert _errors(task_repo) == ["S5-NO-AUTOMATON Order"]


def test_s5_table_header(task_repo):
    _, task_dir, _ = task_repo
    _edit(task_dir / "05-automata.md", "| From | Command/Event | Guard | To |",
          "| From | Event | Guard | To |")
    assert _errors(task_repo) == ["S5-TABLE Order"]


def test_s5_table_without_rows(task_repo):
    _, task_dir, _ = task_repo
    f = task_dir / "05-automata.md"
    lines = [ln for ln in f.read_text(encoding="utf-8").split("\n")
             if not ln.startswith("| Open") and not ln.startswith("| Paid")]
    f.write_text("\n".join(lines), encoding="utf-8")
    assert _errors(task_repo) == ["S5-TABLE Order"]


def test_s5_forbidden(task_repo):
    _, task_dir, _ = task_repo
    _edit(task_dir / "05-automata.md", "Forbidden:", "Not allowed:")
    assert _errors(task_repo) == ["S5-FORBIDDEN Order"]


def test_s5_no_assert(task_repo):
    _, task_dir, _ = task_repo
    _edit(task_dir / "model" / "order.als", "assert E01_REQ_04 {", "assert Renamed {")
    errors = _errors(task_repo)
    assert "S5-NO-ASSERT E01-REQ-04" in errors
    assert "S5-EXTRA-ASSERT Renamed" in errors


def test_s5_dup_assert(task_repo):
    _, task_dir, _ = task_repo
    (task_dir / "model" / "other.als").write_text("assert INV_1 { always (no Order) }\n", encoding="utf-8")
    assert _errors(task_repo) == ["S5-DUP-ASSERT INV-1"]


def test_s5_extra_assert(task_repo):
    _, task_dir, _ = task_repo
    with (task_dir / "model" / "order.als").open("a", encoding="utf-8") as f:
        f.write("assert Sneaky {}\n")
    assert _errors(task_repo) == ["S5-EXTRA-ASSERT Sneaky"]


def test_s5_assert_in_comment_is_ignored(task_repo):
    _, task_dir, _ = task_repo
    with (task_dir / "model" / "order.als").open("a", encoding="utf-8") as f:
        f.write("// assert Sneaky {}\n/* assert Other {} */\n")
    assert check5(*task_repo[:2]).ok


def test_s5_no_check(task_repo):
    _, task_dir, _ = task_repo
    _edit(task_dir / "model" / "order.als", "check INV_1 for 4 but 10 steps\n", "")
    assert _errors(task_repo) == ["S5-NO-CHECK INV-1"]


def test_s5_no_witness(task_repo):
    _, task_dir, _ = task_repo
    _edit(task_dir / "model" / "order.als", "run witness_INV_1", "run witnessed_INV_1")
    assert _errors(task_repo) == ["S5-NO-WITNESS INV-1"]


def test_s5_no_negative(task_repo):
    _, task_dir, _ = task_repo
    (task_dir / "model" / "negative" / "E01_REQ_04.als").unlink()
    assert _errors(task_repo) == ["S5-NO-NEGATIVE E01-REQ-04"]


def test_s5_z3_property_needs_nothing_in_the_model(task_repo):
    repo, _, _ = task_repo
    reg = registry.load_registry(repo)
    assert any(p.id == "INV-2" and p.formal_lang == "z3" for p in reg.properties)
    assert check5(*task_repo[:2]).ok


def test_s5_only_the_tasks_own_properties(task_repo):
    repo, _, _ = task_repo
    f = repo / "out" / "req2spec-registry" / "properties.yaml"
    data = yaml.safe_load(f.read_text(encoding="utf-8"))
    other = dict(next(p for p in data["properties"] if p["id"] == "INV-1"), task="epic-other", id="INV-9")
    data["properties"].append(other)
    f.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    assert check5(*task_repo[:2]).ok


def test_s5_negative_without_own_check(task_repo):
    _, task_dir, _ = task_repo
    f = task_dir / "model" / "negative" / "INV_1.als"
    f.write_text(f.read_text().replace("check INV_1 for 4 but 10 steps\n", ""))
    assert _errors(task_repo) == ["S5-NO-NEGATIVE INV-1"]


def test_s5_assert_on_the_same_line_as_a_predicate(task_repo):
    _, task_dir, _ = task_repo
    with (task_dir / "model" / "order.als").open("a", encoding="utf-8") as f:
        f.write("pred p {} assert SameLine {}\n")
    assert _errors(task_repo) == ["S5-EXTRA-ASSERT SameLine"]


def test_s5_labelled_commands(task_repo):
    _, task_dir, _ = task_repo
    f = task_dir / "model" / "order.als"
    f.write_text(f.read_text().replace("check INV_1 for", "c1: check INV_1 for")
                 .replace("run witness_INV_1", "w1: run witness_INV_1"))
    assert check5(*task_repo[:2]).ok


def test_s5_assert_after_a_block_comment(task_repo):
    _, task_dir, _ = task_repo
    with (task_dir / "model" / "order.als").open("a", encoding="utf-8") as f:
        f.write("/* c */ assert Sneaky {}\n")
    assert _errors(task_repo) == ["S5-EXTRA-ASSERT Sneaky"]


@pytest.mark.parametrize("rel", ["model/.x.als", "model/.hidden/y.als", "model/negative/.z.als"])
def test_s5_hidden_model_file(task_repo, rel):
    f = task_repo[1] / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("sig X {}\n")
    r = check5(*task_repo[:2])
    assert any(e.startswith("S5-HIDDEN") for e in r.errors), r.errors


def test_s5_editor_litter_is_not_hidden_model(task_repo):
    model = task_repo[1] / "model"
    for name in (".DS_Store", ".order.als.swp", "order.als~"):
        (model / name).write_text("junk")
    assert check5(*task_repo[:2]).ok
