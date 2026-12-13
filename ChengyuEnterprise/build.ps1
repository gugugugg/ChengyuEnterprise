param(
    [ValidateSet('All','Native','Java','Forms','Frontend')][string]$Component = 'All',
    [switch]$Incremental
)
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $env:PYTHONUTF8 = '1'
    $env:PYTHONDONTWRITEBYTECODE = '1'
    if (-not $env:CHENGYU_TOOLS) {
        $env:CHENGYU_TOOLS = python -c 'from infrastructure.toolchain import depot; print(depot())'
    }
    if ($Component -in @('All','Native')) {
        python foundation/build.py --rules
        if ($LASTEXITCODE) { throw '柜台计算组件未能完成编译' }
    }
    if ($Component -in @('All','Java')) {
        $params = @('tools/central/build.py')
        if (-not $Incremental) { $params += '--all' }
        python @params
        if ($LASTEXITCODE) { throw '订货中心未能完成编译' }
    }
    if ($Component -in @('All','Forms')) {
        & "$PSScriptRoot\reporting\build.ps1" -Incremental:$Incremental
    }
    if ($Component -in @('All','Frontend')) {
        Push-Location applications
        try {
            if (-not $Incremental -or -not (Test-Path -LiteralPath node_modules)) {
                $cachePath = Join-Path $env:CHENGYU_TOOLS 'frontend\npm'
                npm.cmd ci --offline --cache $cachePath --no-audit --no-fund
                if ($LASTEXITCODE) { throw '请核对运营工作台离线包位置' }
            }
            npm.cmd run build
            if ($LASTEXITCODE) { throw '运营工作台打包未完成' }
        }
        finally { Pop-Location }
    }
}
finally { Pop-Location }
