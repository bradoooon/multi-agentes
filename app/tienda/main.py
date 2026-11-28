"""Tienda en línea (proyecto académico) — API REST con FastAPI.

Es el "proyecto objetivo" sobre el que trabajan los agentes: aquí agregan
funcionalidades, pruebas y configuraciones de despliegue.
"""
from __future__ import annotations

import time

from fastapi import FastAPI, HTTPException, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from tienda.models import CartItemIn, OrderOut, Product
from tienda.store import Store

app = FastAPI(title="Tienda en línea", version="1.0.0")
store = Store()

# --- Métricas para Prometheus (las consume el Agente Monitor) -------------
REQUESTS = Counter(
    "tienda_http_requests_total", "Peticiones HTTP", ["method", "path", "status"]
)
LATENCY = Histogram(
    "tienda_http_request_seconds", "Latencia de peticiones HTTP", ["method", "path"]
)
ORDERS = Counter("tienda_orders_total", "Pedidos confirmados")


@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    route = request.scope.get("route")
    path = getattr(route, "path", "desconocida")
    LATENCY.labels(request.method, path).observe(time.perf_counter() - start)
    REQUESTS.labels(request.method, path, str(response.status_code)).inc()
    # Cabeceras de seguridad básicas (las revisa OWASP ZAP)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    # response.headers["Content-Security-Policy"] = "default-src 'self'"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/products", response_model=list[Product])
def list_products() -> list[Product]:
    return store.list_products()


@app.get("/products/{product_id}", response_model=Product)
def get_product(product_id: int) -> Product:
    product = store.get_product(product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    return product


@app.post("/cart/{cart_id}/items", status_code=201)
def add_to_cart(cart_id: str, item: CartItemIn) -> dict:
    try:
        cart = store.add_to_cart(cart_id, item.product_id, item.quantity)
    except KeyError:
        raise HTTPException(status_code=404, detail="Producto no encontrado") from None
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"cart_id": cart_id, "items": cart}


@app.get("/cart/{cart_id}")
def get_cart(cart_id: str) -> dict:
    return {"cart_id": cart_id, "items": store.get_cart(cart_id), "total": store.cart_total(cart_id)}


@app.post("/cart/{cart_id}/checkout", response_model=OrderOut, status_code=201)
def checkout(cart_id: str) -> OrderOut:
    try:
        order = store.checkout(cart_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    ORDERS.inc()
    return order
