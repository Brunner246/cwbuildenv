#!/usr/bin/env python3
r"""Launch Visual Studio with a cadwork Allc build environment.

All settings live in a TOML config file. The config is located relative to THIS
script (not the current directory), so the launcher works from anywhere.

Config lookup order:
  1. --config PATH
  2. %LAUNCH_VS_ALLC_CONFIG%
  3. launch_vs_allc.toml next to this script

Usage:
    launch_vs_allc.py                              # defaults from the config file
    launch_vs_allc.py --vs 2022 --cadlib 32.0
    launch_vs_allc.py --cadlib 34.0 --dry-run
    launch_vs_allc.py --solution mytool           # a custom solution from the config
    launch_vs_allc.py --ide rider                 # open in Rider instead of Visual Studio
    launch_vs_allc.py --config D:\path\other.toml

The --ide choice only swaps the editor that gets launched; the build
environment (cadlib version env + the selected VS toolchain) is always set up,
because Rider builds through that same MSBuild/VC toolchain.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
import tomllib 

ENV_CONFIG_VAR = "LAUNCH_VS_ALLC_CONFIG"
DEFAULT_CONFIG_NAME = "launch_vs_allc.toml"
ALLC_SOLUTION = "allc"
IDE_VS = "vs"
IDE_RIDER = "rider"


class ConfigError(Exception):
    """A problem with the config file itself or the user's selection."""


# --- Domain objects ----------------------------------------------------------


@dataclass(frozen=True, order=True)
class Version:
    """A MAJOR.MINOR version (e.g. 33.0), validated on construction.

    Replaces the bare strings the cadlib/VS versions used to be: the renderings
    needed elsewhere (dotted, underscored) are named accessors instead of inline
    string surgery, and anything that isn't MAJOR.MINOR is rejected up front.
    """

    major: int
    minor: int

    @classmethod
    def parse(cls, raw: str, *, label: str) -> "Version":
        match = re.fullmatch(r"(\d+)\.(\d+)", str(raw).strip())
        if not match:
            raise ConfigError(
                f"Invalid {label} '{raw}'. Expected MAJOR.MINOR (e.g. 33.0)."
            )
        return cls(int(match.group(1)), int(match.group(2)))

    @property
    def dotted(self) -> str:
        return f"{self.major}.{self.minor}"  # 33.0

    @property
    def underscored(self) -> str:
        return f"{self.major}_{self.minor}"  # 33_0

    def __str__(self) -> str:
        return self.dotted


@dataclass(frozen=True)
class VisualStudio:
    """One configured Visual Studio IDE installation."""

    key: str  # config key, e.g. "2022", "2026"
    root: Path
    version: Version
    vctargets_folder: str

    @classmethod
    def from_config(cls, key: str, data: dict) -> "VisualStudio":
        return cls(
            key=key,
            root=Path(data["root"]),
            version=Version.parse(data["version"], label="Visual Studio version"),
            vctargets_folder=data["vctargets_folder"],
        )

    @property
    def devenv(self) -> Path:
        return self.root / "Common7" / "IDE" / "devenv.exe"

    def toolchain_env(self) -> dict[str, str]:
        vc_targets = self.root / "MSBuild" / "Microsoft" / "VC" / self.vctargets_folder
        return {
            "VSINSTALLDIR": f"{self.root}\\",
            "VisualStudioVersion": str(self.version),
            "VCTargetsPath": f"{vc_targets}\\",
            "VCInstallDir": f"{self.root / 'VC'}\\",
        }


