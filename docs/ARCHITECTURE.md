# Arquitectura de Seyran — Fase 0 (Reconocimiento)

> **Estado:** Borrador de Fase 0 para aprobación. No se ha modificado ningún código fuente ni se ha ejecutado código de Fase 1+.  
> **Fecha de verificación:** 2026-12-28  
> **Idioma:** Documentación en español; código, identificadores, rutas internas y commits en inglés.

---

## 1. Resumen Ejecutivo

**Seyran** será una capa desacoplada sobre **OpenJarvis** (`open-jarvis/OpenJarvis`, licencia `Apache-2.0`), ejecutada de forma *local-first* en macOS, Linux y Windows (WSL2). No editará el núcleo de OpenJarvis: lo consumirá como dependencia fijada a un commit/tag exacto, inyectando identidad neutra, consola web en puerto libre, detector/auto-optimizador de hardware, orquestación externa bajo demanda, canal WhatsApp con doble número (`master_phone` / `agent_phone`), navegador vía MCP (`agent-browser`), memoria opcional (OpenViking vía HTTP/MCP sin copiar código AGPL-3.0), perfiles de skills por *lockfile* e ingesta/auto-mejora controlada por humanos.

### Hallazgos críticos del reconocimiento

1. **Incompatibilidad de versión de Python en el host:** OpenJarvis exige `requires-python = ">=3.11,<3.14"` (documentado en su `pyproject.toml` por ausencia de *wheels* de `numpy 2.2.x` para 3.14+ en Windows). El host actual tiene `Python 3.15.3` como `python3` por defecto y **no** tiene `uv` instalado. Para Fase 1 será obligatorio instalar `uv` y crear un entorno con Python `3.12` o `3.13`.
2. **OpenJarvis ya incluye canales de WhatsApp:** A diferencia de lo que sugeriría una inspección superficial, `src/openjarvis/channels/__init__.py` ya registra dos módulos: `whatsapp` (Cloud API oficial, *solo envío*) y `whatsapp_baileys` (puente Node.js por `stdio` JSON-line con QR y estado de sesión). **No** traen lista blanca `master_phone`/`agent_phone`, cola de reintentos local ni aislamiento de mensajes como dato no confiable; Seyran los envolverá desde `integrations/whatsapp/` sin tocar el núcleo.
3. **`agent-browser` ya está instalado y tiene MCP nativo:** La versión `0.45.1` en `/opt/homebrew/bin/agent-browser` expone `agent-browser mcp [--tools <profiles>] [--config <trusted-path>]` por `stdio` sin necesitar *wrappers* de terceros.
4. **Licencia mixta en OpenViking:** Su servidor principal (`openviking/`, `openviking_gateway/`, `openviking_cli/`, `frontend/`, `web-studio/`, `bot/`) es **AGPL-3.0**, mientras que sus SDKs cliente oficiales (`sdk/python/`, `sdk/typescript/`, `sdk/go/`), `crates/ov_cli/`, `npm/cli/` y `agent-plugins/` son **Apache-2.0** (verificado en `LICENSING.md`). Seyran **no** copiará código AGPL-3.0; solo lo integrará como servicio externo opcional por HTTP/MCP (o mediante su SDK `Apache-2.0` como extra opcional).
5. **Colecciones masivas de skills:** `K-Dense-AI/scientific-agent-skills` pesa ~`472 MB` (`177` skills). **Nunca** se vendoreará en Git; irá en `skills/skills.lock` con instalación bajo demanda.
6. **Voz local (Kokoro TTS) requiere `espeak-ng`:** `kokoro_tts.py` en OpenJarvis soporta español (`"e": "e"`), pero su `pyproject.toml` advierte que `espeak-ng` debe estar en `PATH` para palabras fuera de diccionario. Actualmente `espeak-ng` **no** está instalado en el host.

---

## 2. Entorno Local Detectado

Datos obtenidos directamente en esta máquina:

