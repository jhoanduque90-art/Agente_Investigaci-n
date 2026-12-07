# ADR-001: Arquitectura inicial del Agente de Investigación (DOI → Open Access)

- **Fecha**: 2026-12-07
- **Estado**: Aceptado

## Contexto
Se necesita un agente que reciba DOIs de artículos científicos, valide cuáles tienen versión legal Open Access y descargue sus PDFs en una carpeta local, siguiendo principios de Zero Trust, bajo costo y portabilidad de modelo.

## Decisión
1. **Interfaz inicial CLI (`main.py`)**: permite validar el núcleo del agente y sus pruebas antes de añadir canales externos (ej. Telegram o web).
2. **APIs legales Unpaywall + OpenAlex**: Unpaywall como fuente primaria de enlaces PDF Open Access y OpenAlex como respaldo automático.
3. **Capa `llm.py` intercambiable**: soporta `gemini`, `openai`, `openrouter` y `ollama` desde `.env`, iniciando con `gemini-2.5-flash`.
4. **Confirmación verificada en código**: `ResearchAgent` registra los DOIs aprobados en `_confirmed_dois` cuando el usuario confirma en el CLI; `download_open_access_pdf` bloquea cualquier descarga si no está en ese conjunto.

## Alternativas consideradas
- *Bot de Telegram desde el día 1*: descartado para v0.1 porque añade complejidad de red/tokens antes de validar el flujo DOI.
- *Confiar la confirmación solo al system prompt*: descartado por vulnerabilidad ante alucinaciones o *prompt injection*.

## Consecuencias
- El núcleo queda desacoplado de la interfaz y del proveedor de LLM.
- Todas las pruebas automatizadas pueden ejecutarse sin internet ni claves reales mediante mocks.
