$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$pythonScript = Join-Path $scriptDir 'launch_vs_allc.py'

& python $pythonScript @args
$exitCode = $LASTEXITCODE

if ($null -ne $exitCode) {
    exit $exitCode
}