"""Gatekeeper CLI. Exit codes: 0 ok, 1 refused or check failed, 2 tool error, 3 usage error."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from . import assemble, bmad_ids, boundaries, documents, gate, journal, paths, state as st, trace as tr
from .checks import CHECKS
from .errors import GateError, ToolError
from .hashing import step_fingerprint

ACTOR = "agent"


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"{self.prog}: error: {message}", file=sys.stderr)
        raise SystemExit(3)


class _Usage(Exception):
    pass


def _err(msg: str) -> None:
    print(msg, file=sys.stderr)


def _step(value: str) -> int:
    try:
        n = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid step: {value!r}") from None
    if n not in {s.id for s in st.STEPS}:
        raise argparse.ArgumentTypeError(f"unknown step {n}")
    return n


def _gate(value: str) -> int:
    try:
        g = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid gate: {value!r}") from None
    if g not in gate.GATES:
        raise argparse.ArgumentTypeError(f"unknown gate {g}")
    return g


def _build_parser() -> argparse.ArgumentParser:
    p = _Parser(prog="req2spec")
    p.add_argument("--project-root", help="default: git rev-parse --show-toplevel")
    p.add_argument("--container", help="container folder, relative to the project root "
                                       "(default: env REQ2SPEC_CONTAINER)")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("init")
    sub.add_parser("status")
    sub.add_parser("intake")
    sub.add_parser("assemble")
    sub.add_parser("trace").add_argument("--json", action="store_true",
                                         help="print the findings as a JSON list")
    for name in ("start", "check", "rollback"):
        sub.add_parser(name).add_argument("n", type=_step)
    sub.add_parser("summary").add_argument("gate", type=_gate)
    ap = sub.add_parser("approve")
    ap.add_argument("gate", type=_gate)
    ap.add_argument("--said", help="the architect's reply, word for word")
    return p


def _project_root(arg: str | None) -> Path:
    if arg:
        root = Path(arg).resolve()
        if not root.is_dir():
            raise _Usage(f"project root not found: {arg}")
        return root
    try:
        p = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    except OSError as e:
        raise ToolError(f"git: not found ({e})") from e
    if p.returncode != 0:
        raise _Usage("cannot determine project root; pass --project-root")
    return Path(p.stdout.strip()).resolve()


def _container(repo: Path, arg: str | None) -> Path:
    raw = arg or os.environ.get("REQ2SPEC_CONTAINER")
    if not raw:
        raise _Usage("no container: pass --container or set REQ2SPEC_CONTAINER")
    c = (repo / raw).resolve()
    if not c.is_dir():
        raise _Usage(f"container folder not found: {raw}")
    if not paths.CONTAINER_RE.match(c.name):
        raise _Usage(f"not a program-/initiative-/epic- container: {c.name}")
    return c


def _init(repo: Path, container: Path, task_dir: Path) -> int:
    if (task_dir / "state.json").exists():
        _err(f"already initialised: {paths.rel(repo, task_dir)}/state.json exists")
        return 1
    task = paths.task_name(container)
    here = paths.rel(repo, container)
    for f in sorted(paths.output_folder(repo).rglob("formal-spec-*/state.json")):
        try:
            other = st.load_state(f.parent)
        except (ValueError, KeyError, OSError):
            continue
        if other.task == task and other.container != here:
            _err(f"task name {task} already used by {other.container}")
            return 1
    task_dir.mkdir(parents=True, exist_ok=True)
    st.save_state(task_dir, st.new_state(task, here))
    return 0


def _load(task_dir: Path, repo: Path) -> st.TaskState | None:
    if not (task_dir / "state.json").is_file():
        _err("not initialised: run init first")
        return None
    state = st.load_state(task_dir)
    st.refresh_logged(repo, task_dir, state)
    gate.demote_lost_approvals(repo, task_dir, state)
    st.save_state(task_dir, state)
    return state


def _status(state: st.TaskState) -> int:
    for s in st.STEPS:
        print(f"{s.id} {s.name:<13} {state.steps[s.id].status.value}")
    return 0


def _run_check(n: int, repo: Path, task_dir: Path):
    """Return (result, exit_code); exit_code is None when a result was produced."""
    fn = CHECKS.get(n)
    if fn is None:
        _err(f"no check registered for step {n}")
        return None, 1
    try:
        return fn(repo, task_dir), None
    except ToolError as e:
        _err(str(e))
        return None, 2


def _start(repo: Path, task_dir: Path, state: st.TaskState, n: int) -> int:
    current = state.steps[n].status
    if current in (st.Status.VERIFIED, st.Status.APPROVED):
        _err(f"step {n} is {current.value}; use rollback {n}")
        return 1
    ok, reason = st.can_start(
        state, n, lambda g: gate.approval_problem(repo, task_dir, state, g))
    if not ok:
        _err(reason)
        return 1
    if n > 0:
        result, code = _run_check(n - 1, repo, task_dir)
        if code is not None:
            return code
        if not result.ok:
            _err(f"step {n - 1} no longer passes")
            for line in result.errors:
                _err(line)
            return 1
    state.steps[n].status = st.Status.DRAFT
    st.save_state(task_dir, state)
    journal.append(task_dir, ACTOR, "start", step=n)
    return 0


def _intake(repo: Path, task_dir: Path, state: st.TaskState) -> int:
    status = state.steps[0].status
    if status is not st.Status.DRAFT:
        _err(f"step 0 is {status.value}; intake needs it draft (start 0, or rollback 0)")
        return 1
    container = task_dir.parent
    items, conflicts = bmad_ids.collect(repo, container)
    if conflicts:
        for line in conflicts:
            _err(f"S0-CONFLICT {line}")
        return 1
    n_sources = len(bmad_ids.discover_sources(repo, container))
    (task_dir / "00-requirements.md").write_text(
        documents.render_requirements(repo, task_dir), encoding="utf-8", newline="\n")
    journal.append(task_dir, ACTOR, "intake", step=0)
    print(f"{len(items)} requirements from {n_sources} sources")
    return 0


def _assemble(repo: Path, task_dir: Path) -> int:
    try:
        f = assemble.assemble(repo, task_dir)
    except assemble.MissingPart as e:
        _err(str(e))
        return 1
    except boundaries.FactError as e:
        _err(f"S8-FACTS {e}")
        return 1
    except ToolError as e:
        _err(str(e))
        return 2
    journal.append(task_dir, ACTOR, "assemble", step=8)
    print(f)
    return 0


def _print_findings(findings: list, as_json: bool) -> None:
    if as_json:
        print(json.dumps([{"code": f.code, "subject": f.subject, "detail": f.detail} for f in findings]))
    else:
        for f in findings:
            print(tr.format_finding(f))


def _trace(repo: Path, task_dir: Path, findings: list, as_json: bool) -> int:
    (task_dir / "story-binding.md").write_text(tr.render_binding(repo, task_dir, findings),
                                               encoding="utf-8", newline="\n")
    if as_json or findings:
        _print_findings(findings, as_json)
    else:
        n_props, n_stories = tr.summary_counts(repo, task_dir)
        print(f"trace clean: {n_props} properties, {n_stories} stories")
    return 1 if findings else 0


def _check(repo: Path, task_dir: Path, state: st.TaskState, n: int) -> int:
    ss = state.steps[n]
    if ss.status is st.Status.NOT_STARTED:
        _err(f"step {n} is {ss.status.value}; start it first")
        return 1
    result, code = _run_check(n, repo, task_dir)
    if code is not None:
        return code
    for line in result.info:
        print(line)
    if not result.ok:
        for line in result.errors:
            _err(line)
        return 1
    fp = step_fingerprint(repo, task_dir, st.STEPS[n])
    if fp is None:
        _err(f"no outputs for step {n}")
        return 1
    keep = ss.status is st.Status.APPROVED and ss.fingerprint == fp
    ss.fingerprint = fp
    ss.status = st.Status.APPROVED if keep else st.Status.VERIFIED
    st.save_state(task_dir, state)
    journal.append(task_dir, ACTOR, "check", step=n, fingerprint=fp)
    return 0


def main(argv: list[str] | None = None) -> int:
    try:
        args = _build_parser().parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 0
    try:
        repo = _project_root(args.project_root)
        container = _container(repo, args.container)
    except _Usage as e:
        _err(f"usage error: {e}")
        return 3
    except ToolError as e:
        _err(str(e))
        return 2
    paths.export_tool_env(repo)
    task_dir = paths.run_dir(container)
    if args.command == "init":
        return _init(repo, container, task_dir)
    findings = None
    if args.command == "trace":
        # before _load: its refresh would hide which steps a stale state invalidates
        try:
            findings = tr.trace(repo, task_dir)
        except tr.TicketsError as e:
            findings = [tr.Finding("TR-BAD-TICKETS", container.name, str(e))]
        if not (task_dir / "state.json").is_file() or any(f.code == "TR-NOT-LEAF" for f in findings):
            # no task state to refresh, or no task here at all: report, write nothing
            _print_findings(findings, args.json)
            return 1
    state = _load(task_dir, repo)
    if state is None:
        return 1
    try:
        if findings is not None:
            return _trace(repo, task_dir, findings, args.json)
        return _dispatch(args, repo, task_dir, state)
    finally:
        gate.sync_status(repo, state.task, state, task_dir)


def _dispatch(args, repo: Path, task_dir: Path, state: st.TaskState) -> int:
    if args.command == "status":
        return _status(state)
    if args.command == "intake":
        return _intake(repo, task_dir, state)
    if args.command == "assemble":
        return _assemble(repo, task_dir)
    if args.command == "start":
        return _start(repo, task_dir, state, args.n)
    if args.command == "check":
        return _check(repo, task_dir, state, args.n)
    if args.command == "summary":
        try:
            print(gate.summary(repo, task_dir, args.gate))
        except GateError as e:
            _err(str(e))
            return 1
        except ToolError as e:
            _err(str(e))
            return 2
        return 0
    if args.command == "approve":
        try:
            digest = gate.approve(repo, task_dir, args.gate, args.said)
        except (GateError, ToolError) as e:  # gate.approve has journaled the refusal
            _err(str(e))
            return 1 if isinstance(e, GateError) else 2
        state.steps.update(st.load_state(task_dir).steps)
        print(f"approved gate {args.gate} (digest {digest[:12]})")
        return 0
    st.invalidate_from(state, args.n)
    st.save_state(task_dir, state)
    journal.append(task_dir, ACTOR, "rollback", step=args.n)
    return 0
