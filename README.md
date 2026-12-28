# Seyran

Capa desacoplada, neutra y *local-first* construida sobre **OpenJarvis** (`Apache-2.0`), pensada para ejecutarse en macOS, Linux y Windows (WSL2).

> **Estado actual:** Fase 4 (Navegador MCP) completada — CLI `seyran`, chat en terminal, consola web en `127.0.0.1:<puerto_libre>`, voz local (`faster-whisper` + `Kokoro` vía OpenJarvis + `espeak-ng`/OS fallback), navegador `agent-browser` por MCP con allowlist y protección anti *prompt injection*, detector/auto-optimizador de hardware y onboarding neutro. Consulta la arquitectura completa en [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Requisitos

- Python `>=3.11,<3.14` (requisito upstream de OpenJarvis)
- [`uv`](https://docs.astral.sh/uv/) (gestor de entornos y Python)
- Opcional: `ollama` (inferencia local), `agent-browser` (navegador MCP, Fase 4), `espeak-ng` (Kokoro TTS, Fase 3)

## Instalación local (Fase 1)

```bash
uv python install 3.12
uv sync --python 3.12 --extra dev
# Para instalar también el núcleo fijado de OpenJarvis:
uv sync --python 3.12 --extra openjarvis --extra dev
```

## Uso básico

```bash
uv run seyran doctor
uv run seyran init
uv run seyran status
uv run seyran chat
uv run seyran web
uv run seyran console --open
uv run seyran tune --dry-run
uv run seyran tune --apply
uv run seyran config show
uv run seyran config set-name "MiAgente"
uv run seyran config set-master --name "Usuario" --role "Ingeniería" --projects "ProyectoA,ProyectoB"
uv run seyran voice status
uv run seyran voice list --lang es
uv run seyran voice set ef_dora --backend kokoro --language es
uv run seyran voice test
uv run seyran browser status
uv run seyran browser allow example.com
uv run seyran browser mcp-config
uv run seyran browser fetch https://example.com
uv run seyran browser summarize https://example.com
```

Todos los datos personales (`identity.toml`, `channels.toml`, `runtime.toml`, sesiones y credenciales) se almacenan **fuera del repositorio** en `~/.seyran/` (o `$SEYRAN_HOME`) con permisos restrictivos.

## Pruebas y verificación

```bash
uv run pytest
uv run ruff check seyran tests scripts
uv run python scripts/check_secrets.py
```

## Licencias y terceros

- Código propio de Seyran: [Apache-2.0](LICENSE).
- Avisos de terceros y frontera de licencia `AGPL-3.0` (OpenViking solo como servicio externo opcional): [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
- Pin de OpenJarvis sin modificaciones al núcleo: [vendor/README.md](vendor/README.md).
