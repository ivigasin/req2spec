"""Assembly of the formal specification file and its traceability facts (design spec 8.7, 16.5)."""
from __future__ import annotations

import re
import shutil
from datetime import date
from pathlib import Path

from . import boundaries, documents, fm, paths, registry

SPEC_HEADINGS = ("## 1. Task and scope", "## 2. Glossary", "## 3. Modules", "## 4. State machines",
                 "## 5. Properties by module", "## 6. Cross-cutting properties",
                 "## 7. Architect assumptions", "## 8. Required checks", "## 9. Story binding",
                 "## Appendix A. Traceability", "## Appendix B. Formal part")
SCOPE_PART = "spec-parts/01-scope.md"
STORY_BINDING = ("Stories are bound to these properties by BMAD. Run `req2spec.py trace`; "
                 "the result is in `story-binding.md` beside this file.")
LOG_HEADER = "| Property | Tool | Command | Scope | Result |"
TRACE_DIR = ".trace"  # the variant-name regex rejects a leading dot, so no variant can collide


class MissingPart(Exception):
    """spec-parts/01-scope.md is missing or empty."""


def _cell(s: object) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def _row(*cells: object) -> str:
    return "| " + " | ".join(_cell(c) for c in cells) + " |"


def _table(header: tuple[str, ...], rows: list[tuple]) -> list[str]:
    return [_row(*header), "|" + "---|" * len(header), *(_row(*r) for r in rows)]


def _read(f: Path) -> str | None:
    return f.read_text(encoding="utf-8").replace("\r\n", "\n") if f.is_file() else None


def scope_part(task_dir: Path) -> str:
    text = _read(task_dir / SCOPE_PART)
    if text is None or not text.strip():
        raise MissingPart(f"S8-PARTS {SCOPE_PART} is missing or empty")
    return text.strip("\n")


def _task_props(repo: Path, task: str) -> list[registry.Property]:
    return sorted((p for p in registry.load_registry(repo).properties if p.task == task),
                  key=lambda p: p.id)


def _chosen(b: boundaries.Boundaries) -> boundaries.Variant | None:
    return next((v for v in b.variants if v.name == b.chosen), None)


def _glossary(task_dir: Path) -> list[str]:
    out: list[str] = []
    for section, terms in documents.parse_glossary_definitions(task_dir).items():
        out += [f"### {section}", ""]
        out += [f"- **{t}**: {d}" for t, d in terms] or ["none"]
        out.append("")
    return out[:-1]


def _modules(variant: boundaries.Variant | None, props: list[registry.Property]) -> list[str]:
    if variant is None:
        return ["No module variant is chosen."]
    out: list[str] = []
    for module, items in variant.modules.items():
        out += [f"### {module}", "", "Data items: " + (", ".join(items) or "none"), "", "Properties:"]
        out += [f"- {p.id}: {p.statement}" for p in props if p.owner_module == module] or ["- none"]
        out.append("")
    return out[:-1]


def _automata(task_dir: Path) -> list[str]:
    text = _read(task_dir / "05-automata.md")
    if text is None:
        return ["No state machines."]
    _, body = fm.split(text)
    out: list[str] = []
    dropped_title = False
    for line in body.strip("\n").split("\n"):
        if line.startswith("#"):
            if not dropped_title and re.match(r"#[ \t]", line):
                dropped_title = True
                continue
            line = "#" + line
        out.append(line)
    while out and not out[0].strip():
        out.pop(0)
    return out or ["No state machines."]


def _by_module(variant: boundaries.Variant | None, props: list[registry.Property]):
    names = list(variant.modules) if variant else []
    extra = sorted({p.owner_module for p in props if p.owner_module and p.owner_module not in names})
    for name in [*names, *extra]:
        yield name, [p for p in props if p.owner_module == name]
    loose = [p for p in props if not p.owner_module]
    if loose:
        yield "(no module)", loose


def _properties(variant: boundaries.Variant | None, props: list[registry.Property]) -> list[str]:
    out: list[str] = []
    for module, mine in _by_module(variant, props):
        rows = [(p.id, p.statement, p.enforced_by or "—", "; ".join(map(str, p.checks)) or "—",
                 ", ".join(map(str, p.sources))) for p in mine]
        out += [f"### {module}", "",
                *_table(("Property", "Statement", "Enforced by", "Checks", "Source"), rows), ""]
    return out[:-1] or ["No properties."]


def _crosscutting(repo: Path, task: str, variant: boundaries.Variant | None,
                  props: list[registry.Property], mechanisms: dict[str, str]) -> list[str]:
    cross = boundaries.crosscutting(repo, task, variant).crosscutting if variant else frozenset()
    rows = [(p.id, p.statement, mechanisms.get(p.id, "—"), ", ".join(map(str, p.sources)))
            for p in props if p.id in cross]
    if not rows:
        return ["No cross-cutting properties."]
    return _table(("Property", "Statement", "Mechanism", "Source"), rows)


def _assumptions(task_dir: Path) -> list[str]:
    _, answers = documents.parse_assumptions(task_dir)
    out = []
    for aid in sorted(answers):
        a = answers[aid][0]
        out.append(f"- **{aid}**: {a.question} — {a.answer}" if a.question or a.answer
                   else f"- **{aid}**: (no question recorded)")
    return out or ["No assumptions."]


def _checks(props: list[registry.Property]) -> list[str]:
    return [f"- {p.id}: {c}" for p in props for c in p.checks] or ["No required checks."]


