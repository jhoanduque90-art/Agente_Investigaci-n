# 02 · Manual de Usuario

## 1. Tecnologías utilizadas
- **Python 3.11+** (o gestionado con `uv`)
- **APIs de Open Access**: Unpaywall API y OpenAlex API (gratuitas, uso legal).
- **LLM**: Gemini (`google-genai`) por defecto; compatible con OpenAI, OpenRouter y Ollama (`openai`).
- **Cliente HTTP**: `httpx`
- **Pruebas**: `pytest`

## 2. Instalación paso a paso (Windows PowerShell)

1. **Crear entorno virtual e instalar dependencias**:
   ```powershell
   uv venv --python 3.12
   .\.venv\Scripts\Activate.ps1
   uv pip install -r requirements.txt
   ```
   *(Nota: no uses `pip freeze > requirements.txt` en PowerShell porque guarda en UTF-16; edita `requirements.txt` manualmente en UTF-8.)*

2. **Configurar variables de entorno**:
   ```powershell
   Copy-Item .env.example .env
   ```
   Abre `.env` y configura:
   - `GEMINI_API_KEY`: tu clave de Google AI Studio.
   - `UNPAYWALL_EMAIL`: tu correo electrónico (Unpaywall lo requiere para identificar peticiones en su *polite pool*).
   - `OUTPUT_DIR`: carpeta donde se guardarán los PDFs (por defecto `output`).

3. **Ejecutar el agente**:
   - **Interfaz Web para lotes (recomendada para varios DOIs)**:
     ```powershell
     streamlit run app.py
     ```
   - **Terminal (CLI conversacional)**:
     ```powershell
     python main.py
     ```

## 3. Uso básico
- **En la web (`app.py`)**: sube tu archivo **`.bib` de LaTeX/Overleaf** (o un `.txt`/`.csv`, o pega DOIs/entradas BibTeX en la caja), haz clic en **1. Validar Open Access**, revisa la tabla (incluye la columna `Clave LaTeX` y marca qué referencias no traían DOI en el `.bib`) y pulsa **2. Confirmar y descargar**. Al final verás el resumen exacto y podrás descargar `resumen_lote_*.csv`.
- **En la terminal (`main.py`)**: pega uno o varios DOIs, espera la validación y responde **`sí`** o **`confirmo`** para descargar. Comandos útiles: `/nuevo`, `/salir`.

## 4. Problemas comunes
- **Error `Falta GEMINI_API_KEY en .env`**: asegúrate de haber copiado `.env.example` a `.env` y pegado tu clave sin comillas extra.
- **Unpaywall no responde o devuelve vacío**: verifica que `UNPAYWALL_EMAIL` tenga un correo real (no `tu_correo@ejemplo.com`).
- **El artículo aparece como "NO OPEN ACCESS"**: significa que no tiene versión gratuita legal indexada en Unpaywall/OpenAlex.

## 5. Qué hacer si se filtra una clave API
1. **Revoca la clave inmediatamente** en la consola del proveedor:
   - Gemini: Google AI Studio → *API Keys* → eliminar/revocar clave.
   - OpenAI / OpenRouter: panel de *API Keys* → *Revoke*.
2. **Genera una nueva clave** y actualízala solo en tu `.env` local.
3. **Verifica que `.env` nunca se suba a Git** (`git status` no debe mostrar `.env`). Si alguna vez se subió a un commit, rota la clave de inmediato y limpia el historial antes de hacer público el repositorio.