| Recurso | Valor verificado |
|---|---|
| **SO** | `macOS 27.2.1` (Build `26B131`, Darwin `27.2.0`, `arm64`) |
| **CPU / Chip** | `Apple M1` (8 núcleos) |
| **GPU** | Apple Silicon integrada (Metal, memoria unificada) |
| **RAM / Memoria unificada** | `16 GB` (`17,179,869,184` bytes) |
| **Disco** | `460 GiB` totales / `267 GiB` disponibles (`/System/Volumes/Data`) |
| **Git** | `2.56.1` (`user.name` y `user.email` **sin configurar**) |
| **Python** | `3.15.3` (`/opt/homebrew/bin/python3`) — **fuera del rango `<3.14` de OpenJarvis** |
| **uv** | No instalado |
| **Node.js / npm / pnpm** | `node v26.15.1`, `npm 11.21.3`, `pnpm` presente |
| **Docker** | Presente (`/usr/local/bin/docker`) |
| **Ollama** | Cliente `0.40.24` (no accesible desde el sandbox para listar modelos) |
| **agent-browser** | `0.45.1` (`/opt/homebrew/bin/agent-browser`) |
| **claude (CLI)** | `2.1.358 (Claude Code)` |
| **opencode (CLI)** | Presente (Bun `v1.4.4`; requiere `XDG_DATA_HOME`, `XDG_CONFIG_HOME`, `XDG_STATE_HOME` y `XDG_CACHE_HOME` escribibles bajo sandbox) |
| **gemini (CLI)** | No instalado |
| **gh (GitHub CLI)** | No instalado |
| **ffmpeg / espeak-ng** | `ffmpeg` presente / `espeak-ng` **no instalado** |
| **cargo / rustc** | No instalados (no bloquean si se usan binarios/wheels precompilados) |

> **Nota sobre destino remoto:** `git ls-remote https://github.com/LeivaGonzaloM/Seyran.git HEAD` devolvió salida vacía, confirmando que el repositorio remoto está vacío.

---

## 3. Inventario Verificado de Fuentes Upstream

Todos los commits `HEAD`, versiones, tamaños y licencias fueron verificados vía GitHub API / `git ls-remote` / archivos crudos (`LICENSE`, `LICENSING.md`, `pyproject.toml`, `package.json`, `README.md`):

| # | Repositorio | Commit `HEAD` verificado | Último release / tag | Licencia verificada | Tamaño aprox. | Rol en Seyran |
|---|---|---|---|---|---|---|
| 1 | `open-jarvis/OpenJarvis` | `5e15339ef6ff509e560296f92c62a61881e71bf5` | `desktop-v1.0.5` / `v1.0.5.dev1491` | `Apache-2.0` | ~92 MB | Núcleo fijado (sin editar) |
| 2 | `vercel-labs/agent-browser` | `e461e8e92fc8b90d1952259f52b0351045ee6594` | `v0.45.1` | `Apache-2.0` | ~46 MB | Navegador vía MCP (`agent-browser mcp`) |
| 3 | `volcengine/OpenViking` | `9b4dcc96b53758004084f63d5270a3d4abe81b2d` | `v0.6.0` (`python-sdk@0.1.26`) | `AGPL-3.0` (core) / `Apache-2.0` (`sdk/`, `crates/ov_cli/`, `agent-plugins/`) | ~502 MB | Memoria externa opcional (HTTP/MCP) |
| 4 | `K-Dense-AI/scientific-agent-skills` | `cf1d86a151032053f89089b79f24642240b754cb` | `v2.72.0` | `MIT` (con posibles licencias propias por dependencia/skill) | ~472 MB | Perfil `science` vía `skills/skills.lock` |
| 5 | `mukul975/Anthropic-Cybersecurity-Skills` | `80a9124e68d28cf604bf14972b7f9a6691253e73` | Tag `v1.3.0` | `Apache-2.0` | ~9 MB | Perfil `security` (desactivado por defecto) vía `skills.lock` |
| 6 | `cathrynlavery/diagram-design` | `9b05b657b0aa7623f125d2076207d45145beb809` | Tag `v2.6.286` | `MIT` (+ `THIRD_PARTY_LICENSES.md` para íconos) | — | Perfil `core` (instalado por `skills.lock`) |
| 7 | `walkinglabs/awesome-harness-engineering` | `ae9024f0bffff9fd394f6a385f05811a1e973ab1` | Sin releases | `CC0-1.0` | — | Solo lectura / referencia de diseño |
| 8 | `github.com/topics/agent-memory` | N/A (índice de tema) | N/A | Variable por proyecto | — | Referencia conceptual (no dependencia) |

