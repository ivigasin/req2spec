"""Story trace (design spec 16.6). Ticket semantics mirror BMAD v7.2 `tickets.py`."""
import json
import shutil
import tomllib

import pytest

from conftest import SHOP, SHOP_CONTAINER
from r2s import paths
from r2s.gate import approve
from r2s.trace import Finding, TicketsError, load_stories, trace

# `traced` builds on `gated3`.
pytestmark = pytest.mark.tool

SPEC_REL = "out/initiative-shop/tickets/epic-order-payment/formal-spec-order-payment/formal-spec-order-payment.md"


@pytest.fixture
def registry_edit():
    """A text transform applied to the shop registry before the pipeline runs; parametrize to change it."""
    return None


@pytest.fixture
def gated_registry(tmp_path, registry_edit):
    text = (SHOP / "out" / "req2spec-registry" / "properties.yaml").read_text(encoding="utf-8")
    if registry_edit is not None:
        text = registry_edit(text)
    f = tmp_path / "shop-properties.yaml"
    f.write_text(text, encoding="utf-8")
    return f


@pytest.fixture
def traced(gated3):
    """`gated3` with gate 3 approved and the shop epic's tickets/ copied in."""
    shutil.copytree(SHOP / SHOP_CONTAINER / "tickets", gated3.container / "tickets")
    approve(gated3.repo, gated3.task_dir, 3)
    gated3.tickets = gated3.container / "tickets"
    return gated3


# --- helpers ----------------------------------------------------------------

def _toml_value(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, list):
        return "[" + ", ".join(_toml_value(x) for x in v) + "]"
    return json.dumps(str(v))


def edit_entry(t, n, **fields):
    """Set fields of [[entry]] `n` in tickets.toml (rewrites the file)."""
    f = t.tickets / "tickets.toml"
    data = tomllib.loads(f.read_text(encoding="utf-8"))
    out = []
    for e in data["entry"]:
        if e["id"] == n:
            e.update(fields)
        out.append("[[entry]]\n" + "".join(f"{k} = {_toml_value(v)}\n" for k, v in e.items()))
    f.write_text("\n".join(out), encoding="utf-8")


def write_md(t, name, meta: str, body: str = "# Story\n"):
    (t.tickets / name).write_text(f"---\n{meta.strip()}\n---\n\n{body}", encoding="utf-8")


def leaf(t, name, n, extra=""):
    write_md(t, name, f'id: {n}\ntype: story\ntitle: "Story {n}"\n{extra}')


def plan(t, name, ticket, status):
    write_md(t, name, f"title: 'Plan'\ntype: feature\nticket: {ticket}\nstatus: {status}\n", "")


def unbound(t):
    return sorted(f.subject for f in trace(t.repo, t.task_dir) if f.code == "TR-UNBOUND")


# --- the brief's tests --------------------------------------------------------

def test_clean(traced):
    assert trace(traced.repo, traced.task_dir) == []


def test_tr_unbound_invariant(traced):
    edit_entry(traced, 1, invariants=[])
    assert Finding("TR-UNBOUND", "INV-1") in trace(traced.repo, traced.task_dir)


def test_dropped_story_does_not_bind(traced):
    # a tree where story 3 is the only story that lists INV-1
    edit_entry(traced, 1, invariants=[])
    edit_entry(traced, 3, context=[SPEC_REL])
    plan_file = traced.tickets / "story-old-flow-plan.md"
    kept = plan_file.read_text()
    plan_file.unlink()                          # story 3 active: it binds INV-1
    assert trace(traced.repo, traced.task_dir) == []
    plan_file.write_text(kept)                  # story 3 dropped by its plan: INV-1 has no binder left
    assert unbound(traced) == ["INV-1"]


@pytest.mark.parametrize("registry_edit", [lambda s: s.replace("- id: E01-REQ-03\n", "- id: E01-REQ-03.2\n")])
def test_sub_id_binds_base(traced):
    edit_entry(traced, 2, covers=["E01-REQ-03.1", "E01-REQ-04", "E01-REQ-05", "E01-REQ-06"])
    findings = trace(traced.repo, traced.task_dir)
    assert findings == [], findings
    edit_entry(traced, 2, covers=["E01-REQ-04", "E01-REQ-05", "E01-REQ-06"])
    assert unbound(traced) == ["E01-REQ-03.2"]


