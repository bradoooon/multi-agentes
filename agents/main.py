"""Punto de entrada (CLI) del sistema multiagente DevSecOps.

Ejemplos:
    python -m agents.main                                  # demo con el requerimiento de cupones
    python -m agents.main --requisito "Quiero lista de deseos"
    python -m agents.main --auto-approve                   # sin pausas (modo CI)
    LLM_PROVIDER=github python -m agents.main              # usando GitHub Models
"""
from __future__ import annotations

import argparse
import json
import shutil
import time
import uuid
from pathlib import Path

from langgraph.types import Command
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table

from agents import mock_data
from agents.config import settings
from agents.graph import build_graph
from agents.llm import get_llm
from agents.nodes.common import console
from agents.report import build_report


def prepare_workspace(run_id: str) -> Path:
    run_dir = settings.runs_dir / run_id
    workdir = run_dir / "proyecto"
    shutil.copytree(settings.target_project, workdir,
                    ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", ".coverage", "coverage.json"))
    return workdir


def ask_human(payload: dict) -> dict:
    console.print(Panel(json.dumps(payload["resumen"], ensure_ascii=False, indent=2),
                        title=f"✋ Supervisión humana — {payload['gate']}", border_style="yellow"))
    approved = Confirm.ask(payload["pregunta"], default=True)
    comment = Prompt.ask("Comentario (opcional)", default="")
    return {"aprobado": approved, "comentario": comment}


def run(requirement: str, auto_approve: bool) -> dict:
    run_id = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    workdir = prepare_workspace(run_id)
    console.print(Panel(f"[bold]Requerimiento:[/] {requirement}\n[bold]LLM:[/] {settings.llm_provider} "
                        f"{get_llm().model}\n[bold]Ejecución:[/] {run_id}", title="Sistema multiagente DevSecOps"))
    graph = build_graph()
    config = {"configurable": {"thread_id": run_id, "auto_approve": auto_approve}, "recursion_limit": 100}
    state_in = {"run_id": run_id, "workdir": str(workdir), "requirement": requirement,
                "iteration": 0, "approvals": {}, "status": "en_progreso"}

    t0 = time.perf_counter()
    result = graph.invoke(state_in, config)
    while "__interrupt__" in result:                       # pausas de supervisión humana
        payload = result["__interrupt__"][0].value
        result = graph.invoke(Command(resume=ask_human(payload)), config)
    elapsed = time.perf_counter() - t0

    final = graph.get_state(config).values
    metrics = build_report(final, workdir.parent, elapsed, get_llm().calls)
    table = Table(title=f"Resultado: {final.get('status')}")
    table.add_column("Métrica")
    table.add_column("Valor", justify="right")
    for k, v in metrics.items():
        table.add_row(k, str(v))
    console.print(table)
    console.print(f"Reporte: {workdir.parent / 'REPORTE.md'}")
    return final


def main() -> None:
    parser = argparse.ArgumentParser(description="Sistema multiagente DevSecOps")
    parser.add_argument("--requisito", default=mock_data.DEFAULT_REQUIREMENT)
    parser.add_argument("--requisito-archivo", type=Path)
    parser.add_argument("--auto-approve", action="store_true", help="aprueba las compuertas humanas (CI)")
    args = parser.parse_args()
    requirement = args.requisito_archivo.read_text(encoding="utf-8") if args.requisito_archivo else args.requisito
    final = run(requirement, args.auto_approve)
    raise SystemExit(0 if final.get("status") == "completado" else 1)


if __name__ == "__main__":
    main()
