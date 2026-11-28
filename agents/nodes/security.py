"""Agente Security: SAST (reglas propias + Bandit + Semgrep) y SCA (pip-audit)."""
from __future__ import annotations

import json
import time
from pathlib import Path

from agents import prompts
from agents.config import settings
from agents.llm import get_llm
from agents.nodes.common import banner, console, event
from agents.tools import runners, security_rules


def security_node(state: dict) -> dict:
    t0 = time.perf_counter()
    workdir = state["workdir"]
    with banner("Agente Security", "🛡️"):
        results = [
            security_rules.scan(workdir),
            runners.run_bandit(workdir),
            runners.run_semgrep(workdir),
            runners.run_pip_audit(workdir),
        ]
        findings = [f for r in results for f in r["findings"]]
        order = ["CRITICAL", "HIGH", "MEDIUM", "LOW"]
        findings = sorted(findings, key=lambda f: order.index(f["severity"]) if f["severity"] in order else 4)
        blocking = [f for f in findings if f["severity"] in settings.blocking_severities]

        for r in results:
            console.print(f"  {r['tool']}: {r['status']} ({len(r['findings'])} hallazgos)")
        for f in findings:
            console.print(f"   [{'red' if f in blocking else 'yellow'}]{f['severity']}[/] {f['rule']} "
                          f"{f['file']}:{f['line']} — {f['message']}")

        advice = ""
        if findings and not settings.is_mock:
            answer = get_llm().complete_json(prompts.SECURITY, json.dumps(findings, ensure_ascii=False))
            advice = json.dumps(answer, ensure_ascii=False, indent=2)

        report = {
            "iteration": state.get("iteration", 1),
            "tools": {r["tool"]: r["status"] for r in results},
            "findings": findings,
            "blocking": len(blocking),
            "by_severity": {s: sum(f["severity"] == s for f in findings) for s in ("CRITICAL", "HIGH", "MEDIUM", "LOW")},
            "gate_ok": not blocking,
            "advice": advice,
        }
        (Path(workdir) / "reports").mkdir(exist_ok=True)
        (Path(workdir) / "reports" / f"security_iter{state.get('iteration', 1)}.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2))

    feedback = ""
    if findings:
        feedback = "Corrige estos hallazgos de seguridad:\n" + "\n".join(
            f"- [{f['severity']}] {f['rule']} en {f['file']}:{f['line']}: {f['message']}" for f in findings)
        if advice:
            feedback += f"\nRecomendaciones:\n{advice}"
    # Solo se regresa al Programador si hay hallazgos bloqueantes; los demás quedan registrados.
    return {
        "security_report": report,
        "feedback": feedback if blocking else "",
        "findings_log": [{"type": "vulnerabilidad", "iteration": state.get("iteration", 1),
                          "count": len(findings), "blocking": len(blocking)}],
        "history": [event("security", t0, "ok" if report["gate_ok"] else "falla",
                          f"{len(findings)} hallazgos ({len(blocking)} bloqueantes)",
                          iteration=state.get("iteration", 1))],
    }