def test_leaf_file_overrides_bindings(traced):
    edit_entry(traced, 1, invariants=[])
    leaf(traced, "story-pay.md", 1, "invariants: [INV-1]")
    assert trace(traced.repo, traced.task_dir) == []
    # replace, not union: the entry's INV-1 is gone once the leaf lists only INV-2
    edit_entry(traced, 1, invariants=["INV-1"])
    leaf(traced, "story-pay.md", 1, "invariants: [INV-2]")
    assert unbound(traced) == ["INV-1"]


def test_leaf_file_drops_an_entry_id(traced):
    # the entry binds INV-1 and E01-REQ-01; the leaf's lists replace them
    leaf(traced, "story-pay.md", 1, "invariants: []")
    assert unbound(traced) == ["INV-1"]
    leaf(traced, "story-pay.md", 1, "covers: [E01-REQ-02]")
    findings = trace(traced.repo, traced.task_dir)
    assert Finding("TR-UNBOUND", "E01-REQ-01") in findings
    (drift,) = [f for f in findings if f.code == "TR-COVERS-DRIFT"]
    assert drift.subject == "1"
    assert "E01-REQ-01, E01-REQ-02" in drift.detail and "leaf: E01-REQ-02" in drift.detail


def test_leaf_covers_equal_to_entry_is_no_drift(traced):
    leaf(traced, "story-pay.md", 1, "covers: [E01-REQ-02, E01-REQ-01]")
    assert trace(traced.repo, traced.task_dir) == []


def test_leaf_context_replaces_entry_context(traced):
    leaf(traced, "story-pay.md", 1, "context: [out/initiative-shop/prd-shop/prd-shop.md]")
    (f,) = trace(traced.repo, traced.task_dir)
    assert f.code == "TR-NO-CONTEXT" and f.subject == "1"


def test_leaf_null_list_keeps_entry_list(traced):
    leaf(traced, "story-pay.md", 1, "invariants:\ncontext: ''")
    assert trace(traced.repo, traced.task_dir) == []


def test_tr_no_context(traced):
    edit_entry(traced, 2, context=[])
    (f,) = [f for f in trace(traced.repo, traced.task_dir) if f.code == "TR-NO-CONTEXT"]
    assert f.subject == "2" and "INV-2" in f.detail


@pytest.mark.parametrize("ctx", ["{project-root}/" + SPEC_REL, "./" + SPEC_REL, "././" + SPEC_REL,
                                 "/" + SPEC_REL, SPEC_REL.replace("/", "\\")])
def test_context_prefix_normalized(traced, ctx):
    edit_entry(traced, 2, context=[ctx])
    assert trace(traced.repo, traced.task_dir) == []


def test_tr_stale_when_spec_edited(traced):
    (traced.task_dir / "01-glossary.md").write_text("# Glossary\n\nChanged.\n")
    before = (traced.task_dir / "state.json").read_bytes()
    findings = trace(traced.repo, traced.task_dir)
    assert [f.code for f in findings] == ["TR-STALE"]
    assert findings[0] == Finding("TR-STALE", "epic-order-payment", "refresh invalidated steps 1-8")
    assert (traced.task_dir / "state.json").read_bytes() == before      # refresh ran on a copy


def test_tr_stale_when_gate_3_not_approved(gated3):
    shutil.copytree(SHOP / SHOP_CONTAINER / "tickets", gated3.container / "tickets")
    (f,) = trace(gated3.repo, gated3.task_dir)
    assert f.code == "TR-STALE" and "step 8 is verified" in f.detail


def _delete_snapshot(snap):
    snap.unlink()


def _corrupt_digest(snap):
    data = json.loads(snap.read_text())
    data["digest"] = "0" * 64
    snap.write_text(json.dumps(data))


@pytest.mark.parametrize("break_it, detail", [
    (_delete_snapshot, "gate 3 not approved: no approval record"),
    (_corrupt_digest, "gate 3 not approved: files changed since approval"),
])
def test_tr_stale_when_gate_3_record_is_broken(traced, break_it, detail):
    from r2s.gate import _snapshot_file
    break_it(_snapshot_file(traced.task_dir, 3))
    before = (traced.task_dir / "state.json").read_bytes()
    (f,) = trace(traced.repo, traced.task_dir)
    assert f == Finding("TR-STALE", "epic-order-payment", detail)
    assert (traced.task_dir / "state.json").read_bytes() == before      # trace reads a copy


def test_tr_no_tickets(traced):
    shutil.rmtree(traced.tickets)
    assert [f.code for f in trace(traced.repo, traced.task_dir)] == ["TR-NO-TICKETS"]


def test_tr_no_tickets_when_no_entry(traced):
    for p in traced.tickets.iterdir():
        p.unlink()
    (traced.tickets / "tickets.toml").write_text("# nothing yet\n")
    assert [f.code for f in trace(traced.repo, traced.task_dir)] == ["TR-NO-TICKETS"]


