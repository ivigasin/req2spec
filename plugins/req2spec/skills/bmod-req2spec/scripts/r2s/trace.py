"""Story trace (design spec 16.6): every property of the task is bound by an active story.

Ticket semantics mirror BMAD v7.2.0 `skills/method/bmod-method/scripts/tickets.py` and
`frontmatter.py` (commit c978bf8). Each copied rule cites its line numbers there (`T` = tickets.py,
`F` = frontmatter.py). Where tickets.py refuses a tree, `load_stories` raises `TicketsError`.
Read-only: nothing here writes a file.
"""
from __future__ import annotations

import copy
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

import yaml

from . import gate, paths, registry, state as st

TICKETS = "tickets"                                   # T 80
BREAKDOWN = "tickets.toml"                            # T 79
TABLES = ("initiative", "epic", "entry")              # T 81
STATUSES = ("draft", "ready-for-dev", "in-progress", "in-review", "built", "done", "blocked",
            "dropped")                                # T 58
STATES = ("backlog", "in-progress", "review", "done", "dropped")   # T 59
STATE_OF = {                                          # T 61-71
    "": "backlog", "draft": "backlog", "ready-for-dev": "backlog", "in-progress": "in-progress",
    "blocked": "in-progress", "in-review": "review", "built": "review", "done": "done",
    "dropped": "dropped",
}
LEAF_TYPES = ("story", "spike", "bug")                # T 72
CONTAINER_DIR_RE = re.compile(r"^(?:program|initiative|epic)-[^/]+$")   # T 73-74
NAME_RE = re.compile(r"^(story|spike|bug)-(.+)\.md$")                    # T 75
_ID_RE = re.compile(r"^[0-9A-Za-z]+$")                # T 76
SUB_ID_RE = re.compile(r"^(.+)\.[0-9]+$")             # T 92
_LIST_KEYS = ("covers", "after", "references", "notes", "okrs", "invariants", "context")   # T 241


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
    """tickets.py would refuse this tree (its TicketError)."""


# --- frontmatter, as BMAD reads it -------------------------------------------------

_FENCE = re.compile(r"^---[ \t]*(?:\r?\n|\Z)", re.MULTILINE)   # F 12


def _split(text: str) -> str:
    """F `split` (15-24): the YAML block; ValueError when there is none or it never closes."""
    text = text.removeprefix("﻿")
    opening = _FENCE.match(text)
    if opening is None:
        raise ValueError("document has no frontmatter")
    closing = _FENCE.search(text, opening.end())
    if closing is None:
        raise ValueError("frontmatter is not terminated")
    return text[opening.end():closing.start()]


class _TypedLoader(yaml.SafeLoader):
    """F 27-36: only null, `true`/`false` and whole numbers are typed; `1.10` and `yes` stay text."""


