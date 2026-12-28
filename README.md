# Seyran

Capa desacoplada, neutra y *local-first* construida sobre **OpenJarvis** (`Apache-2.0`), instalable en macOS, Linux y Windows (WSL2).

> **Estado actual:** **Fases 0 a 9 completadas** (base CLI, consola web en puerto libre `127.0.0.1`, identidad y voz local `faster-whisper`/`Kokoro` + `espeak-ng`/OS fallback, navegador `agent-browser` por MCP con allowlist, memoria nativa + adaptador opcional OpenViking HTTP sin código AGPL-3.0, perfiles de skills con `skills.lock`, conectores bajo demanda + WhatsApp doble número, ingesta/auto-mejora con `rollback`, instaladores, respaldo cifrado y CI). Consulta [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) y [docs/SECURITY.md](docs/SECURITY.md).

## Instalación rápida

### macOS / Linux / WSL2
```bash
./scripts/install.sh
```

### Windows (PowerShell; recomendado WSL2)
```powershell
.\scripts\install.ps1
```

## Comandos principales

```bash
# Diagnóstico, onboarding y auto-optimización
uv run seyran doctor
uv run seyran init
uv run seyran status
uv run seyran tune --dry-run
uv run seyran tune --apply

# Chat en terminal y consola web local (puerto libre en 127.0.0.1)
uv run seyran chat
uv run seyran web --open

# Identidad y voz local
uv run seyran config show
uv run seyran config set-name "MiAgente"
uv run seyran config set-master --name "Usuario" --role "Ingeniería" --projects "ProyectoA,ProyectoB"
uv run seyran voice status
uv run seyran voice list --lang es
uv run seyran voice set ef_dora --backend kokoro --language es
uv run seyran voice test

# Navegador MCP (agent-browser con allowlist)
uv run seyran browser status
uv run seyran browser allow example.com
uv run seyran browser mcp-config
uv run seyran browser fetch https://example.com
uv run seyran browser summarize https://example.com

# Memoria (nativa por defecto; OpenViking HTTP opcional)
uv run seyran memory status
uv run seyran memory remember "Preferencia de ejemplo" --tag pref
uv run seyran memory recall "Preferencia"

# Skills por perfiles y lockfile
uv run seyran skills list
uv run seyran skills index
uv run seyran skills enable security --confirm-authorized-defensive

# Conectores bajo demanda y WhatsApp doble número
uv run seyran providers
uv run seyran connect linear
uv run seyran whatsapp status
uv run seyran whatsapp pair --accept-tos-risk

# Ingesta segura, auditoría, rollback y respaldo cifrado
uv run seyran ingest ./documento.md
uv run seyran audit
uv run seyran rollback <proposal_id>
uv run seyran export ./seyran-backup.seyran
uv run seyran import ./seyran-backup.seyran
uv run seyran update
```

Todos los datos personales (`identity.toml`, `channels.toml`, `runtime.toml`, `history/`, `memory/`, `whatsapp_auth/`, `audit.jsonl`) se almacenan **fuera del repositorio** en `~/.seyran/` (o `$SEYRAN_HOME`).

## Pruebas, lint y seguridad

```bash
uv run ruff check seyran integrations tests scripts
uv run python scripts/check_secrets.py --all
uv run pytest -v
```

## Licencias

- Código propio de Seyran: [Apache-2.0](LICENSE).
- Avisos de terceros y frontera de licencia `AGPL-3.0`: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
- Pin de OpenJarvis sin modificaciones al núcleo: [vendor/README.md](vendor/README.md).