def test_tr_not_leaf(shop):
    repo, _ = shop
    initiative = repo / "out" / "initiative-shop"
    assert [f.code for f in trace(repo, paths.run_dir(initiative))] == ["TR-NOT-LEAF"]


def test_cli_writes_binding_and_exit_codes(traced):
    binding = traced.task_dir / "story-binding.md"
    assert traced.cli("trace") == 0, traced.cli.err
    assert traced.cli.out.strip() == "trace clean: 5 properties, 2 stories"
    text = binding.read_text()
    assert "| Property | Statement | Stories |" in text and "## Findings" in text
    assert "| INV-1 | An order is charged at most once. | 1 |" in text
    assert "| E01-REQ-03 | A declined charge leaves the order open. | 2 |" in text
    edit_entry(traced, 1, invariants=[])
    assert traced.cli("trace") == 1
    assert traced.cli.out.splitlines() == ["TR-UNBOUND INV-1"]
    assert "| INV-1 | An order is charged at most once. | — |" in binding.read_text()
    assert "- TR-UNBOUND INV-1" in binding.read_text()
    assert traced.cli("trace", "--json") == 1
    assert json.loads(traced.cli.out) == [{"code": "TR-UNBOUND", "subject": "INV-1", "detail": ""}]
    edit_entry(traced, 1, invariants=["INV-1"])
    assert traced.cli("trace", "--json") == 0
    assert json.loads(traced.cli.out) == []


def test_cli_stale_detail_names_invalidated_steps(traced):
    (traced.task_dir / "01-glossary.md").write_text("# Glossary\n\nChanged.\n")
    assert traced.cli("trace") == 1
    assert traced.cli.out.startswith("TR-STALE") and "steps 1-8" in traced.cli.out


def test_trace_never_touches_bmad_files(traced):
    def snap():
        return {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in sorted(traced.container.rglob("*"))
                if p.is_file() and traced.task_dir not in p.parents}
    before = snap()
    assert before and any(p.name == "tickets.toml" for p in before)
    assert traced.cli("trace") == 0
    assert snap() == before
    edit_entry(traced, 1, invariants=[])
    before = snap()
    assert traced.cli("trace") == 1
    assert traced.cli("trace", "--json") == 1
    assert snap() == before


# --- dropped rules copied from tickets.py ------------------------------------------

def test_leaf_status_dropped_without_plan(traced):
    leaf(traced, "story-pay.md", 1, "status: dropped")
    assert unbound(traced) == ["E01-REQ-01", "INV-1"]


def test_plan_status_wins_over_leaf_status(traced):
    leaf(traced, "story-pay.md", 1, "status: dropped")
    plan(traced, "story-pay-plan.md", 1, "in-progress")
    assert trace(traced.repo, traced.task_dir) == []


def test_plan_dropped_wins_over_leaf_status(traced):
    leaf(traced, "story-pay.md", 1, "status: in-progress")
    plan(traced, "story-pay-plan.md", 1, "dropped")
    assert unbound(traced) == ["E01-REQ-01", "INV-1"]


def test_tracker_status_dropped_wins_over_plan(traced):
    leaf(traced, "story-pay.md", 1, "tracker_status: dropped")
    plan(traced, "story-pay-plan.md", 1, "in-progress")
    assert unbound(traced) == ["E01-REQ-01", "INV-1"]


def test_tracker_status_active_wins_over_dropped_plan(traced):
    leaf(traced, "story-pay.md", 1, "tracker_status: in-progress")
    plan(traced, "story-pay-plan.md", 1, "dropped")
    assert trace(traced.repo, traced.task_dir) == []


def test_any_md_with_ticket_is_a_plan(traced):
    plan(traced, "notes-for-one.md", 1, "dropped")
    assert unbound(traced) == ["E01-REQ-01", "INV-1"]


def test_plan_may_name_the_leaf_stem(traced):
    leaf(traced, "story-pay.md", 1)
    plan(traced, "story-pay-plan.md", "story-pay", "dropped")
    assert unbound(traced) == ["E01-REQ-01", "INV-1"]


def test_plan_naming_nothing_is_skipped(traced):
    plan(traced, "orphan-plan.md", 42, "dropped")
    assert trace(traced.repo, traced.task_dir) == []


