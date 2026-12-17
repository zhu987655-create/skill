@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Install embedded-firmware-style for Codex
set "EFS_INSTALLER=%~f0"
powershell.exe -NoLogo -NoProfile -NonInteractive -Command ^
  "$ErrorActionPreference = 'Stop'; try {" ^
  "  $parts = [IO.File]::ReadAllText($env:EFS_INSTALLER) -split '(?m)^# PowerShell\r?$', 2;" ^
  "  if ($parts.Count -ne 2) { throw 'Incomplete installer.' };" ^
  "  & ([scriptblock]::Create($parts[1]))" ^
  "} catch { [Console]::Error.WriteLine('Install failed: ' + $_.Exception.Message); exit 1 }"
set "result=%errorlevel%"
if not "%result%"=="0" echo If you use personal rules or patches, run Update-Embedded-Firmware.cmd instead.
if /i not "%~1"=="--no-pause" pause
exit /b %result%

# PowerShell
Set-StrictMode -Version Latest
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

# This installer owns one skill. The manifest cannot redirect installation to other skills.
$id = 'embedded-firmware-style'
$root = [IO.Path]::GetDirectoryName($env:EFS_INSTALLER)
$release = [IO.File]::ReadAllText((Join-Path $root 'manifest.json')) | ConvertFrom-Json

function Assert-FileName([string]$name) {
    if (!$name -or $name.IndexOfAny([IO.Path]::GetInvalidFileNameChars()) -ge 0 -or
        $name -match '[. ]$|^(con|prn|aux|nul|com[1-9\u00b9\u00b2\u00b3]|lpt[1-9\u00b9\u00b2\u00b3])(\.|$)') {
        throw "Invalid file or directory name: $name"
    }
}

function Get-StreamSha256([IO.Stream]$inputStream) {
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($sha.ComputeHash($inputStream)).Replace('-', '') }
    finally { $sha.Dispose() }
}

function Assert-Folder([IO.DirectoryInfo]$folder, [string]$prefix, $expected) {
    if ($folder.Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw "Refusing to follow a directory link: $folder"
    }
    foreach ($item in $folder.GetFileSystemInfos()) {
        $relative = $prefix + $item.Name
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw "Refusing to follow a link: $relative"
        }
        if ($item -is [IO.DirectoryInfo]) {
            Assert-Folder $item ($relative + '/') $expected
        } else {
            if (!$expected.ContainsKey($relative)) { throw "Extra local file: $relative" }
            $localStream = $item.OpenRead()
            try { $hash = Get-StreamSha256 $localStream }
            finally { $localStream.Dispose() }
            if ($hash -ne $expected[$relative]) {
                throw "Different local file: $relative"
            }
            $expected.Remove($relative)
        }
    }
}

# Use the release metadata as data only. Never derive the expected hash from the downloaded ZIP.
if ($release -isnot [PSCustomObject] -or $release.schema -isnot [int] -or $release.schema -ne 1 -or
    $release.skill -isnot [string] -or $release.skill -cne $id -or $release.version -isnot [string] -or
    $release.sha256 -isnot [string] -or $release.sha256 -cnotmatch '\A[a-f0-9]{64}\z' -or
    $release.version -cne ('sha256-' + $release.sha256.Substring(0, 16)) -or
    $release.files -isnot [array] -or $release.fileCount -isnot [int] -or
    $release.fileCount -ne $release.files.Count) {
    throw 'Invalid release manifest.'
}
if ($release.archive -isnot [string] -or $release.archive -notmatch '\.zip$') {
    throw 'Invalid archive name.'
}
Assert-FileName $release.archive
$base = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' }
$skills = [IO.Path]::GetFullPath((Join-Path $base 'skills'))
$target = Join-Path $skills $id
# Legacy Win32 MAX_PATH includes the terminating NUL.
$maxPath = 260
$expected = @{}
foreach ($file in $release.files) {
    if ($file.path -isnot [string] -or $file.sha256 -isnot [string] -or
        $file.sha256 -cnotmatch '\A[a-f0-9]{64}\z') { throw 'Invalid file record.' }
    foreach ($part in $file.path.Split('/')) { Assert-FileName $part }
    # Check the final path too, since the staging folder has a shorter name.
    if ([IO.Path]::Combine($target, $file.path).Length -ge $maxPath) {
        throw 'Install path too long. Use a shorter CODEX_HOME.'
    }
    $expected.Add($file.path, $file.sha256)
}
if ($release.files.path -cnotcontains 'SKILL.md') { throw 'Missing SKILL.md in manifest.' }

