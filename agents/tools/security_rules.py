"""Reglas SAST propias (ligeras) que siempre se ejecutan, aunque no haya Bandit/Semgrep.

Sirven como respaldo y como ejemplo didáctico de cómo funciona un analizador estático.
"""
from __future__ import annotations

import re
from pathlib import Path

RULES = [
    ("SEC001", "HIGH", r"""(?i)(secret|token|password|passwd|api_key)\s*=\s*["'][^"']{6,}["']""",
     "Secreto escrito directamente en el código (CWE-798). Usa variables de entorno."),
    ("SEC002", "HIGH", r"\b(eval|exec)\s*\(", "Uso de eval/exec: posible inyección de código (CWE-95)."),
    ("SEC003", "MEDIUM", r"hashlib\.(md5|sha1)\s*\(", "Hash débil MD5/SHA1 (CWE-327). Usa SHA-256 o HMAC."),
    ("SEC004", "HIGH", r"shell\s*=\s*True", "subprocess con shell=True: inyección de comandos (CWE-78)."),
    ("SEC005", "HIGH", r"""(execute|executemany)\(\s*f["']""", "SQL construido con f-string: inyección SQL (CWE-89)."),
    ("SEC006", "MEDIUM", r"pickle\.loads?\(", "Deserialización insegura con pickle (CWE-502)."),
    ("SEC007", "MEDIUM", r"verify\s*=\s*False", "Verificación TLS deshabilitada (CWE-295)."),
    ("SEC008", "LOW", r"debug\s*=\s*True", "Modo debug activo en código de producción."),
    ("SEC009", "MEDIUM", r"(?i)\w*(token|api_key|password)\w*\s*==|==\s*\w*(token|api_key|password)",
     "Comparación de secretos con == (ataque de tiempo, CWE-208). Usa hmac.compare_digest."),
]


def scan(workdir: str | Path, folder: str = "tienda") -> dict:
    findings = []
    root = Path(workdir)
    for path in sorted((root / folder).rglob("*.py")):
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if line.strip().startswith("#"):
                continue
            for rule_id, severity, pattern, message in RULES:
                if re.search(pattern, line):
                    findings.append({
                        "tool": "reglas-propias", "rule": rule_id, "severity": severity,
                        "file": path.relative_to(root).as_posix(), "line": lineno, "message": message,
                    })
    return {"tool": "reglas-propias", "status": "ejecutada", "findings": findings}