def test_unlisted_leaf_story_binds(traced):
    edit_entry(traced, 1, covers=[], invariants=[])
    leaf(traced, "story-extra.md", 9,
         f"covers: [E01-REQ-01]\ninvariants: [INV-1]\ncontext: [{SPEC_REL}]")
    assert trace(traced.repo, traced.task_dir) == []
    ids = [s.id for s in load_stories(traced.repo, traced.container)]
    assert ids == ["1", "2", "3", "9"]


def test_load_stories_fixture(traced):
    stories = {s.id: s for s in load_stories(traced.repo, traced.container)}
    assert stories["3"].dropped and not stories["1"].dropped and not stories["2"].dropped
    assert stories["2"].covers == ("E01-REQ-03", "E01-REQ-04", "E01-REQ-05", "E01-REQ-06")
    assert stories["2"].invariants == ("INV-2",) and stories["2"].context == (SPEC_REL,)


def test_cli_unreadable_tickets(traced):
    (traced.tickets / "tickets.toml").write_text("[[entry]\nid = \n")
    assert traced.cli("trace") == 1
    assert traced.cli.out.startswith("TR-BAD-TICKETS epic-order-payment: tickets.toml:")
    assert (traced.task_dir / "story-binding.md").is_file()


# --- trees tickets.py refuses: TR-BAD-TICKETS, never fail open -------------------

def _bad(t):
    with pytest.raises(TicketsError):
        trace(t.repo, t.task_dir)
    assert t.cli("trace") == 1
    assert t.cli.out.startswith("TR-BAD-TICKETS epic-order-payment: ")
    assert len(t.cli.out.splitlines()) == 1


def test_bad_unclosed_leaf_frontmatter(traced):
    (traced.tickets / "story-pay.md").write_text("---\nid: 1\ntype: story\nstatus: dropped\n")
    _bad(traced)


def test_bad_unknown_leaf_status(traced):
    leaf(traced, "story-pay.md", 1, "status: Dropped")
    _bad(traced)


def test_bad_unknown_tracker_status(traced):
    leaf(traced, "story-pay.md", 1, "tracker_status: gone")
    _bad(traced)


@pytest.mark.parametrize("key", ["covers", "invariants", "context"])
def test_bad_non_list_in_tickets_toml(traced, key):
    edit_entry(traced, 1, **{key: "E01-REQ-01"})
    _bad(traced)


def test_bad_entry_type(traced):
    edit_entry(traced, 1, type="epic")
    _bad(traced)


def test_bad_yaml_is_one_line(traced):
    write_md(traced, "notes.md", ": : :")
    _bad(traced)


def test_stale_wins_over_bad_tickets(traced):
    (traced.tickets / "tickets.toml").write_text("[[entry]\n")
    (traced.task_dir / "01-glossary.md").write_text("# Glossary\n\nChanged.\n")
    assert [f.code for f in trace(traced.repo, traced.task_dir)] == ["TR-STALE"]


def test_not_leaf_needs_no_toml_parse(shop):
    repo, _ = shop
    initiative = repo / "out" / "initiative-shop"
    (initiative / "tickets" / "tickets.toml").write_text("[[epic]]\nid = \n")    # broken TOML
    assert [f.code for f in trace(repo, paths.run_dir(initiative))] == ["TR-NOT-LEAF"]


# --- CLI without a task state ----------------------------------------------------

@pytest.mark.parametrize("as_json", [False, True])
def test_cli_not_leaf(shop, capsys, as_json):
    from conftest import CliHelper
    repo, _ = shop
    cli = CliHelper(repo, repo / "out" / "initiative-shop", capsys)
    assert cli("trace", *(["--json"] if as_json else [])) == 1
    if as_json:
        (f,) = json.loads(cli.out)
        assert f["code"] == "TR-NOT-LEAF" and f["subject"] == "initiative-shop"
    else:
        assert cli.out.startswith("TR-NOT-LEAF initiative-shop: ") and len(cli.out.splitlines()) == 1
    assert not (cli.task_dir / "story-binding.md").exists()


@pytest.mark.parametrize("as_json", [False, True])
def test_cli_not_initialised(shop, capsys, as_json):
    from conftest import CliHelper
    repo, container = shop
    cli = CliHelper(repo, container, capsys)
    assert not (cli.task_dir / "state.json").exists()
    assert cli("trace", *(["--json"] if as_json else [])) == 1
    want = {"code": "TR-STALE", "subject": "epic-order-payment", "detail": "not initialised"}
    if as_json:
        assert json.loads(cli.out) == [want]
    else:
        assert cli.out == "TR-STALE epic-order-payment: not initialised\n"
    assert not (cli.task_dir / "story-binding.md").exists()
    assert not (cli.task_dir / "state.json").exists()
