# Integraciones de Seyran

Directorio reservado para los adaptadores desacoplados que se implementan en las fases correspondientes:

- `browser/` — Navegador vía MCP (`agent-browser mcp`, allowlist de dominios y política anti-inyección) — *Fase 4*
- `memory/` — Memoria nativa de OpenJarvis + adaptador opcional OpenViking (HTTP/MCP, sin código AGPL-3.0) — *Fase 5*
- `whatsapp/` — Doble número (`master_phone` / `agent_phone`), allowlist estricta, cola local y emparejamiento QR — *Fase 7*
- `opencode/` — Adaptador bajo demanda para OpenCode CLI / `opencode serve` — *Fase 7*
- `openrouter/` — Adaptador bajo demanda para OpenRouter (API compatible con OpenAI) — *Fase 7*
- `providers/` — Adaptadores bajo demanda para Claude (API/CLI), Gemini (API) y Gemini CLI — *Fase 7*
