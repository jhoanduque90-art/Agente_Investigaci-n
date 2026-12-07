"""Capa de modelo intercambiable (Gemini, OpenAI, OpenRouter, Ollama).

Las herramientas y la lógica del agente no dependen del proveedor de LLM.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import inspect
import json
import time
from typing import Any, Callable, get_type_hints

from .config import Settings


@dataclass
class ToolCall:
    """Representa una llamada a herramienta solicitada por el modelo."""

    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMResponse:
    """Respuesta unificada de cualquier proveedor de LLM."""

    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)


_PY_TO_JSON_TYPE = {
    str: "string",
    int: "integer",
    float: "number",
    bool: "boolean",
}


def function_to_openai_schema(func: Callable[..., Any]) -> dict[str, Any]:
    """Convierte una función Python con type hints y docstring en schema de tool."""
    sig = inspect.signature(func)
    hints = get_type_hints(func)
    doc = inspect.getdoc(func) or ""
    description = doc.split("Args:")[0].strip() if "Args:" in doc else doc.strip()

    properties: dict[str, Any] = {}
    required: list[str] = []

    for param_name, param in sig.parameters.items():
        py_type = hints.get(param_name, str)
        json_type = _PY_TO_JSON_TYPE.get(py_type, "string")
        properties[param_name] = {"type": json_type}
        if param.default is inspect.Parameter.empty:
            required.append(param_name)

    return {
        "type": "function",
        "function": {
            "name": func.__name__,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        },
    }


def _run_with_retries(fn: Callable[[], Any], max_retries: int = 3) -> Any:
    """Ejecuta una llamada al LLM con reintentos exponenciales ante errores transitorios."""
    last_exc: Exception | None = None
    for attempt in range(max_retries):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if attempt < max_retries - 1:
                time.sleep(1.5 * (2**attempt))
    raise RuntimeError(f"Error al consultar el modelo tras {max_retries} intentos: {last_exc}")


class LLMClient:
    """Cliente unificado que abstrae el proveedor configurado en .env."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.provider = settings.llm_provider
        self.model = settings.llm_model
        self._client = self._build_client()

    def _build_client(self) -> Any:
        if self.provider == "gemini":
            if not self.settings.gemini_api_key:
                raise ValueError("Falta GEMINI_API_KEY en .env")
            from google import genai  # lazy import

            return genai.Client(api_key=self.settings.gemini_api_key)

        if self.provider in {"openai", "openrouter", "ollama"}:
            from openai import OpenAI  # lazy import

            if self.provider == "openai":
                if not self.settings.openai_api_key:
                    raise ValueError("Falta OPENAI_API_KEY en .env")
                return OpenAI(api_key=self.settings.openai_api_key)

            if self.provider == "openrouter":
                if not self.settings.openrouter_api_key:
                    raise ValueError("Falta OPENROUTER_API_KEY en .env")
                return OpenAI(
                    api_key=self.settings.openrouter_api_key,
                    base_url="https://openrouter.ai/api/v1",
                )

            base_url = self.settings.ollama_base_url.rstrip("/") + "/v1"
            return OpenAI(api_key="ollama", base_url=base_url)

        raise ValueError(
            f"Proveedor no soportado: '{self.provider}'. Usa gemini, openai, openrouter u ollama."
        )

    def chat(
        self,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[Callable[..., Any]],
    ) -> LLMResponse:
        """Envía el historial y las herramientas al proveedor activo."""
        if self.provider == "gemini":
            return self._chat_gemini(system_prompt, messages, tools)
        return self._chat_openai_compatible(system_prompt, messages, tools)

    def _chat_gemini(
        self,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[Callable[..., Any]],
    ) -> LLMResponse:
        from google.genai import types

        contents: list[types.Content] = []
        for msg in messages:
            role = "user" if msg["role"] in {"user", "tool"} else "model"
            if msg["role"] == "tool":
                part = types.Part.from_function_response(
                    name=msg["name"],
                    response={"result": msg["content"]},
                )
                contents.append(types.Content(role="user", parts=[part]))
            elif msg.get("tool_calls"):
                parts = [
                    types.Part.from_function_call(name=tc.name, args=tc.arguments)
                    for tc in msg["tool_calls"]
                ]
                contents.append(types.Content(role="model", parts=parts))
            else:
                contents.append(
                    types.Content(role=role, parts=[types.Part.from_text(text=msg["content"])])
                )

        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            tools=tools,
            temperature=0.1,
        )

        response = _run_with_retries(
            lambda: self._client.models.generate_content(
                model=self.model,
                contents=contents,
                config=config,
            )
        )

        tool_calls: list[ToolCall] = []
        text_parts: list[str] = []

        if response.candidates:
            for part in response.candidates[0].content.parts or []:
                if getattr(part, "function_call", None):
                    fc = part.function_call
                    tool_calls.append(
                        ToolCall(
                            id=f"call_{fc.name}_{len(tool_calls)}",
                            name=fc.name,
                            arguments=dict(fc.args or {}),
                        )
                    )
                elif getattr(part, "text", None):
                    text_parts.append(part.text)

        return LLMResponse(text="\n".join(text_parts).strip(), tool_calls=tool_calls)

    def _chat_openai_compatible(
        self,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[Callable[..., Any]],
    ) -> LLMResponse:
        formatted_messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        for msg in messages:
            if msg["role"] == "tool":
                formatted_messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": msg["tool_call_id"],
                        "content": msg["content"],
                    }
                )
            elif msg.get("tool_calls"):
                formatted_messages.append(
                    {
                        "role": "assistant",
                        "content": msg.get("content") or "",
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {
                                    "name": tc.name,
                                    "arguments": json.dumps(tc.arguments),
                                },
                            }
                            for tc in msg["tool_calls"]
                        ],
                    }
                )
            else:
                formatted_messages.append({"role": msg["role"], "content": msg["content"]})

        tool_schemas = [function_to_openai_schema(t) for t in tools]

        response = _run_with_retries(
            lambda: self._client.chat.completions.create(
                model=self.model,
                messages=formatted_messages,
                tools=tool_schemas if tool_schemas else None,
                temperature=0.1,
            )
        )

        choice = response.choices[0].message
        tool_calls: list[ToolCall] = []
        for tc in choice.tool_calls or []:
            args = json.loads(tc.function.arguments or "{}")
            tool_calls.append(ToolCall(id=tc.id, name=tc.function.name, arguments=args))

        return LLMResponse(text=(choice.content or "").strip(), tool_calls=tool_calls)
