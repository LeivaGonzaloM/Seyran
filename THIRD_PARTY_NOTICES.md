# Avisos de Terceros (THIRD_PARTY_NOTICES)

Seyran (código propio) se distribuye bajo la licencia **Apache-2.0** (ver [LICENSE](LICENSE)).

Este documento registra las dependencias, integraciones opcionales y fuentes externas verificadas al 2026-12-28. **Ningún código AGPL-3.0 se copia ni se distribuye dentro de este repositorio.**

| Proyecto | Repositorio | Commit / Tag fijado | Licencia | Forma de integración |
|---|---|---|---|---|
| **OpenJarvis** | https://github.com/open-jarvis/OpenJarvis | `5e15339ef6ff509e560296f92c62a61881e71bf5` (`desktop-v1.0.5` / `v1.0.5.dev1491`) | `Apache-2.0` | Dependencia externa fijada (sin editar el núcleo) |
| **agent-browser** | https://github.com/vercel-labs/agent-browser | `e461e8e92fc8b90d1952259f52b0351045ee6594` (`v0.45.1`) | `Apache-2.0` | Binario CLI externo invocado por MCP (`agent-browser mcp`) |
| **OpenViking** | https://github.com/volcengine/OpenViking | `9b4dcc96b53758004084f63d5270a3d4abe81b2d` (`v0.6.0`) | `AGPL-3.0` (servidor core) / `Apache-2.0` (`sdk/`, `crates/ov_cli/`, `agent-plugins/`) | **Solo servicio externo opcional vía HTTP/MCP.** No se copia ni vendorea código AGPL-3.0 en este repo. |
| **scientific-agent-skills** | https://github.com/K-Dense-AI/scientific-agent-skills | `cf1d86a151032053f89089b79f24642240b754cb` (`v2.72.0`) | `MIT` (las skills individuales pueden declarar dependencias con licencias propias) | Registrado en `skills/skills.lock`, instalación bajo demanda (perfil `science`) |
| **Anthropic-Cybersecurity-Skills** | https://github.com/mukul975/Anthropic-Cybersecurity-Skills | `80a9124e68d28cf604bf14972b7f9a6691253e73` (`v1.3.0`) | `Apache-2.0` | Registrado en `skills/skills.lock`, instalación bajo demanda (perfil `security`, desactivado por defecto) |
| **diagram-design** | https://github.com/cathrynlavery/diagram-design | `9b05b657b0aa7623f125d2076207d45145beb809` (`v2.6.286`) | `MIT` (íconos sujetos a su propio `THIRD_PARTY_LICENSES.md`) | Registrado en `skills/skills.lock`, instalación bajo demanda (perfil `core`) |
| **awesome-harness-engineering** | https://github.com/walkinglabs/awesome-harness-engineering | `ae9024f0bffff9fd394f6a385f05811a1e973ab1` | `CC0-1.0` | Solo referencia de lectura (no dependencia) |

## Frontera de licencia AGPL-3.0

OpenViking se ejecuta, si el usuario lo habilita explícitamente, como un proceso o servicio HTTP/MCP separado fuera del paquete de Seyran. Seyran opera íntegramente sin OpenViking utilizando la memoria nativa de OpenJarvis.
