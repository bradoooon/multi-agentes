"""Agente Programador: diseño + retroalimentación → código fuente dentro de tienda/."""
from __future__ import annotations

import json
import time
from pathlib import Path

from agents import mock_data, prompts
from agents.config import settings
from agents.llm import get_llm
from agents.nodes.common import banner, console, event
from agents.tools.files import read_tree, safe_write


def developer_node(state: dict) -> dict:
    t0 = time.perf_counter()
    iteration = state.get("iteration", 0) + 1
    workdir = state["workdir"]
    with banner(f"Agente Programador (iteración {iteration})", "💻"):
        if settings.is_mock:
            files = mock_data.developer_files(iteration)
            notes = mock_data.DEVELOPER_NOTES.get(iteration, "")
            main_py = Path(workdir) / "tienda" / "main.py"
            if "cupones_router" not in main_py.read_text(encoding="utf-8"):
                files["tienda/main.py"] = main_py.read_text(encoding="utf-8") + mock_data.ROUTER_REGISTRATION
        else:
            prompt = (
                f"Historias:\n{json.dumps(state['user_stories'], ensure_ascii=False)}\n\n"
                f"Diseño:\n{json.dumps(state['design'], ensure_ascii=False)}\n\n"
                f"Código actual:\n{json.dumps(read_tree(workdir), ensure_ascii=False)}\n\n"
                f"Retroalimentación a corregir:\n{state.get('feedback') or 'ninguna (primera versión)'}"
            )
            answer = get_llm().complete_json(prompts.DEVELOPER, prompt)
            files, notes = answer.get("files", {}), answer.get("notas", "")
            # Filtrar archivos fuera del prefijo permitido (el LLM a veces incluye tests)
            files = {k: v for k, v in files.items() if k.startswith("tienda/")}

        written = [safe_write(workdir, path, content, ("tienda/",)) for path, content in files.items()]
        for path in written:
            console.print(f"  escrito: {path}")
        if notes:
            console.print(f"  [italic]{notes}[/]")
    return {
        "iteration": iteration,
        "generated_files": sorted(set(state.get("generated_files", [])) | set(written)),
        "feedback": "",
        "history": [event("programador", t0, "ok", notes or f"{len(written)} archivos", iteration=iteration)],
    }
