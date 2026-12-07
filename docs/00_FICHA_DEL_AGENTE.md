# 00 · Ficha del Agente

- **Nombre**: Asistente de Investigación (DOI → Open Access)
- **Objetivo**: Validar si una lista de artículos científicos (identificados por DOI) está disponible en Open Access legal y descargar sus PDFs en una carpeta local controlada.
- **Modelo por defecto**: `gemini-2.5-flash` (intercambiable desde `.env` vía `llm.py` por OpenAI, OpenRouter u Ollama).
- **Nivel de autonomía**: **Asistido / Human-in-the-loop**. Puede consultar metadatos libremente (solo lectura), pero **requiere confirmación explícita** del usuario antes de descargar archivos a disco.

## Herramientas y bloques de construcción
- **LLM**: interpreta lenguaje natural, extrae DOIs, decide qué herramientas invocar y resume resultados.
- **Herramientas (APIs)**:
  - `check_open_access(doi)`: consulta Unpaywall API y OpenAlex API.
  - `download_open_access_pdf(doi, confirm_download)`: descarga PDFs validados en `output/`.
  - `list_downloaded_papers()`: lista archivos ya descargados.
- **Código determinista**: validación de formato DOI, limpieza de nombres de archivo para Windows, verificación de cabecera `%PDF-`, contención de rutas y control de confirmación.

## Patrones agénticos aplicados
| Patrón | Estado | Cómo se aplica |
| :--- | :---: | :--- |
| **Tool Use** | ✅ | El LLM invoca funciones Python tipadas con contratos claros (`check_open_access`, `download_open_access_pdf`, `list_downloaded_papers`). |
| **Planning** | 🟡 | El agente encadena pasos por turno (validar todos los DOIs → presentar resumen → esperar confirmación → descargar). |
| **Reflection** | 🟡 | Ante un error de herramienta o falta de PDF en Unpaywall, el código intenta respaldo en OpenAlex y el LLM reporta el estado real al usuario. |
| **Multi-agent** | ❌ | No aplica en v0.1; un único agente es suficiente y mantiene bajo el costo. |

## Puede / No puede y limitaciones
- ✅ **Puede**: limpiar DOIs pegados como URL, verificar disponibilidad Open Access legal, explicar licencias y descargar PDFs a `output/`.
- ❌ **No puede**: descargar artículos de pago/cerrados, usar fuentes no oficiales (ej. Sci-Hub), ni sobrescribir PDFs existentes.
- ⚠️ **Limitaciones**: depende de que el editor o repositorio tenga el enlace directo al PDF indexado en Unpaywall/OpenAlex; algunos sitios bloquean descargas directas con *anti-bot* (en ese caso reporta el error sin intentar evadirlo).
