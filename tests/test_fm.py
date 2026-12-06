from r2s import fm


def test_frontmatter_roundtrip():
    meta, body = fm.split("---\ntitle: x\nstatus: draft\n---\n# H\n")
    assert meta == {"title": "x", "status": "draft"} and body == "# H\n"
    assert fm.split(fm.join(meta, body)) == (meta, body)


def test_no_frontmatter():
    assert fm.split("# H\n") == ({}, "# H\n")
