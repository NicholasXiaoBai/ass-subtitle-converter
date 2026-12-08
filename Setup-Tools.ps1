param(
    [string]$RendererArchive = '',
    [string]$ProbeArchive = ''
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression.FileSystem
$engineDir = Join-Path $PSScriptRoot 'bin'
New-Item -ItemType Directory -Path $engineDir -Force | Out-Null

function Install-PlatformTool {
    param([string]$Name, [string]$Url, [string]$Sha256, [string]$Archive)
    $destination = Join-Path $engineDir $Name
    if (Test-Path -LiteralPath $destination -PathType Leaf) {
        Write-Host "$Name already exists in bin."
        return
    }
    if (-not $Archive -and (Get-Command $Name -CommandType Application -ErrorAction SilentlyContinue)) {
        Write-Host "$Name is already available on PATH."
        return
    }

    $temp = Join-Path ([System.IO.Path]::GetTempPath()) ('ass-subtitle-tools-' + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $temp | Out-Null
    $download = Join-Path $temp 'official.zip'
    $candidate = Join-Path $temp $Name
    try {
        if ($Archive) {
            $archivePath = (Resolve-Path -LiteralPath $Archive).ProviderPath
        } else {
            Write-Host "Downloading $Name from its official GitHub release."
            & curl.exe --fail --location --retry 2 --connect-timeout 20 --output $download $Url
            if ($LASTEXITCODE -ne 0) { throw "Download failed for $Name." }
            $archivePath = $download
        }
        $sha = [System.Security.Cryptography.SHA256]::Create()
        $archiveStream = [System.IO.File]::OpenRead($archivePath)
        try {
            $digest = [BitConverter]::ToString($sha.ComputeHash($archiveStream)).Replace('-', '')
        } finally {
            $archiveStream.Dispose()
            $sha.Dispose()
        }
        if ($digest -ne $Sha256) {
            throw "SHA-256 verification failed for $Name."
        }
        $zip = [System.IO.Compression.ZipFile]::OpenRead($archivePath)
        try {
            $entries = @($zip.Entries | Where-Object { $_.Name -eq $Name })
            if ($entries.Count -ne 1) { throw "Expected one $Name entry in the official archive." }
            [System.IO.Compression.ZipFileExtensions]::ExtractToFile($entries[0], $candidate, $false)
        } finally {
            $zip.Dispose()
        }
        [System.IO.File]::Copy($candidate, $destination, $false)
        Write-Host "Installed $Name in bin."
    } finally {
        foreach ($tempFile in @($download, $candidate)) {
            if (Test-Path -LiteralPath $tempFile -PathType Leaf) { Remove-Item -LiteralPath $tempFile }
        }
        [System.IO.Directory]::Delete($temp)
    }
}

$renderer = @{
    Name = 'ass2bdnxml.exe'
    Url = 'https://github.com/Masaiki/ass2bdnxml/releases/download/v1.10/ass2bdnxml-windows-x64.zip'
    Sha256 = '897fd7d7d77666be3687a1168088f48189ba8e976641e58a749256295b1f0bcc'
    Archive = $RendererArchive
}
$probe = @{
    Name = 'ffprobe.exe'
    Url = 'https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip'
    Sha256 = 'b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd'
    Archive = $ProbeArchive
}
Install-PlatformTool @renderer
Install-PlatformTool @probe
Write-Host "Ready. Open ASSSubtitleConverter.exe to convert subtitles."
