"""Story trace (design spec 16.6): every property of the task is bound by an active story.

Ticket semantics mirror BMAD v7.2.0 `skills/method/bmod-method/scripts/tickets.py` (commit c978bf8).
Each copied rule cites its line numbers there. Read-only: nothing here writes a file.
"""
from __future__ import annotations

import copy
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from . import fm, paths, registry, state as st

TICKETS = "tickets"                                   # tickets.py 80
BREAKDOWN = "tickets.toml"                            # tickets.py 79
LEAF_TYPES = ("story", "spike", "bug")                # tickets.py 72
_ID_RE = re.compile(r"^[0-9A-Za-z]+$")                # tickets.py 76
SUB_ID_RE = re.compile(r"^(.+)\.[0-9]+$")             # tickets.py 92
STATE_OF = {                                          # tickets.py 61-71
    "": "backlog", "draft": "backlog", "ready-for-dev": "backlog", "in-progress": "in-progress",
    "blocked": "in-progress", "in-review": "review", "built": "review", "done": "done",
    "dropped": "dropped",
}


@dataclass(frozen=True)
class Story:
    id: str
    title: str
    covers: tuple[str, ...]
    invariants: tuple[str, ...]
    context: tuple[str, ...]
    dropped: bool
    file: str | None = None
    entry_covers: tuple[str, ...] | None = None    # the [[entry]]'s covers, None when unlisted
    file_covers: tuple[str, ...] | None = None     # the leaf's covers, None when it has none


@dataclass(frozen=True)
class Finding:
    code: str
    subject: str
    detail: str = ""


class TicketsError(ValueError):
    """tickets/ cannot be read the way tickets.py reads it (tickets.py would refuse too)."""


# --- reading tickets/ (mirrors tickets.py load_folder / join_plans) ---------------------

