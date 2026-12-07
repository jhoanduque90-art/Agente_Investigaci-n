# ADR-002: Interfaz Web local (Streamlit) y resumen determinista por lotes

- **Fecha**: 2026-12-07
- **Estado**: Aceptado

## Contexto
Al pasar múltiples DOIs a la vez, la terminal de Windows dificulta pegar listas largas o revisar tablas de estado, y el LLM no debe encargarse de contar o armar reportes de archivos descargados.

## Decisión
1. **Front web local con Streamlit (`app.py`)**: permite pegar múltiples DOIs o subir un `.txt`/`.csv`, ver una tabla previa de validación Open Access, confirmar con un botón (**Zero Trust visual**) y descargar el resumen final. Se mantiene `main.py` (CLI) intacto compartiendo el mismo `ResearchToolkit`.
2. **Resumen y conteos en Python**: `check_batch`, `download_batch`, `summarize_batch_results` y `save_batch_report_csv` calculan estados y exportan `output/resumen_lote_*.csv` de forma determinista.

## Alternativas consideradas
- *Solo CLI leyendo archivo `.txt`*: funcional pero menos cómodo para revisar tablas y confirmar visualmente.
- *FastAPI + React*: sobredimensionado para una herramienta local de aprendizaje.

## Consecuencias
- Cero duplicación de lógica: `app.py` y `agent.py` llaman a los mismos métodos de `ResearchToolkit`.
- Reportes auditables en CSV por cada lote procesado.