*Nota sobre tasa de API:* Los últimos 3 repositorios (`diagram-design`, `awesome-harness-engineering`, `Seyran`) alcanzaron el límite de GitHub API sin autenticar y sus `HEAD` / tags se verificaron mediante `git ls-remote` y `raw.githubusercontent.com`. Sus tamaños no se reportan para no inventar valores.

### Licencia propia de Seyran
- Código propio de Seyran: **`Apache-2.0`** (compatible con OpenJarvis `Apache-2.0`, `agent-browser` `Apache-2.0`, `Anthropic-Cybersecurity-Skills` `Apache-2.0`, `diagram-design` `MIT`, `scientific-agent-skills` `MIT` y `awesome-harness-engineering` `CC0-1.0`).
- OpenViking queda estrictamente aislado como servicio externo opcional por HTTP/MCP; ningún archivo `AGPL-3.0` ingresará al repositorio.
- Se incluirán `LICENSE` y `THIRD_PARTY_NOTICES.md` desde Fase 1.

---

## 4. Puntos de Extensión Reales en OpenJarvis

Verificados en `src/openjarvis/` en el commit `5e15339ef6ff509e560296f92c62a61881e71bf5`:

| Subsistema | Módulo / punto de extensión real | Notas verificadas |
|---|---|---|
| **CLI** | `openjarvis.cli:main` (Click), subcomandos `init`, `ask`, `chat`, `serve`, `gui`, `model`, `memory`, `channel`, `channels`, `skill`, `doctor`, `config`, `connect`, `vault`, `scan`, `digest`, `telemetry`, `workflow`, `agents`, `gateway`, `auth`, `tunnel` | Seyran expondrá su propio binario `seyran` (Click) y delegará o invocará los primitives de OpenJarvis sin modificarlos. |
| **Configuración y hardware** | `openjarvis.core.config` (`HardwareInfo`, `GpuInfo`, `load_config()`, `OPENJARVIS_HOME`, `XDG_DATA_HOME`) | `config.toml` vive fuera del repo (`~/.openjarvis/config.toml`). Seyran guardará su estado privado en `~/.seyran/` (permisos restrictivos). |
| **Identidad y System Prompt** | `openjarvis.prompt.builder.SystemPromptBuilder` + archivos `SOUL.md`, `MEMORY.md`, `USER.md` + `agent.default_system_prompt` | Permite inyectar `agent_name` y contexto del `Maestro` en CLI y servidor sin parchear el núcleo. |
| **Motor de inferencia** | `openjarvis.engine` (`ollama`, `nim`, `openai_compat_engines`; opcionales: `cloud`, `litellm`, `gemma_cpp`, `apple_fm`) | En `pyproject.toml`: extras `inference-mlx`, `inference-cloud` (`openai`, `anthropic`), `inference-google` (`google-genai`), `inference-litellm==1.110.0` (evita incidentes `1.82.7/1.82.8`). |
| **Voz (STT / TTS)** | `openjarvis.speech` — STT: `faster_whisper` (`SpeechRegistry`, fallback automático de `compute_type`, requiere `av>=11,<19`), `openai_whisper`, `deepgram`. TTS: `kokoro_tts` (`TTSRegistry`, `hexgrad/Kokoro-82M`, prefijos `a/b/z/j/f/i/p/h/e`), `cartesia_tts`, `elevenlabs_tts`, `openai_tts`. | Español mapeado a `lang_code="e"`. Verificar calidad y disponibilidad de `espeak-ng`; añadir fallback limpio (e.g. `say` en macOS / `espeak-ng` / aviso claro) si falla Kokoro. |
| **Servidor / API** | `openjarvis.server.app` (FastAPI), `routes.py` (`/v1/chat/completions`, `/v1/models`), `connectors_router.py` (`/v1/connectors`), `gui_cmd.py` | Seyran levantará su propia consola web en `127.0.0.1:<puerto_libre>` consumiendo el API local de OpenJarvis o adaptador directo. |
| **Memoria** | `openjarvis.memory` (`FactStore`, `LocalFactStore`, `MemoryService`, `FactExtractor`) | Fallback nativo completo sin OpenViking. |
| **Skills** | `openjarvis.skills` (`SkillManager`, `SkillLoader`, `SkillImporter`, `SkillExecutor`, `SkillParser`, `ToolTranslator`) | Sigue el estándar abierto `agentskills.io`. Seyran añade perfiles (`core`, `science`, `security`, `design`), índice liviano progresivo y `skills/skills.lock`. |
| **Canales** | `openjarvis.channels` (`BaseChannel`, `ChannelRegistry`) — incluye `whatsapp` (Cloud API send-only) y `whatsapp_baileys` (puente Node.js QR) | `integrations/whatsapp/` encapsulará reglas de doble número, allowlist, sanitización y cola de reintentos. |
| **Herramientas y MCP** | `openjarvis.tools` (`BaseTool`, `ToolRegistry`, `mcp_adapter`, `browser`, `browser_axtree`, `shell_exec`, `docker_shell_exec`, `file_read`, `file_write`) | `agent-browser mcp` se conecta vía `mcp_adapter` con `--config <trusted-path>`. |
| **Seguridad y Sandbox** | `openjarvis.security.setup_security()` (`GuardrailsEngine`, `SecretScanner`, `PIIScanner`, `CapabilityPolicy`, `RateLimiter`, `AuditLogger`) + `openjarvis.sandbox` (`ContainerRunner`, `MountAllowlist`) | Seyran activará perfil conservador (`default_deny` para escritura/ejecución/admin) y añadirá confirmaciones humanas explícitas. |

