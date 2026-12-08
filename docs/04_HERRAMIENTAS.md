# 04 · Contrato de Herramientas (Tools)

Todas las herramientas están implementadas en [`src/agente_investigacion/doi_tools.py`](../../src/agente_investigacion/doi_tools.py), devuelven texto claro para el LLM y capturan errores sin lanzar excepciones crudas.

| Herramienta | Parámetros | Retorno | Errores manejados | ¿Reversible? | ¿Requiere confirmación? |
| :--- | :--- | :--- | :--- | :---: | :---: |
| `check_open_access` | `doi: str` | Estado (`OPEN ACCESS DISPONIBLE`, `OPEN ACCESS SOLO WEB`, `NO OPEN ACCESS`, `NO ENCONTRADO`, `ERROR`), título, año, autor, licencia, conteo de mirrors PDF y fuente. | DOI inválido, 404, errores HTTP/red. | N/A (solo lectura) | No |
| `download_open_access_pdf` | `doi: str`, `confirm_download: bool = False` | Ruta y tamaño en KB (`DESCARGADO OK`), o `OMITIDO` si ya existe; prueba mirrors alternativos si la editorial devuelve `403`. | Sin confirmación en código (`BLOQUEADO POR SEGURIDAD`), DOI inválido, solo web / no OA, respuesta no-PDF, bloqueo `403` (incluye enlace manual). | Sí (borrar archivo manual en `output/`) | **Sí** (en prompt y validado en código) |
| `list_downloaded_papers` | Ninguno | Lista de archivos `.pdf` en `output/`. | Carpeta inexistente o vacía. | N/A (solo lectura) | No |
