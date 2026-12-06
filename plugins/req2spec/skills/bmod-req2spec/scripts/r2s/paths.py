"""Project paths and BMAD config lookup."""
from __future__ import annotations

import os
import re
import tomllib
from pathlib import Path

CONTAINER_RE = re.compile(r"^(program|initiative|epic)-(.+)$")

_CONFIG_FILES = ("_bmad/config.toml", "_bmad/custom/config.toml", "_bmad/custom/config.user.toml")


def _merge(a: dict, b: dict) -> dict:
    out = dict(a)
    for k, v in b.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(repo: Path) -> dict:
    cfg: dict = {}
    for name in _CONFIG_FILES:
        f = repo / name
        if f.is_file():
            with f.open("rb") as fh:
                cfg = _merge(cfg, tomllib.load(fh))
    return cfg


def _get(cfg: dict, dotted: str):
    cur = cfg
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def _subst(value: str, repo: Path, output: str | None = None) -> str:
    value = value.replace("{project-root}", str(repo))
    if output is not None:
        value = value.replace("{output_folder}", output)
    return value


def output_folder(repo: Path) -> Path:
    raw = _get(load_config(repo), "core.output_folder") or "{project-root}/_bmad-output"
    p = Path(_subst(raw, repo))
    return p if p.is_absolute() else repo / p


def _configured(repo: Path, key: str) -> Path | None:
    raw = _get(load_config(repo), key)
    if not raw:
        return None
    p = Path(_subst(str(raw), repo, str(output_folder(repo))))
    return p if p.is_absolute() else repo / p


def registry_dir(repo: Path) -> Path:
    return _configured(repo, "modules.req2spec.registry_dir") or output_folder(repo) / "req2spec-registry"


def export_tool_env(repo: Path) -> None:
    """Fill REQ2SPEC_ALLOY_JAR / REQ2SPEC_SOUFFLE: env, then config, then default."""
    vendor = repo / "_bmad" / "req2spec" / "vendor"
    if "REQ2SPEC_ALLOY_JAR" not in os.environ:
        p = _configured(repo, "modules.req2spec.alloy_jar") or vendor / "alloy.jar"
        os.environ["REQ2SPEC_ALLOY_JAR"] = str(p)
    if "REQ2SPEC_SOUFFLE" not in os.environ:
        raw = _get(load_config(repo), "modules.req2spec.souffle")
        if raw and not re.search(r"[/\\]", str(raw)):
            value = str(raw)  # bare executable name: PATH lookup
        else:
            p = _configured(repo, "modules.req2spec.souffle")
            if p is None:
                p = vendor / "souffle" if (vendor / "souffle").exists() else Path("souffle")
            value = str(p)
        os.environ["REQ2SPEC_SOUFFLE"] = value


def task_name(container: Path) -> str:
    return container.name


def slug(container: Path) -> str:
    m = CONTAINER_RE.match(container.name)
    if not m:
        raise ValueError(f"not a program/initiative/epic folder: {container.name}")
    return m.group(2)


def run_dir(container: Path) -> Path:
    return container / f"formal-spec-{slug(container)}"


def spec_path(task_dir: Path) -> Path:
    return task_dir / (task_dir.name + ".md")


def rel(repo: Path, p: Path) -> str:
    return Path(os.path.relpath(p, repo)).as_posix()