def _id(value):
    """tickets.py `_id` (266-275): a number, or letters and digits; digits alone are the number."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and _ID_RE.match(value) and value not in ("true", "false"):
        return int(value) if value.isdigit() else value
    return None


def _blank(value) -> bool:
    # tickets.py parse_frontmatter (138) reads a null value as "", and treats "" as absent.
    return value is None or value == ""


def _str_list(value, where: str, field: str) -> list[str]:
    """tickets.py `_str_list` (159-164)."""
    if _blank(value):
        return []
    if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
        raise TicketsError(f"{where}: {field} must be a list of strings")
    return value


def _override_str_list(meta: dict, key: str, fallback: list[str], where: str) -> list[str]:
    """tickets.py `_override_str_list` (167-170): the leaf's list replaces the entry's unless absent or empty."""
    if key not in meta or _blank(meta[key]):
        return fallback
    return _str_list(meta[key], where, key)


def _breakdown(tdir: Path) -> dict:
    f = tdir / BREAKDOWN
    if not f.is_file():
        return {}
    try:
        return tomllib.loads(f.read_text(encoding="utf-8-sig"))   # utf-8-sig: tickets.py read_text 187-189
    except tomllib.TOMLDecodeError as e:
        raise TicketsError(f"{BREAKDOWN}: {e}") from e


def _frontmatter(path: Path) -> dict:
    try:
        meta, _ = fm.split(path.read_text(encoding="utf-8-sig"))
    except ValueError as e:
        raise TicketsError(f"{path.name}: {e}") from e
    return meta


def _state(tracker_status, status) -> str:
    # tickets.py 403 (leaf) and 455 (plan): `tracker_status or STATE_OF[status]`.
    # An unknown plan status reads as blocked (448-452); an unknown leaf status is refused (400).
    return str(tracker_status or "") or STATE_OF.get(str(status or ""), "in-progress")


def load_stories(repo: Path, container: Path) -> list[Story]:
    """Every ticket of `<container>/tickets/`, in tickets.py order: entries, unlisted leaves, stray leaves."""
    tdir = container / TICKETS
    rows: dict = {}
    for e in _breakdown(tdir).get("entry", []) or []:              # tickets.py 312-358
        n = _id(e.get("id"))
        if n is None:
            raise TicketsError(f"{BREAKDOWN}: every entry needs an `id`")
        if n in rows:
            raise TicketsError(f"{BREAKDOWN}: two entries with id {n}")
        covers = [str(c) for c in e.get("covers", [])]
        rows[n] = {"id": n, "file": None, "title": str(e.get("title", "")),
                   "covers": covers, "entry_covers": covers, "file_covers": None,
                   "invariants": [str(v) for v in e.get("invariants", [])],
                   "context": [str(v) for v in e.get("context", [])],
                   "tracker_status": "", "state": "planned"}
    unlisted: dict = {}
    stray: list = []
    plans: list[tuple[str, dict]] = []
    seen: dict = {}
    for path in sorted(tdir.glob("*.md")) if tdir.is_dir() else []:   # tickets.py 362
        meta = _frontmatter(path)
        if meta.get("type") not in LEAF_TYPES:                    # tickets.py 367-370: plans are any
            if "ticket" in meta:                                  # non-leaf file with a `ticket` key
                plans.append((path.name, meta))
            continue
        n = _id(meta.get("id"))
        if n is not None:                                         # tickets.py 373-377
            if n in seen:
                raise TicketsError(f"{seen[n]} and {path.name} share the id {n}")
            seen[n] = path.name
        row = rows.get(n) if n is not None else None
        if row is None:                                           # tickets.py 378-397: unlisted leaf
            row = {"id": n, "covers": [], "entry_covers": None, "invariants": [], "context": [],
                   "title": ""}
            (stray.append(row) if n is None else unlisted.__setitem__(n, row))
        where = path.name
        file_covers = [str(c) for c in meta["covers"]] if isinstance(meta.get("covers"), list) else None
        tracker_status = str(meta.get("tracker_status") or "")
        row.update({                                              # tickets.py 398-421
            "file": path.name,
            "title": str(meta.get("title") or row["title"]),
            "tracker_status": tracker_status,
            "state": _state(tracker_status, meta.get("status")),
            "file_covers": file_covers,
            "covers": file_covers if file_covers is not None else row["covers"],
            "invariants": _override_str_list(meta, "invariants", row["invariants"], where),
            "context": _override_str_list(meta, "context", row["context"], where),
        })
    out = (list(rows.values())
           + [unlisted[n] for n in sorted(unlisted, key=lambda n: (isinstance(n, str), n))] + stray)
    _join_plans(out, plans)
    return [Story(id=str(r["id"]) if r["id"] is not None else r["file"], title=r["title"],
                  covers=tuple(r["covers"]), invariants=tuple(r["invariants"]),
                  context=tuple(r["context"]), dropped=r["state"] == "dropped", file=r["file"],
                  entry_covers=None if r["entry_covers"] is None else tuple(r["entry_covers"]),
                  file_covers=None if r["file_covers"] is None else tuple(r["file_covers"]))
            for r in out]


def _join_plans(rows: list[dict], plans: list[tuple[str, dict]]) -> None:
    """tickets.py `join_plans` (428-458): a plan's status sets the state of the row its `ticket` names,
    by entry id, else by leaf file stem; a plan naming nothing is skipped."""
    joined: dict[int, str] = {}
    for name, meta in plans:
        ticket = meta["ticket"]
        row = None
        if _id(ticket) is not None:
            ticket = _id(ticket)
            row = next((r for r in rows if r["id"] == ticket), None)
        if row is None and isinstance(ticket, str) and ticket:
            row = next((r for r in rows if r["file"] == f"{ticket}.md"), None)
        if row is None:
            continue
        if id(row) in joined:
            raise TicketsError(f"{joined[id(row)]} and {name} are both plans for ticket {ticket!r}")
        joined[id(row)] = name
        row["state"] = _state(row["tracker_status"] if row["file"] else "", meta.get("status"))


# --- binding ---------------------------------------------------------------------

def norm_ctx_path(raw: str) -> str:
    """tickets.py `_norm_ctx_path` (2248-2254)."""
    cleaned = raw.strip().replace("\\", "/")
    if cleaned.startswith("{project-root}/"):
        cleaned = cleaned[len("{project-root}/"):]
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/")


def _resolves_to(item: str, base: str) -> bool:
    """tickets.py `_resolve_declared_id` (2193-2199): `X` or `X.n` names `X`."""
    if item == base:
        return True
    m = SUB_ID_RE.match(item)
    return bool(m) and m.group(1) == base


def binds(story: Story, prop_id: str) -> bool:
    base = registry.base_id(prop_id)
    ids = story.invariants if base.startswith("INV-") else story.covers
    return any(_resolves_to(i, base) for i in ids)


def _task_properties(repo: Path, task_dir: Path) -> list[registry.Property]:
    task = paths.task_name(task_dir.parent)
    return sorted((p for p in registry.load_registry(repo).properties if p.task == task),
                  key=lambda p: p.id)


def _stale(repo: Path, task_dir: Path) -> Finding | None:
    task = paths.task_name(task_dir.parent)
    if not (task_dir / "state.json").is_file():
        return Finding("TR-STALE", task, "not initialised")
    state = copy.deepcopy(st.load_state(task_dir))
    invalidated = st.refresh(repo, task_dir, state)
    if invalidated:
        span = (f"step {invalidated[0]}" if len(invalidated) == 1
                else f"steps {invalidated[0]}-{invalidated[-1]}")
        return Finding("TR-STALE", task, f"refresh invalidated {span}")
    status = state.steps[8].status
    if status is not st.Status.APPROVED:
        return Finding("TR-STALE", task, f"step 8 is {status.value}")
    return None


def _leaf_kind(container: Path) -> str | None:
    data = _breakdown(container / TICKETS)
    for kind in ("epic", "initiative"):
        if kind in data:
            return kind
    return None


def trace(repo: Path, task_dir: Path) -> list[Finding]:
    container = task_dir.parent
    kind = _leaf_kind(container)
    if kind is not None:
        return [Finding("TR-NOT-LEAF", container.name,
                        f"{TICKETS}/{BREAKDOWN} holds [[{kind}]]: stories live in child containers; "
                        "run req2spec per child")]
    stale = _stale(repo, task_dir)
    if stale is not None:
        return [stale]
    stories = load_stories(repo, container)
    if not stories:
        return [Finding("TR-NO-TICKETS", container.name, f"no [[entry]] in {TICKETS}/{BREAKDOWN}")]
    active = [s for s in stories if not s.dropped]             # tickets.py 2292
    findings: list[Finding] = []
    for s in active:                                           # tickets.py 2311-2315: covers_drift
        if (s.entry_covers is not None and s.file_covers is not None
                and sorted(s.entry_covers) != sorted(s.file_covers)):
            findings.append(Finding("TR-COVERS-DRIFT", s.id,
                                    f"entry: {', '.join(s.entry_covers)}; leaf: {', '.join(s.file_covers)}"))
    props = _task_properties(repo, task_dir)
    spec = paths.rel(repo, paths.spec_path(task_dir))
    no_context: dict[str, list[str]] = {}
    for p in props:
        bound = [s for s in active if binds(s, p.id)]
        if not bound:
            findings.append(Finding("TR-UNBOUND", p.id))
        for s in bound:
            if spec not in {norm_ctx_path(c) for c in s.context}:
                no_context.setdefault(s.id, []).append(p.id)
    findings += [Finding("TR-NO-CONTEXT", sid, ", ".join(ids)) for sid, ids in no_context.items()]
    return findings


def summary_counts(repo: Path, task_dir: Path) -> tuple[int, int]:
    """(properties of the task, active stories)."""
    stories = load_stories(repo, task_dir.parent)
    return len(_task_properties(repo, task_dir)), sum(1 for s in stories if not s.dropped)


def _cell(text: str) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")


def render_binding(repo: Path, task_dir: Path, findings: list[Finding]) -> str:
    try:
        active = [s for s in load_stories(repo, task_dir.parent) if not s.dropped]
    except TicketsError:
        active = []
    lines = [f"# Story binding: {paths.task_name(task_dir.parent)}", "",
             "Written by `req2spec.py trace`. Do not edit.", "",
             "| Property | Statement | Stories |", "| --- | --- | --- |"]
    for p in _task_properties(repo, task_dir):
        ids = [s.id for s in active if binds(s, p.id)]
        lines.append(f"| {p.id} | {_cell(p.statement)} | {', '.join(ids) if ids else '—'} |")
    lines += ["", "## Findings", ""]
    if findings:
        lines += [f"- {format_finding(f)}" for f in findings]
    else:
        lines.append("None.")
    return "\n".join(lines) + "\n"


def format_finding(f: Finding) -> str:
    return " ".join(x for x in (f.code, f.subject) if x) + (f": {f.detail}" if f.detail else "")
