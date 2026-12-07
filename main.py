"""Punto de entrada CLI para el Asistente de Investigación."""

from __future__ import annotations

import sys

from src.agente_investigacion.agent import ResearchAgent
from src.agente_investigacion.config import load_settings
from src.agente_investigacion.doi_tools import ResearchToolkit
from src.agente_investigacion.llm import LLMClient


def main() -> int:
    """Inicia la sesión interactiva en terminal."""
    try:
        settings = load_settings()
        llm_client = LLMClient(settings)
    except Exception as exc:  # noqa: BLE001
        print(f"Error de configuración: {exc}")
        print("Revisa tu archivo .env (puedes copiar .env.example a .env).")
        return 1

    toolkit = ResearchToolkit(
        output_dir=settings.output_dir,
        unpaywall_email=settings.unpaywall_email,
        timeout_seconds=settings.http_timeout_seconds,
    )
    agent = ResearchAgent(
        llm_client=llm_client,
        toolkit=toolkit,
        inactivity_timeout_seconds=settings.inactivity_timeout_seconds,
    )

    print("=== Asistente de Investigación (Open Access por DOI) ===")
    print(f"Proveedor: {settings.llm_provider} | Modelo: {settings.llm_model}")
    print(f"Carpeta de salida: {settings.output_dir}")
    print("Comandos: /nuevo (reiniciar historial) | /salir (terminar)\n")

    while True:
        try:
            user_input = input("Tú: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n¡Hasta luego!")
            return 0

        if not user_input:
            continue
        if user_input.lower() in {"/salir", "salir", "exit", "quit"}:
            print("¡Hasta luego!")
            return 0
        if user_input.lower() == "/nuevo":
            agent.reset_session()
            print("Agente: Historial reiniciado.\n")
            continue

        try:
            reply = agent.handle_message(user_input)
            print(f"\nAgente:\n{reply}\n")
        except Exception as exc:  # noqa: BLE001
            print(f"\nError inesperado al procesar el mensaje: {exc}\n")


if __name__ == "__main__":
    sys.exit(main())
