"""Revisión automática de Pull Requests (se ejecuta en GitHub Actions, job `revision-ia`).

1. Corre las reglas SAST propias sobre la aplicación.
2. Si hay LLM configurado, le pide al Agente Security revisar el diff.
3. Publica el resultado como comentario en el PR (no bloquea: la decisión es humana).
"""
from __future__ import annotations

import os
import subprocess

from agents.config import ROOT, settings
from agents.llm import get_llm
from agents.tools import github, security_rules

REVIEW_PROMPT = """Eres el Agente Security revisando un Pull Request de una API FastAPI.
Señala solo problemas reales de seguridad, calidad o pruebas faltantes, con archivo y línea,
y una sugerencia concreta. Si no hay problemas relevantes, dilo. Responde en Markdown, en español, breve."""


def main() -> None:
    base = os.getenv("BASE_REF", "main")
    diff = subprocess.run(["git", "diff", f"origin/{base}...HEAD", "--", "*.py", "*.yml", "Dockerfile"],
                          cwd=ROOT, capture_output=True, text=True).stdout[:30000]
    findings = security_rules.scan(ROOT / "app")["findings"]

    body = ["## 🛡️ Revisión automática del Agente Security\n"]
    if findings:
        body.append("| Severidad | Regla | Ubicación | Detalle |\n|---|---|---|---|")
        body += [f"| {f['severity']} | {f['rule']} | `{f['file']}:{f['line']}` | {f['message']} |" for f in findings]
    else:
        body.append("Reglas SAST propias: sin hallazgos.")
    if diff and not settings.is_mock:
        body.append("\n### Revisión del modelo de lenguaje\n")
        body.append(get_llm().complete(REVIEW_PROMPT, diff))
    body.append("\n> Comentario generado por IA. La aprobación del PR sigue siendo responsabilidad del equipo.")
    text = "\n".join(body)
    print(text)

    pr = os.getenv("PR_NUMBER")
    if pr:
        github.comment_pr(int(pr), text)


if __name__ == "__main__":
    main()
