# cwbuildenv

Launch an IDE (Visual Studio, Rider, or VS Code) with a cadwork **cadlib /
Allc** build environment.

The launcher sets every environment variable a cadlib build expects
(`CW_*`, `QTDIR`, `ARCH_*`, a prepended `PATH`), then opens the right `.sln` in
your editor of choice — all driven by a single TOML config file. Pick a VS
version, a cadlib version, a solution, and an editor (`--ide vs|rider|code`);
the launcher resolves the rest.

For **Visual Studio** and **VS Code**, the launcher runs the selected VS install's
`VsDevCmd.bat` and uses the captured **Developer environment** as the base — so
`cl`, `msbuild`, `INCLUDE` and `LIB` are all present. devenv needs this because
Visual Studio's *design-time build* (the one that feeds IntelliSense) shells out
to `qmake`, which probes for `cl` **on `PATH`**; without it the design-time build
fails and IntelliSense silently drops the project's include dirs (cadlib headers
show as not found) even though a real build — which gets `cl` via the toolset, not
`PATH` — still succeeds. For VS Code the same base makes every integrated terminal
a Developer PowerShell. **Rider** manages its own toolchain, so it just inherits
the current environment.

The launcher does **not** pin individual VS toolchain variables (`VCTargetsPath`,
`VSINSTALLDIR`, `VisualStudioVersion`, …): the `.vcxproj` resolves its own
`PlatformToolset`, and hand-forcing those makes the C++ targets load
inconsistently. The toolchain arrives wholesale through the captured Developer
environment instead.

## Layout