### Estrategia de fijación de OpenJarvis
- **Recomendado:** Dependencia fijada por commit en `pyproject.toml` (o submódulo Git en `vendor/OpenJarvis` en commit `5e15339ef6ff509e560296f92c62a61881e71bf5`). Para mantener el repositorio liviano y evitar problemas de `hatch-vcs`/submódulos en Windows, se recomienda **submódulo opcional o instalación editable/pin por Git commit en `uv`**, documentando el SHA exacto en `vendor/README.md` y `THIRD_PARTY_NOTICES.md`. (Decisión abierta para aprobación al final de este documento.)

---

## 5. Arquitectura Propuesta de Seyran

```text
Seyran/
├── seyran/                    # Paquete principal (Apache-2.0)
│   ├── cli/                   # Comando `seyran` (Click): init, chat, web, config, voice, tune, connect, ingest, rollback, doctor, export, import, update
│   ├── onboarding/            # Wizard neutro (guarda en ~/.seyran/, fuera del repo)
│   ├── hardware/              # Telemetría (RAM/unificada, GPU/VRAM, CPU, disco) y tuner --dry-run/--apply
│   ├── web_console/           # Servidor FastAPI/HTML ligero en 127.0.0.1:<puerto_libre>
│   ├── router/                # Enrutamiento local-first + conectores externos bajo demanda con topes
│   ├── connector_builder/     # Flujo `seyran connect <provider|url>` en rama aislada + escaneo + confirmación
│   ├── self_improver/         # `seyran ingest` + propuestas diff + escaneo + historial + `seyran rollback`
│   ├── security/              # Confirmaciones humanas, anti-prompt-injection, auditoría localhost, chequeo secretos
│   └── voice/                 # Capa sobre OpenJarvis speech/TTS + prueba y fallback
├── config/
│   ├── seyran.toml            # Plantilla neutra (sin datos personales)
│   └── profiles/              # core.toml, science.toml, security.toml, design.toml, hw_*.toml
├── skills/
│   ├── core/                  # Skills propias ligeras
│   └── skills.lock            # Repo, commit SHA, hash SHA-256, licencia, perfil
├── integrations/
│   ├── browser/               # Configuración MCP agent-browser + allowlist dominios + política acciones
│   ├── memory/                # Adaptador OpenJarvis nativo + adaptador OpenViking opcional (HTTP/MCP)
│   ├── whatsapp/              # Wrapper doble número (master_phone / agent_phone), allowlist, cola local, QR
│   ├── opencode/              # Adaptador CLI/serve (`opencode serve` / `opencode run`)
│   ├── openrouter/            # Adaptador HTTP OpenAI-compatible bajo demanda
│   └── providers/             # Claude (API/CLI `claude -p`), Gemini (API `google-genai`), Gemini CLI (`gemini -p`)
├── scripts/                   # install.sh, install.ps1, doctor.sh/ps1, backup.sh/ps1, check_secrets.py
├── vendor/                    # Referencia de pin de OpenJarvis (sin editar núcleo)
├── tests/                     # Suite pytest (sin descargar modelos pesados en CI)
├── docs/                      # Documentación en español (ARCHITECTURE.md, SECURITY.md, etc.)
├── .env.example
├── .gitignore
├── LICENSE                    # Apache-2.0
└── THIRD_PARTY_NOTICES.md
```

