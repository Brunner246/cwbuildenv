"""Configuration- and CLI-level constants shared across the package."""

from __future__ import annotations

# Config lookup.
ENV_CONFIG_VAR = "CWBUILDENV_CONFIG"
DEFAULT_CONFIG_NAME = "cwbuildenv.toml"

# The always-available, auto-derived solution name.
ALLC_SOLUTION = "allc"

# Supported editors (--ide).
IDE_VS = "vs"
IDE_RIDER = "rider"
IDE_CODE = "code"
