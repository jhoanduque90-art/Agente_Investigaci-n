# 05 · Riesgos, Permisos y Privacidad

## Permisos requeridos (Mínimo Privilegio)
- **APIs externas**: Unpaywall y OpenAlex (solo lectura pública, sin acceso a cuentas personales).
- **Sistema de archivos**: escritura limitada exclusivamente a `OUTPUT_DIR` (`output/` por defecto), verificada con `target_path.is_relative_to(self.output_dir)`.
- **LLM**: acceso solo a la conversación actual (se reinicia por inactividad a los 15 min).

## Matriz de riesgos

| Riesgo | Probabilidad | Impacto | Control actual | Control posible futuro |
| :--- | :---: | :---: | :--- | :--- |
| El LLM intenta descargar sin permiso del usuario | Media | Medio | Confirmación obligatoria en código (`_confirmed_dois`) además del prompt. | Límite máximo de descargas por lote. |
| Descarga de archivo malicioso o página HTML en lugar de PDF | Media | Alto | Verificación de firma `%PDF-` y `Content-Type` antes de guardar en disco. | Escaneo de tamaño máximo permitido (ej. 50 MB). |
| Sobrescritura accidental de un PDF existente | Baja | Medio | Verificación `target_path.exists()` (idempotencia: omite si ya existe). | Opción explícita de renombrar con sufijo. |
| Path traversal en nombre de archivo por DOI raro | Baja | Alto | Sanitización de caracteres inválidos + verificación `is_relative_to(output_dir)`. | Hash corto determinista si el nombre excede longitud. |
| Filtración de API key en GitHub | Baja | Alto | `.gitignore` desde el inicio + `.env.example` sin claves + guía de revocación. | Hook `pre-commit` de detección de secretos. |

## Privacidad
- Los DOIs de artículos científicos son identificadores públicos, pero si se usan modelos gratuitos en la nube pueden registrar el historial. Para manuscritos o búsquedas confidenciales, configurar `LLM_PROVIDER=ollama` en `.env` para ejecución 100% local.
- Los documentos internos (`docs/03_REVISAR_Y_MEJORAS.md` y `docs/BITACORA.md`) están excluidos de Git en `.gitignore`.
