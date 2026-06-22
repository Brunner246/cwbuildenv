"""Domain objects parsed out of the config and assembled into a launch plan.

These are small, named value objects: a config profile becomes a typed object
with the renderings it needs as named accessors, instead of inline string
surgery on bare strings sprinkled through the code.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .errors import ConfigError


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

    @classmethod
    def from_config(cls, key: str, data: dict) -> "VisualStudio":
        return cls(
            key=key,
            root=Path(data["root"]),
            version=Version.parse(data["version"], label="Visual Studio version"),
        )

    @property
    def devenv(self) -> Path:
        return self.root / "Common7" / "IDE" / "devenv.exe"

    @property
    def vsdevcmd(self) -> Path:
        return self.root / "Common7" / "Tools" / "VsDevCmd.bat"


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
    def version_tree(self) -> Path:
        # Root of this cadlib version's source tree, e.g. D:\source\cadlib\v_34.0.
        return self.cadlib_root / self.version_token

    def solution_path(self, raw: str) -> Path:
        """Resolve a configured custom-solution path against this cadlib version.

        Relative paths resolve under the version tree (cadlib_root/v_<version>),
        so --cadlib selects the matching tree the same way `allc` does. Absolute
        paths are used verbatim, for solutions that live outside the tree and
        should stay pinned regardless of the selected version.
        """
        path = Path(raw)
        return path if path.is_absolute() else self.version_tree / path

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
        return self.version_tree / "3d" / "Allc" / f"Allc{short}.sln"

    def env(self) -> dict[str, str]:
        ver = self.version.dotted
        arch3d = self.exe_dir / "3d.x64"
        # The import library dir is versioned: _implib_33.0, _implib_34.0, ...
        # (suffix follows the cadlib version, so exe_2027/34.0 -> _implib_34.0).
        implib = arch3d / f"_implib_{ver}"
        # CW_IMPLIB_RELEASE_X64 / CW_IMPLIB_DEBUG_X64 are the *unversioned* base:
        # the project itself appends "_$(CW3D_LO_VER)" (e.g. AdditionalLibraryDirectories
        # = $(CW_IMPLIB_RELEASE_X64)_$(CW3D_LO_VER)\3d), so handing it the already-
        # versioned path would produce a doubled suffix (_implib_33.0_33.0) that
        # doesn't exist.
        implib_base = arch3d / "_implib"
        return {
            "CW3D_LO_VER": ver,
            "CW_LO_VER": ver,
            "CW2D_LO_VER": ver,
            "CW2DR_LO_VER": ver,
            "CW2DV_LO_VER": ver,
            "CW_EXE_LO_DIR": str(self.exe_dir),
            "CW_3RD_PARTY": str(self.cadlib_root / "3rdParty"),
            "CW_CADLIB": str(self.cadlib_root),
            "CW_IMPLIB": str(implib),
            "IMPLIB_DIR": str(implib / "common"),
            "CW_IMPLIB_RELEASE_X64": str(implib_base),
            "CW_IMPLIB_DEBUG_X64": str(implib_base),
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
    open_target: Path  # what the editor is told to open (the .sln, or a folder)
    process_env: dict[str, str]  # full environment handed to the child process
    managed_env: dict[str, str]  # only the variables we set (for --dry-run)
