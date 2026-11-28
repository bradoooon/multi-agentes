"""Configuración central del sistema multiagente (se lee de variables de entorno / .env)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

try:  # python-dotenv es opcional
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Settings:
    # Proveedor del modelo: mock | openai | github | gemini | groq | ollama | anthropic
    llm_provider: str = field(default_factory=lambda: os.getenv("LLM_PROVIDER", "mock").lower())
    llm_model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", ""))
    llm_temperature: float = field(default_factory=lambda: float(os.getenv("LLM_TEMPERATURE", "0.2")))

    # Proyecto objetivo (la tienda) y carpeta donde se guardan las ejecuciones
    target_project: Path = field(default_factory=lambda: ROOT / os.getenv("TARGET_PROJECT", "app"))
    runs_dir: Path = field(default_factory=lambda: ROOT / os.getenv("RUNS_DIR", "runs"))

    # Políticas del orquestador (quality gates)
    max_iterations: int = field(default_factory=lambda: int(os.getenv("MAX_ITERATIONS", "4")))
    min_coverage: float = field(default_factory=lambda: float(os.getenv("MIN_COVERAGE", "80")))
    blocking_severities: tuple = ("CRITICAL", "HIGH")

    # Despliegue y monitoreo
    deploy_mode: str = field(default_factory=lambda: os.getenv("DEPLOY_MODE", "none"))  # none|compose
    app_url: str = field(default_factory=lambda: os.getenv("APP_URL", ""))
    prometheus_url: str = field(default_factory=lambda: os.getenv("PROMETHEUS_URL", ""))

    # Integración con GitHub (opcional)
    github_token: str = field(default_factory=lambda: os.getenv("GITHUB_TOKEN", ""))
    github_repository: str = field(default_factory=lambda: os.getenv("GITHUB_REPOSITORY", ""))

    @property
    def is_mock(self) -> bool:
        return self.llm_provider == "mock"


settings = Settings()
