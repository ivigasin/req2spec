"""Lint of the agent skills: required sections, real commands, the closing rules (task 13)."""
import re
from pathlib import Path

import pytest
import yaml

from r2s import boundaries, documents, fm
from r2s.checks import step3, step5
from r2s.cli import _build_parser
from r2s.state import STEPS

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / "plugins" / "req2spec" / "skills"
RUN = 'uv run "{project-root}/_bmad/req2spec/scripts/req2spec.py"'
STEP_DIRS = {0: "intake", 1: "glossary", 2: "gaps", 3: "properties", 4: "boundaries",
             5: "automata", 6: "verification", 7: "enforcement", 8: "assembly"}
SECTIONS = ["## Before you start", "## Inputs", "## What to produce", "## Rules", "## Finish"]
GATE_OF = {3: 1, 4: 2, 8: 3}
CLOSING_RULE = ("Never edit state.json, journal.log, 00-requirements.md, 06-verification.md, "
                "the formal-spec file, story-binding.md or anything under the registry's facts "
                "folder. Never edit a PRD, a ticket, tickets.toml or a plan.")
GATE_ASK = ('Present the summary, then HALT and ask: "Approve gate {g}?" Do not continue until '
            'the architect answers.')
GATE_APPROVE = ('When the architect approves, run `{run} approve {g} --said \'<the architect\'s '
                'reply, word for word; write each \' as \'\\\'\'>\'`. Any other answer is a change request: go back into '
                'the step.')
MEMBERS = ["req2spec", *(f"req2spec-step-{n}-{name}" for n, name in STEP_DIRS.items()), "req2spec-trace"]
TEMPLATES = [
    "req2spec-step-1-glossary/template-01-glossary.md",
    "req2spec-step-2-gaps/template-02-assumptions.md",
    "req2spec-step-3-properties/template-upstream-changes.md",
    "req2spec-step-4-boundaries/template-04-boundaries.md",
    "req2spec-step-4-boundaries/template-boundaries.yaml",
    "req2spec-step-5-automata/template-05-automata.md",
    "req2spec-step-5-automata/template-model.als",
    "req2spec-step-8-assembly/template-01-scope.md",
]


def skill_text(n: int) -> str:
    return (SKILLS / f"req2spec-step-{n}-{STEP_DIRS[n]}" / "SKILL.md").read_text(encoding="utf-8")


def _section(text: str, heading: str) -> str:
    start = text.index(heading) + len(heading)
    nxt = re.search(r"^## ", text[start:], re.M)
    return text[start:start + nxt.start()] if nxt else text[start:]


@pytest.mark.parametrize("n,name", STEP_DIRS.items())
def test_step_skill(n, name):
    text = (SKILLS / f"req2spec-step-{n}-{name}" / "SKILL.md").read_text(encoding="utf-8")
    meta, _ = fm.split(text)
    assert meta["name"] == f"req2spec-step-{n}-{name}" and meta["description"].startswith("Use when")
    pos = [text.index(s) for s in SECTIONS]
    assert pos == sorted(pos)
    assert f"`{RUN} start {n}`" in text and f"`{RUN} check {n}`" in text
    assert "Never edit a PRD, a ticket, tickets.toml or a plan." in text
    for out in [o for o in STEPS[n].outputs if not o.startswith("@")]:
        assert out.rstrip("/?") in text
    if n in GATE_OF:
        assert f"`{RUN} summary {GATE_OF[n]}`" in text
        flat = " ".join(text.split())
        assert " ".join(GATE_ASK.format(g=GATE_OF[n]).split()) in flat
        assert " ".join(GATE_APPROVE.format(run=RUN, g=GATE_OF[n]).split()) in flat


@pytest.mark.parametrize("n", STEP_DIRS)
def test_rules_end_with_closing_rule(n):
    rules = _section(skill_text(n), "## Rules")
    assert " ".join(rules.split()).endswith(CLOSING_RULE)


@pytest.mark.parametrize("n", STEP_DIRS)
def test_before_you_start_and_finish(n):
    text = skill_text(n)
    assert f"`{RUN} start {n}`" in _section(text, "## Before you start")
    finish = _section(text, "## Finish")
    assert f"`{RUN} check {n}`" in finish
    if n in GATE_OF:
        assert f"`{RUN} summary {GATE_OF[n]}`" in finish
        flat = " ".join(finish.split())
        assert " ".join(GATE_ASK.format(g=GATE_OF[n]).split()) in flat
        assert " ".join(GATE_APPROVE.format(run=RUN, g=GATE_OF[n]).split()) in flat


def test_step0_uses_intake():
    assert f"`{RUN} intake`" in skill_text(0)


