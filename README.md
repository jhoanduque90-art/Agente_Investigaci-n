# Asistente de Investigación (Open Access por DOI)

Agente de IA en Python que recibe DOIs de artículos científicos, valida en fuentes legales (**Unpaywall** y **OpenAlex**) cuáles tienen versión **Open Access (OA)** y descarga sus PDFs en una carpeta de salida local previa confirmación del usuario.

## Inicio rápido

1. Crea tu archivo `.env` a partir de `.env.example` y completa `GEMINI_API_KEY` (o el proveedor que prefieras) y `UNPAYWALL_EMAIL`.
2. Instala dependencias en un entorno virtual (ver [Manual de Usuario](docs/02_MANUAL_DE_USUARIO.md)).
3. Ejecuta el agente:
   - **Interfaz Web (recomendada para varios DOIs)**:
     ```powershell
     streamlit run app.py
     ```
   - **Terminal (CLI conversacional)**:
     ```powershell
     python main.py
     ```

## Documentación del proyecto

- [Ficha del Agente](docs/00_FICHA_DEL_AGENTE.md) — resumen, modelo, patrones agénticos y límites.
- [Flujo Agéntico](docs/01_FLUJO_AGENTICO.md) — diagramas Mermaid de flujo y separación LLM / Código / Humano.
- [Manual de Usuario](docs/02_MANUAL_DE_USUARIO.md) — instalación, uso, solución de problemas y rotación de claves.
- [Contrato de Herramientas](docs/04_HERRAMIENTAS.md) — parámetros, retornos, errores y confirmación.
- [Riesgos y Permisos](docs/05_RIESGOS_Y_PERMISOS.md) — matriz de riesgos, privacidad y Zero Trust.
- [ADR-001: Arquitectura inicial](docs/decisiones/ADR-001-arquitectura-inicial.md) — decisiones técnicas de arranque.
- [ADR-002: Front web y lotes](docs/decisiones/ADR-002-front-web-y-lotes.md) — interfaz Streamlit y resumen determinista.
- [Casos de Prueba (Evals)](docs/evals/casos_de_prueba.md) — casos funcionales, de seguridad y resultados.
- [Prompt v1](prompts/agente_v1.md) — prompt versionado y justificación de reglas.
- [Historial de cambios](CHANGELOG.md)