```mermaid
flowchart TB
  subgraph User["Usuario (Maestro)"]
    TUI["Terminal: seyran chat"]
    WEB["Navegador: 127.0.0.1:PORT"]
    WA["WhatsApp: master_phone / agent_phone"]
    VOICE["Voz local: faster-whisper / Kokoro"]
  end

  subgraph Seyran["Capa Seyran (Apache-2.0)"]
    CLI["seyran CLI"]
    ROUTER["Policy Router + Cost Caps + Human Approvals"]
    TUNER["Hardware Detector & Tuner"]
    SEC["Guardrails / Untrusted Data Sandbox"]
    SKILLS["Skill Loader (skills.lock)"]
    SELF["Ingest & Self-Improver (branch + rollback)"]
  end

  subgraph Core["Núcleo intacto (fijado por SHA)"]
    OJ["OpenJarvis (Apache-2.0)"]
  end

  subgraph Local["Servicios Locales"]
    OLLAMA["Ollama / MLX"]
    MEM_NAT["Memoria nativa OpenJarvis"]
  end

  subgraph Optional["Integraciones Opcionales / Bajo Demanda"]
    AB["agent-browser mcp (allowlist)"]
    OV["OpenViking externo (AGPL-3.0, HTTP/MCP)"]
    EXT["OpenCode / OpenRouter / Claude / Gemini / Gemini CLI"]
  end

  TUI --> CLI
  WEB --> CLI
  WA --> SEC --> ROUTER
  VOICE --> OJ
  CLI --> ROUTER
  TUNER --> OLLAMA
  ROUTER --> OJ
  OJ --> OLLAMA
  OJ --> MEM_NAT
  ROUTER --> AB
  ROUTER -. "opcional" .-> OV
  ROUTER -. "bajo demanda + aviso" .-> EXT
  SKILLS --> OJ
  SELF --> SEC
```

### Datos privados fuera del repositorio
Todo estado personal vivirá en `~/.seyran/` (permisos `0700` en POSIX; equivalente en `%APPDATA%\Seyran` / WSL2):
- `identity.toml` (nombre del agente, idioma, voz, contexto del Maestro)
- `channels.toml` (`master_phone`, `agent_phone`, allowlist estricta)
- `secrets/` (almacén local o integración con keyring / variables de entorno; nunca en chat ni repo)
- `whatsapp_auth/` (sesión persistente cifrada/restringida)
- `history/`, `memory/`, `queue/`, `audit.jsonl`, `self_improve/`

---

## 6. Presupuesto de RAM y Disco (Referencia: Apple M1 16 GB / 267 GiB libres)

Con **16 GB de memoria unificada**, macOS + servicios base consumen ~4–6 GB, dejando ~**10–12 GB útiles** para IA local + herramientas. Por ello, el perfil automático `balanced-16gb` debe ser conservador:

| Componente | RAM estimada en ejecución | Disco estimado | Política en equipo 16 GB |
|---|---|---|---|
| macOS + navegador del usuario | ~4.5–6.0 GB | — | Base fija |
| **LLM local (Ollama/MLX `7B–8B Q4_K_M`)** | ~4.8–6.0 GB | ~4.5–5.5 GB | **Activo por defecto** (`num_ctx=4096`–`8192`, `concurrencia=1`) |
| LLM ligero alternativo (`3B Q4_K_M`) | ~2.2–2.8 GB | ~2.0 GB | Recomendado si se usa voz + navegador simultáneos |
| **faster-whisper (`small` / `base` `int8`)** | ~0.5–1.0 GB | ~0.15–0.5 GB | Carga perezosa (*lazy*), liberar tras inactividad |
| **Kokoro-82M TTS** | ~0.4–0.8 GB | ~0.35 GB + `espeak-ng` | Carga perezosa |
| **OpenJarvis + Seyran consola web** | ~0.25–0.45 GB | ~0.5–1.0 GB (venv) | Siempre activo en `127.0.0.1` |
| **agent-browser + Chromium headless** | ~0.4–0.9 GB | ~0.3–0.6 GB | Bajo demanda; cerrar al inactividad |
| **WhatsApp Baileys (Node.js)** | ~0.1–0.2 GB | ~0.1–0.2 GB | Mucho más ligero que Chromium/Playwright |
| **Embeddings extra / visión / workers** | ~1.0–3.0 GB | ~0.5–4.0 GB | **Desactivados por defecto** en perfil 16 GB |
| **OpenViking (opcional)** | ~1.0–2.5+ GB | ~1.0–3.0+ GB | **Desactivado por defecto** (servicio externo) |

