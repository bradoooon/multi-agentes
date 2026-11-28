"""Salidas deterministas para el modo demostración (LLM_PROVIDER=mock).

Escenario: "cupones de descuento". La primera versión del código tiene un error
de lógica y dos problemas de seguridad a propósito, para que en la demostración
se vea al Orquestador regresar el trabajo al Programador:

    iteración 1 → falla el Tester (descuento mal calculado)
    iteración 2 → pasa el Tester, falla Security (secreto en el código, MD5, ==)
    iteración 3 → pasan ambos y el flujo continúa a DevOps
"""

DEFAULT_REQUIREMENT = (
    "Como dueño de la tienda quiero crear cupones de descuento (porcentaje) para que los "
    "clientes los apliquen a su carrito antes de pagar. Solo un administrador puede crearlos."
)

USER_STORIES = [
    {
        "id": "HU-01",
        "titulo": "Crear cupón de descuento",
        "como": "administrador de la tienda",
        "quiero": "registrar un cupón con un código y un porcentaje de descuento",
        "para": "lanzar promociones",
        "criterios": [
            "Dado un token de administrador válido, cuando registro el cupón PROMO10 con 10 %, entonces se crea (201).",
            "Dado que no envío token o es inválido, cuando intento crear un cupón, entonces recibo 401.",
            "Dado un código con minúsculas o un porcentaje mayor a 50, entonces recibo 422.",
            "Dado un código ya existente, entonces recibo 409.",
        ],
        "prioridad": "Alta",
        "puntos": 3,
    },
    {
        "id": "HU-02",
        "titulo": "Aplicar cupón al carrito",
        "como": "cliente",
        "quiero": "aplicar un cupón válido a mi carrito",
        "para": "pagar un precio menor",
        "criterios": [
            "Dado un carrito de $360 y el cupón PROMO10, cuando lo aplico, entonces el descuento es $36 y el total $324.",
            "Dado un cupón inexistente, entonces recibo 404.",
            "Dado un carrito vacío, entonces recibo 400.",
        ],
        "prioridad": "Alta",
        "puntos": 2,
    },
    {
        "id": "HU-03",
        "titulo": "Proteger la administración de cupones",
        "como": "responsable de seguridad",
        "quiero": "que el token de administrador no esté en el código y se compare en tiempo constante",
        "para": "evitar fuga de credenciales y ataques de tiempo",
        "criterios": [
            "El token se lee de la variable de entorno TIENDA_ADMIN_TOKEN.",
            "El análisis SAST no reporta hallazgos de severidad alta.",
        ],
        "prioridad": "Alta",
        "puntos": 1,
    },
]

DESIGN = {
    "componentes": [
        {"nombre": "tienda.features.cupones (router)", "responsabilidad": "Endpoints de cupones"},
        {"nombre": "CouponIn (Pydantic)", "responsabilidad": "Validar código y porcentaje"},
        {"nombre": "Store", "responsabilidad": "Calcular subtotal del carrito"},
    ],
    "endpoints": [
        {"metodo": "POST", "ruta": "/coupons", "descripcion": "Crea un cupón (requiere X-Admin-Token)"},
        {"metodo": "POST", "ruta": "/cart/{cart_id}/apply-coupon/{code}", "descripcion": "Calcula el total con descuento"},
    ],
    "diagrama_clases": """classDiagram
    class CouponIn {
      +str code
      +int percent
    }
    class Store {
      +cart_total(cart_id) float
    }
    class CuponesRouter {
      +create_coupon(CouponIn, token)
      +apply_coupon(cart_id, code)
    }
    CuponesRouter --> CouponIn
    CuponesRouter --> Store""",
    "diagrama_secuencia": """sequenceDiagram
    actor Cliente
    participant API as FastAPI /cart
    participant Store
    Cliente->>API: POST /cart/c1/apply-coupon/PROMO10
    API->>Store: cart_total(c1)
    Store-->>API: 360.0
    API-->>Cliente: {subtotal: 360, descuento: 36, total: 324}""",
    "decisiones": [
        "Router independiente para no modificar la lógica existente del carrito.",
        "Validación de entradas con Pydantic (patrón ^[A-Z0-9]+$, porcentaje 1–50).",
        "Token de administrador desde variable de entorno y comparación con hmac.compare_digest.",
    ],
    "amenazas": [
        {"amenaza": "Spoofing: crear cupones sin ser administrador", "mitigacion": "Token en cabecera, 401 si falta"},
        {"amenaza": "Tampering: porcentajes abusivos", "mitigacion": "Límite de 50 % validado en el modelo"},
        {"amenaza": "Information disclosure: token en el repositorio", "mitigacion": "Variable de entorno y escaneo de secretos"},
    ],
}

_HEADER = '''"""Cupones de descuento (generado por el Agente Programador)."""
import hashlib
import hmac
import os

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(tags=["cupones"])
_coupons: dict[str, int] = {}
'''

_MODEL = '''

class CouponIn(BaseModel):
    code: str = Field(min_length=3, max_length=20, pattern=r"^[A-Z0-9]+$")
    percent: int = Field(gt=0, le=50)
'''

_INSECURE_AUTH = '''
_DEFAULT_TOKEN = "super-secreto-123"


def _admin_token() -> str:
    return os.getenv("TIENDA_ADMIN_TOKEN", _DEFAULT_TOKEN)
''' + _MODEL + '''

@router.post("/coupons", status_code=201)
def create_coupon(coupon: CouponIn, x_admin_token: str | None = Header(default=None)) -> dict:
    token_ok = x_admin_token == _admin_token()
    if not token_ok:
        raise HTTPException(status_code=401, detail="No autorizado")
    if coupon.code in _coupons:
        raise HTTPException(status_code=409, detail="El cupón ya existe")
    _coupons[coupon.code] = coupon.percent
    audit_id = hashlib.md5(coupon.code.encode()).hexdigest()
    return {"code": coupon.code, "percent": coupon.percent, "audit_id": audit_id}
'''