| Path                            | Purpose                                                                       |
| ------------------------------- | ----------------------------------------------------------------------------- |
| `cwbuildenv/`                   | The launcher package (see [Project structure](#project-structure)).          |
| `cwbuildenv.py`                 | Thin entry point that forwards to the package (kept so the wrappers and `python cwbuildenv.py` work unchanged). |
| `cwbuildenv.toml`               | **Committed** base config: defaults + VS/cadlib version metadata + project env. |
| `cwbuildenv.local.toml`         | **Gitignored** per-user overlay: your machine paths, IDE exes, author identity. |
| `cwbuildenv.local.toml.example` | Template — copy it to `cwbuildenv.local.toml` and fill in your paths.         |
| `cwbuildenv.cmd`                | Wrapper so you can call `cwbuildenv` from any directory.                       |
| `cwbuildenv.ps1`                | PowerShell wrapper with the same behavior as the CMD wrapper.                 |

### Project structure

The logic lives in the `cwbuildenv` package, split into focused modules:

| Module                   | Responsibility                                                          |
| ------------------------ | ---------------------------------------------------------------------- |
| `cwbuildenv/constants.py`| Magic strings (config file names, IDE keys).                          |
| `cwbuildenv/errors.py`   | The `ConfigError` exception.                                          |
| `cwbuildenv/models.py`   | Domain objects: `Version`, `VisualStudio`, `CadlibBuild`, `Solution`, `LaunchPlan`. |
| `cwbuildenv/config.py`   | TOML loading + deep-merge of the overlay + the `Config` accessors.    |
| `cwbuildenv/devenv.py`   | Capturing the `VsDevCmd.bat` developer environment (`--ide code`).    |
| `cwbuildenv/plan.py`     | Assembling a `LaunchPlan` from a `Config` and the CLI selection.      |
| `cwbuildenv/cli.py`      | Argument parsing and the `main()` entry point.                        |
| `cwbuildenv/__main__.py` | Lets you run the tool with `python -m cwbuildenv`.                    |

## Install

1. Keep the files in the **same folder**.
2. Create your machine-specific config:
   ```cmd
   copy cwbuildenv.local.toml.example cwbuildenv.local.toml
   ```
   then edit `cwbuildenv.local.toml` with your real paths. It is gitignored, so
   `git pull` / commits to the shared base never overwrite it.
3. Add that folder to your `PATH` so `cwbuildenv` is available everywhere.
4. Requires **Python 3.11+** (uses the standard-library `tomllib`). On 3.10 or
   older, `pip install tomli`.

Once on `PATH`, `cwbuildenv.cmd` forwards to the Python script and always finds
its config next to itself, no matter what directory you run it from. In
PowerShell, `cwbuildenv.ps1` does the same argument forwarding with `$args`.

## Usage

```cmd
cwbuildenv                              :: defaults (VS2026 + cadlib 33.0 + allc)
cwbuildenv --vs 2022 --cadlib 32.0      :: pick a VS and cadlib version
cwbuildenv --cadlib 34.0 --dry-run      :: print everything, launch nothing
cwbuildenv --solution mytool            :: open a custom solution (see below)
cwbuildenv --ide rider                  :: open in Rider instead of Visual Studio
cwbuildenv --ide code                   :: open in VS Code (Developer PowerShell)
cwbuildenv --config D:\path\other.toml  :: use a different config file
```

```powershell
cwbuildenv
cwbuildenv --vs 2022 --cadlib 32.0
```

### Options

| Option              | Description                                                                 |
| ------------------- | -------------------------------------------------------------------------- |
| `--vs KEY`          | Visual Studio key from the config (e.g. `2022`, `2026`).                   |
| `--cadlib VERSION`  | cadlib version key from the config (e.g. `32.0`, `33.0`, `34.0`).          |
| `--solution NAME`   | Solution to open: `allc` (auto-derived) or a name from `[solutions]`.      |
| `--ide IDE`         | Editor to launch: `vs` (devenv.exe), `rider` (rider64.exe), or `code` (VS Code). |
| `--config PATH`     | Path to the TOML config file (overrides the default lookup).               |
| `--dry-run`         | Resolve and print all paths + the full environment, but do **not** launch. |

Any option left out falls back to the matching `default_*` key in the config.

`--dry-run` is the fastest way to debug a misconfiguration: it prints the
resolved `devenv.exe`, the solution path (with a `found` / `MISSING` marker),
and every environment variable the launcher would set. Each variable whose value
is a filesystem path (`CW_3RD_PARTY`, `QTDIR`, the implib dirs, …) gets its own
`found` / `MISSING` marker too, plus a closing summary, so
a dependency pointing at a non-existent directory is obvious at a glance.

## Configuration

Configuration is **layered** across two files. Windows paths use
**single-quoted** TOML *literal* strings so backslashes are taken verbatim (no
escaping needed).

| File                    | Committed? | Holds                                                                 |
| ----------------------- | ---------- | --------------------------------------------------------------------- |
| `cwbuildenv.toml`       | yes        | Generic base — defaults, VS/cadlib version metadata, project `[env]`. |
| `cwbuildenv.local.toml` | no (gitignored) | Your machine — `cadlib_root`, `cadwork_dir`, IDE exes, VS install roots, `[author]`, custom `[solutions]`. |

At load time the launcher reads the base, then **deep-merges**
`cwbuildenv.local.toml` (if present) on top — your values win. The merge is
recursive, so a `[vs."2026"]` block in the local file can add just `root` while
the base keeps that install's `version`. Scalars and arrays replace wholesale;
tables merge key-by-key at every depth.

Because every personal path lives only in the gitignored overlay, pulling or
committing changes to the shared base config can never clobber your setup.
`--dry-run` prints both the `config` (base) and `local` (overlay) paths so you
can see exactly what was merged.

> A fresh checkout has no `cwbuildenv.local.toml` — copy it from
> `cwbuildenv.local.toml.example`. Without it, the launcher exits with a config
> error naming the missing key and pointing at the overlay file.

### Top-level keys

These live in the base `cwbuildenv.toml` (defaults) and the overlay
`cwbuildenv.local.toml` (the machine paths):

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
name to a `.sln` path — then select one with `--solution NAME` (or make it the
`default_solution`):

```toml
[solutions]
bim      = '3d\Bim\Bim.sln'              # relative -> follows --cadlib
mytool   = 'D:\source\mytool\mytool.sln' # absolute -> fixed location
```

A **relative** path resolves under the selected cadlib version tree
(`<cadlib_root>\v_<ver>\...`), so `--cadlib 34.0 --solution bim` opens the `bim`
solution from the `v_34.0` tree and `--cadlib 33.0` from `v_33.0` — the same way
`allc` tracks the version. An **absolute** path is used verbatim and stays
pinned regardless of `--cadlib`.

```cmd
cwbuildenv --solution mytool
```

> The `[solutions]` table must stay **below** all top-level keys
> (`path_prepend`, `tool_paths`, …) in the TOML file, otherwise those bare keys
> would be parsed as part of the table.

### Editors (`--ide`)

Three editors are supported; the cadlib build environment (the `CW_*` / `QTDIR` /
`ARCH_*` vars + a prepended `PATH`) is set up the same way for all of them. VS and
VS Code additionally get the captured VS Developer environment as their base;
Rider inherits the plain environment (see the note in the intro).

```toml
default_ide = "vs"   # "vs" (devenv.exe), "rider" (rider64.exe), or "code" (VS Code)

# Required only for --ide rider:
rider_exe = 'C:\Users\you\AppData\Local\Programs\Rider\bin\rider64.exe'

# Required only for --ide code:
code_exe  = 'C:\Users\you\AppData\Local\Programs\Microsoft VS Code\Code.exe'

# Optional (--ide code): what VS Code opens — a folder or a .code-workspace.
# When unset, VS Code opens the selected solution's folder.
# code_open = 'D:\source\cadlib'
```

- **`vs`** opens the `.sln` in `devenv.exe`, launched with the VS Developer
  environment so IntelliSense's design-time build (`qmake` → `cl`) works.
- **`rider`** opens the `.sln` in Rider, which resolves the MSBuild/VC toolchain
  itself.
- **`code`** opens a *folder* in VS Code (the `.sln`'s folder, or `code_open` if
  set). Before launching, the tool runs the selected VS install's `VsDevCmd.bat`
  and hands VS Code the captured **Developer environment**, so any integrated
  terminal is a Developer PowerShell ready to run
  `msbuild Allc33_0.sln /p:Configuration=Debug /p:Platform=x64`.

> **VS Code caveat — launch with no VS Code already running.** VS Code reuses an
> already-open instance: if a window is already open, it hands the folder to the
> *existing* process (with its *original* environment) and the injected Developer
> environment is lost. Close VS Code first, then `cwbuildenv --ide code`. If you
> must keep another window open, force a separate instance with an isolated
> `--user-data-dir`, or define a Developer-PowerShell terminal profile in
> `.vscode/settings.json` instead.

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

`version` is per VS release and only appears in `--dry-run` output. The launcher
does **not** inject any VS toolchain variables (`VCTargetsPath`, `VSINSTALLDIR`,
etc.) — devenv/Rider resolve the toolchain from the solution's own
`PlatformToolset`, so forcing those from here only breaks project loading.

```toml
[vs."2022"]
root    = 'C:\Program Files\Microsoft Visual Studio\2022\Professional'
version = "17.0"

[vs."2026"]
root    = 'C:\Program Files\Microsoft Visual Studio\18\Professional'
version = "18.0"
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

The launcher finds its **base** config in this order:

1. `--config PATH`
2. `%CWBUILDENV_CONFIG%` environment variable
3. `cwbuildenv.toml` next to `cwbuildenv.py`

Because the default is resolved relative to the script (not the current
directory), the launcher works from anywhere.

Whichever base path is chosen, the launcher then looks for a sibling **overlay**
named `<base-stem>.local.<ext>` (e.g. `cwbuildenv.toml` → `cwbuildenv.local.toml`,
or `--config foo.toml` → `foo.local.toml`) and deep-merges it on top if present.
The overlay is optional but is where machine-specific paths belong.

## Exit codes

| Code | Meaning                                                              |
| ---- | ------------------------------------------------------------------- |
| `0`  | Editor launched, or `--dry-run` completed.                          |
| `1`  | The editor executable or the open target (solution / folder) was not found on disk. |
| `2`  | Config problem: missing file, invalid TOML, an unknown key/name, or VsDevCmd failed. |

## How it works

The `cwbuildenv` package parses the config (`config.py`) into small, named
objects (`Config`, `VisualStudio`, `CadlibBuild`, `Solution`, `LaunchPlan` in
`models.py`), assembles the full environment (`plan.py`), then `cli.py` starts
the chosen editor on its open target as a detached process with that
environment and the target's folder as the working directory. For `--ide code`
the base environment is the full Developer environment captured from
`VsDevCmd.bat` (see `devenv.capture_dev_env`), with the cadlib/VS layers and the
Qt-prepended `PATH` applied on top.

You can run the launcher three equivalent ways:

```cmd
cwbuildenv                  :: via the .cmd / .ps1 wrapper on PATH
python cwbuildenv.py        :: the thin entry-point script
python -m cwbuildenv        :: the package directly
```
