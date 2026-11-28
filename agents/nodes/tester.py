"""Agente Tester: criterios de aceptación → pruebas pytest; ejecuta y mide cobertura."""
from __future__ import annotations

import json
import time
from pathlib import Path

from agents import mock_data, prompts
from agents.config import settings
from agents.llm import get_llm
from agents.nodes.common import banner, console, event
from agents.tools.files import read_tree, safe_write
from agents.tools.runners import run_pytest


def tester_node(state: dict) -> dict:
    t0 = time.perf_counter()
    workdir = state["workdir"]
    with banner("Agente Tester", "🧪"):
        # Las pruebas se escriben una vez a partir de los criterios de aceptación;
        # en las siguientes iteraciones solo se vuelven a ejecutar.
        if not state.get("test_report"):
            if settings.is_mock:
                files = mock_data.TESTS
            else:
                generated = {k: v for k, v in read_tree(workdir).items() if k in state.get("generated_files", [])}
                answer = get_llm().complete_json(
                    prompts.TESTER,
                    f"Historias:\n{json.dumps(state['user_stories'], ensure_ascii=False)}\n\n"
                    f"Código bajo prueba:\n{json.dumps(generated, ensure_ascii=False)}",
                )
                files = answer.get("files", {})
            for path, content in files.items():
                console.print(f"  pruebas escritas: {safe_write(workdir, path, content, ('tests/',))}")

        report = run_pytest(workdir)
        report["iteration"] = state.get("iteration", 1)
        report["tests_total"] = report["passed"] + report["failed"]
        report["gate_ok"] = report["ok"] and report["coverage"] >= settings.min_coverage
        color = "green" if report["gate_ok"] else "red"
        console.print(f"  [{color}]{report['summary']} · cobertura {report['coverage']} %[/]")
        (Path(workdir) / "reports").mkdir(exist_ok=True)
        (Path(workdir) / "reports" / f"pytest_iter{state.get('iteration', 1)}.txt").write_text(report["output"])

    feedback = ""
    if not report["gate_ok"]:
        feedback = ("Fallaron las pruebas o la cobertura es menor a "
                    f"{settings.min_coverage} %. Salida de pytest:\n{report['output'][-2500:]}")
    return {
        "test_report": report,
        "feedback": feedback,
        "findings_log": [] if report["ok"] else [{"type": "defecto", "iteration": state.get("iteration", 1),
                                                   "count": report["failed"]}],
        "history": [event("tester", t0, "ok" if report["gate_ok"] else "falla",
                          f"{report['passed']} pasan, {report['failed']} fallan, cobertura {report['coverage']} %",
                          iteration=state.get("iteration", 1))],
    }