**Total típico activo (sin navegador/voz simultáneos):** ~10.0–12.5 GB RAM.  
**Margen si se activan STT + TTS + navegador a la vez:** usar modelo `3B–4B Q4` o descargar el modelo LLM durante picos, o `num_ctx=4096`.  
**Disco total base (sin `OpenViking` ni `scientific-agent-skills` completo):** ~7–10 GB (3.7% de los 267 GiB libres).

Perfiles que expondrá `seyran tune --dry-run / --apply`:
- `minimal-8gb`: modelo `1.5B–3B Q4`, `ctx=2048–4096`, concurrencia `1`, sin voz/embeddings/workers.
- `balanced-16gb`: modelo `7B–8B Q4_K_M` (o `3B–4B` con voz activa), `ctx=4096–8192`, concurrencia `1`, embeddings extra y visión simultánea desactivados.
- `performance-32gb+`: modelo `14B–32B Q4` (según VRAM/unificada), `ctx=16384+`, concurrencia `2`, voz y embeddings opcionales.

---

## 7. Viabilidad y Diseño de Componentes Clave

### 7.1 WhatsApp Web (doble número: `master_phone` y `agent_phone`)
Se evaluaron tres rutas reales:

| Opción | Viabilidad | RAM | Riesgo ToS / Baneo | Notas |
|---|---|---|---|---|
| **A. Baileys (Node.js) — `openjarvis.channels.whatsapp_baileys`** | Alta (ya existe en OpenJarvis, requiere Node 22+, tenemos `v26.15.1`) | Baja (~100–200 MB) | **Alto** (protocolo no oficial; Meta puede suspender el número sin aviso) | Permite QR (`seyran whatsapp pair`), persistencia en `auth_dir` fuera del repo y `assistant_has_own_number`. Recomendado **solo con número dedicado (`agent_phone`)**, nunca número personal crítico. |
| **B. Playwright / Chromium sobre WhatsApp Web** | Media-Baja | Alta (~400–900 MB) | **Alto** + frágil ante cambios de DOM | Desaconsejado en equipos de 16 GB. |
| **C. WhatsApp Cloud API oficial — `openjarvis.channels.whatsapp`** | Media (envío listo; recepción requiere webhook público/túnel) | Mínima | **Nulo** | No usa QR; requiere cuenta Meta Business y costos por conversación/plantillas. |

**Diseño recomendado:**
- Desactivado por defecto hasta que el usuario lo habilite explícitamente.
- `integrations/whatsapp/` define interfaz unificada con dos adaptadores: **Baileys (QR)** como ruta local principal (reutilizando `WhatsAppBaileysChannel` cuando sea viable, o envolviéndolo con políticas propias) y **Cloud API oficial** como alternativa sin riesgo de baneo.
- **Doble número:**
  - `master_phone`: único remitente autorizado con privilegios de control, órdenes y aprobaciones humanas.
  - `agent_phone`: número dedicado de Seyran; si el usuario habilita un segundo perfil/canal de reporte, opera **sin privilegios administrativos por defecto**.
- **Seguridad:** allowlist estricta en E.164, rate-limiting, mensajes entrantes envueltos como *untrusted data* (mitigación de prompt injection), cola/reintentos local en SQLite/JSONL, persistencia de sesión fuera del repo (`~/.seyran/whatsapp_auth/` con modo `0700`) y aviso explícito de ToS antes del emparejamiento QR.

### 7.2 Consola Web en Puerto Libre
- Enlazada **exclusivamente a `127.0.0.1`** (nunca `0.0.0.0`).
- Reserva automática de puerto libre usando `socket.bind(("127.0.0.1", 0))` (con opción `--port <n>` si el usuario quiere fijar uno) y validación de colisión al arrancar.
- Imprime la URL exacta (`http://127.0.0.1:<port>/`) y token CSRF/sesión local aleatorio para mitigar peticiones no autorizadas desde otras pestañas del navegador (protección *cross-site localhost*).
- Reutilizable sobre FastAPI + Uvicorn (ya incluidos en el extra `server` de OpenJarvis) con frontend estático minimalista sin paso de compilación pesado en Fase 2.

