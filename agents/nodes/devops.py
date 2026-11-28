"""Agente DevOps: revisa el Dockerfile, genera el pipeline CI/CD y los manifiestos de despliegue,
construye la imagen, la escanea (Trivy) y, si se configuró, despliega con Docker Compose."""
from __future__ import annotations

import json
import re
import subprocess
import time
from pathlib import Path

import yaml

from agents import prompts
from agents.config import ROOT, settings
from agents.llm import get_llm
from agents.nodes.common import banner, console, event
from agents.tools import runners

TEMPLATES = ROOT / "agents" / "templates"

DOCKERFILE_RULES = [
    ("DL-USER", r"^USER\s+(?!root)", True, "La imagen debe ejecutarse con un usuario sin privilegios"),
    ("DL-HEALTH", r"^HEALTHCHECK", True, "Debe existir HEALTHCHECK"),
    ("DL-LATEST", r"^FROM\s+\S+:latest", False, "No usar la etiqueta :latest en la imagen base"),
    ("DL-ADD", r"^ADD\s+https?://", False, "No descargar archivos con ADD desde Internet"),
    ("DL-SECRET", r"^ENV\s+.*(PASSWORD|TOKEN|SECRET)", False, "No declarar secretos en ENV"),
]


def lint_dockerfile(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    problems = []
    for rule, pattern, must_exist, message in DOCKERFILE_RULES:
        found = re.search(pattern, text, re.M | re.I) is not None
        if found != must_exist:
            problems.append(f"{rule}: {message}")
    return problems


def render(template: str, **values) -> str:
    text = (TEMPLATES / template).read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", str(value))
    return text


def devops_node(state: dict) -> dict:
    t0 = time.perf_counter()
    workdir = Path(state["workdir"])
    image = f"tienda:{state['run_id']}"
    with banner("Agente DevOps", "🚀"):
        # 1) Revisión del Dockerfile
        problems = lint_dockerfile(workdir / "Dockerfile")
        console.print(f"  Dockerfile: {'sin problemas' if not problems else problems}")

        # 2) Pipeline CI/CD y manifiestos generados desde plantillas
        outputs = {
            ".github/workflows/ci-devsecops.yml": render(
                "ci-devsecops.yml", APP_DIR="app", PYTHON_VERSION="3.12", MIN_COVERAGE=int(settings.min_coverage)),
            "deploy/docker-compose.deploy.yml": render("docker-compose.deploy.yml", IMAGE=image),
            "deploy/k8s-deployment.yaml": render("k8s-deployment.yaml", IMAGE=image),
        }
        for rel, content in outputs.items():
            if rel.endswith((".yml", ".yaml")):
                list(yaml.safe_load_all(content))  # valida que el YAML sea correcto
            target = workdir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            console.print(f"  generado y validado: {rel}")

        # 3) Construcción de la imagen y escaneo del contenedor
        build = runners.docker_build(workdir, image)
        console.print(f"  docker build: {build['status']}")
        trivy = runners.trivy_image(image, workdir) if build["status"] == "ok" else \
            {"tool": "trivy", "status": "omitida", "findings": []}
        console.print(f"  trivy: {trivy['status']} ({len(trivy['findings'])} vulnerabilidades HIGH/CRITICAL)")

        # 4) Despliegue (opcional)
        deploy = {"mode": settings.deploy_mode, "status": "no solicitado"}
        if settings.deploy_mode == "compose" and build["status"] == "ok":
            proc = subprocess.run(["docker", "compose", "-f", "deploy/docker-compose.deploy.yml", "up", "-d"],
                                  cwd=workdir, capture_output=True, text=True)
            deploy["status"] = "desplegado" if proc.returncode == 0 else f"error: {proc.stderr[-300:]}"
        console.print(f"  despliegue: {deploy['status']}")

        # 5) Descripción del Pull Request / notas de versión
        summary = {
            "historias": [s["id"] + " " + s["titulo"] for s in state.get("user_stories", [])],
            "archivos": state.get("generated_files", []),
            "pruebas": state.get("test_report", {}).get("summary"),
            "cobertura": state.get("test_report", {}).get("coverage"),
            "seguridad": state.get("security_report", {}).get("by_severity"),
            "iteraciones": state.get("iteration"),
        }
        if settings.is_mock:
            pr = "## Cambios generados por el sistema multiagente\n\n" + "\n".join(
                f"- **{k}**: {v}" for k, v in summary.items())
        else:
            pr = get_llm().complete(prompts.DEVOPS, json.dumps(summary, ensure_ascii=False))
        (workdir / "reports").mkdir(exist_ok=True)
        (workdir / "reports" / "PULL_REQUEST.md").write_text(pr, encoding="utf-8")

    ok = not problems and build["status"] in ("ok", "omitida") and \
        not any(f["severity"] == "CRITICAL" for f in trivy["findings"])
    report = {"dockerfile": problems, "artifacts": list(outputs), "build": build["status"],
              "trivy": {"status": trivy["status"], "findings": trivy["findings"]}, "deploy": deploy, "ok": ok}
    return {"devops_report": report,
            "history": [event("devops", t0, "ok" if ok else "falla",
                              f"pipeline y manifiestos generados; build {build['status']}; despliegue {deploy['status']}")]}
