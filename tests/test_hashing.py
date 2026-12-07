from r2s import fm, paths
from r2s.hashing import step_fingerprint
from r2s.paths import run_dir
from r2s.state import STEPS


def test_fingerprint_none_when_output_missing(project):
    assert step_fingerprint(project[0], run_dir(project[1]), STEPS[0]) is None


def test_fingerprint_stable_and_content_sensitive(task_repo):
    repo, task_dir, _ = task_repo
    a = step_fingerprint(repo, task_dir, STEPS[1])
    assert a == step_fingerprint(repo, task_dir, STEPS[1])
    (task_dir / "01-glossary.md").write_text("other")
    assert step_fingerprint(repo, task_dir, STEPS[1]) != a


def test_missing_source_hashes_as_missing(task_repo):
    repo, task_dir, _ = task_repo
    before = step_fingerprint(repo, task_dir, STEPS[0])
    src = repo / fm.split((task_dir / "00-requirements.md").read_text())[0]["sources"][0]
    src.unlink()
    after = step_fingerprint(repo, task_dir, STEPS[0])
    assert after is not None and after != before


def test_optional_file_absent_then_present_changes_fingerprint(task_repo):
    repo, task_dir, _ = task_repo
    absent = step_fingerprint(repo, task_dir, STEPS[3])
    assert absent is not None
    (task_dir / "upstream-changes.md").write_text("# Upstream\n")
    present = step_fingerprint(repo, task_dir, STEPS[3])
    assert present != absent
    (task_dir / "upstream-changes.md").write_text("# Upstream 2\n")
    assert step_fingerprint(repo, task_dir, STEPS[3]) != present


def test_registry_projection_feeds_fingerprint(task_repo):
    repo, task_dir, _ = task_repo
    before = step_fingerprint(repo, task_dir, STEPS[3])
    reg_file = repo / "out" / "req2spec-registry" / "properties.yaml"
    reg_file.write_text(reg_file.read_text().replace("An order is charged at most once.",
                                                     "An order is charged exactly once."))
    assert step_fingerprint(repo, task_dir, STEPS[3]) != before


def _make_spec(task_dir, meta, body):
    parts = task_dir / "spec-parts"
    parts.mkdir(exist_ok=True)
    (parts / "01-scope.md").write_text("# Scope\n")
    paths.spec_path(task_dir).write_text(fm.join(meta, body))


def test_spec_fingerprint_ignores_status_and_updated(task_repo):
    repo, task_dir, _ = task_repo
    _make_spec(task_dir, {"title": "T", "status": "draft", "updated": "2026-01-01"}, "Body\n")
    base = step_fingerprint(repo, task_dir, STEPS[8])
    assert base is not None
    _make_spec(task_dir, {"title": "T", "status": "approved", "updated": "2026-02-02"}, "Body\n")
    assert step_fingerprint(repo, task_dir, STEPS[8]) == base
    _make_spec(task_dir, {"title": "T", "status": "draft", "updated": "2026-01-01"}, "Body edited\n")
    assert step_fingerprint(repo, task_dir, STEPS[8]) != base
    _make_spec(task_dir, {"title": "T2", "status": "draft", "updated": "2026-01-01"}, "Body\n")
    assert step_fingerprint(repo, task_dir, STEPS[8]) != base


def test_fingerprint_of_directory_changes_with_content(task_repo):
    repo, task_dir, _ = task_repo
    (task_dir / "05-automata.md").write_text("# Automata\n")
    assert step_fingerprint(repo, task_dir, STEPS[5]) is None  # model/ missing
    model = task_dir / "model"
    (model / "sub").mkdir(parents=True)
    assert step_fingerprint(repo, task_dir, STEPS[5]) is None  # model/ empty
    (model / "sub" / "a.als").write_text("sig A {}")
    one = step_fingerprint(repo, task_dir, STEPS[5])
    assert one is not None
    (model / "sub" / "a.als").write_text("sig B {}")
    two = step_fingerprint(repo, task_dir, STEPS[5])
    assert two != one
    (model / "b.als").write_text("sig C {}")
    assert step_fingerprint(repo, task_dir, STEPS[5]) != two


def test_declarations_feed_step_3_fingerprint(task_repo):
    repo, task_dir, _ = task_repo
    absent = step_fingerprint(repo, task_dir, STEPS[3])
    decl = repo / "out" / "req2spec-registry" / "declarations.smt2"
    decl.write_text("(declare-const x Int)\n")
    present = step_fingerprint(repo, task_dir, STEPS[3])
    assert present is not None and present != absent
    decl.write_text("(declare-const x Real)\n")
    assert step_fingerprint(repo, task_dir, STEPS[3]) != present
    decl.unlink()
    assert step_fingerprint(repo, task_dir, STEPS[3]) == absent


def test_newly_discovered_source_changes_step_0_fingerprint(task_repo):
    repo, task_dir, _ = task_repo
    before = step_fingerprint(repo, task_dir, STEPS[0])
    run = task_dir.parent / "prd-epic-order-payment"
    run.mkdir()
    (run / "prd-epic-order-payment.md").write_text(
        "---\ntemplate: prd-epic\n---\n# PRD\n\n## Requirements\n\n- **REQ-1 — X:** The system shall x.\n")
    after = step_fingerprint(repo, task_dir, STEPS[0])
    assert after is not None and after != before


def test_pair_encoding_does_not_collide(task_repo):
    """A name holding a tab and a newline cannot pose as two (name, hash) pairs."""
    import hashlib
    repo, task_dir, _ = task_repo
    (task_dir / "05-automata.md").write_text("# Automata\n")
    model = task_dir / "model"
    model.mkdir()
    (model / "a.als").write_text("X")
    (model / "z").write_text("Y")
    two = step_fingerprint(repo, task_dir, STEPS[5])
    (model / "a.als").unlink()
    (model / "z").unlink()
    h = hashlib.sha256(b"X").hexdigest()
    forged = model / f"a.als\t{h}\nmodel"
    forged.mkdir()
    (forged / "z").write_text("Y")
    assert step_fingerprint(repo, task_dir, STEPS[5]) != two


def test_model_fingerprint_ignores_dotfiles_and_swap_files(task_repo):
    repo, task_dir, _ = task_repo
    (task_dir / "05-automata.md").write_text("# Automata\n")
    model = task_dir / "model"
    (model / "negative").mkdir(parents=True)
    (model / "a.als").write_text("sig A {}")
    base = step_fingerprint(repo, task_dir, STEPS[5])
    for name in (".DS_Store", ".a.als.swp", "a.als.swp", "a.als.swo", "a.als~", "#a.als#",
                 "negative/.x.als.swp", ".hidden/b.als.swp"):
        f = model / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("junk")
    assert step_fingerprint(repo, task_dir, STEPS[5]) == base
    (model / ".hidden" / "b.als").write_text("sig B {}")   # a hidden model file is still hashed
    assert step_fingerprint(repo, task_dir, STEPS[5]) != base
