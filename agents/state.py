"""Estado compartido que viaja por el grafo (memoria común de los agentes)."""
from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class ProjectState(TypedDict, total=False):
    run_id: str
    workdir: str                      # copia del proyecto sobre la que trabajan los agentes
    requirement: str                  # requerimiento del Product Owner
    user_stories: list[dict]          # salida del Agente Analista
    design: dict                      # salida del Agente Diseñador
    generated_files: list[str]        # archivos creados/modificados por el Programador
    iteration: int                    # ciclos Programador → Tester/Security
    feedback: str                     # retroalimentación para el Programador
    test_report: dict                 # salida del Agente Tester
    security_report: dict             # salida del Agente Security
    devops_report: dict               # salida del Agente DevOps
    monitor_report: dict              # salida del Agente Monitor
    approvals: dict                   # decisiones humanas (diseño, liberación)
    next_step: str                    # decisión del Orquestador
    status: str                       # en_progreso | completado | bloqueado | rechazado
    history: Annotated[list[dict], operator.add]   # bitácora de eventos (se acumula)
    findings_log: Annotated[list[dict], operator.add]  # todos los hallazgos detectados
    meta: dict[str, Any]
