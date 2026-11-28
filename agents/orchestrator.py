"""Agente Orquestador (supervisor).

Todos los agentes regresan aquí al terminar. El Orquestador lee el estado
compartido y decide, con reglas deterministas y auditables, quién trabaja
después. Se eligió una política determinista (no un LLM) para que las
decisiones de calidad y seguridad sean reproducibles y explicables.
"""
from __future__ import annotations

import time

from langchain_core.runnables import RunnableConfig
from langgraph.types import interrupt

from agents.config import settings
from agents.nodes.common import console, event

END = "__end__"


def decide(state: dict) -> tuple[str, str, str]:
    """Devuelve (siguiente_paso, motivo, estado_global)."""
    it = state.get("iteration", 0)
    approvals = state.get("approvals", {})
    tests = state.get("test_report") or {}
    sec = state.get("security_report") or {}

    if not state.get("user_stories"):
        return "analyst", "No hay historias de usuario", "en_progreso"
    if not state.get("design"):
        return "designer", "Falta el diseño técnico", "en_progreso"
    if "design" not in approvals:
        return "human_design", "El diseño requiere aprobación humana", "en_progreso"
    if not approvals["design"]["aprobado"]:
        return END, "Diseño rechazado por el Product Owner", "rechazado"
    if it == 0:
        return "developer", "Diseño aprobado: inicia la implementación", "en_progreso"
    if tests.get("iteration") != it:
        return "tester", f"Probar la iteración {it}", "en_progreso"
    if not tests.get("gate_ok"):
        if it >= settings.max_iterations:
            return END, "Se agotaron las iteraciones con pruebas fallidas", "bloqueado"
        return "developer", "Quality gate de pruebas no superado → regresa al Programador", "en_progreso"
    if sec.get("iteration") != it:
        return "security", f"Analizar seguridad de la iteración {it}", "en_progreso"
    if not sec.get("gate_ok"):
        if it >= settings.max_iterations:
            return END, "Se agotaron las iteraciones con vulnerabilidades bloqueantes", "bloqueado"
        return "developer", "Security gate no superado → regresa al Programador", "en_progreso"
    if "release" not in approvals:
        return "human_release", "La liberación requiere aprobación humana", "en_progreso"
    if not approvals["release"]["aprobado"]:
        return END, "Liberación rechazada", "rechazado"
    if not state.get("devops_report"):
        return "devops", "Construir pipeline, imagen y despliegue", "en_progreso"
    if not state.get("monitor_report"):
        return "monitor", "Verificar el sistema desplegado", "en_progreso"
    return END, "Flujo completado", "completado"


def orchestrator_node(state: dict) -> dict:
    t0 = time.perf_counter()
    step, reason, status = decide(state)
    console.print(f"[bold cyan]🧭 Orquestador:[/] {reason} → [bold]{step if step != END else 'FIN'}[/]")
    return {"next_step": step, "status": status,
            "history": [event("orquestador", t0, "decision", reason, next=step)]}


def route(state: dict) -> str:
    return state["next_step"]


def _gate(kind: str, question: str, summary_fn):
    def node(state: dict, config: RunnableConfig) -> dict:
        t0 = time.perf_counter()
        auto = config.get("configurable", {}).get("auto_approve", False)
        if auto:
            decision = {"aprobado": True, "comentario": "aprobación automática (modo CI)", "auto": True}
        else:
            # Pausa el grafo; la CLI o el revisor responde y se reanuda con Command(resume=...)
            decision = interrupt({"gate": kind, "pregunta": question, "resumen": summary_fn(state)})
            decision = {"auto": False, **decision}
        approvals = {**state.get("approvals", {}), kind: decision}
        verdict = "aprobado" if decision["aprobado"] else "rechazado"
        return {"approvals": approvals,
                "history": [event(f"humano:{kind}", t0, verdict, decision.get("comentario", ""),
                                  manual=not decision.get("auto", False))]}
    return node


human_design_node = _gate(
    "design", "¿Apruebas las historias y el diseño?",
    lambda s: {"historias": [h["id"] + " " + h["titulo"] for h in s.get("user_stories", [])],
               "endpoints": [e["metodo"] + " " + e["ruta"] for e in s.get("design", {}).get("endpoints", [])]},
)
human_release_node = _gate(
    "release", "¿Autorizas construir y desplegar esta versión?",
    lambda s: {"pruebas": s.get("test_report", {}).get("summary"),
               "cobertura": s.get("test_report", {}).get("coverage"),
               "seguridad": s.get("security_report", {}).get("by_severity"),
               "iteraciones": s.get("iteration")},
)
