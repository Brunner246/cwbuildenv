"""Loading and accessing the layered TOML configuration.

The committed base file (``cwbuildenv.toml``) holds the generic structure; an
optional gitignored sibling (``cwbuildenv.local.toml``) supplies machine-specific
paths and deep-merges on top, so commits never clobber a user's setup.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

from .constants import (
    ALLC_SOLUTION,
    DEFAULT_CONFIG_NAME,
    ENV_CONFIG_VAR,
    IDE_CODE,
    IDE_RIDER,
    IDE_VS,
)
from .errors import ConfigError
from .models import CadlibBuild, Solution, VisualStudio

# The config files live in the repo root, next to the package directory.
_REPO_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Config:
    """Parsed TOML config plus the accessors used to build a LaunchPlan."""

    path: Path
    local_path: Path | None  # the .local.toml overlay, if one was merged in
    cadlib_root: Path
    cadwork_dir: Path
    default_vs: str | None
    default_cadlib: str | None
    default_solution: str
    default_ide: str
    rider_exe: Path | None  # rider64.exe; None when not configured
    code_exe: Path | None  # Code.exe; None when not configured
    code_open: Path | None  # folder/.code-workspace VS Code opens; None -> sln folder
    const_env: dict[str, str]  # version-independent env + author identity
    path_prepend: list[str]
    tool_paths: list[str]
    custom_solutions: dict[str, str]  # name -> .sln path
    _vs_profiles: dict
    _cadlib_profiles: dict

    @classmethod
    def load(cls, path: Path) -> "Config":
        # The committed base file holds the generic structure; an optional
        # gitignored sibling (cwbuildenv.local.toml) supplies machine-specific
        # paths and deep-merges on top, so commits never clobber a user's setup.
        raw = _read_toml(path)
        local_path = local_config_path(path)
        local_used = local_path.is_file()
        if local_used:
            raw = _deep_merge(raw, _read_toml(local_path))
        for key in ("vs", "cadlib", "cadlib_root", "cadwork_dir"):
            if key not in raw:
                hint = (
                    "" if local_used
                    else f" Machine-specific keys usually live in {local_path.name} "
                    "(create it next to the base config)."
                )
                raise ConfigError(
                    f"Config {path} is missing required key '{key}'.{hint}"
                )
        rider_raw = raw.get("rider_exe")
        code_raw = raw.get("code_exe")
        code_open_raw = raw.get("code_open")
        return cls(
            path=path,
            local_path=local_path if local_used else None,
            cadlib_root=Path(raw["cadlib_root"]),
            cadwork_dir=Path(raw["cadwork_dir"]),
            default_vs=raw.get("default_vs"),
            default_cadlib=raw.get("default_cadlib"),
            default_solution=raw.get("default_solution", ALLC_SOLUTION),
            default_ide=raw.get("default_ide", IDE_VS),
            rider_exe=Path(rider_raw) if rider_raw else None,
            code_exe=Path(code_raw) if code_raw else None,
            code_open=Path(code_open_raw) if code_open_raw else None,
            const_env={**raw.get("env", {}), **raw.get("author", {})},
            path_prepend=list(raw.get("path_prepend", [])),
            tool_paths=list(raw.get("tool_paths", [])),
            custom_solutions=dict(raw.get("solutions", {})),
            _vs_profiles=raw["vs"],
            _cadlib_profiles=raw["cadlib"],
        )

    def visual_studio(self, key: str | None) -> VisualStudio:
        if key is None or key not in self._vs_profiles:
            available = ", ".join(sorted(self._vs_profiles))
            raise ConfigError(f"Unknown VS '{key}'. Configured: {available}")
        return VisualStudio.from_config(key, self._vs_profiles[key])

    def cadlib(self, key: str | None) -> CadlibBuild:
        if key is None or key not in self._cadlib_profiles:
            available = ", ".join(sorted(self._cadlib_profiles))
            raise ConfigError(f"Unknown cadlib '{key}'. Configured: {available}")
        return CadlibBuild.from_config(
            key, self._cadlib_profiles[key], self.cadlib_root, self.cadwork_dir
        )

    def launcher(self, ide: str | None, vs: VisualStudio) -> tuple[str, Path]:
        """Resolve which editor to launch. Returns (ide_label, executable)."""
        chosen = ide or self.default_ide
        if chosen == IDE_VS:
            return IDE_VS, vs.devenv
        if chosen == IDE_RIDER:
            if self.rider_exe is None:
                raise ConfigError(
                    "Rider requested but 'rider_exe' is not set in the config."
                )
            return IDE_RIDER, self.rider_exe
        if chosen == IDE_CODE:
            if self.code_exe is None:
                raise ConfigError(
                    "VS Code requested but 'code_exe' is not set in the config."
                )
            return IDE_CODE, self.code_exe
        raise ConfigError(
            f"Unknown IDE '{chosen}'. Configured: {IDE_VS}, {IDE_RIDER}, {IDE_CODE}"
        )

    def solution(self, name: str | None, cadlib: CadlibBuild) -> Solution:
        # The Allc solution is always available; custom entries sit next to it.
        # Custom paths resolve against the selected cadlib version (relative ->
        # under v_<version>, absolute -> verbatim), so --cadlib picks the right
        # tree the same way the derived Allc solution does.
        available = {ALLC_SOLUTION: cadlib.allc_solution}
        available.update(
            {n: cadlib.solution_path(p) for n, p in self.custom_solutions.items()}
        )
        chosen = name or self.default_solution
        if chosen not in available:
            listing = ", ".join(sorted(available))
            raise ConfigError(f"Unknown solution '{chosen}'. Configured: {listing}")
        return Solution(name=chosen, path=available[chosen])


def resolve_config_path(cli_config: str | None) -> Path:
    """Find the config file independently of the current working directory."""
    if cli_config:
        return Path(cli_config).expanduser()
    env_value = os.environ.get(ENV_CONFIG_VAR)
    if env_value:
        return Path(env_value).expanduser()
    # Next to the package (in the repo root) -> found no matter where invoked from.
    return _REPO_ROOT / DEFAULT_CONFIG_NAME


def local_config_path(base: Path) -> Path:
    """The per-user overlay that sits beside the base: foo.toml -> foo.local.toml."""
    return base.with_name(f"{base.stem}.local{base.suffix}")


def _read_toml(path: Path) -> dict:
    with path.open("rb") as fh:
        return tomllib.load(fh)


def _deep_merge(base: dict, override: dict) -> dict:
    """Recursively overlay `override` onto `base`; `override` wins on conflict.

    Tables (dicts) merge key-by-key at every depth, so a [vs."2026"] in the
    local file can add just `root` while the base keeps `version`. Scalars and
    arrays replace wholesale.
    """
    result = dict(base)
    for key, value in override.items():
        existing = result.get(key)
        if isinstance(existing, dict) and isinstance(value, dict):
            result[key] = _deep_merge(existing, value)
        else:
            result[key] = value
    return result
