"""Cliente único para el modelo de lenguaje.

Todos los proveedores compatibles con la API de OpenAI (OpenAI, GitHub Models,
Gemini, Groq, Ollama local) usan el mismo SDK; Anthropic usa su propio SDK.
En modo "mock" no se llama a ningún modelo: cada agente usa salidas
deterministas, útil para demostraciones en clase y para pruebas del pipeline.
"""
from __future__ import annotations

import json
import os
import re

from agents.config import settings

OPENAI_COMPATIBLE = {
    # proveedor: (base_url, variable con la llave, modelo por defecto)
    "openai": (None, "OPENAI_API_KEY", "gpt-4o-mini"),
    "github": ("https://models.github.ai/inference", "GITHUB_TOKEN", "openai/gpt-4o-mini"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEY", "gemini-4-hydrogen"),
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY", "llama-3.3-70b-versatile"),
    "ollama": (os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1"), None, "llama3.1"),
}


class LLMClient:
    def __init__(self) -> None:
        self.provider = settings.llm_provider
        self.calls = 0
        if self.provider == "mock":
            self.model = "mock"
            return
        if self.provider == "anthropic":
            import anthropic  # pip install anthropic

            self.model = settings.llm_model or "claude-sonnet-4-5"
            self._client = anthropic.Anthropic()
            return
        if self.provider not in OPENAI_COMPATIBLE:
            raise ValueError(f"Proveedor LLM no soportado: {self.provider}")
        from openai import OpenAI  # pip install openai

        base_url, key_env, default_model = OPENAI_COMPATIBLE[self.provider]
        api_key = os.getenv(key_env, "") if key_env else "ollama"
        if not api_key:
            raise RuntimeError(f"Falta la variable {key_env} para el proveedor {self.provider}")
        self.model = settings.llm_model or default_model
        self._client = OpenAI(base_url=base_url, api_key=api_key)

    def complete(self, system: str, user: str) -> str:
        if self.provider == "mock":
            raise RuntimeError("complete() no se usa en modo mock")
        self.calls += 1
        if self.provider == "anthropic":
            msg = self._client.messages.create(
                model=self.model,
                max_tokens=8000,
                temperature=settings.llm_temperature,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
            return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        from openai import BadRequestError  # pip install openai

        kwargs = {
            "model": self.model,
            "temperature": settings.llm_temperature,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        if getattr(self, "_json_mode", False):
            kwargs["response_format"] = {"type": "json_object"}
        try:
            resp = self._client.chat.completions.create(**kwargs)
        except BadRequestError:
            if "response_format" not in kwargs:
                raise
            kwargs.pop("response_format")
            resp = self._client.chat.completions.create(**kwargs)
        return resp.choices[0].message.content or ""

    def complete_json(self, system: str, user: str):
        """Pide JSON (usando JSON mode si el proveedor lo soporta) y reintenta una vez si falla."""
        sys_prompt = system + "\nResponde ÚNICAMENTE con un objeto JSON válido, sin texto adicional."
        last_err: Exception | None = None
        self._json_mode = True
        try:
            for attempt in range(2):
                prompt = user if attempt == 0 else (
                    f"{user}\n\nIMPORTANTE: tu respuesta anterior no pudo parsearse como JSON válido ({last_err}). "
                    "Devuelve ÚNICAMENTE un JSON válido y correctamente escapado."
                )
                text = self.complete(sys_prompt, prompt)
                try:
                    return extract_json(text)
                except ValueError as exc:
                    last_err = exc
        finally:
            self._json_mode = False
        raise ValueError(f"El modelo no devolvió JSON válido ({last_err})")


def _fix_newlines_in_strings(text: str) -> str:
    """Intenta reparar saltos de línea literales dentro de strings JSON (el error más común)."""
    result = []
    in_string = False
    escape = False
    for ch in text:
        if escape:
            result.append(ch)
            escape = False
            continue
        if ch == "\\":
            result.append(ch)
            escape = True
            continue
        if ch == '"':
            in_string = not in_string
            result.append(ch)
            continue
        if in_string and ch == "\n":
            result.append("\\n")
            continue
        if in_string and ch == "\r":
            continue
        if in_string and ch == "\t":
            result.append("\\t")
            continue
        result.append(ch)
    return "".join(result)


def extract_json(text: str):
    candidates = [text]
    for m in re.finditer(r"```(?:json)?\s*(.*?)```", text, re.DOTALL):
        candidates.insert(0, m.group(1))
    first_fence = re.search(r"```(?:json)?\s*", text)
    last_fence = text.rfind("```")
    if first_fence and last_fence > first_fence.end():
        candidates.append(text[first_fence.end() : last_fence])

    for candidate in candidates:
        stripped = candidate.strip()
        for strict in (True, False):
            try:
                return json.loads(stripped, strict=strict)
            except json.JSONDecodeError:
                pass
        for opener, closer in (("{", "}"), ("[", "]")):
            start, end = candidate.find(opener), candidate.rfind(closer)
            if start != -1 and end > start:
                snippet = candidate[start : end + 1]
                for strict in (True, False):
                    try:
                        return json.loads(snippet, strict=strict)
                    except json.JSONDecodeError:
                        continue
                # Intentar reparar saltos de línea literales dentro de strings
                fixed = _fix_newlines_in_strings(snippet)
                try:
                    return json.loads(fixed)
                except json.JSONDecodeError:
                    continue
    raise ValueError("El modelo no devolvió JSON válido")


_llm: LLMClient | None = None


def get_llm() -> LLMClient:
    global _llm
    if _llm is None:
        _llm = LLMClient()
    return _llm
