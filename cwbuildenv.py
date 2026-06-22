#!/usr/bin/env python3
r"""Thin launcher for the cwbuildenv package.

Opens Visual Studio, Rider, or VS Code with every environment variable a cadlib
build expects already set. All the real logic lives in the ``cwbuildenv``
package next to this file; this script just forwards to it so the existing
wrappers (cwbuildenv.cmd / cwbuildenv.ps1) and `python cwbuildenv.py` keep
working. The package can equally be run with `python -m cwbuildenv`.

Config lookup order:
  1. --config PATH
  2. %CWBUILDENV_CONFIG%
  3. cwbuildenv.toml next to this script

Usage:
    cwbuildenv.py                              # defaults from the config file
    cwbuildenv.py --vs 2022 --cadlib 32.0
    cwbuildenv.py --cadlib 34.0 --dry-run
    cwbuildenv.py --solution mytool            # a custom solution from the config
    cwbuildenv.py --ide rider                  # open in Rider instead of Visual Studio
    cwbuildenv.py --ide code                   # open in VS Code (Developer PowerShell)
    cwbuildenv.py --config D:\path\other.toml
"""

from __future__ import annotations

import sys
from pathlib import Path

# Make the sibling package importable even when this file is invoked by path
# (e.g. `python C:\tools\vslaunch\cwbuildenv.py`) from an unrelated directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from cwbuildenv.cli import main  # noqa: E402  (after sys.path bootstrap)

if __name__ == "__main__":
    raise SystemExit(main())
