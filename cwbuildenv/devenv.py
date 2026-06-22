"""Capturing the full Visual Studio Developer Command Prompt environment.

Used for ``--ide code``: VS Code is handed this environment as its base so every
integrated terminal is a Developer PowerShell.
"""

from __future__ import annotations

import subprocess

from .errors import ConfigError
from .models import VisualStudio


def capture_dev_env(vs: VisualStudio) -> dict[str, str]:
    """Run VsDevCmd.bat and capture the full Developer Command Prompt environment.

    The returned dict supersets os.environ with everything a developer shell sets
    up -- msbuild and cl on PATH, INCLUDE, LIB, etc. Handed to VS Code as its base
    environment, it makes every integrated terminal a Developer PowerShell.
    """
    devcmd = vs.vsdevcmd
    if not devcmd.is_file():
        raise ConfigError(f"VsDevCmd.bat not found for VS{vs.key}: {devcmd}")
    # Use a single '&' (not '&&') so `set` always runs and we capture the env even
    # though VsDevCmd can exit non-zero on harmless noise (e.g. a vswhere fallback).
    # Success is judged by the env it produced, not by its exit code. The noise
    # lands on stderr; stdout is the clean `set` dump.
    #
    # shell=True (a plain string, not an argv list) is deliberate: the command mixes
    # a quoted path, '&' and 'set', and argv-list quoting (list2cmdline) would
    # backslash-escape the inner quotes and hand cmd a mangled command line. As a
    # string, cmd /c strips the outer quotes and runs it verbatim.
    command = f'call "{devcmd}" -arch=amd64 -host_arch=amd64 -no_logo & set'
    completed = subprocess.run(command, capture_output=True, shell=True)
    # cmd's `set` output is in the console codepage, not UTF-8.
    text = completed.stdout.decode("mbcs", errors="replace")
    env: dict[str, str] = {}
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        if sep and key:
            env[key] = value
    # A real Developer environment always exports the VC tools dir; its absence
    # means VsDevCmd never set things up, so refuse rather than launch half-armed.
    if "VCToolsInstallDir" not in env:
        raise ConfigError(
            f"VsDevCmd.bat for VS{vs.key} did not produce a developer environment "
            f"(no VCToolsInstallDir): {devcmd}"
        )
    return env
