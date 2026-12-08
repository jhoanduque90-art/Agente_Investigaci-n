# Changelog

Todos los cambios relevantes de código, **prompt** y **modelo** se registran aquí.

## [0.4.0] - 2026-12-08

### Corregido
- En OpenAlex ya no se usa `open_access.oa_url` (página HTML) como si fuera `pdf_url`; ahora las referencias Open Access sin PDF directo se clasifican como **`OA_WEB_ONLY`** (`🌐 OA solo web`) con su enlace directo.

### Añadido
- **Respaldo multi-mirror ante bloqueos `403`**: `doi_tools.py` ahora recolecta todas las ubicaciones PDF (`oa_locations` en Unpaywall y `locations` en OpenAlex, priorizando repositorios institucionales/arXiv/HAL cuando el servidor de la editorial bloquea con `403 Forbidden`).
- **Columna y panel de enlaces clicables (`Enlace OA` / `enlace_oa`)** en `app.py` y en el CSV exportado para abrir en 1 clic desde el navegador los artículos con protección anti-bot (`MANUAL_BROWSER`) o visor web (`OA_WEB_ONLY`).

## [0.3.0] - 2026-12-07

### Añadido
- Soporte nativo para archivos **BibTeX (`.bib`)** de LaTeX/Overleaf en `doi_tools.py` (`parse_bibtex_and_remainder`) y en el front web `app.py`:
  - Maneja llaves anidadas de LaTeX (`{{...}}`, `{\`{e}}`), títulos multilínea, comentarios `%`, campos `doi` / `DOI` con o sin URL y entradas duplicadas.
  - Identifica referencias sin campo `doi` (libros clásicos, tesis, reportes técnicos) con el estado `NO_DOI` (`Sin DOI en .bib`) sin hacer llamadas HTTP innecesarias.
  - Conserva la `Clave LaTeX` (`cite_key`) en la tabla y en el CSV exportado (`clave_latex`).

## [0.2.0] - 2026-12-07

### Añadido
- Interfaz web local con **Streamlit** (`app.py`) para pegar múltiples DOIs o subir archivos `.txt`/`.csv`, validar en tabla, confirmar visualmente antes de descargar y descargar un reporte CSV.
- Procesamiento por lotes determinista en `src/agente_investigacion/doi_tools.py` (`check_batch`, `download_batch`, `extract_candidates_from_text`, `summarize_batch_results`, `save_batch_report_csv`).
- [ADR-002](docs/decisiones/ADR-002-front-web-y-lotes.md) y pruebas simuladas de lotes en `tests/test_batch.py`.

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
