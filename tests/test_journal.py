from r2s import journal


def test_journal_roundtrip(tmp_path):
    journal.append(tmp_path, "agent", "check", step=0, fingerprint="abc")
    (e,) = journal.read(tmp_path)
    assert (e["actor"], e["action"], e["step"], e["fingerprint"]) == ("agent", "check", 0, "abc")
    assert e["gate"] is None
    assert e["ts"].endswith("+00:00") or e["ts"].endswith("Z")


def test_journal_appends_in_order_and_empty_read(tmp_path):
    assert journal.read(tmp_path) == []
    journal.append(tmp_path, "a", "one")
    journal.append(tmp_path, "b", "two", gate=1)
    assert [e["action"] for e in journal.read(tmp_path)] == ["one", "two"]
    assert journal.read(tmp_path)[1]["gate"] == 1