@dataclass(frozen=True)
class CadlibBuild:
    """One cadlib version combined with the shared cadlib/cadwork roots."""

    version: Version  # from the config key, e.g. "33.0"
    exe_year: str
    arch_net: str
    arch_hoops: str
    cadlib_root: Path
    cadwork_dir: Path

    @classmethod
    def from_config(
        cls, key: str, data: dict, cadlib_root: Path, cadwork_dir: Path
    ) -> "CadlibBuild":
        return cls(
            version=Version.parse(key, label="cadlib version"),
            exe_year=data["exe_year"],
            arch_net=data["arch_net"],
            arch_hoops=data["arch_hoops"],
            cadlib_root=cadlib_root,
            cadwork_dir=cadwork_dir,
        )

    @property
    def version_token(self) -> str:
        return f"v_{self.version.dotted}"  # v_33.0

    @property
    def exe_dir(self) -> Path:
        return self.cadwork_dir / f"exe_{self.exe_year}"

    @property
    def qt_dir(self) -> Path:
        return self.cadlib_root / "3rdParty" / self.version_token / "Qt" / "x64"

    @property
    def qt_bin_dir(self) -> Path:
        return self.qt_dir / "bin"

    @property
    def allc_solution(self) -> Path:
        short = self.version.underscored  # 33_0 -> Allc33_0.sln
        return self.cadlib_root / self.version_token / "3d" / "Allc" / f"Allc{short}.sln"

    def env(self) -> dict[str, str]:
        ver = self.version.dotted
        arch3d = self.exe_dir / "3d.x64"
        implib_ver = arch3d / f"_implib_{ver}"
        implib = arch3d / "_implib"
        return {
            "CW3D_LO_VER": ver,
            "CW_LO_VER": ver,
            "CW2D_LO_VER": ver,
            "CW2DR_LO_VER": ver,
            "CW2DV_LO_VER": ver,
            "CW_EXE_LO_DIR": str(self.exe_dir),
            "CW_3RD_PARTY": str(self.cadlib_root / "3rdParty"),
            "CW_CADLIB": str(self.cadlib_root),
            "CW_IMPLIB": str(implib_ver),
            "IMPLIB_DIR": str(implib_ver / "common"),
            "CW_IMPLIB_RELEASE_X64": str(implib),
            "CW_IMPLIB_DEBUG_X64": str(implib),
            "QTDIR": str(self.qt_dir),
            "Qt6_DIR": str(self.qt_dir),
            "ARCH_NET_X64": self.arch_net,
            "ARCH_HOOPS_X64": self.arch_hoops,
        }


@dataclass(frozen=True)
class Solution:
    """The .sln to open: either the auto-derived Allc one or a custom path."""

    name: str
    path: Path


@dataclass(frozen=True)
class LaunchPlan:
    """Everything needed to launch (or describe) one IDE session."""

    ide: str  # IDE_VS or IDE_RIDER
    launcher: Path  # the editor executable to run (devenv.exe / rider64.exe)
    visual_studio: VisualStudio
    cadlib: CadlibBuild
    solution: Solution
    process_env: dict[str, str]  # full environment handed to the child process
    managed_env: dict[str, str]  # only the variables we set (for --dry-run)


@dataclass(frozen=True)
class Config:
    """Parsed TOML config plus the accessors used to build a LaunchPlan."""

    path: Path
    cadlib_root: Path
    cadwork_dir: Path
    default_vs: str | None
    default_cadlib: str | None
    default_solution: str
    default_ide: str
    rider_exe: Path | None  # rider64.exe; None when not configured
    const_env: dict[str, str]  # version-independent env + author identity
    path_prepend: list[str]
    tool_paths: list[str]
    custom_solutions: dict[str, str]  # name -> .sln path
    _vs_profiles: dict
    _cadlib_profiles: dict

    @classmethod
    def load(cls, path: Path) -> "Config":
        with path.open("rb") as fh:
            raw = tomllib.load(fh)
        for key in ("vs", "cadlib", "cadlib_root", "cadwork_dir"):
            if key not in raw:
                raise ConfigError(f"Config {path} is missing required key '{key}'.")
        rider_raw = raw.get("rider_exe")
        return cls(
            path=path,
            cadlib_root=Path(raw["cadlib_root"]),
            cadwork_dir=Path(raw["cadwork_dir"]),
            default_vs=raw.get("default_vs"),
            default_cadlib=raw.get("default_cadlib"),
            default_solution=raw.get("default_solution", ALLC_SOLUTION),
            default_ide=raw.get("default_ide", IDE_VS),
            rider_exe=Path(rider_raw) if rider_raw else None,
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
        raise ConfigError(f"Unknown IDE '{chosen}'. Configured: {IDE_VS}, {IDE_RIDER}")

    def solution(self, name: str | None, cadlib: CadlibBuild) -> Solution:
        # The Allc solution is always available; custom entries sit next to it.
        available = {ALLC_SOLUTION: cadlib.allc_solution}
        available.update({n: Path(p) for n, p in self.custom_solutions.items()})
        chosen = name or self.default_solution
        if chosen not in available:
            listing = ", ".join(sorted(available))
            raise ConfigError(f"Unknown solution '{chosen}'. Configured: {listing}")
        return Solution(name=chosen, path=available[chosen])


# --- Plan construction -------------------------------------------------------


def resolve_config_path(cli_config: str | None) -> Path:
    """Find the config file independently of the current working directory."""
    if cli_config:
        return Path(cli_config).expanduser()
    env_value = os.environ.get(ENV_CONFIG_VAR)
    if env_value:
        return Path(env_value).expanduser()
    # Next to this script -> found no matter where the launcher is invoked from.
    return Path(__file__).resolve().parent / DEFAULT_CONFIG_NAME


def build_launch_plan(
    cfg: Config,
    vs_key: str | None,
    cadlib_key: str | None,
    solution_name: str | None,
    ide: str | None,
) -> LaunchPlan:
    vs = cfg.visual_studio(vs_key)
    cadlib = cfg.cadlib(cadlib_key)
    solution = cfg.solution(solution_name, cadlib)
    ide_label, launcher = cfg.launcher(ide, vs)

    # Later layers win: const < cadwork version env < VS toolchain.
    managed: dict[str, str] = {}
    managed.update(cfg.const_env)
    managed.update(cadlib.env())
    managed.update(vs.toolchain_env())
    managed = {k: str(v) for k, v in managed.items()}  # env values must be str

    process_env = os.environ.copy()
    process_env.update(managed)

    # Inherited PATH read from the live, case-insensitive os.environ; collapse
    # any case variants so the child can't end up with both "Path" and "PATH".
    inherited = os.environ.get("PATH", "")
    for key in [k for k in process_env if k.upper() == "PATH"]:
        del process_env[key]
    parts = [str(cadlib.qt_bin_dir), *cfg.path_prepend, *cfg.tool_paths]
    if inherited:
        parts.append(inherited)
    path_value = os.pathsep.join(parts)
    process_env["PATH"] = path_value
    managed["PATH"] = path_value

    return LaunchPlan(
        ide=ide_label,
        launcher=launcher,
        visual_studio=vs,
        cadlib=cadlib,
        solution=solution,
        process_env=process_env,
        managed_env=managed,
    )


# --- CLI ---------------------------------------------------------------------


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="launch_vs_allc.py",
        description="Launch Visual Studio with a cadwork Allc build environment "
        "(all settings come from a TOML config file).",
    )
    parser.add_argument("--vs", help="Visual Studio key from the config (e.g. 2022, 2026)")
    parser.add_argument(
        "--cadlib", metavar="VERSION",
        help="cadlib version key from the config (e.g. 32.0, 33.0, 34.0)",
    )
    parser.add_argument(
        "--solution", metavar="NAME",
        help=f"solution to open: '{ALLC_SOLUTION}' (auto-derived) or a custom "
        "name from the [solutions] config table",
    )
    parser.add_argument(
        "--ide", choices=[IDE_VS, IDE_RIDER],
        help=f"editor to launch: '{IDE_VS}' (devenv.exe) or '{IDE_RIDER}' "
        f"(rider64.exe); default comes from the config (default_ide)",
    )
    parser.add_argument("--config", help="path to the TOML config file")
    parser.add_argument(
        "--dry-run", action="store_true",
        help="resolve and print paths + environment, but do not launch VS",
    )
    return parser.parse_args(argv[1:])


