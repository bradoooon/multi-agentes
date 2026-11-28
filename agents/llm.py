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
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEY", "gemini-2.5-flash"),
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
        resp = self._client.chat.completions.create(
            model=self.model,
            temperature=settings.llm_temperature,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        )
        return resp.choices[0].message.content or ""

    def complete_json(self, system: str, user: str):
        """Pide JSON y lo extrae aunque el modelo lo envuelva en ```json ... ```."""
        text = self.complete(system + "\nResponde ÚNICAMENTE con JSON válido.", user)
        return extract_json(text)


def extract_json(text: str):
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fenced:
        text = fenced.group(1)
    for opener, closer in (("{", "}"), ("[", "]")):
        start, end = text.find(opener), text.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                continue
    raise ValueError("El modelo no devolvió JSON válido")


_llm: LLMClient | None = None


def get_llm() -> LLMClient:
    global _llm
    if _llm is None:
        _llm = LLMClient()
    return _llm
