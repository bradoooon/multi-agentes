"""Ejecución de herramientas externas (pytest, Bandit, Semgrep, pip-audit, Docker, Trivy).

Cada función devuelve un diccionario normalizado. Si la herramienta no está
instalada se marca como "omitida" en lugar de fallar, para que el prototipo
funcione en cualquier equipo y en GitHub Actions.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path


def _run(cmd: list[str], cwd: str | Path, timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)


def available(tool: str) -> bool:
    return shutil.which(tool) is not None


# --------------------------------------------------------------------- pruebas
def run_pytest(workdir: str | Path) -> dict:
    cov_file = Path(workdir) / "coverage.json"
    cov_file.unlink(missing_ok=True)
    proc = _run(
        [sys.executable, "-m", "pytest", "-q", "--tb=short", "--cov", "--cov-report=json",
         "-p", "no:cacheprovider"],
        cwd=workdir,
    )
    summary = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
    m_pass = re.search(r"(\d+) passed", summary)
    m_fail = re.search(r"(\d+) (failed|error)", summary)
    passed = int(m_pass.group(1)) if m_pass else 0
    failed = int(m_fail.group(1)) if m_fail else (0 if proc.returncode == 0 else 1)
    coverage = 0.0
    if cov_file.exists():
        coverage = json.loads(cov_file.read_text())["totals"]["percent_covered"]
    return {
        "ok": proc.returncode == 0,
        "passed": passed,
        "failed": failed,
        "coverage": round(coverage, 1),
        "summary": summary,
        "output": (proc.stdout + proc.stderr)[-4000:],
    }


# ------------------------------------------------------------------ seguridad
def run_bandit(workdir: str | Path) -> dict:
    if not available("bandit"):
        return {"tool": "bandit", "status": "omitida", "findings": []}
    proc = _run(["bandit", "-r", "tienda", "-f", "json", "-q"], cwd=workdir)
    data = json.loads(proc.stdout or "{}")
    findings = [
        {
            "tool": "bandit",
            "rule": r["test_id"],
            "severity": r["issue_severity"].upper(),
            "file": r["filename"],
            "line": r["line_number"],
            "message": r["issue_text"],
        }
        for r in data.get("results", [])
    ]
    return {"tool": "bandit", "status": "ejecutada", "findings": findings}


def run_semgrep(workdir: str | Path) -> dict:
    if not available("semgrep"):
        return {"tool": "semgrep", "status": "omitida", "findings": []}
    proc = _run(
        ["semgrep", "scan", "--config", "p/python", "--config", "p/secrets", "--json", "--quiet", "tienda"],
        cwd=workdir,
    )
    try:
        data = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError:
        return {"tool": "semgrep", "status": "error", "findings": [], "detail": proc.stderr[-500:]}
    sev_map = {"ERROR": "HIGH", "WARNING": "MEDIUM", "INFO": "LOW"}
    findings = [
        {
            "tool": "semgrep",
            "rule": r["check_id"].split(".")[-1],
            "severity": sev_map.get(r["extra"].get("severity", "INFO"), "LOW"),
            "file": r["path"],
            "line": r["start"]["line"],
            "message": r["extra"].get("message", "")[:200],
        }
        for r in data.get("results", [])
    ]
    return {"tool": "semgrep", "status": "ejecutada", "findings": findings}


def run_pip_audit(workdir: str | Path) -> dict:
    """Análisis de dependencias (SCA) contra la base de datos OSV."""
    if not available("pip-audit"):
        return {"tool": "pip-audit", "status": "omitida", "findings": []}
    proc = _run(["pip-audit", "-r", "requirements.txt", "-f", "json", "--progress-spinner", "off"],
                cwd=workdir, timeout=300)
    try:
        data = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError:
        return {"tool": "pip-audit", "status": "error", "findings": [], "detail": proc.stderr[-300:]}
    findings = []
    for dep in data.get("dependencies", []):
        for vuln in dep.get("vulns", []):
            findings.append({
                "tool": "pip-audit",
                "rule": vuln["id"],
                "severity": "HIGH",
                "file": "requirements.txt",
                "line": 0,
                "message": f"{dep['name']}=={dep['version']} vulnerable; corregido en {vuln.get('fix_versions')}",
            })
    return {"tool": "pip-audit", "status": "ejecutada", "findings": findings}


# --------------------------------------------------------------- contenedores
def docker_build(workdir: str | Path, tag: str) -> dict:
    if not available("docker"):
        return {"status": "omitida", "detail": "Docker no está instalado"}
    if _run(["docker", "info"], cwd=workdir, timeout=30).returncode != 0:
        return {"status": "omitida", "detail": "El servicio de Docker no está en ejecución"}
    proc = _run(["docker", "build", "-t", tag, "."], cwd=workdir, timeout=900)
    return {"status": "ok" if proc.returncode == 0 else "error", "detail": proc.stderr[-800:]}


def trivy_image(tag: str, workdir: str | Path) -> dict:
    if not available("trivy"):
        return {"tool": "trivy", "status": "omitida", "findings": []}
    proc = _run(["trivy", "image", "--quiet", "--format", "json", "--severity", "HIGH,CRITICAL", tag],
                cwd=workdir, timeout=900)
    data = json.loads(proc.stdout or "{}")
    findings = []
    for res in data.get("Results", []) or []:
        for v in res.get("Vulnerabilities", []) or []:
            findings.append({
                "tool": "trivy", "rule": v["VulnerabilityID"], "severity": v["Severity"],
                "file": res.get("Target", ""), "line": 0,
                "message": f"{v['PkgName']} {v.get('InstalledVersion')} → {v.get('FixedVersion')}",
            })
    return {"tool": "trivy", "status": "ejecutada", "findings": findings}
