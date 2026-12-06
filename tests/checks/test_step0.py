from conftest import CliHelper
from r2s import documents, fm, paths
from r2s.checks import CHECKS
from r2s.checks.step0 import check0
from r2s.checks.step1 import check1
from r2s.checks.step2 import check2

PRD_EPIC = "out/initiative-shop/tickets/epic-order-payment/prd-epic-order-payment/prd-epic-order-payment.md"
PRD_SHOP = "out/initiative-shop/prd-shop/prd-shop.md"


def _codes(result):
    return [e.split()[0] for e in result.errors]


def _cli(shop, capsys):
    """CLI on the shop copy with step 0 started (draft)."""
    helper = CliHelper(*shop, capsys)
    assert helper("init") == 0, helper.err
    assert helper("start", "0") == 0, helper.err
    return helper


def test_checks_registered():
    assert CHECKS[0] is check0 and CHECKS[1] is check1 and CHECKS[2] is check2


def test_valid_fixture_passes(task):
    repo, task_dir = task
    for check in (check0, check1, check2):
        r = check(repo, task_dir)
        assert r.ok, r.errors


def test_committed_requirements_match_render(task):
    repo, task_dir = task
    text = (task_dir / "00-requirements.md").read_text(encoding="utf-8")
    assert text == documents.render_requirements(repo, task_dir)
    meta, body = fm.split(text)
    assert meta == {"task": "epic-order-payment",
                    "container": "out/initiative-shop/tickets/epic-order-payment",
                    "sources": ["out/initiative-shop/tickets/epic-order-payment/epic-order-payment.md",
                                PRD_EPIC, "out/initiative-shop/initiative-shop.md", PRD_SHOP]}
    assert body.startswith("# Requirements: epic-order-payment\n")
    assert "- **INV-1**: Charge once: Each order shall be charged at most once.\n" in body


def test_intake_writes_requirements(shop, capsys):
    cli = _cli(shop, capsys)
    target = cli.task_dir / "00-requirements.md"
    expected = target.read_text(encoding="utf-8")
    target.unlink()
    assert cli("intake") == 0, cli.err
    assert cli.out.strip() == "9 requirements from 4 sources"
    assert target.read_text(encoding="utf-8") == expected
    last = cli.journal[-1]
    assert (last["actor"], last["action"], last["step"]) == ("agent", "intake", 0)
    assert cli("check", "0") == 0, cli.err


def test_s0_conflict(shop_copy, capsys):
    repo, container = shop_copy
    prd = repo / PRD_SHOP
    prd.write_text(prd.read_text().replace("charged at most once", "charged once at most"))
    cli = _cli(shop_copy, capsys)
    before = (cli.task_dir / "00-requirements.md").read_bytes()
    assert cli("intake") == 1
    assert "S0-CONFLICT INV-1: " in cli.err
    assert (cli.task_dir / "00-requirements.md").read_bytes() == before
    assert all(e["action"] != "intake" for e in cli.journal)
    r = check0(repo, cli.task_dir)
    assert not r.ok
    assert f"S0-CONFLICT INV-1: {paths.rel(repo, container)}/epic-order-payment.md | {PRD_SHOP}" in r.errors


def test_s0_source_changed(shop_copy, capsys):
    repo, _ = shop_copy
    prd = repo / PRD_EPIC
    prd.write_text(prd.read_text().replace(
        "## Rules, edge cases",
        "- **E01-REQ-07 — Receipt:** WHEN a charge settles, the shop shall email a receipt.\n\n"
        "## Rules, edge cases"))
    cli = _cli(shop_copy, capsys)
    r = check0(repo, cli.task_dir)
    assert _codes(r) == ["S0-STALE"]
    assert cli("intake") == 0, cli.err
    assert check0(repo, cli.task_dir).ok
    assert "E01-REQ-07" in documents.parse_requirements(cli.task_dir)


def test_s0_hand_edit(task):
    repo, task_dir = task
    f = task_dir / "00-requirements.md"
    f.write_text(f.read_text(encoding="utf-8").replace("charged at most once", "charged at least once"),
                 encoding="utf-8")
    assert _codes(check0(repo, task_dir)) == ["S0-STALE"]


def test_s0_extra_and_missing_id(task):
    repo, task_dir = task
    f = task_dir / "00-requirements.md"
    good = f.read_text(encoding="utf-8")
    f.write_text(good + "- **INV-9**: An extra one.\n", encoding="utf-8")
    assert _codes(check0(repo, task_dir)) == ["S0-STALE"]
    f.write_text(good.replace("- **INV-3**: Audit trail: The order service shall record every order state change.\n",
                              ""), encoding="utf-8")
    assert _codes(check0(repo, task_dir)) == ["S0-STALE"]
    f.unlink()
    assert _codes(check0(repo, task_dir)) == ["S0-STALE"]


def test_s0_crlf_is_not_stale(task):
    repo, task_dir = task
    f = task_dir / "00-requirements.md"
    f.write_bytes(f.read_bytes().replace(b"\n", b"\r\n"))
    assert check0(repo, task_dir).ok


def test_s0_empty(project):
    repo, container = project
    (container / "epic-order-payment.md").write_text("# Epic\n\n## Description\n\n- INV-1: not in a source section.\n")
    task_dir = paths.run_dir(container)
    task_dir.mkdir()
    assert "S0-EMPTY" in _codes(check0(repo, task_dir))


def test_s0_no_sources(project):
    repo, container = project
    task_dir = paths.run_dir(container)
    task_dir.mkdir()
    assert _codes(check0(repo, task_dir)) == ["S0-NO-SOURCES"]


def test_non_ascii_clause_survives(shop_copy, capsys):
    repo, _ = shop_copy
    ru = "Система оплаты должна списать сумму заказа ровно один раз."
    he = "מערכת התשלום תחזיר את סכום ההזמנה."
    prd = repo / PRD_EPIC
    prd.write_text(prd.read_text(encoding="utf-8").replace(
        "## Rules, edge cases",
        f"- **E01-REQ-07 — Оплата:** {ru}\n- **E01-REQ-08 — החזר:** {he}\n\n## Rules, edge cases"),
        encoding="utf-8")
    cli = _cli(shop_copy, capsys)
    assert cli("intake") == 0, cli.err
    reqs = documents.parse_requirements(cli.task_dir)
    assert reqs["E01-REQ-07"] == f"Оплата: {ru}"
    assert reqs["E01-REQ-08"] == f"החזר: {he}"
    assert check0(repo, cli.task_dir).ok


def test_intake_requires_draft(cli):
    assert cli("intake") == 1
    assert "draft" in cli.err
    assert not (cli.task_dir / "00-requirements.md").exists()


def test_intake_refuses_verified_step(shop, capsys):
    cli = _cli(shop, capsys)
    assert cli("check", "0") == 0, cli.err
    assert cli("intake") == 1


def test_normalize():
    assert documents.normalize("  a  b\n\tc  ") == "a b c"
