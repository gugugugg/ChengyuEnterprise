param([switch]$Incremental)

$ErrorActionPreference = 'Stop'
$bin = Join-Path $PSScriptRoot 'out'
$framework = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319'
$compiler = Join-Path $framework 'csc.exe'
$base = @('/nologo','/target:library','/codepage:65001','/optimize+','/langversion:5')
$oldTemp = $env:TEMP
$oldTmp = $env:TMP
[void][IO.Directory]::CreateDirectory($bin)
try {
    $env:TEMP = $bin
    $env:TMP = $bin
    $engine = Join-Path $bin 'Chengyu.Forms.dll'
    $parts = Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'Engine') -Filter '*.cs'
    $fresh = (Test-Path -LiteralPath $engine) -and
             (($parts | Measure-Object -Property LastWriteTimeUtc -Maximum).Maximum -le
               (Get-Item -LiteralPath $engine).LastWriteTimeUtc)
    if (-not $Incremental -or -not $fresh) {
        & $compiler @base "/out:$engine" /reference:System.Web.Extensions.dll $parts.FullName
        if ($LASTEXITCODE) { throw '报表计算组件编译未完成' }
    }
    $writer = Join-Path $bin 'Chengyu.Publisher.exe'
    $source = Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'Office') -Filter '*.cs'
    & $compiler /nologo /target:exe /optimize+ /langversion:5 /codepage:65001 "/out:$writer" `
        "/reference:$engine" /reference:System.IO.Compression.dll /reference:System.Web.Extensions.dll `
        /reference:System.Xml.Linq.dll $source.FullName
    if ($LASTEXITCODE) { throw '报表发布器编译未完成' }
    Write-Host '已生成营运报表发布器'
}
finally {
    $env:TEMP = $oldTemp
    $env:TMP = $oldTmp
}