### 7.3 Orquestación Externa (`OpenCode`, `OpenRouter`, `Claude`, `Gemini`, `Gemini CLI`)
Todos los conectores arrancan **desactivados o en modo bajo demanda**; nunca sustituyen el flujo local sin política explícita, exigen **topes de tokens/costo por sesión** y muestran **aviso previo** antes de enviar datos externos.

| Conector | Mecanismo real verificado | Estado en este host | Auth / Notas |
|---|---|---|---|
| **OpenCode** | CLI `opencode run [message..]`, `opencode serve --hostname 127.0.0.1 --port 0` (HTTP OpenAPI), `opencode acp`, `opencode mcp` | Instalado (Bun `v1.4.4`) | Bajo sandbox requiere `XDG_DATA_HOME`, `XDG_CONFIG_HOME`, `XDG_STATE_HOME`, `XDG_CACHE_HOME` escribibles. Nunca usar `--auto` por defecto. |
| **OpenRouter** | API REST compatible con OpenAI (`https://openrouter.ai/api/v1`) vía `httpx` / cliente `openai` | Remoto (sin CLI requerida) | `OPENROUTER_API_KEY` en almacén local/env. Tope de gasto y selección explícita de modelo. |
| **Claude (API / CLI)** | API vía extra `inference-cloud` (`anthropic>=0.30`) o CLI `claude -p/--print` (verificado `2.1.358`) | CLI instalada (`2.1.358`) | `ANTHROPIC_API_KEY` o sesión local de `claude`. Respetar `--allowedTools` restrictivo y no usar `--allow-dangerously-skip-permissions`. |
| **Gemini (API)** | SDK `google-genai>=1.0` (ya existe extra `inference-google` en OpenJarvis) | Requiere extra + clave | `GEMINI_API_KEY` / `GOOGLE_API_KEY` en almacén local/env. |
| **Gemini CLI** | `gemini -p/--prompt`, `--output-format json\|stream-json`, `-s/--sandbox`, exit codes `0/1/42/53` (según docs de `google-gemini/gemini-cli`) | **No instalada** | Adaptador opcional con detección automática de binario; no bloquea si falta. |
| **Registro dinámico (`seyran connect`)** | Investiga docs vía `agent-browser` (como dato no confiable) -> genera esqueleto de adaptador en rama aislada -> escaneo estático (red/comandos/licencia) -> confirmación humana -> solicitud de credenciales por env/almacén local | Diseño listo para Fase 7 | Nunca guarda credenciales en chat ni en Git. |

### 7.4 Navegador MCP (`agent-browser`)
- Comando verificado: `agent-browser mcp --tools core --config <trusted-path>`.
- Usar `--config` apuntando a una configuración confiable fuera del repo (`~/.seyran/agent-browser.json`) para evitar descubrimiento accidental de configs del proyecto/sitio.
- Allowlist de dominios explícita y bloqueo de acciones destructivas/pagos/login sin confirmación humana.
- Todo output (`snapshot`, `read`, `eval`) se encapsula con marcadores de *untrusted external data* antes de entrar al prompt del LLM.

### 7.5 Skills y `skills.lock`
- Perfiles: `core` (único activo al inicio; incluye `diagram-design`), `science`, `security` (desactivado por defecto; requiere confirmación explícita de uso defensivo/autorizado sobre objetivos propios), `design`.
- Carga progresiva: índice liviano (`name` + `description`) -> `SKILL.md` bajo demanda -> `references/` solo si se necesita, con tope estricto de tokens.
- Entornos aislados (`venv` por perfil con `uv`) para skills con dependencias pesadas.
- `skills/skills.lock` registra: `repo`, `commit_sha`, `subpath`, `sha256`, `license`, `profile`, `installed_at`.

### 7.6 Ingesta y Auto-mejora Controlada
- `seyran ingest <url|path>`: extrae texto/docs en sandbox como **datos no confiables**, jamás ejecuta instrucciones embebidas ni comandos sugeridos por el documento.
- Toda propuesta de auto-mejora (regla, prompt, conector, skill, dependencia) se materializa como **diff/artefacto en rama aislada**, pasa un escaneo estático (red, subprocess/shell, permisos, licencia, secretos), solicita **confirmación humana** y queda registrada con `seyran rollback`.

