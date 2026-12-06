from r2s import fm
from r2s.state import Status, can_start, invalidate_from, load_state, new_state, refresh, save_state


def test_fresh_state_allows_only_step_0():
    s = new_state("t", "out/epic-t")
    assert can_start(s, 0) == (True, "")
    assert can_start(s, 1) == (False, "step 0 is not_started")


def test_unknown_step():
    assert can_start(new_state("t", "c"), 9) == (False, "unknown step 9")


def test_gate_blocks_next_step():
    s = new_state("t", "out/epic-t")
    for i in range(4):
        s.steps[i].status = Status.VERIFIED
    assert can_start(s, 4) == (False, "gate 1 not approved")
    s.steps[3].status = Status.APPROVED
    assert can_start(s, 4) == (True, "")


def test_invalidate_from_resets_later_steps():
    s = new_state("t", "out/epic-t")
    for i in range(6):
        s.steps[i].status = Status.VERIFIED
        s.steps[i].fingerprint = "x"
    invalidate_from(s, 2)
    assert s.steps[1].status is Status.VERIFIED
    assert s.steps[2].status is Status.DRAFT and s.steps[2].fingerprint is None
    assert s.steps[5].status is Status.NOT_STARTED and s.steps[5].fingerprint is None


def test_save_load_roundtrip(tmp_path):
    s = new_state("t", "out/epic-t")
    s.steps[0].status = Status.VERIFIED
    s.steps[0].fingerprint = "abc"
    save_state(tmp_path, s)
    assert load_state(tmp_path) == s


def test_refresh_clean_returns_nothing(task_repo):
    repo, task_dir, state = task_repo
    assert refresh(repo, task_dir, state) == []


def test_refresh_detects_edit(task_repo):
    repo, task_dir, state = task_repo
    (task_dir / "01-glossary.md").write_text("changed")
    assert refresh(repo, task_dir, state) == list(range(1, 9))
    assert state.steps[0].status is Status.VERIFIED and state.steps[1].status is Status.DRAFT


def test_refresh_detects_source_edit(task_repo):
    repo, task_dir, state = task_repo
    src = repo / fm.split((task_dir / "00-requirements.md").read_text())[0]["sources"][0]
    src.write_text(src.read_text() + "\n- **INV-9 — New:** The system shall x.\n")
    assert refresh(repo, task_dir, state) == list(range(9))
    assert state.steps[0].status is Status.DRAFT