def _traceability(repo: Path, task: str, props: list[registry.Property]) -> list[str]:
    rows = [(s, p.id, p.owner_module or "—", "; ".join(map(str, p.checks)) or "—")
            for p in props for s in p.sources]
    reg = registry.load_registry(repo)
    rows += [(n["id"], "—", "—", f"non-property: {n.get('reason', '')}")
             for n in reg.non_properties if n.get("task") == task]
    rows.sort(key=lambda r: (r[0], r[1]))
    return _table(("Source", "Property", "Module", "Check"), rows)


def _model_files(repo: Path, task_dir: Path, p: registry.Property) -> list[str]:
    from .checks.step5 import model_files, strip_comments  # checks import this module: no top-level cycle
    if p.formal_lang == "z3":
        return [paths.rel(repo, paths.registry_dir(repo) / "declarations.smt2")]
    name = registry.alloy_name(p.id)
    found = [f for f in model_files(task_dir)
             if re.search(rf"\bassert\s+{re.escape(name)}\b", strip_comments(f.read_text(encoding="utf-8")))]
    neg = task_dir / "model" / "negative" / f"{name}.als"
    if neg.is_file():
        found.append(neg)
    return [f.relative_to(task_dir).as_posix() if f.is_relative_to(task_dir) else paths.rel(repo, f)
            for f in found]


def _formal(repo: Path, task_dir: Path, props: list[registry.Property]) -> list[str]:
    log = _read(task_dir / "06-verification.md")
    log_lines = log.split("\n") if log is not None else None
    out: list[str] = []
    for p in props:
        files = _model_files(repo, task_dir, p)
        out += [f"### {p.id}", "", f"```{p.formal_lang}", p.formal, "```", "",
                "Model file: " + (", ".join(f"`{f}`" for f in files) or "none"), ""]
        if log_lines is None:
            out += ["No verification log.", ""]
            continue
        rows = [l for l in log_lines if l.startswith(f"| {p.id} | ")]
        out += [LOG_HEADER, "|---|---|---|---|---|", *rows, ""] if rows else ["No verification log rows.", ""]
    return out[:-1] or ["No properties."]


def render(repo: Path, task_dir: Path) -> str:
    """The body of the specification file (no frontmatter). Deterministic: it contains no dates."""
    task = paths.task_name(task_dir.parent)
    scope = scope_part(task_dir)
    props = _task_props(repo, task)
    b = boundaries.load_boundaries(task_dir)
    variant = _chosen(b)
    sections: list[tuple[str, list[str]]] = [
        (SPEC_HEADINGS[0], scope.split("\n")),
        (SPEC_HEADINGS[1], _glossary(task_dir)),
        (SPEC_HEADINGS[2], _modules(variant, props)),
        (SPEC_HEADINGS[3], _automata(task_dir)),
        (SPEC_HEADINGS[4], _properties(variant, props)),
        (SPEC_HEADINGS[5], _crosscutting(repo, task, variant, props, b.mechanisms)),
        (SPEC_HEADINGS[6], _assumptions(task_dir)),
        (SPEC_HEADINGS[7], _checks(props)),
        (SPEC_HEADINGS[8], [STORY_BINDING]),
        (SPEC_HEADINGS[9], _traceability(repo, task, props)),
        (SPEC_HEADINGS[10], _formal(repo, task_dir, props)),
    ]
    lines = [f"# Formal specification: {task}", ""]
    for heading, body in sections:
        lines += [heading, "", *body, ""]
    return "\n".join(lines)


def requirement_sources(task_dir: Path) -> list:
    f = task_dir / "00-requirements.md"
    if not f.is_file():
        return []
    return list(fm.split(f.read_text(encoding="utf-8"))[0].get("sources") or [])


def assemble(repo: Path, task_dir: Path) -> Path:
    """Write the specification file (status draft) and return its path."""
    body = render(repo, task_dir)
    task = paths.task_name(task_dir.parent)
    f = paths.spec_path(task_dir)
    today = date.today().isoformat()
    created = today
    if f.is_file():
        try:
            old = fm.split(f.read_text(encoding="utf-8"))[0].get("created")
        except ValueError:
            old = None  # unparsable frontmatter: start over
        created = str(old) if old else today
    meta = {"title": f"Formal specification: {task}", "template": "formal-spec", "status": "draft",
            "sources": requirement_sources(task_dir), "created": created, "updated": today}
    f.write_text(fm.join(meta, body), encoding="utf-8", newline="\n")
    return f


def write_trace_facts(repo: Path, task_dir: Path) -> Path:
    """Datalog inputs of traceability.dl under <registry dir>/facts/<task>/trace/ (replaced each run)."""
    task = paths.task_name(task_dir.parent)
    base = (paths.registry_dir(repo) / "facts" / task).resolve()
    d = base / TRACE_DIR
    if d.resolve().parent != base:
        raise ValueError(f"trace directory escapes {base}")
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    props = _task_props(repo, task)
    reg = registry.load_registry(repo)
    _, answers = documents.parse_assumptions(task_dir)
    sources = sorted({*documents.parse_requirements(task_dir), *answers})
    rels = {
        "source": [(s,) for s in sources],
        "derives": [(s, p.id) for p in props for s in dict.fromkeys(map(str, p.sources))],
        "non_property": [(n["id"],) for n in reg.non_properties if n.get("task") == task],
        "property": [(p.id,) for p in props],
        "owned": [(p.id,) for p in props if p.owner_module],
        "enforced": [(p.id,) for p in props if p.enforced_by],
    }
    texts = {name: boundaries.fact_rows(name, rows) for name, rows in rels.items()}  # FactError
    for name, text in texts.items():
        (d / f"{name}.facts").write_text(text, encoding="utf-8")
    return d
