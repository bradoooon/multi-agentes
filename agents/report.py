"""Cálculo de métricas de evaluación de cada ejecución y bitácora histórica (runs/historial.csv)."""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path


def _finding_keys(path: Path) -> set[tuple]:
    data = json.loads(path.read_text())
    return {(f["rule"], f["file"]) for f in data["findings"]}


def build_report(state: dict, run_dir: Path, seconds: float, llm_calls: int) -> dict:
    history = state.get("history", [])
    work = [h for h in history if h["agent"] != "orquestador"]
    manual = [h for h in work if h.get("manual")]
    per_agent: dict[str, float] = defaultdict(float)
    for h in work:
        per_agent[h["agent"]] += h["seconds"]

    # Vulnerabilidades: identificadas en cualquier iteración vs. las que siguen en la última
    reports = sorted((Path(state["workdir"]) / "reports").glob("security_iter*.json"))
    identified = set().union(*(_finding_keys(p) for p in reports)) if reports else set()
    remaining = _finding_keys(reports[-1]) if reports else set()
    defects = sum(f["count"] for f in state.get("findings_log", []) if f["type"] == "defecto")

    tests = state.get("test_report", {})
    monitor = state.get("monitor_report", {})
    metrics = {
        "run_id": state["run_id"],
        "estado": state.get("status"),
        "duracion_total_s": round(seconds, 1),
        "iteraciones": state.get("iteration", 0),
        "tareas_totales": len(work),
        "tareas_automaticas": len(work) - len(manual),
        "automatizacion_pct": round((len(work) - len(manual)) / len(work) * 100, 1) if work else 0,
        "intervenciones_humanas": len(manual),
        "defectos_detectados_antes_integracion": defects,
        "vulnerabilidades_identificadas": len(identified),
        "vulnerabilidades_corregidas": len(identified - remaining),
        "vulnerabilidades_pendientes": len(remaining),
        "pruebas_aprobadas": tests.get("passed", 0),
        "pruebas_totales": tests.get("tests_total", 0),
        "cobertura_pct": tests.get("coverage", 0),
        "tiempo_promedio_por_tarea_s": round(sum(h["seconds"] for h in work) / len(work), 2) if work else 0,
        "monitor_estado": monitor.get("status"),
        "monitor_p95_ms": monitor.get("metrics", {}).get("p95_ms"),
        "llamadas_llm": llm_calls,
    }
    (run_dir / "report.json").write_text(json.dumps(
        {"metricas": metrics, "tiempo_por_agente_s": per_agent, "bitacora": history},
        ensure_ascii=False, indent=2))

    md = [f"# Reporte de ejecución {state['run_id']}\n", f"Estado final: **{metrics['estado']}**\n",
          "## Métricas\n", "| Métrica | Valor |", "|---|---|"]
    md += [f"| {k.replace('_', ' ')} | {v} |" for k, v in metrics.items()]
    md += ["\n## Tiempo por agente (s)\n", "| Agente | Segundos |", "|---|---|"]
    md += [f"| {a} | {round(s, 2)} |" for a, s in per_agent.items()]
    md += ["\n## Bitácora\n", "| Hora | Agente | Resultado | Detalle |", "|---|---|---|---|"]
    md += [f"| {h['timestamp'][11:]} | {h['agent']} | {h['status']} | {h['detail'][:90]} |" for h in history]
    (run_dir / "REPORTE.md").write_text("\n".join(md), encoding="utf-8")

    hist = run_dir.parent / "historial.csv"
    new = not hist.exists()
    with hist.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(metrics))
        if new:
            writer.writeheader()
        writer.writerow(metrics)
    return metrics
