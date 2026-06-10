# launch-vs

Launch Visual Studio with a cadwork **Allc** build environment.

The launcher sets every environment variable a cadlib build expects
(`CW_*`, `QTDIR`, `ARCH_*`, the VS toolchain vars, a prepended `PATH`), then
opens the right `.sln` in the right Visual Studio — all driven by a single TOML
config file. Pick a VS version, a cadlib version, and a solution; the launcher
resolves the rest.

## Files

| File                  | Purpose                                                        |
| --------------------- | ------------------------------------------------------------- |
| `launch_vs_allc.py`   | The launcher.                                                  |
| `launch_vs_allc.toml` | All configuration (paths, versions, env vars, solutions).     |
| `launch-vs.cmd`       | Wrapper so you can call `launch-vs` from any directory.        |
| `launch-vs.ps1`       | PowerShell wrapper with the same behavior as the CMD wrapper.  |

## Install

1. Keep all three files in the **same folder**.
2. Add that folder to your `PATH` so `launch-vs` is available everywhere.
3. Requires **Python 3.11+** (uses the standard-library `tomllib`). On 3.10 or
   older, `pip install tomli`.

Once on `PATH`, `launch-vs.cmd` forwards to the Python script and always finds
its config next to itself, no matter what directory you run it from. In
PowerShell, `launch-vs.ps1` does the same argument forwarding with `$args`.

## Usage

```cmd
launch-vs                              :: defaults (VS2026 + cadlib 33.0 + allc)
launch-vs --vs 2022 --cadlib 32.0      :: pick a VS and cadlib version
launch-vs --cadlib 34.0 --dry-run      :: print everything, launch nothing
launch-vs --solution mytool            :: open a custom solution (see below)
launch-vs --config D:\path\other.toml  :: use a different config file
```

```powershell
launch-vs
launch-vs --vs 2022 --cadlib 32.0
```

### Options

| Option              | Description                                                                 |
| ------------------- | -------------------------------------------------------------------------- |
| `--vs KEY`          | Visual Studio key from the config (e.g. `2022`, `2026`).                   |
| `--cadlib VERSION`  | cadlib version key from the config (e.g. `32.0`, `33.0`, `34.0`).          |
| `--solution NAME`   | Solution to open: `allc` (auto-derived) or a name from `[solutions]`.      |
| `--config PATH`     | Path to the TOML config file (overrides the default lookup).               |
| `--dry-run`         | Resolve and print all paths + the full environment, but do **not** launch. |

Any option left out falls back to the matching `default_*` key in the config.

`--dry-run` is the fastest way to debug a misconfiguration: it prints the
resolved `devenv.exe`, the solution path (with a `found` / `MISSING` marker),
and every environment variable the launcher would set.

## Configuration

All settings live in `launch_vs_allc.toml`. Windows paths use **single-quoted**
TOML *literal* strings so backslashes are taken verbatim (no escaping needed).

### Top-level keys

```toml
default_vs       = "2026"          # used when --vs is omitted
default_cadlib   = "33.0"          # used when --cadlib is omitted
default_solution = "allc"          # used when --solution is omitted

cadlib_root = 'D:\source\cadlib'   # root of the cadlib source tree
cadwork_dir = 'D:\cadwork.dir'     # cadwork install dir (holds exe_<year>)

path_prepend = [ ... ]             # version-independent PATH entries
tool_paths   = [ ... ]             # extra tool folders for VS's terminal
```

The child process `PATH` is built as:
`<Qt bin dir> ; path_prepend… ; tool_paths… ; <inherited PATH>`.

### Solutions

The built-in **`allc`** solution is always available and is derived
automatically from the chosen cadlib version
(`<cadlib_root>\v_<ver>\3d\Allc\Allc<ver>.sln`).

To open something else, add named entries under `[solutions]` — each maps a
name to a literal `.sln` path — then select one with `--solution NAME` (or make
it the `default_solution`):

```toml
[solutions]
mytool   = 'D:\source\mytool\mytool.sln'
sandbox  = 'D:\experiments\sandbox\sandbox.sln'
```

```cmd
launch-vs --solution mytool
```

> The `[solutions]` table must stay **below** all top-level keys
> (`path_prepend`, `tool_paths`, …) in the TOML file, otherwise those bare keys
> would be parsed as part of the table.

### Environment & author identity

```toml
[env]                              # version-independent env vars, set verbatim
CW_PROJECT    = "3d"
CW_DEBUG_FILE = "debugFile31.3d"

[author]                          # cadwork author identity, set at VS runtime
CW_AUTHOR_NAME     = "Brunner"
CW_AUTHOR_INITIALS = "mbr"
CW_AUTHOR_EMAIL    = "brunner@cadwork.swiss"
```

### Visual Studio installs

`vctargets_folder` tracks the IDE: `v170` = VS2022, `v180` = VS2026.

```toml
[vs."2022"]
root             = 'C:\Program Files\Microsoft Visual Studio\2022\Professional'
version          = "17.0"
vctargets_folder = "v170"

[vs."2026"]
root             = 'C:\Program Files\Microsoft Visual Studio\18\Professional'
version          = "18.0"
vctargets_folder = "v180"
```

### cadlib versions

`exe_year` selects the cadwork program folder (`exe_<year>`); `arch_*` are the
per-version build variants.

```toml
[cadlib."33.0"]
exe_year   = "2026"
arch_net   = "NT_VC15_64_DLL"
arch_hoops = "nt_x64_v143"
```

## Config file lookup

The launcher finds its config in this order:

1. `--config PATH`
2. `%LAUNCH_VS_ALLC_CONFIG%` environment variable
3. `launch_vs_allc.toml` next to `launch_vs_allc.py`

Because the default is resolved relative to the script (not the current
directory), the launcher works from anywhere.

## Exit codes

| Code | Meaning                                                              |
| ---- | ------------------------------------------------------------------- |
| `0`  | VS launched, or `--dry-run` completed.                              |
| `1`  | `devenv.exe` or the selected solution file was not found on disk.   |
| `2`  | Config problem: missing file, invalid TOML, or an unknown key/name. |

## How it works

`launch_vs_allc.py` parses the config into small, named objects
(`Config`, `VisualStudio`, `CadlibBuild`, `Solution`, `LaunchPlan`), assembles
the full environment, then starts `devenv.exe <solution>` as a detached process
with that environment and the solution's folder as the working directory.