def main() -> int:
    args = parse_args(sys.argv)

    config_path = resolve_config_path(args.config)
    try:
        cfg = Config.load(config_path)
    except FileNotFoundError:
        print(f"Config file not found: {config_path}", file=sys.stderr)
        print(
            f"Put {DEFAULT_CONFIG_NAME} next to the script, set %{ENV_CONFIG_VAR}%, "
            f"or pass --config.",
            file=sys.stderr,
        )
        return 2
    except tomllib.TOMLDecodeError as exc:
        print(f"Invalid TOML in {config_path}: {exc}", file=sys.stderr)
        return 2
    except ConfigError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    try:
        plan = build_launch_plan(
            cfg,
            args.vs or cfg.default_vs,
            args.cadlib or cfg.default_cadlib,
            args.solution,
            args.ide,
        )
    except ConfigError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    vs, cadlib, solution = plan.visual_studio, plan.cadlib, plan.solution

    if args.dry_run:
        print(f"config  : {config_path}")
        print(f"{plan.ide} + VS{vs.key} toolchain + cadlib {cadlib.version} + solution {solution.name}")
        print(f"  launcher: {plan.launcher}  ({'found' if plan.launcher.is_file() else 'MISSING'})")
        print(f"  solution: {solution.path}  ({'found' if solution.path.is_file() else 'MISSING'})")
        print("  environment:")
        for key in sorted(plan.managed_env):
            print(f"    {key}={plan.managed_env[key]}")
        return 0

    if not plan.launcher.is_file():
        print(f"{plan.ide} executable not found: {plan.launcher}", file=sys.stderr)
        return 1
    if not solution.path.is_file():
        print(f"Solution not found: {solution.path}", file=sys.stderr)
        return 1

    print(
        f"[{config_path.name}] Launching {plan.ide} (VS{vs.key} toolchain) "
        f"+ cadlib {cadlib.version} -> {solution.path.name}"
    )
    subprocess.Popen(
        [str(plan.launcher), str(solution.path)],
        env=plan.process_env,
        cwd=str(solution.path.parent),
        creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
