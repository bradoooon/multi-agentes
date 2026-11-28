"""Agente Monitor: verifica salud, tasa de errores y latencia, y genera alertas.

Fuentes, en orden de preferencia:
1. PROMETHEUS_URL  → consulta PromQL y alertas activas (despliegue con docker-compose).
2. APP_URL         → sondeo HTTP directo a /health y /metrics.
3. Monitoreo sintético local → levanta la app en un subproceso y le envía tráfico de prueba.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.parse
import urllib.request

from agents import prompts
from agents.config import settings
from agents.llm import get_llm
from agents.nodes.common import banner, console, event

THRESHOLDS = {"error_rate_pct": 1.0, "p95_ms": 300.0}

SYNTHETIC = r"""
import json, os, time, statistics
os.environ.setdefault("TIENDA_ADMIN_TOKEN", "monitor")
from fastapi.testclient import TestClient
import tienda.main as main
c = TestClient(main.app)
lat, errors, total = [], 0, 0
plan = [("get", "/health", None), ("get", "/products", None), ("get", "/products/1", None),
        ("post", "/cart/m1/items", {"product_id": 4, "quantity": 1}), ("get", "/cart/m1", None)]
for i in range(20):
    for method, path, body in plan:
        t = time.perf_counter()
        r = getattr(c, method)(path, json=body) if body else getattr(c, method)(path)
        lat.append((time.perf_counter() - t) * 1000)
        total += 1
        errors += r.status_code >= 500
lat.sort()
print(json.dumps({"requests": total, "errors": errors,
                  "p95_ms": round(lat[int(len(lat) * 0.95) - 1], 2),
                  "avg_ms": round(statistics.mean(lat), 2),
                  "health": c.get("/health").json().get("status")}))
"""


def _get(url: str) -> str:
    with urllib.request.urlopen(url, timeout=5) as r:  # nosec B310 - URL configurada por el equipo
        return r.read().decode()


def from_prometheus() -> dict:
    base = settings.prometheus_url.rstrip("/")

    def q(expr: str) -> float:
        data = json.loads(_get(f"{base}/api/v1/query?query={urllib.parse.quote(expr)}"))
        result = data["data"]["result"]
        return float(result[0]["value"][1]) if result else 0.0

    total = q("sum(rate(tienda_http_requests_total[5m]))")
    errors = q('sum(rate(tienda_http_requests_total{status=~"5.."}[5m]))')
    p95 = q("histogram_quantile(0.95, sum(rate(tienda_http_request_seconds_bucket[5m])) by (le))") * 1000
    alerts = json.loads(_get(f"{base}/api/v1/alerts"))["data"]["alerts"]
    return {"source": "prometheus", "rps": round(total, 3),
            "error_rate_pct": round(errors / total * 100, 2) if total else 0.0,
            "p95_ms": round(p95, 1), "health": "ok" if q("up{job='tienda'}") == 1 else "down",
            "prometheus_alerts": [a["labels"].get("alertname") for a in alerts if a.get("state") == "firing"]}


def from_url() -> dict:
    t = time.perf_counter()
    health = json.loads(_get(settings.app_url.rstrip("/") + "/health")).get("status")
    latency = (time.perf_counter() - t) * 1000
    return {"source": "http", "health": health, "p95_ms": round(latency, 1), "error_rate_pct": 0.0}


def synthetic(workdir: str) -> dict:
    proc = subprocess.run([sys.executable, "-c", SYNTHETIC], cwd=workdir, capture_output=True, text=True,
                          timeout=120)
    if proc.returncode != 0:
        return {"source": "sintetico", "health": "down", "error": proc.stderr[-500:],
                "error_rate_pct": 100.0, "p95_ms": 0.0}
    data = json.loads(proc.stdout.strip().splitlines()[-1])
    data["error_rate_pct"] = round(data["errors"] / data["requests"] * 100, 2)
    data["source"] = "sintetico"
    return data


def monitor_node(state: dict) -> dict:
    t0 = time.perf_counter()
    with banner("Agente Monitor", "📈"):
        try:
            if settings.prometheus_url:
                metrics = from_prometheus()
            elif settings.app_url:
                metrics = from_url()
            else:
                metrics = synthetic(state["workdir"])
        except Exception as exc:  # el monitor nunca debe tumbar el flujo
            metrics = {"source": "error", "health": "desconocido", "error": str(exc),
                       "error_rate_pct": 0.0, "p95_ms": 0.0}

        alerts = list(metrics.get("prometheus_alerts", []))
        if metrics.get("health") not in ("ok",):
            alerts.append("AplicacionCaida")
        if metrics.get("error_rate_pct", 0) > THRESHOLDS["error_rate_pct"]:
            alerts.append("TasaDeErroresAlta")
        if metrics.get("p95_ms", 0) > THRESHOLDS["p95_ms"]:
            alerts.append("LatenciaAlta")

        diagnosis = {}
        if not settings.is_mock:
            diagnosis = get_llm().complete_json(prompts.MONITOR, json.dumps(
                {"metricas": metrics, "alertas": alerts}, ensure_ascii=False))
        status = "saludable" if not alerts else "degradado"
        console.print(f"  fuente: {metrics['source']} · salud: {metrics.get('health')} · "
                      f"errores: {metrics.get('error_rate_pct')} % · p95: {metrics.get('p95_ms')} ms")
        console.print(f"  estado: [{'green' if not alerts else 'red'}]{status}[/] {alerts or ''}")

    report = {"metrics": metrics, "alerts": alerts, "status": status, "thresholds": THRESHOLDS,
              "diagnosis": diagnosis}
    return {"monitor_report": report,
            "history": [event("monitor", t0, "ok" if not alerts else "alerta",
                              f"estado {status}, p95 {metrics.get('p95_ms')} ms")]}
