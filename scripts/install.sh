#!/usr/bin/env bash
# Seyran idempotent installer for macOS, Linux, and WSL2
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

echo "==> Verificando uv..."
if ! command -v uv >/dev/null 2>&1; then
  echo "Instalando uv..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

echo "==> Asegurando Python 3.12 (OpenJarvis requiere >=3.11,<3.14)..."
uv python install 3.12

echo "==> Sincronizando dependencias y núcleo fijado OpenJarvis..."
uv sync --python 3.12 --extra openjarvis --extra dev

echo "==> Ejecutando diagnóstico inicial..."
uv run seyran doctor

echo ""
echo "Instalación lista. Comandos útiles:"
echo "  uv run seyran init          # Onboarding neutro fuera del repo"
echo "  uv run seyran tune --apply  # Auto-optimizar según hardware"
echo "  uv run seyran web --open    # Abrir consola web en 127.0.0.1"
echo "  uv run seyran chat          # Chat en terminal"
