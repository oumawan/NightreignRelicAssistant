$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $repoRoot

$name = "NightreignRelicAssistant"
$venv = Join-Path $repoRoot ".venv-build"
$python = Join-Path $venv "Scripts\python.exe"
$resourceSource = Join-Path $repoRoot "src\nightreign_relic_assistant\resources"
$resourceTarget = "nightreign_relic_assistant\resources"

if (-not (Test-Path $python)) {
  python -m venv $venv
}

& $python -m pip install --upgrade pip
& $python -m pip install --upgrade pyinstaller PyQt6 pymem psutil

& $python -m PyInstaller `
  --noconfirm `
  --clean `
  --onefile `
  --windowed `
  --name $name `
  --paths "src" `
  --hidden-import nightreign_relic_assistant `
  --hidden-import pymem `
  --hidden-import psutil `
  --add-data "$resourceSource;$resourceTarget" `
  "packaging\pyinstaller_entry.py"

Write-Host "Built: $(Join-Path $repoRoot "dist\$name.exe")"
