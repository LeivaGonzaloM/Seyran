#!/usr/bin/env bash
set -euo pipefail
OUT="${1:-$HOME/seyran-backup-$(date +%Y%m%d).seyran}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"
exec uv run seyran export "$OUT"
