param(
    [int]$Port = 7610,
    [string]$DataDir,
    [ValidateSet('sample','full')][string]$Profile = 'sample',
    [switch]$Open,
    [switch]$LocalOnly,
    [switch]$Stop
)
$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
if (-not $DataDir) {
    $DataDir = if ($Profile -eq 'full') { "$PSScriptRoot\var-full" } else { "$PSScriptRoot\var" }
}
$boot = @("$PSScriptRoot\run.py", '--data-dir', $DataDir, '--profile', $Profile, '--port', $Port)
if ($LocalOnly) { $boot += '--local-only' }
if ($Open) { $boot += '--open' }
if ($Stop) { $boot += '--stop' }
python @boot
exit $LASTEXITCODE
