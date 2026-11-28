"""Agente Diseñador: historias → componentes, endpoints, UML (Mermaid) y modelo de amenazas."""
from __future__ import annotations

import json
import time
from pathlib import Path

from agents import mock_data, prompts
from agents.config import settings
from agents.llm import get_llm
from agents.nodes.common import banner, console, event


def designer_node(state: dict) -> dict:
    t0 = time.perf_counter()
    with banner("Agente Diseñador", "📐"):
        if settings.is_mock:
            design = mock_data.DESIGN
        else:
            design = get_llm().complete_json(
                prompts.DESIGNER,
                "Historias de usuario:\n" + json.dumps(state["user_stories"], ensure_ascii=False),
            )
        md = ["# Diseño técnico\n", "## Componentes\n"]
        md += [f"- **{c['nombre']}**: {c['responsabilidad']}" for c in design.get("componentes", [])]
        md += ["\n## Endpoints\n", "| Método | Ruta | Descripción |", "|---|---|---|"]
        md += [f"| {e['metodo']} | `{e['ruta']}` | {e['descripcion']} |" for e in design.get("endpoints", [])]
        md += ["\n## Diagrama de clases\n", "```mermaid", design.get("diagrama_clases", ""), "```"]
        md += ["\n## Diagrama de secuencia\n", "```mermaid", design.get("diagrama_secuencia", ""), "```"]
        md += ["\n## Decisiones\n"] + [f"- {d}" for d in design.get("decisiones", [])]
        md += ["\n## Modelo de amenazas (STRIDE)\n", "| Amenaza | Mitigación |", "|---|---|"]
        md += [f"| {a['amenaza']} | {a['mitigacion']} |" for a in design.get("amenazas", [])]
        out = Path(state["workdir"]) / "docs" / "diseno.md"
        out.write_text("\n".join(md), encoding="utf-8")
        console.print(f"  {len(design.get('endpoints', []))} endpoints, "
                      f"{len(design.get('amenazas', []))} amenazas modeladas → docs/diseno.md")
    return {"design": design, "history": [event("disenador", t0, "ok", "Diseño y modelo de amenazas generados")]}
