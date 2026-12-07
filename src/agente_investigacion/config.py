"""Configuración centralizada con rutas absolutas y variables de entorno."""

from dataclasses import dataclass
import os
from pathlib import Path
from dotenv import load_dotenv

# Ruta raíz del proyecto (siempre absoluta)
BASE_DIR = Path(__file__).resolve().parent.parent.parent
PROMPTS_DIR = BASE_DIR / "prompts"


@dataclass(frozen=True)
class Settings:
    """Parámetros de configuración cargados desde .env."""

    llm_provider: str
    llm_model: str
    gemini_api_key: str
    openai_api_key: str
    openrouter_api_key: str
    ollama_base_url: str
    unpaywall_email: str
    output_dir: Path
    inactivity_timeout_seconds: int = 900
    http_timeout_seconds: float = 15.0


def load_settings(env_path: Path | None = None) -> Settings:
    """Carga variables desde .env y resuelve rutas absolutas."""
    target_env = env_path or (BASE_DIR / ".env")
    if target_env.exists():
        load_dotenv(dotenv_path=target_env, override=False)

    raw_output = os.getenv("OUTPUT_DIR", "output").strip() or "output"
    output_path = Path(raw_output)
    if not output_path.is_absolute():
        output_path = (BASE_DIR / output_path).resolve()

    return Settings(
        llm_provider=os.getenv("LLM_PROVIDER", "gemini").strip().lower(),
        llm_model=os.getenv("LLM_MODEL", "gemini-2.5-flash").strip(),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        openrouter_api_key=os.getenv("OPENROUTER_API_KEY", "").strip(),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").strip(),
        unpaywall_email=os.getenv("UNPAYWALL_EMAIL", "").strip(),
        output_dir=output_path,
    )
