"""Assembling a :class:`LaunchPlan` from a Config and the CLI selection."""

from __future__ import annotations

import os

from .config import Config
from .constants import IDE_CODE, IDE_VS
from .devenv import capture_dev_env
from .models import LaunchPlan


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

    # Later layers win: const < cadwork version env.
    #
    # We do NOT force individual VS toolchain variables (VCTargetsPath,
    # VSINSTALLDIR, VCInstallDir, VisualStudioVersion): the .vcxproj declares its
    # own PlatformToolset and imports $(VCTargetsPath)\Microsoft.Cpp.props, so
    # pinning those by hand makes the C++ targets load inconsistently. The
    # toolchain instead arrives wholesale via the captured developer environment
    # (base_env, below).
    managed: dict[str, str] = {}
    managed.update(cfg.const_env)
    managed.update(cadlib.env())
    managed = {k: str(v) for k, v in managed.items()}  # env values must be str

    # devenv and VS Code both get the full VsDevCmd *Developer* environment as
    # their base; Rider manages its own toolchain, so it just inherits os.environ.
    #   - VS Code: every integrated terminal becomes a Developer PowerShell.
    #   - devenv: the Qt/MSBuild *design-time* build (the one VS runs to feed
    #     IntelliSense) shells out to qmake, which probes for cl.exe ON PATH to
    #     read the Qt config. A plain environment has no cl, so the design-time
    #     build fails and IntelliSense silently drops the project's include dirs
    #     (cadlib headers show as not found) even though a real build -- which
    #     gets cl via the toolset, not PATH -- still succeeds.
    base_env = (
        capture_dev_env(vs) if ide_label in (IDE_VS, IDE_CODE) else dict(os.environ)
    )
    process_env = dict(base_env)
    process_env.update(managed)

    # Inherited PATH read from the base env (case-insensitively); collapse any
    # case variants so the child can't end up with both "Path" and "PATH".
    inherited = next((v for k, v in base_env.items() if k.upper() == "PATH"), "")
    for key in [k for k in process_env if k.upper() == "PATH"]:
        del process_env[key]
    parts = [str(cadlib.qt_bin_dir), *cfg.path_prepend, *cfg.tool_paths]
    if inherited:
        parts.append(inherited)
    path_value = os.pathsep.join(parts)
    process_env["PATH"] = path_value
    managed["PATH"] = path_value

    # VS Code opens a folder (configurable, else the solution's folder); the
    # other editors open the .sln itself.
    if ide_label == IDE_CODE:
        open_target = cfg.code_open if cfg.code_open else solution.path.parent
    else:
        open_target = solution.path

    return LaunchPlan(
        ide=ide_label,
        launcher=launcher,
        visual_studio=vs,
        cadlib=cadlib,
        solution=solution,
        open_target=open_target,
        process_env=process_env,
        managed_env=managed,
    )
