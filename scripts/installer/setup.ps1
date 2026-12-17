$ErrorActionPreference = "Stop"

$payload = Join-Path $PSScriptRoot "payload.zip"
$installRoot = if ($env:CATALOG_PARSER_INSTALL_DIR) { $env:CATALOG_PARSER_INSTALL_DIR } else { Join-Path $env:LOCALAPPDATA "Programs" }
$appDir = Join-Path $installRoot "Мониторинг цен"
$exePath = Join-Path $appDir "Мониторинг цен.exe"
$iconPath = Join-Path $appDir "assets\app_icon.ico"

Add-Type -AssemblyName System.IO.Compression.FileSystem

if (Test-Path $appDir) {
    Get-Process | Where-Object { $_.Path -like "$appDir*" } | Stop-Process -Force -ErrorAction SilentlyContinue
    Remove-Item -Path $appDir -Recurse -Force
}

New-Item -ItemType Directory -Path $installRoot -Force | Out-Null
[System.IO.Compression.ZipFile]::ExtractToDirectory($payload, $installRoot)

if (-not $env:CATALOG_PARSER_INSTALL_DIR) {
    $desktop = [Environment]::GetFolderPath("Desktop")
    $shortcutPath = Join-Path $desktop "Мониторинг цен.lnk"
    $ws = New-Object -ComObject WScript.Shell
    $sc = $ws.CreateShortcut($shortcutPath)
    $sc.TargetPath = $exePath
    $sc.WorkingDirectory = $appDir
    $sc.IconLocation = "$iconPath,0"
    $sc.Description = "Мониторинг каталога и цен"
    $sc.Save()

    Start-Process -FilePath $exePath -WorkingDirectory $appDir
}