@pytest.mark.parametrize("n,needles", [
    (0, ["S0-CONFLICT", "Shared nouns"]),
    (1, ["Not domain statements", "[lifecycle]"]),
    (2, ["Is that allowed?", "Do not ask the PM", "repeat", "cancel", "concurrent", "failure",
         "bounds", "permission", "deadline", "irreversible"]),
    (3, ["paraphrase", "upstream-changes.md", f"`{RUN} rollback 0`", "Never invent an id"]),
    (4, ["footprint", "shared_transaction", "saga", "reconciliation"]),
    (5, ["for 4 but 10 steps", "witness_", "model/negative/"]),
    (6, ["S6-COUNTEREXAMPLE", f"`{RUN} rollback 3`", f"`{RUN} rollback 5`", f"`{RUN} rollback 2`",
         "Never weaken a property on your own."]),
    (7, ["L2: ", "type", "storage_constraint", "transition", "pre_action_check",
         "journal_observer", "reconciliation", "L5"]),
    (8, [f"`{RUN} assemble`", "spec-parts/01-scope.md", "bmad-agent-po", "companions:", "context:"]),
])
def test_step_specific_rules(n, needles):
    rules = _section(skill_text(n), "## Rules")
    for needle in needles:
        assert needle in rules, needle


@pytest.mark.parametrize("member", MEMBERS)
def test_no_signing_left(member):
    text = (SKILLS / member / "SKILL.md").read_text(encoding="utf-8")
    for word in ("trustedKey", "allowed_signers", "tag -s", "ssh-keygen", "signed tag"):
        assert word not in text, (member, word)


def test_orchestrator():
    text = (SKILLS / "req2spec" / "SKILL.md").read_text(encoding="utf-8")
    assert f"`{RUN} status`" in text and "treat its module boundaries as binding" in text
    assert "_bmad/custom/bmad-agent-architect.toml" in text
    assert ("When the active container has a formal-spec-* companion, read it before anything else; "
            "cite its property ids in every AD-n; treat its module boundaries as binding, and ask the "
            "architect to reopen req2spec gate 2 to change them.") in text
    assert f"`{RUN} init`" in text and "req2spec-trace" in text
    for g in (1, 2, 3):
        assert f"`{RUN} approve {g} --said '<the architect's reply, word for word; write each ' as '\\''>'`" in text
    assert "Approve gate" in text and "HALT" in text
    assert "after John, the PM (`bmad-agent-pm`)" in text  # the ordering that bmod.toml cannot carry


def test_step6_counterexample_command():
    rules = _section(skill_text(6), "## Rules")
    assert 'exec -q -f -c <Alloy name> -o "<scratch folder>"' in rules
    assert "<scratch folder>/receipt.json" in rules and "commands.<Alloy name>.solution" in rules


def test_trace_skill():
    text = (SKILLS / "req2spec-trace" / "SKILL.md").read_text(encoding="utf-8")
    assert f"`{RUN} trace`" in text
    for code in ("TR-UNBOUND", "TR-NO-CONTEXT"):
        assert code in text
    assert "Never edit a PRD, a ticket, tickets.toml or a plan." in text


def test_record_stub():
    text = (SKILLS / "bmod-req2spec" / "SKILL.md").read_text(encoding="utf-8")
    assert fm.split(text)[0]["name"] == "bmod-req2spec"
    assert "bmad setup req2spec" in text


@pytest.mark.parametrize("member", MEMBERS)
def test_skill_frontmatter(member):
    meta, body = fm.split((SKILLS / member / "SKILL.md").read_text(encoding="utf-8"))
    assert meta["name"] == member
    assert meta["description"].startswith("Use when")
    assert body.strip()


def _commands():
    sub = next(a for a in _build_parser()._actions if a.dest == "command")
    return set(sub.choices)


_RUN_USE = re.compile(re.escape(RUN) + r"((?:\s+--[a-z-]+(?:\s+<[^>]+>|\s+\S+)?)*)\s+([a-z]+)([^`\n]*)")


@pytest.mark.parametrize("member", MEMBERS)
def test_commands_are_real(member):
    """Every `RUN <command>` names a real subcommand with real flags; no other invocation form."""
    text = (SKILLS / member / "SKILL.md").read_text(encoding="utf-8")
    commands = _commands()
    uses = _RUN_USE.findall(text)
    assert uses, member
    for pre, cmd, rest in uses:
        assert cmd in commands, (member, cmd)
        for flag in re.findall(r"--[a-z-]+", pre):
            assert flag in ("--container", "--project-root"), (member, flag)
        for flag in re.findall(r"--[a-z-]+", rest):
            assert cmd in ("trace", "approve") and flag == {"trace": "--json", "approve": "--said"}[cmd], (member, cmd, flag)
        if cmd in ("start", "check", "rollback"):
            assert re.match(r"\s+[0-8]\b", rest), (member, cmd, rest)
        if cmd in ("summary", "approve"):
            assert re.match(r"\s+[1-3]\b", rest), (member, cmd, rest)


