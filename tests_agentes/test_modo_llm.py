"""Recorre todo el grafo simulando un LLM real (sin red) para validar el camino 'no mock'."""
import json
import shutil

import pytest

from agents import mock_data
from agents.config import settings
from agents.llm import LLMClient, extract_json


def fake_complete(self, system, user):
    self.calls += 1
    if "Analista" in system:
        return "```json\n" + json.dumps(mock_data.USER_STORIES) + "\n```"
    if "Diseñador" in system:
        return json.dumps(mock_data.DESIGN)
    if "Programador" in system:
        files = mock_data.developer_files(3)
        main_py = (settings.target_project / "tienda" / "main.py").read_text()
        files["tienda/main.py"] = main_py + mock_data.ROUTER_REGISTRATION
        return json.dumps({"files": files, "notas": "versión segura"})
    if "Tester" in system:
        return json.dumps({"files": mock_data.TESTS})
    if "Monitor" in system:
        return '{"diagnostico": "ok", "acciones": []}'
    return "Resumen del PR"


@pytest.fixture()
def llm_simulado(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(settings, "runs_dir", tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-prueba")
    monkeypatch.setattr(LLMClient, "complete", fake_complete)
    import agents.llm as llm
    monkeypatch.setattr(llm, "_llm", None)
    yield
    shutil.rmtree(tmp_path, ignore_errors=True)


def test_flujo_completo_con_llm(llm_simulado):
    from agents.main import run
    final = run("Cupones de descuento", auto_approve=True)
    assert final["status"] == "completado"
    assert final["iteration"] == 1          # el código "seguro" pasa a la primera
    assert final["security_report"]["gate_ok"]


def test_extract_json_tolera_texto_extra():
    assert extract_json('Claro, aquí está:\n```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('[1, 2]') == [1, 2]
    assert extract_json('```json\n{"code": "```py\\nx=1\\n```"}\n```') == {"code": "```py\nx=1\n```"}
    assert extract_json('{"code": "linea1\nlinea2"}') == {"code": "linea1\nlinea2"}


def test_extract_json_repara_saltos_de_linea_literales():
    # Simula lo que Gemini devuelve: JSON con saltos de línea literales dentro de strings
    raw = '{"files": {"app.py": "import os\nprint(1)\n"}, "notas": "ok"}'
    result = extract_json(raw)
    assert result["files"]["app.py"] == "import os\nprint(1)\n"
    assert result["notas"] == "ok"


def test_complete_json_reintenta_si_falla_el_primer_intento(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-prueba")
    client = LLMClient()
    respuestas = iter(["no es json", '{"ok": true}'])
    monkeypatch.setattr(client, "complete", lambda system, user: next(respuestas))
    assert client.complete_json("sys", "usr") == {"ok": True}


def test_complete_json_activa_response_format(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-prueba")
    client = LLMClient()
    capturado = {}

    def fake_create(**kwargs):
        capturado.update(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{"ok": true}'))])

    monkeypatch.setattr(client._client.chat.completions, "create", fake_create)
    assert client.complete_json("sys", "usr") == {"ok": True}
    assert capturado["response_format"] == {"type": "json_object"}


def test_proveedor_gemini_configura_cliente_openai_compatible(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "llm_model", "")
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-prueba")
    client = LLMClient()
    assert client.model == "gemini-4-hydrogen"
    assert "generativelanguage.googleapis.com" in str(client._client.base_url)


def test_proveedor_gemini_sin_llave_falla(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        LLMClient()