_SECURE_AUTH = '''

def _admin_token() -> str:
    return os.getenv("TIENDA_ADMIN_TOKEN", "")
''' + _MODEL + '''

@router.post("/coupons", status_code=201)
def create_coupon(coupon: CouponIn, x_admin_token: str | None = Header(default=None)) -> dict:
    expected = _admin_token()
    if not expected:
        raise HTTPException(status_code=503, detail="Administración de cupones no configurada")
    if x_admin_token is None or not hmac.compare_digest(x_admin_token, expected):
        raise HTTPException(status_code=401, detail="No autorizado")
    if coupon.code in _coupons:
        raise HTTPException(status_code=409, detail="El cupón ya existe")
    _coupons[coupon.code] = coupon.percent
    audit_id = hashlib.sha256(coupon.code.encode()).hexdigest()[:16]
    return {"code": coupon.code, "percent": coupon.percent, "audit_id": audit_id}
'''

_APPLY = '''

@router.post("/cart/{{cart_id}}/apply-coupon/{{code}}")
def apply_coupon(cart_id: str, code: str) -> dict:
    import tienda.main as main  # importación diferida para evitar ciclos

    percent = _coupons.get(code)
    if percent is None:
        raise HTTPException(status_code=404, detail="Cupón no encontrado")
    subtotal = main.store.cart_total(cart_id)
    if subtotal <= 0:
        raise HTTPException(status_code=400, detail="El carrito está vacío")
    descuento = round(subtotal * percent / {divisor}, 2)
    return {{"subtotal": subtotal, "descuento": descuento, "total": round(subtotal - descuento, 2)}}
'''


def developer_files(iteration: int) -> dict[str, str]:
    if iteration <= 1:
        code = _HEADER + _INSECURE_AUTH + _APPLY.format(divisor=10)       # error de lógica
    elif iteration == 2:
        code = _HEADER + _INSECURE_AUTH + _APPLY.format(divisor=100)      # lógica ok, inseguro
    else:
        code = _HEADER + _SECURE_AUTH + _APPLY.format(divisor=100)        # versión final
    return {"tienda/features/cupones.py": code}


DEVELOPER_NOTES = {
    1: "Primera versión de HU-01 y HU-02.",
    2: "Corrijo el cálculo del descuento (porcentaje / 100) según la falla reportada por el Tester.",
    3: "Atiendo a Security: token desde TIENDA_ADMIN_TOKEN sin valor por defecto, hmac.compare_digest y SHA-256.",
}

TESTS = {
    "tests/test_cupones.py": '''import pytest
from fastapi.testclient import TestClient

import tienda.main as main
from tienda.features import cupones
from tienda.store import Store

TOKEN = "token-de-prueba"
ADMIN = {"x-admin-token": TOKEN}


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("TIENDA_ADMIN_TOKEN", TOKEN)
    main.store = Store()
    cupones._coupons.clear()
    return TestClient(main.app)


def test_crear_cupon_valido(client):  # HU-01
    r = client.post("/coupons", json={"code": "PROMO10", "percent": 10}, headers=ADMIN)
    assert r.status_code == 201
    assert r.json()["code"] == "PROMO10"


def test_crear_cupon_sin_token(client):  # HU-01
    assert client.post("/coupons", json={"code": "PROMO10", "percent": 10}).status_code == 401


def test_crear_cupon_token_invalido(client):  # HU-01
    r = client.post("/coupons", json={"code": "PROMO10", "percent": 10}, headers={"x-admin-token": "x"})
    assert r.status_code == 401


@pytest.mark.parametrize("payload", [{"code": "promo", "percent": 10}, {"code": "PROMO", "percent": 80}])
def test_crear_cupon_datos_invalidos(client, payload):  # HU-01
    assert client.post("/coupons", json=payload, headers=ADMIN).status_code == 422


def test_crear_cupon_duplicado(client):  # HU-01
    client.post("/coupons", json={"code": "PROMO10", "percent": 10}, headers=ADMIN)
    r = client.post("/coupons", json={"code": "PROMO10", "percent": 15}, headers=ADMIN)
    assert r.status_code == 409


def test_aplicar_cupon(client):  # HU-02
    client.post("/coupons", json={"code": "PROMO10", "percent": 10}, headers=ADMIN)
    client.post("/cart/c1/items", json={"product_id": 1, "quantity": 2})
    r = client.post("/cart/c1/apply-coupon/PROMO10")
    assert r.status_code == 200
    assert r.json() == {"subtotal": 360.0, "descuento": 36.0, "total": 324.0}


def test_aplicar_cupon_inexistente(client):  # HU-02
    client.post("/cart/c1/items", json={"product_id": 1, "quantity": 1})
    assert client.post("/cart/c1/apply-coupon/NOEXISTE").status_code == 404


def test_aplicar_cupon_carrito_vacio(client):  # HU-02
    client.post("/coupons", json={"code": "PROMO10", "percent": 10}, headers=ADMIN)
    assert client.post("/cart/vacio/apply-coupon/PROMO10").status_code == 400
''',
}

ROUTER_REGISTRATION = (
    "\n\n# Registrado por el Agente Programador\n"
    "from tienda.features.cupones import router as cupones_router  # noqa: E402\n\n"
    "app.include_router(cupones_router)\n"
)
