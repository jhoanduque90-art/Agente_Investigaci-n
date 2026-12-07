# 01 · Flujo Agéntico

Este diagrama muestra cómo se reparten las responsabilidades entre **Humano**, **LLM**, **Código Python** y **APIs externas**.

```mermaid
flowchart TD
    U["Usuario pega DOIs en CLI"] --> C1["Código: verifica inactividad y guarda historial"]
    C1 --> LLM1["LLM: extrae DOIs del texto"]
    LLM1 --> T1["Tool check_open_access (Código)"]
    T1 --> V1{"Código: ¿DOI válido?"}
    V1 -- No --> R1["Retorna ERROR de formato al LLM"]
    V1 -- Sí --> API1["Unpaywall API"]
    API1 --> OA1{"¿Tiene PDF OA?"}
    OA1 -- Sí --> CACHE["Código: guarda metadatos verificados en caché"]
    OA1 -- No --> API2["OpenAlex API (respaldo)"]
    API2 --> CACHE
    CACHE --> LLM2["LLM: presenta resumen OA vs cerrados y pide confirmación"]
    LLM2 --> H{"Humano: ¿Confirma descarga?"}
    H -- No --> END1["Código: revoca confirmaciones y finaliza"]
    H -- Sí --> C2["Código: registra DOIs aprobados en _confirmed_dois"]
    C2 --> T2["Tool download_open_access_pdf (Código)"]
    T2 --> SEC{"Código: ¿confirmado + OA + ruta segura + no existe?"}
    SEC -- Falla --> BLK["Bloqueado/Omitido sin descargar"]
    SEC -- OK --> PDF["Descarga PDF, valida %PDF- y guarda en output/"]
    PDF --> LLM3["LLM: informa archivos descargados"]
```

## Patrones observados en el flujo
1. **Tool Use (✅)**: el LLM nunca consulta internet ni toca el disco directamente; siempre pasa por las herramientas Python.
2. **Zero Trust en Código (✅)**: aunque el LLM intentara llamar a `download_open_access_pdf(..., confirm_download=True)`, el código rechaza la descarga si el usuario no confirmó en el turno anterior.
3. **Respaldo determinista (🟡)**: el fallback de Unpaywall → OpenAlex ocurre dentro de Python para ahorrar tokens y evitar decisiones erráticas.
