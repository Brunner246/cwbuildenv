@echo off
rem Wrapper so launch_vs_allc.py can be called from any directory.
rem Keep this file in the SAME folder as launch_vs_allc.py and launch_vs_allc.toml,
rem then add that folder to your PATH. %~dp0 is this file's own folder, so the
rem script and its config are always found regardless of the current directory.
python "%~dp0launch_vs_allc.py" %*
