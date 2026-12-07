# Changelog

Todos los cambios relevantes de código, **prompt** y **modelo** se registran aquí.

## [0.1.0] - 2026-12-07

### Añadido
- Estructura inicial del proyecto con `.gitignore` (secretos, descargas y docs privados excluidos).
- **Modelo por defecto**: `gemini-2.5-flash` mediante capa intercambiable `src/agente_investigacion/llm.py` (soporta Gemini, OpenAI, OpenRouter y Ollama).
- **Prompt `v1`** (`prompts/agente_v1.md`): validación obligatoria antes de descargar y confirmación humana explícita.
- Herramientas deterministas en `src/agente_investigacion/doi_tools.py`:
  - `check_open_access`: consulta Unpaywall y OpenAlex como respaldo.
  - `download_open_access_pdf`: descarga segura con validación de confirmación en código, detección de PDF y protección contra sobrescritura.
  - `list_downloaded_papers`: lista los PDFs en la carpeta de salida.
- CLI interactiva en `main.py` con reinicio por inactividad (15 min) y comando `/nuevo`.
- Documentación completa en `docs/` y suite de pruebas simuladas en `tests/`.
