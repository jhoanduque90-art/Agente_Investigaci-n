"""Orquestador del agente de investigación: bucle conversacional, herramientas y Zero Trust."""

from __future__ import annotations

from pathlib import Path
import time
from typing import Any, Callable

from .config import PROMPTS_DIR
from .doi_tools import ResearchToolkit, normalize_doi
from .llm import LLMClient, LLMResponse

AFFIRMATIVE_WORDS = {
    "si",
    "sí",
    "confirmo",
    "confirmar",
    "adelante",
    "ok",
    "vale",
    "dale",
    "yes",
    "descarga",
    "descargalos",
    "descárgalos",
    "procede",
}


def load_system_prompt(prompt_path: Path | None = None) -> str:
    """Lee la sección '# System Prompt' del archivo de prompt versionado."""
    path = prompt_path or (PROMPTS_DIR / "agente_v1.md")
    raw = path.read_text(encoding="utf-8")
    if "---" in raw:
        raw = raw.split("---", 1)[0]
    lines = [line for line in raw.splitlines() if line.strip() != "# System Prompt"]
    return "\n".join(lines).strip()


def _is_user_confirmation(user_text: str) -> bool:
    """Detecta confirmación explícita del usuario en lenguaje natural."""
    cleaned = user_text.strip().lower().rstrip(".!")
    tokens = set(cleaned.split())
    return bool(tokens & AFFIRMATIVE_WORDS)


class ResearchAgent:
    """Agente conversacional que coordina LLM + herramientas deterministas."""

    def __init__(
        self,
        llm_client: LLMClient | Any,
        toolkit: ResearchToolkit,
        system_prompt: str | None = None,
        inactivity_timeout_seconds: int = 900,
        max_tool_iterations: int = 10,
    ) -> None:
        self.llm = llm_client
        self.toolkit = toolkit
        self.system_prompt = system_prompt or load_system_prompt()
        self.inactivity_timeout_seconds = inactivity_timeout_seconds
        self.max_tool_iterations = max_tool_iterations

        self.history: list[dict[str, Any]] = []
        self.pending_oa_dois: list[str] = []
        self.last_activity_ts: float = time.monotonic()

        self._tools: list[Callable[..., Any]] = [
            self.toolkit.check_open_access,
            self.toolkit.download_open_access_pdf,
            self.toolkit.list_downloaded_papers,
        ]
        self._tool_map: dict[str, Callable[..., Any]] = {
            fn.__name__: fn for fn in self._tools
        }

    def reset_session(self) -> None:
        """Reinicia historial y confirmaciones pendientes."""
        self.history.clear()
        self.pending_oa_dois.clear()
        self.toolkit.revoke_all_confirmations()
        self.last_activity_ts = time.monotonic()

    def _check_inactivity(self) -> bool:
        now = time.monotonic()
        if self.history and (now - self.last_activity_ts) > self.inactivity_timeout_seconds:
            self.reset_session()
            return True
        self.last_activity_ts = now
        return False

    def _update_pending_from_tool_result(self, tool_name: str, args: dict[str, Any], result: str) -> None:
        if tool_name == "check_open_access":
            doi = normalize_doi(str(args.get("doi", "")))
            if doi and result.startswith("OPEN ACCESS DISPONIBLE") and doi not in self.pending_oa_dois:
                self.pending_oa_dois.append(doi)
        elif tool_name == "download_open_access_pdf" and result.startswith(("DESCARGADO OK", "OMITIDO")):
            doi = normalize_doi(str(args.get("doi", "")))
            if doi and doi in self.pending_oa_dois:
                self.pending_oa_dois.remove(doi)

    def handle_message(self, user_message: str) -> str:
        """Procesa un mensaje del usuario ejecutando el ciclo LLM <-> herramientas."""
        was_reset = self._check_inactivity()

        # Zero Trust en código: solo otorgar confirmación si hay DOIs OA pendientes y el usuario confirma
        if self.pending_oa_dois and _is_user_confirmation(user_message):
            self.toolkit.grant_download_confirmation(self.pending_oa_dois)
        else:
            self.toolkit.revoke_all_confirmations()

        self.history.append({"role": "user", "content": user_message})

        final_text = ""
        for _ in range(self.max_tool_iterations):
            response: LLMResponse = self.llm.chat(
                system_prompt=self.system_prompt,
                messages=self.history,
                tools=self._tools,
            )

            if not response.tool_calls:
                final_text = response.text or "Listo."
                self.history.append({"role": "assistant", "content": final_text})
                break

            self.history.append(
                {
                    "role": "assistant",
                    "content": response.text,
                    "tool_calls": response.tool_calls,
                }
            )

            for tc in response.tool_calls:
                tool_fn = self._tool_map.get(tc.name)
                if tool_fn is None:
                    result = f"ERROR: Herramienta desconocida '{tc.name}'."
                else:
                    try:
                        result = str(tool_fn(**tc.arguments))
                    except Exception as exc:  # noqa: BLE001
                        result = f"ERROR al ejecutar '{tc.name}': {exc}"

                self._update_pending_from_tool_result(tc.name, tc.arguments, result)
                self.history.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "name": tc.name,
                        "content": result,
                    }
                )
        else:
            final_text = (
                "Se alcanzó el límite de pasos en este turno. "
                "Por favor, reformula o divide tu solicitud."
            )
            self.history.append({"role": "assistant", "content": final_text})

        if was_reset:
            return "[Sesión reiniciada por inactividad]\n" + final_text
        return final_text
