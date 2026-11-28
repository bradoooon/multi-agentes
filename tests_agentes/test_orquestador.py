"""Pruebas unitarias de la política del Orquestador (quality gates y compuertas humanas)."""
from agents.orchestrator import END, decide

BASE = {"user_stories": [1], "design": {"x": 1}, "approvals": {"design": {"aprobado": True}}}


def test_empieza_por_el_analista():
    assert decide({})[0] == "analyst"


def test_pide_aprobacion_del_diseno():
    assert decide({"user_stories": [1], "design": {"x": 1}, "approvals": {}})[0] == "human_design"


def test_diseno_rechazado_termina():
    s = {**BASE, "approvals": {"design": {"aprobado": False}}}
    assert decide(s)[0] == END and decide(s)[2] == "rechazado"


def test_pruebas_fallidas_regresan_al_programador():
    s = {**BASE, "iteration": 1, "test_report": {"iteration": 1, "gate_ok": False}}
    assert decide(s)[0] == "developer"


def test_vulnerabilidad_bloqueante_regresa_al_programador():
    s = {**BASE, "iteration": 2, "test_report": {"iteration": 2, "gate_ok": True},
         "security_report": {"iteration": 2, "gate_ok": False}}
    assert decide(s)[0] == "developer"


def test_limite_de_iteraciones_bloquea():
    s = {**BASE, "iteration": 4, "test_report": {"iteration": 4, "gate_ok": False}}
    assert decide(s)[2] == "bloqueado"


def test_liberacion_requiere_humano():
    s = {**BASE, "iteration": 1, "test_report": {"iteration": 1, "gate_ok": True},
         "security_report": {"iteration": 1, "gate_ok": True}}
    assert decide(s)[0] == "human_release"
