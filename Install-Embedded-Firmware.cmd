@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Install embedded-firmware-style for Codex
echo This installs embedded-firmware-style for your Windows account only.
echo It does not change existing skills, your projects, or system settings.
echo.
set "EFS_PACKAGE=%~dp0embedded-firmware-style-general-lgbl.zip"
powershell.exe -NoLogo -NoProfile -Command ^
  "$ErrorActionPreference = 'Stop';" ^
  "try {" ^
  "  Add-Type -AssemblyName System.IO.Compression.FileSystem;" ^
  "  $id = 'embedded-firmware-style';" ^
  "  $zip = $env:EFS_PACKAGE;" ^
  "  if (-not [IO.File]::Exists($zip)) { throw 'Place embedded-firmware-style-general-lgbl.zip next to this installer.' };" ^
  "  $expected = '5e941c47a1dfdc937180d15564ca4298f6ff6934ff6a0f03d198cf44f6e72c8c';" ^
  "  $profileRoot = [IO.Path]::GetFullPath($env:USERPROFILE);" ^
  "  $base = Join-Path $profileRoot '.codex'; if ($env:CODEX_HOME) { $base = [IO.Path]::GetFullPath($env:CODEX_HOME) };" ^
  "  $skills = Join-Path $base 'skills';" ^
  "  $target = Join-Path $skills $id;" ^
  "  $legacy = Join-Path $profileRoot '.agents\skills\embedded-firmware-style';" ^
  "  if (Test-Path -LiteralPath $legacy) { throw ('Found another installation. No changes made: ' + $legacy) };" ^
  "  $locked = [IO.File]::Open($zip, 'Open', 'Read', 'Read');" ^
  "  try {" ^
  "    $proof = [Security.Cryptography.SHA256]::Create(); try { $actual = [BitConverter]::ToString($proof.ComputeHash($locked)).Replace('-', '') } finally { $proof.Dispose() }; if ($actual -ne $expected) { throw 'The ZIP does not match the verified version. Nothing installed.' };" ^
  "    $archive = [IO.Compression.ZipFile]::OpenRead($zip);" ^
  "    try {" ^
  "      if ($archive.Entries.Count -ne 333) { throw 'Unexpected ZIP file count.' };" ^
  "      $existing = Test-Path -LiteralPath $target;" ^
  "      if ($existing) { $folder = $target } else {" ^
  "        [void][IO.Directory]::CreateDirectory($skills);" ^
  "        $stage = Join-Path $base ('efs-install-' + [guid]::NewGuid().ToString('N'));" ^
  "        [IO.Compression.ZipFile]::ExtractToDirectory($zip, $stage);" ^
  "        $folder = Join-Path $stage $id;" ^
  "      };" ^
  "      $hasher = [Security.Cryptography.SHA256]::Create();" ^
  "      try {" ^
  "        foreach ($entry in $archive.Entries) {" ^
  "          $path = Join-Path $folder ($entry.FullName.Substring($id.Length + 1));" ^
  "          if (-not [IO.File]::Exists($path)) { throw ('Missing file. No files overwritten: ' + $path) };" ^
  "          $stream = $entry.Open();" ^
  "          try { $a = [Convert]::ToBase64String($hasher.ComputeHash($stream)) } finally { $stream.Dispose() };" ^
  "          $stream = [IO.File]::OpenRead($path);" ^
  "          try { $b = [Convert]::ToBase64String($hasher.ComputeHash($stream)) } finally { $stream.Dispose() };" ^
  "          if ($a -cne $b) { throw ('Different file. No files overwritten: ' + $path) };" ^
  "        };" ^
  "      } finally { $hasher.Dispose() };" ^
  "      if (-not $existing) {" ^
  "        [IO.Directory]::Move($folder, $target);" ^
  "        [IO.Directory]::Delete($stage, $false);" ^
  "      };" ^
  "      if (-not (Test-Path -LiteralPath (Join-Path $target 'SKILL.md') -PathType Leaf)) { throw 'Missing SKILL.md.' };" ^
  "    } finally { $archive.Dispose() };" ^
  "  } finally { $locked.Dispose() };" ^
  "  Write-Host 'Verified 333 files.';" ^
  "  Write-Host ('Installed in ' + $target);" ^
  "  Write-Host 'Open a new Codex chat. Type $embedded-firmware-style to use the skill.';" ^
  "} catch { Write-Host ('Install failed: ' + $_.Exception.Message); exit 1 }"
set "result=%errorlevel%"
echo.
if not "%~1"=="--no-pause" pause
exit /b %result%
