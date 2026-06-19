"""Command-line argument parsing and the ``main`` entry point."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tomllib
from pathlib import Path

from .config import Config, resolve_config_path
from .constants import (
    ALLC_SOLUTION,
    DEFAULT_CONFIG_NAME,
    ENV_CONFIG_VAR,
    IDE_CODE,
    IDE_RIDER,
    IDE_VS,
)
from .errors import ConfigError
from .plan import build_launch_plan

# An env value that starts with a drive letter (e.g. "D:\..." or "C:/...") is a
# filesystem path we can existence-check in --dry-run. Version strings ("33.0"),
# arch tags, author names and CW_DEBUG_FILE don't match, so they're left alone.
_ABS_PATH_RE = re.compile(r"^[A-Za-z]:[\\/]")


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="cwbuildenv",
        description="Launch an IDE (Visual Studio, Rider, or VS Code) with a "
        "cadwork cadlib (Allc) build environment "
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
        "--ide", choices=[IDE_VS, IDE_RIDER, IDE_CODE],
        help=f"editor to launch: '{IDE_VS}' (devenv.exe), '{IDE_RIDER}' "
        f"(rider64.exe), or '{IDE_CODE}' (VS Code, Developer PowerShell); "
        f"default comes from the config (default_ide)",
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
        print(f"local   : {cfg.local_path if cfg.local_path else '(none — base only)'}")
        print(f"{plan.ide} + VS{vs.key} toolchain + cadlib {cadlib.version} + solution {solution.name}")
        print(f"  launcher: {plan.launcher}  ({'found' if plan.launcher.is_file() else 'MISSING'})")
        print(f"  solution: {solution.path}  ({'found' if solution.path.is_file() else 'MISSING'})")
        print(f"  open    : {plan.open_target}  ({'found' if plan.open_target.exists() else 'MISSING'})")
        if plan.ide == IDE_CODE:
            vct = plan.process_env.get("VCToolsInstallDir", "?")
            print(f"  dev env : full VsDevCmd developer environment injected as base "
                  f"(VCToolsInstallDir={vct}; msbuild/cl on PATH below)")
        # These two are intentionally unversioned bases: the project appends
        # "_<CW3D_LO_VER>" itself, so the directory to existence-check is the
        # value with that suffix, not the bare value.
        version_suffixed = {"CW_IMPLIB_RELEASE_X64", "CW_IMPLIB_DEBUG_X64"}
        cw_ver = plan.managed_env.get("CW3D_LO_VER", "")
        print("  environment:")
        missing = 0
        for key in sorted(plan.managed_env):
            value = plan.managed_env[key]
            # Mark path-valued vars found/MISSING; skip PATH (a long ;-joined
            # list of mostly-inherited system entries).
            if key.upper() != "PATH" and _ABS_PATH_RE.match(value):
                probe = f"{value}_{cw_ver}" if key in version_suffixed and cw_ver else value
                if Path(probe.rstrip("\\/")).exists():
                    mark = "  (found)"
                else:
                    mark = "  (MISSING)"
                    missing += 1
            else:
                mark = ""
            print(f"    {key}={value}{mark}")
        if missing:
            print(f"  {missing} dependency path(s) MISSING (see above)")
        else:
            print("  all dependency paths exist")
        return 0

    if not plan.launcher.is_file():
        print(f"{plan.ide} executable not found: {plan.launcher}", file=sys.stderr)
        return 1
    if not plan.open_target.exists():
        print(f"Open target not found: {plan.open_target}", file=sys.stderr)
        return 1

    cwd = plan.open_target if plan.open_target.is_dir() else plan.open_target.parent
    print(
        f"[{config_path.name}] Launching {plan.ide} (VS{vs.key} toolchain) "
        f"+ cadlib {cadlib.version} -> {plan.open_target.name}"
    )
    subprocess.Popen(
        [str(plan.launcher), str(plan.open_target)],
        env=plan.process_env,
        cwd=str(cwd),
        creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    return 0
