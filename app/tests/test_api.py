import pytest
from fastapi.testclient import TestClient

import tienda.main as main
from tienda.store import Store


@pytest.fixture()
def client():
    main.store = Store()  # estado limpio en cada prueba
    return TestClient(main.app)


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_list_products(client):
    products = client.get("/products").json()
    assert len(products) == 4
    assert {"id", "name", "price", "stock"} <= products[0].keys()


def test_get_product_not_found(client):
    assert client.get("/products/999").status_code == 404


def test_add_to_cart_and_total(client):
    r = client.post("/cart/c1/items", json={"product_id": 1, "quantity": 2})
    assert r.status_code == 201
    cart = client.get("/cart/c1").json()
    assert cart["total"] == 360.0


def test_add_to_cart_rejects_invalid_quantity(client):
    r = client.post("/cart/c1/items", json={"product_id": 1, "quantity": 0})
    assert r.status_code == 422


def test_add_to_cart_unknown_product(client):
    r = client.post("/cart/c1/items", json={"product_id": 99, "quantity": 1})
    assert r.status_code == 404


def test_add_to_cart_insufficient_stock(client):
    r = client.post("/cart/c1/items", json={"product_id": 3, "quantity": 11})
    assert r.status_code == 409


def test_checkout_reduces_stock(client):
    client.post("/cart/c2/items", json={"product_id": 2, "quantity": 3})
    r = client.post("/cart/c2/checkout")
    assert r.status_code == 201
    assert r.json()["total"] == 630.0
    assert client.get("/products/2").json()["stock"] == 37


def test_checkout_empty_cart(client):
    assert client.post("/cart/vacio/checkout").status_code == 400


def test_security_headers(client):
    r = client.get("/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"


def test_metrics_endpoint(client):
    client.get("/products")
    body = client.get("/metrics").text
    assert "tienda_http_requests_total" in body
