# Seguridad y Límites de Confianza en Seyran

1. **Datos privados fuera del repositorio:** Toda identidad, contexto del Maestro, números de WhatsApp (`master_phone` / `agent_phone`), sesiones, memoria, historial, auditoría y colas viven en `$SEYRAN_HOME` (por defecto `~/.seyran/`) con permisos `0700`/`0600` en POSIX.
2. **Solo localhost por defecto:** La consola web (`seyran web`) solo acepta enlaces en `127.0.0.1` / `localhost` / `::1`, usa token de sesión aleatorio y cookie `HttpOnly` + `SameSite=Strict`, y bloquea `Host`/`Origin` no loopback.
3. **Datos externos no confiables:** El contenido web (`agent-browser`), archivos ingeridos (`seyran ingest`) y mensajes de WhatsApp entrantes se envuelven en bloques `<untrusted_*>` y se escanean contra patrones de *prompt injection*.
4. **Confirmaciones humanas:** Acciones sensibles (`delete_files`, `install_packages`, `send_external_data`, `publish`, `purchase`, `use_credentials`, `enable_security_profile`, `apply_self_improvement`) exigen confirmación explícita.
5. **Frontera de licencia AGPL-3.0:** No se copia código de OpenViking. Solo se integra opcionalmente como servicio HTTP externo separado.
6. **Higiene de secretos:** Ejecutar `uv run python scripts/check_secrets.py --all` antes de publicar cambios.
7. **WhatsApp:** `baileys` es un protocolo no oficial con riesgo de suspensión por Meta; usar únicamente un número secundario dedicado como `agent_phone` o usar `cloud_api` oficial.