---

## 8. Matriz de Riesgos y Mitigaciones

| Riesgo | Severidad | Mitigación |
|---|---|---|
| **Incompatibilidad Python 3.15 vs `<3.14` de OpenJarvis** | Alta | Exigir `uv` + Python `3.12`/`3.13` en `install.sh` / `install.ps1` / `seyran doctor`. |
| **Contaminación de licencia AGPL-3.0 (OpenViking)** | Alta | Cero código copiado; integración solo por HTTP/MCP externo opcional y chequeo en CI. |
| **Suspensión de número WhatsApp (Baileys no oficial)** | Alta | Aviso explícito pre-emparejamiento, recomendar número secundario dedicado (`agent_phone`), rate-limiting y adaptador oficial Cloud API como alternativa. |
| **Prompt injection vía web / WhatsApp / ingest** | Alta | Encapsular todo contenido externo como dato no confiable, allowlist de dominios y remitentes, confirmación humana para acciones con efecto secundario. |
| **Fuga de secretos / sesiones / datos personales en Git** | Alta | `.gitignore` estricto, `.env.example`, datos privados en `~/.seyran/` y script de chequeo de secretos antes de commit + CI. |
| **Saturación de RAM en equipos de 16 GB** | Media | `seyran tune` fija `Q4`, `num_ctx=4096–8192`, `concurrencia=1`, carga perezosa de voz y desactiva embeddings/workers pesados por defecto. |
| **Calidad de Kokoro TTS en español / falta de `espeak-ng`** | Media | Verificación en `seyran voice test` y `doctor`; fallback documentado (e.g. `say` en macOS o alerta explícita). |
| **Auto-mejora o `seyran connect` inseguro** | Alta | Rama aislada + escaneo estático + confirmación humana obligatoria + `seyran rollback`. |
| **Acceso de terceros locales / DNS rebinding a consola web** | Media | Enlace estricto a `127.0.0.1`, token de sesión local, validación de `Host`/`Origin`. |
| **Bug de sandbox en `opencode` (XDG dirs)** | Baja | Fijar explícitamente `XDG_*_HOME` aislados al invocar `opencode` en entorno restringido. |

---

## 9. Hoja de Ruta y Plan de Fases

- **Fase 0 (actual):** Reconocimiento y `docs/ARCHITECTURE.md`. **Pausa para aprobación.**
- **Fase 1 — Base:** `LICENSE`, `THIRD_PARTY_NOTICES.md`, `.gitignore`, `.env.example`, chequeo de secretos, esqueleto `seyran/`, integración fijada de OpenJarvis, detector de hardware inicial y onboarding neutro (`~/.seyran/`).
- **Fase 2 — Consola y canales locales:** `seyran chat` (TUI con historial local) + `seyran web` / `seyran console` en `127.0.0.1:<puerto_libre>`.
- **Fase 3 — Identidad y voz:** `seyran config set-name/set-master`, `seyran voice list/set/test`, persistencia tras reinicio y fallback TTS/STT.
- **Fase 4 — Navegador:** `agent-browser mcp` con `--config`, allowlist de dominios, mitigación de prompt injection y resumen web.
- **Fase 5 — Memoria:** Adaptador opcional OpenViking (HTTP/MCP) + fallback nativo de OpenJarvis.
- **Fase 6 — Skills:** Perfiles (`core`, `science`, `security`, `design`), carga progresiva, `skills/skills.lock` y venvs aislados.
- **Fase 7 — Conectores y WhatsApp:** OpenCode, OpenRouter, Claude (API/CLI), Gemini (API/CLI), `seyran connect` y `integrations/whatsapp/` (`seyran whatsapp pair` + `master_phone` / `agent_phone`).
- **Fase 8 — Auto-mejora y seguridad:** `seyran ingest`, propuestas en rama aislada con escaneo y `seyran rollback`, sandbox, confirmaciones humanas, logs y pruebas anti-inyección.
- **Fase 9 — Portabilidad:** `install.sh` / `install.ps1` idempotentes, `seyran doctor`, `seyran update`, `seyran export` / `seyran import` cifrados, CI (Linux/macOS/Windows sin modelos pesados) y docs finales.
