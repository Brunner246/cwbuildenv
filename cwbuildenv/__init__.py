"""cwbuildenv — launch an IDE with a cadwork cadlib (Allc) build environment.

The package is split into focused modules:

  constants  — magic strings (config names, IDE keys)
  errors     — the ConfigError exception
  models     — the domain objects (Version, VisualStudio, CadlibBuild, …)
  config     — TOML loading + the Config accessors
  devenv     — capturing the VsDevCmd developer environment
  plan       — assembling a LaunchPlan from a Config + CLI selection
  cli        — argument parsing and the main() entry point

The public entry point is :func:`cwbuildenv.cli.main`; run the tool with
``python -m cwbuildenv`` or via the thin ``cwbuildenv.py`` launcher.
"""

from __future__ import annotations

from .errors import ConfigError

__all__ = ["ConfigError", "main"]


def main() -> int:
    """Convenience re-export of :func:`cwbuildenv.cli.main`."""
    from .cli import main as _main

    return _main()