if (Test-Path -LiteralPath (Join-Path $env:USERPROFILE ".agents\skills\$id")) {
    throw 'Another installation exists under .agents\skills. No files changed.'
}

# Hash and read the same open file. Check every ZIP entry before writing anything.
$zip = [IO.File]::OpenRead((Join-Path $root $release.archive))
try {
    if ((Get-StreamSha256 $zip) -ne $release.sha256) {
        throw 'ZIP checksum mismatch. Download the ZIP and manifest from the same release.'
    }
    $zip.Position = 0
    $archive = [IO.Compression.ZipArchive]::new($zip, [IO.Compression.ZipArchiveMode]::Read, $true)
    try {
        $pending = [Collections.Generic.Dictionary[string,string]]::new([StringComparer]::Ordinal)
        foreach ($file in $release.files) { $pending.Add("$id/" + $file.path, $file.sha256) }
        foreach ($entry in $archive.Entries) {
            $key = $entry.FullName
            if (!$pending.ContainsKey($key)) { throw "Unexpected or duplicate ZIP entry: $key" }
            $stream = $entry.Open()
            try { $hash = Get-StreamSha256 $stream }
            finally { $stream.Dispose() }
            if ($hash -ne $pending[$key]) { throw "File checksum mismatch: $key" }
            [void]$pending.Remove($key)
        }
        if ($pending.Count) { throw 'ZIP is missing files listed in the manifest.' }

        if (Test-Path -LiteralPath $target) {
            # Existing installs are read-only, including files added by the user.
            Assert-Folder ([IO.DirectoryInfo]::new($target)) '' $expected
            if ($expected.Count) { throw 'Local files missing. Existing installation left unchanged.' }
            Write-Host "Already installed and verified: $target"
        } else {
            # Keep staging paths shorter than the final paths on Windows PowerShell.
            $stage = Join-Path $skills ('.efs-' + [guid]::NewGuid().ToString('N').Substring(0, 16))
            if (Test-Path -LiteralPath $stage) { throw 'Staging folder already exists.' }
            [void][IO.Directory]::CreateDirectory($stage)
            try {
                foreach ($entry in $archive.Entries) {
                    $path = [IO.Path]::GetFullPath((Join-Path $stage $entry.FullName.Substring($id.Length + 1)))
                    if (!$path.StartsWith($stage + '\', [StringComparison]::OrdinalIgnoreCase)) {
                        throw 'Entry escapes staging folder.'
                    }
                    [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($path))
                    [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $path)
                }
                Assert-Folder ([IO.DirectoryInfo]::new($stage)) '' $expected
                if ($expected.Count) { throw 'Missing files after extraction.' }
                [IO.Directory]::Move($stage, $target)
            } finally {
                if ([IO.Directory]::Exists($stage)) {
                    $temp = Get-Item -LiteralPath $stage -Force
                    if ($temp.FullName -eq $stage -and $temp.Parent.FullName -eq $skills -and
                        $temp.Name -match '^\.efs-[0-9a-f]{16}$' -and
                        !($temp.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                        Remove-Item -LiteralPath $temp.FullName -Recurse -Force
                    }
                }
            }
            Write-Host "Installed in $target"
        }
    } finally { $archive.Dispose() }
} finally { $zip.Dispose() }
Write-Host ("Verified {0} files, version {1}." -f $release.fileCount, $release.version)
Write-Host 'Open a new Codex chat and type $embedded-firmware-style.'
