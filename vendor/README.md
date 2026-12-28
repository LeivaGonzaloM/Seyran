# Núcleo fijado (vendor)

Seyran **no modifica ni vendorea el código fuente** de OpenJarvis en este repositorio.

- **Repositorio upstream:** https://github.com/open-jarvis/OpenJarvis
- **Licencia:** `Apache-2.0`
- **Commit fijado:** `5e15339ef6ff509e560296f92c62a61881e71bf5` (`desktop-v1.0.5` / `v1.0.5.dev1491`)
- **Requisito Python upstream:** `>=3.11,<3.14`

La integración se realiza como dependencia Git fijada en `pyproject.toml` (extra `openjarvis`):

```bash
uv sync --extra openjarvis
```

Si en alguna fase futura fuese inevitable aplicar un parche temporal, el diff se aislará aquí en `vendor/patches/` con su justificación técnica explícita y sin alterar el repositorio upstream.
