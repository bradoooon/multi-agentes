"""Calcula métricas DORA a partir de las ejecuciones del pipeline en GitHub Actions.

Uso:
    export GITHUB_TOKEN=ghp_...            # token con permiso de lectura de Actions
    python scripts/metricas_dora.py usuario/devsecops-agentes [--dias 30]

Métricas:
- Frecuencia de despliegue: ejecuciones exitosas del pipeline en main por semana.
- Lead time de cambios: tiempo desde el commit hasta que el pipeline en main termina con éxito.
- Tasa de fallo de cambios: % de ejecuciones en main que fallaron.
- MTTR: tiempo promedio desde una ejecución fallida hasta la siguiente exitosa.
- Confiabilidad del pipeline: % de ejecuciones exitosas (todas las ramas).
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import urllib.request
from datetime import datetime, timedelta, timezone

WORKFLOW = "ci-devsecops.yml"


def _get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as r:  # nosec B310 - API de GitHub
        return json.loads(r.read())


def _ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("repo")
    parser.add_argument("--dias", type=int, default=30)
    args = parser.parse_args()
    since = datetime.now(timezone.utc) - timedelta(days=args.dias)

    runs, page = [], 1
    while True:
        data = _get(f"https://api.github.com/repos/{args.repo}/actions/workflows/{WORKFLOW}/runs"
                    f"?per_page=100&page={page}&created=>={since.date()}")
        runs += [r for r in data["workflow_runs"] if r["status"] == "completed"]
        if len(data["workflow_runs"]) < 100:
            break
        page += 1

    main_runs = sorted((r for r in runs if r["head_branch"] == "main" and r["event"] == "push"),
                       key=lambda r: r["created_at"])
    ok = [r for r in main_runs if r["conclusion"] == "success"]
    failed = [r for r in main_runs if r["conclusion"] == "failure"]

    lead = [(_ts(r["updated_at"]) - _ts(r["head_commit"]["timestamp"])).total_seconds() / 3600 for r in ok]
    restore, pending = [], None
    for r in main_runs:
        if r["conclusion"] == "failure" and pending is None:
            pending = _ts(r["updated_at"])
        elif r["conclusion"] == "success" and pending is not None:
            restore.append((_ts(r["updated_at"]) - pending).total_seconds() / 3600)
            pending = None

    weeks = max(args.dias / 7, 1)
    result = {
        "periodo_dias": args.dias,
        "frecuencia_despliegue_por_semana": round(len(ok) / weeks, 2),
        "lead_time_promedio_h": round(statistics.mean(lead), 2) if lead else None,
        "tasa_fallo_cambios_pct": round(len(failed) / len(main_runs) * 100, 1) if main_runs else None,
        "mttr_promedio_h": round(statistics.mean(restore), 2) if restore else None,
        "confiabilidad_pipeline_pct": round(sum(r["conclusion"] == "success" for r in runs) / len(runs) * 100, 1)
        if runs else None,
        "ejecuciones_analizadas": len(runs),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
