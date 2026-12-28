# Seyran idempotent installer for Windows (recommends WSL2 for full parity)
$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

Write-Host "==> Verificando uv..."
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "Instalando uv..."
    powershell -ExecutionPolicy Bypass -c "irm https://astral.sh/uv/install.ps1 | iex"
    $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
}

Write-Host "==> Asegurando Python 3.12 (OpenJarvis requiere >=3.11,<3.14)..."
uv python install 3.12

Write-Host "==> Sincronizando dependencias y núcleo fijado OpenJarvis..."
uv sync --python 3.12 --extra openjarvis --extra dev

Write-Host "==> Ejecutando diagnóstico inicial..."
uv run seyran doctor

Write-Host ""
Write-Host "Instalación lista. Para máxima compatibilidad con voz y WhatsApp se recomienda WSL2."
Write-Host "  uv run seyran init"
Write-Host "  uv run seyran tune --apply"
Write-Host "  uv run seyran web --open"
