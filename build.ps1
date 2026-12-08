param(
    [string]$Python = 'python.exe',
    [string]$OutputDirectory = (Join-Path $PSScriptRoot 'dist'),
    [string]$PyInstallerPath = ''
)
$ErrorActionPreference = 'Stop'
$resolvedOutput = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
$target = Join-Path $resolvedOutput 'ASSSubtitleConverter.exe'
if (Test-Path -LiteralPath $target) { throw 'Output already exists. Choose a different -OutputDirectory.' }
$work = Join-Path ([IO.Path]::GetTempPath()) ('ass-subtitle-pack-' + [Guid]::NewGuid().ToString('N'))
$artifacts = Join-Path $work 'artifacts'
New-Item -ItemType Directory -Path $work,$resolvedOutput -Force | Out-Null
$icon = Join-Path $PSScriptRoot 'bin\converter.ico'
$buildArgs = @(
    '--onefile', '--windowed', '--noupx', '--name', 'ASSSubtitleConverter'
    '--distpath', $artifacts, '--workpath', (Join-Path $work 'work'), '--specpath', $work
    '--icon', $icon, '--add-data', ($icon + ':bin')
    '--collect-submodules', 'fontTools.ttLib.tables'
    (Join-Path $PSScriptRoot 'gui.py')
)
if ($PyInstallerPath) {
    $driver = 'import sys; sys.path.insert(0, sys.argv[1]); from PyInstaller.__main__ import run; run(sys.argv[2:])'
    & $Python -B -X utf8 -c $driver $PyInstallerPath @buildArgs
} else {
    & $Python -B -X utf8 -m PyInstaller @buildArgs
}
$built = Join-Path $artifacts 'ASSSubtitleConverter.exe'
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $built)) { throw 'PyInstaller build failed.' }
[IO.File]::Copy($built, $target, $false)
Get-Item -LiteralPath $target
