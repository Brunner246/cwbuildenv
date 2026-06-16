# cwbuildenv

Launch an IDE (Visual Studio, Rider, or VS Code) with a cadwork **cadlib /
Allc** build environment.

The launcher sets every environment variable a cadlib build expects
(`CW_*`, `QTDIR`, `ARCH_*`, the VS toolchain vars, a prepended `PATH`), then
opens the right `.sln` in your editor of choice — all driven by a single TOML
config file. Pick a VS version, a cadlib version, a solution, and an editor
(`--ide vs|rider|code`); the launcher resolves the rest.

The selected Visual Studio always supplies the MSBuild/VC toolchain, even when
the editor is Rider or VS Code. For VS Code the launcher additionally runs that
VS install's `VsDevCmd.bat` and injects the captured **Developer environment**,
so every VS Code integrated terminal is a Developer PowerShell — `msbuild`,
`cl`, `INCLUDE` and `LIB` are ready, and `msbuild Allc33_0.sln` just works.

## Files

| File                            | Purpose                                                                       |
| ------------------------------- | ----------------------------------------------------------------------------- |
| `cwbuildenv.py`                 | The launcher.                                                                 |
| `cwbuildenv.toml`               | **Committed** base config: defaults + VS/cadlib version metadata + project env. |
| `cwbuildenv.local.toml`         | **Gitignored** per-user overlay: your machine paths, IDE exes, author identity. |
| `cwbuildenv.local.toml.example` | Template — copy it to `cwbuildenv.local.toml` and fill in your paths.         |
| `cwbuildenv.cmd`                | Wrapper so you can call `cwbuildenv` from any directory.                       |
| `cwbuildenv.ps1`                | PowerShell wrapper with the same behavior as the CMD wrapper.                 |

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
and every environment variable the launcher would set.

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
the base keeps that install's `version` and `vctargets_folder`. Scalars and
arrays replace wholesale; tables merge key-by-key at every depth.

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
name to a literal `.sln` path — then select one with `--solution NAME` (or make
it the `default_solution`):

```toml
[solutions]
mytool   = 'D:\source\mytool\mytool.sln'
sandbox  = 'D:\experiments\sandbox\sandbox.sln'
```

```cmd
cwbuildenv --solution mytool
```

> The `[solutions]` table must stay **below** all top-level keys
> (`path_prepend`, `tool_paths`, …) in the TOML file, otherwise those bare keys
> would be parsed as part of the table.

### Editors (`--ide`)

Three editors are supported; the build environment (cadlib version env + the
selected VS toolchain) is set up the same way for all of them.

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

- **`vs`** opens the `.sln` in `devenv.exe`.
- **`rider`** opens the `.sln` in Rider, which builds through the same MSBuild/VC
  toolchain.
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

`cwbuildenv.py` parses the config into small, named objects
(`Config`, `VisualStudio`, `CadlibBuild`, `Solution`, `LaunchPlan`), assembles
the full environment, then starts the chosen editor on its open target as a
detached process with that environment and the target's folder as the working
directory. For `--ide code` the base environment is the full Developer
environment captured from `VsDevCmd.bat` (see `capture_dev_env`), with the
cadlib/VS layers and the Qt-prepended `PATH` applied on top.