_BARE = re.compile(r"`((?:start|check|rollback|summary|approve)\s+[0-9]\S*)`")


@pytest.mark.parametrize("doc", [f"{m}/SKILL.md" for m in MEMBERS] + ["bmod-req2spec/help/req2spec.md"])
def test_no_bare_commands(doc):
    """A command is always written as a full line (`uv run ".../req2spec.py" rollback 3`), never as
    a bare `rollback 3`, `check 6` or `start 0` the agent could not run as written."""
    text = (SKILLS / doc).read_text(encoding="utf-8")
    assert not _BARE.findall(text), (doc, _BARE.findall(text))


@pytest.mark.parametrize("member", ["req2spec", *(f"req2spec-step-{n}-{STEP_DIRS[n]}" for n in GATE_OF)])
def test_agent_approves_only_on_the_architects_word(member):
    text = " ".join((SKILLS / member / "SKILL.md").read_text(encoding="utf-8").split())
    assert "Never run the approve command unless the architect has just approved in this conversation." in text


def test_no_skill_uses_reserved_prefix():
    assert not [d.name for d in SKILLS.iterdir() if d.name.startswith("bmad-")]


@pytest.mark.parametrize("rel", TEMPLATES)
def test_templates_exist(rel):
    f = SKILLS / rel
    assert f.is_file() and f.read_text(encoding="utf-8").strip()


@pytest.mark.parametrize("rel", TEMPLATES)
def test_templates_are_named_in_their_skill(rel):
    folder, name = rel.split("/")
    assert name in (SKILLS / folder / "SKILL.md").read_text(encoding="utf-8")


def _task_dir_with(tmp_path, name, src):
    d = tmp_path / "formal-spec-x"
    d.mkdir(exist_ok=True)
    (d / name).write_text((SKILLS / src).read_text(encoding="utf-8"), encoding="utf-8")
    return d


def test_template_glossary_parses(tmp_path):
    d = _task_dir_with(tmp_path, "01-glossary.md", TEMPLATES[0])
    g = documents.parse_glossary(d)
    assert g.sections_in_order == documents.GLOSSARY_SECTIONS and not g.bad_lines
    assert g.lifecycle_entities and g.not_domain
    assert all(refs for terms in g.terms.values() for refs in terms.values())


def test_template_assumptions_parse(tmp_path):
    d = _task_dir_with(tmp_path, "02-assumptions.md", TEMPLATES[1])
    commands, answers = documents.parse_assumptions(d)
    assert not documents.assumption_bad_lines(d)
    assert commands and all(set(k) == set(documents.GAP_KEYS) for k in commands.values())
    assert answers and all(a.question and a.answer for defs in answers.values() for a in defs)


def test_template_upstream_changes_parses(tmp_path):
    d = _task_dir_with(tmp_path, "upstream-changes.md", TEMPLATES[2])
    ids, bad = step3._upstream(d)
    assert ids and not bad


def test_template_boundaries_parse(tmp_path):
    d = _task_dir_with(tmp_path, "boundaries.yaml", TEMPLATES[4])
    b = boundaries.load_boundaries(d)
    assert 2 <= len(b.variants) <= 3 and b.chosen in {v.name for v in b.variants}
    doc = (SKILLS / TEMPLATES[3]).read_text(encoding="utf-8")
    for v in b.variants:
        assert f"## Variant {v.name}" in doc
    assert "## Decision" in doc
    assert yaml.safe_load((SKILLS / TEMPLATES[4]).read_text(encoding="utf-8"))["crosscutting_mechanisms"]


def test_template_automata_parses():
    sections = step5._sections((SKILLS / TEMPLATES[5]).read_text(encoding="utf-8"))
    assert sections
    for lines in sections.values():
        assert step5._table_ok(lines) and step5._forbidden_ok(lines)


def test_template_model_has_the_parity_commands():
    text = step5.strip_comments((SKILLS / TEMPLATES[6]).read_text(encoding="utf-8"))
    names = step5._ASSERT_RE.findall(text)
    assert names
    for n in names:
        assert n in step5._CHECK_RE.findall(text) and f"witness_{n}" in step5._RUN_RE.findall(text)
    assert "for 4 but 10 steps" in text