_TypedLoader.yaml_implicit_resolvers = {
    first: [(tag, rx) for tag, rx in resolvers if tag == "tag:yaml.org,2002:null"]
    for first, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
_TypedLoader.add_implicit_resolver("tag:yaml.org,2002:bool", re.compile(r"^(?:true|false)$"), list("tf"))
_TypedLoader.add_implicit_resolver("tag:yaml.org,2002:int", re.compile(r"^-?(?:0|[1-9][0-9]*)$"),
                                   list("-0123456789"))


def _parse_frontmatter(text: str, where: str) -> dict:
    """T `parse_frontmatter` (122-140) with F `load` (39-50, typed)."""
    try:
        block = _split(text)
    except ValueError:
        return {}
    try:
        data = yaml.load(block, Loader=_TypedLoader)
    except yaml.YAMLError as e:                                               # T 131-139: one line
        mark = getattr(e, "problem_mark", None)
        at = f" at line {mark.line + 2}" if mark else ""
        raise TicketsError(f"{where}: frontmatter is not valid YAML{at}: "
                           f"{getattr(e, 'problem', None) or e}") from e
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise TicketsError(f"{where}: frontmatter is not `key: value` lines")
    return {key: "" if value is None else value for key, value in data.items()}   # T 140


# --- reading tickets/ -------------------------------------------------------------------

def _id(value):
    """T `_id` (266-275): a number, or letters and digits; digits alone are the number."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and _ID_RE.match(value) and value not in ("true", "false"):
        return int(value) if value.isdigit() else value
    return None


def _str_list(value, where: str, field: str) -> list[str]:
    """T `_str_list` (159-164)."""
    if value in (None, ""):
        return []
    if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
        raise TicketsError(f"{where}: {field} must be a list of strings")
    return value


def _override_str_list(meta: dict, key: str, fallback: list[str], where: str) -> list[str]:
    """T `_override_str_list` (167-170): the leaf's list replaces the entry's unless absent or empty."""
    if key not in meta or meta[key] in (None, ""):
        return fallback
    return _str_list(meta[key], where, key)


def _one_of(value, allowed: tuple, where: str, field: str):
    """T `_one_of` (177-181)."""
    if value not in ("", *allowed):
        raise TicketsError(f"{where}: {field} {value!r} is not one of {', '.join(allowed)}")
    return value


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")         # T `read_text` 187-189


def _tickets_dir(folder: Path) -> Path:
    """T `tickets_dir` (192-204), including its refusal of the earlier layout (197-203)."""
    if not (folder / f"{folder.name}.md").is_file() and not (folder / TICKETS).is_dir():
        return folder
    if (folder / BREAKDOWN).is_file() or any(
            NAME_RE.match(p.name) or (CONTAINER_DIR_RE.match(p.name) and p.is_dir()) for p in folder.iterdir()):
        raise TicketsError(f"{folder.name} uses the earlier layout, its tickets beside {folder.name}.md "
                           f"instead of in {folder.name}/{TICKETS}/")
    return folder / TICKETS


def _breakdown(folder: Path) -> dict:
    """T `load_breakdown` (221-263), with every refusal."""
    path = _tickets_dir(folder) / BREAKDOWN
    if not path.is_file():
        return {}
    where = BREAKDOWN
    try:
        data = tomllib.loads(_read(path))
    except tomllib.TOMLDecodeError as e:
        raise TicketsError(f"{where}: {e}") from e
    floor = data.get("next_id", 0)                                            # T 230-232
    if isinstance(floor, bool) or not isinstance(floor, int):
        raise TicketsError(f"{where}: `next_id` must be a whole number")
    kinds = [f"[[{t}]]" for t in TABLES if t in data]                        # T 233-235
    if len(kinds) > 1:
        raise TicketsError(f"{where}: a breakdown holds one kind of table, not {' and '.join(kinds)}")
    for table in TABLES:
        rows = data.get(table, [])
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):   # T 237-239
            raise TicketsError(f"{where}: write `[[{table}]]` tables, one per {table}")
        for r in rows:
            for key in _LIST_KEYS:                                            # T 240-243
                if not isinstance(r.get(key, []), list):
                    raise TicketsError(f"{where}: `{key}` must be a list")
            r["id"] = _id(r.get("id"))                                        # T 244-246
            if r["id"] is None:
                raise TicketsError(f"{where}: every {table} needs an `id`: a number, or letters and digits")
            if table == "entry":                                              # T 247-254
                for a in r.get("after", []):
                    if isinstance(a, bool) or not isinstance(a, (int, str)):
                        raise TicketsError(f"{where}: entry {r['id']} `after` {a!r} is not an id")
            else:                                                             # T 255-263
                if not isinstance(r.get("slug"), str) or not r["slug"]:
                    raise TicketsError(f"{where}: {table} {r['id']} needs a `slug`")
                for a in r.get("after", []):
                    if not isinstance(a, dict) or (_id(a.get(table)) is None and not isinstance(a.get(table), str)):
                        raise TicketsError(f"{where}: an {table}'s `after` takes tables")
    return data


def _list(value, where: str) -> list:
    """T `_list` (151-156), used for `after`."""
    if value in (None, ""):
        return []
    if not isinstance(value, list):
        raise TicketsError(f"{where}: after must be a list")
    return value


def load_stories(repo: Path, container: Path) -> list[Story]:
    """Every ticket of the container, as T `load_folder` (307-425) reads them, then `join_plans`.

    Not mirrored: the `after` graph (T `_resolve` 558-645, `_check_cycles` 647-672), sibling epic
    folders and the container file (`load_container` 278-299). None of them changes a binding;
    `tickets.py trace` reports them, and it must be clean too (design spec 16.6)."""
    rows: dict = {}
    for e in _breakdown(container).get("entry", []):                           # T 314
        n, kind = e["id"], e.get("type")
        if kind not in LEAF_TYPES:                                            # T 316-317
            raise TicketsError(f"{BREAKDOWN}: entry {n} type {kind!r} is not one of {', '.join(LEAF_TYPES)}")
        if n in rows:                                                         # T 318-319
            raise TicketsError(f"{BREAKDOWN}: two entries with id {n}")
        covers = [str(c) for c in e.get("covers", [])]
        rows[n] = {"id": n, "file": None, "title": str(e.get("title", "")),  # T 320-353
                   "covers": covers, "entry_covers": covers, "file_covers": None,
                   "invariants": [str(v) for v in e.get("invariants", [])],
                   "context": [str(v) for v in e.get("context", [])],
                   "tracker_status": "", "state": "planned"}
        _list(e.get("after"), f"{BREAKDOWN} entry {n}")                       # T 351
    unlisted: dict = {}
    stray: list = []
    plans: list[tuple[str, dict]] = []
    seen: dict = {}
    tdir = _tickets_dir(container)
    for path in sorted(tdir.glob("*.md")):                                   # T 356
        text = _read(path)
        meta = _parse_frontmatter(text, path.name)
        if not meta and text.startswith("---") and NAME_RE.match(path.name):   # T 359-360
            raise TicketsError(f"{path.name}: frontmatter does not close")
        if meta.get("type") not in LEAF_TYPES:                                # T 361-363: plans are any
            if "ticket" in meta:                                              # non-leaf file with `ticket`
                plans.append((path.name, meta))
            continue
        status = _one_of(meta.get("status", ""), STATUSES, path.name, "status")          # T 364
        tracker_status = _one_of(meta.get("tracker_status", ""), STATES, path.name,
                                 "tracker_status")                                     # T 365
        n = _id(meta.get("id"))
        if n is not None:                                                     # T 367-371
            if n in seen:
                raise TicketsError(f"{seen[n]} and {path.name} share the id {n}")
            seen[n] = path.name
        row = rows.get(n) if n is not None else None
        if row is None:                                                       # T 373-391: unlisted leaf
            row = {"id": n, "covers": [], "entry_covers": None, "invariants": [], "context": [],
                   "title": ""}
            if n is None:
                stray.append(row)
            else:
                unlisted[n] = row
        file_covers = [str(c) for c in meta["covers"]] if isinstance(meta.get("covers"), list) else None
        row.update({                                                          # T 395-419
            "file": path.name,
            "title": str(meta.get("title", "") or row["title"]),
            "tracker_status": tracker_status,
            "state": tracker_status or STATE_OF[status],                      # T 403
            "file_covers": file_covers,
            "covers": file_covers if file_covers is not None else row["covers"],   # T 408-409
            "okrs": _override_str_list(meta, "okrs", [], path.name),           # T 410-412
            "invariants": _override_str_list(meta, "invariants", row["invariants"], path.name),
            "context": _override_str_list(meta, "context", row["context"], path.name),
        })
        _list(meta.get("after", []), path.name)                               # T 420
    out = (list(rows.values())                                                # T 421
           + [unlisted[n] for n in sorted(unlisted, key=lambda n: (isinstance(n, str), n))] + stray)
    _join_plans(out, plans)                                                   # T 422
    return [Story(id=str(r["id"]) if r["id"] is not None else r["file"], title=r["title"],
                  covers=tuple(r["covers"]), invariants=tuple(r["invariants"]),
                  context=tuple(r["context"]), dropped=r["state"] == "dropped", file=r["file"],
                  entry_covers=None if r["entry_covers"] is None else tuple(r["entry_covers"]),
                  file_covers=None if r["file_covers"] is None else tuple(r["file_covers"]))
            for r in out]


def _join_plans(rows: list[dict], plans: list[tuple[str, dict]]) -> None:
    """T `join_plans` (428-458): a plan's status sets the state of the row its `ticket` names."""
    for name, meta in plans:
        ticket = meta["ticket"]
        row = None
        if _id(ticket) is not None:                                           # T 436-438: by id
            ticket = _id(ticket)
            row = next((r for r in rows if r["id"] == ticket), None)
        if row is None and isinstance(ticket, str) and ticket:                # T 439-440: by leaf stem
            row = next((r for r in rows if r["file"] == f"{ticket}.md"), None)
        if row is None:                                                       # T 441-445: skipped
            continue
        if "plan" in row:                                                     # T 446-447
            raise TicketsError(f"{row['plan']} and {name} are both plans for ticket {ticket!r}")
        status = str(meta.get("status", "") or "")                            # T 448
        if status not in ("", *STATUSES):                                     # T 452-456: reads as blocked
            status = "blocked"
        row["plan"] = name
        row["state"] = row["tracker_status"] or STATE_OF[status]              # T 457


# --- binding ---------------------------------------------------------------------

def norm_ctx_path(raw: str) -> str:
    """T `_norm_ctx_path` (2248-2254)."""
    cleaned = raw.strip().replace("\\", "/")
    if cleaned.startswith("{project-root}/"):
        cleaned = cleaned[len("{project-root}/"):]
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/")


def _resolves_to(item: str, base: str) -> bool:
    """T `_resolve_declared_id` (2193-2199) with `SUB_ID_RE` (92): `X` or `X.n` names `X`."""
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
    for g in sorted(gate.GATES):  # an `approved` in state.json counts only with its signed tag
        n = gate.GATES[g]
        if state.steps[n].status is not st.Status.APPROVED:
            return Finding("TR-STALE", task, f"gate {g} not approved: step {n} is {state.steps[n].status.value}")
        verdict, why = gate.approval_check(repo, task_dir, task, g)
        if verdict == gate.UNVERIFIABLE:
            return Finding("TR-STALE", task, f"gate {g} " + gate.UNVERIFIABLE_NOTE.format(why=why))
        if verdict == gate.REFUSED:
            return Finding("TR-STALE", task, f"gate {g} not approved: {why}")
    return None


_PARENT_TABLE_RE = re.compile(r"^[ \t]*\[\[[ \t]*(epic|initiative)[ \t]*\]\]", re.M)


def _parent_kind(container: Path) -> str | None:
    """`epic` or `initiative` when the container holds child containers, else None.

    A text scan, not a TOML parse, so it cannot fail: TR-NOT-LEAF is decided before staleness,
    and a broken tickets.toml must not hide TR-STALE. Like T `load_tree` (518, `epic_folders` 461-469), a child
    container folder in tickets/ counts as well as an `[[epic]]` / `[[initiative]]` table."""
    tdir = container / TICKETS
    f = tdir / BREAKDOWN
    if f.is_file():
        m = _PARENT_TABLE_RE.search(f.read_text(encoding="utf-8-sig", errors="replace"))
        if m:
            return m.group(1)
    if tdir.is_dir():
        for d in sorted(tdir.iterdir()):
            m = CONTAINER_DIR_RE.match(d.name)
            if m and d.is_dir() and (d / f"{d.name}.md").is_file():
                return d.name.split("-", 1)[0]
    return None


def trace(repo: Path, task_dir: Path) -> list[Finding]:
    """Findings in order: TR-NOT-LEAF, TR-STALE (each returned alone), then the story checks.

    Raises TicketsError where tickets.py would refuse the tree (the CLI reports TR-BAD-TICKETS)."""
    container = task_dir.parent
    kind = _parent_kind(container)
    if kind is not None:
        return [Finding("TR-NOT-LEAF", container.name,
                        f"{container.name} holds {kind} containers: stories live in child containers; "
                        "run req2spec per child")]
    stale = _stale(repo, task_dir)
    if stale is not None:
        return [stale]
    stories = load_stories(repo, container)
    if not stories:
        return [Finding("TR-NO-TICKETS", container.name, f"no [[entry]] in {TICKETS}/{BREAKDOWN}")]
    active = [s for s in stories if not s.dropped]             # T 2292
    findings: list[Finding] = []
    for s in active:                                           # T 2314-2318: covers_drift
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
