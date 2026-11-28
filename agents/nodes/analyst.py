"""Agente Analista: requerimiento → historias de usuario (+ issues opcionales en GitHub)."""
from __future__ import annotations

import json
import time
from pathlib import Path

from agents import mock_data, prompts
from agents.config import settings
from agents.llm import get_llm
from agents.nodes.common import banner, console, event
from agents.tools import github


def analyst_node(state: dict) -> dict:
    t0 = time.perf_counter()
    with banner("Agente Analista", "📋"):
        if settings.is_mock:
            stories = mock_data.USER_STORIES
        else:
            stories = get_llm().complete_json(prompts.ANALYST, state["requirement"])
            if isinstance(stories, dict):
                stories = stories.get("historias") or stories.get("user_stories") or [stories]

        out = Path(state["workdir"]) / "docs" / "historias_usuario.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        lines = ["# Historias de usuario\n", f"> Requerimiento: {state['requirement']}\n"]
        for s in stories:
            lines.append(f"## {s['id']} — {s['titulo']} ({s['prioridad']}, {s['puntos']} pts)\n")
            lines.append(f"**Como** {s['como']}, **quiero** {s['quiero']}, **para** {s['para']}.\n")
            lines += [f"- {c}" for c in s["criterios"]] + [""]
            try:
                url = github.create_issue(f"{s['id']}: {s['titulo']}",
                                          "\n".join(f"- [ ] {c}" for c in s["criterios"]),
                                          ["historia-de-usuario", f"prioridad:{s['prioridad'].lower()}"])
            except Exception as exc:  # GitHub es opcional: un fallo no detiene el flujo
                url = None
                console.print(f"  [yellow]no se pudo crear el issue: {exc}[/]")
            if url:
                console.print(f"  issue creado: {url}")
        out.write_text("\n".join(lines), encoding="utf-8")
        (out.parent / "historias_usuario.json").write_text(json.dumps(stories, ensure_ascii=False, indent=2))
        for s in stories:
            console.print(f"  [bold]{s['id']}[/] {s['titulo']}")
    return {
        "user_stories": stories,
        "history": [event("analista", t0, "ok", f"{len(stories)} historias de usuario generadas")],
    }
