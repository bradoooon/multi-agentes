"""Almacenamiento en memoria (suficiente para el prototipo académico)."""
from __future__ import annotations

import itertools
import threading

from tienda.models import OrderOut, Product

SEED = [
    Product(id=1, name="Taza artesanal de Talavera", price=180.0, stock=25),
    Product(id=2, name="Café de Veracruz 500 g", price=210.0, stock=40),
    Product(id=3, name="Rebozo de algodón", price=650.0, stock=10),
    Product(id=4, name="Pan de muerto (pieza)", price=45.0, stock=60),
]


class Store:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._products = {p.id: p.model_copy() for p in SEED}
        self._carts: dict[str, dict[int, int]] = {}
        self._order_ids = itertools.count(1)

    def list_products(self) -> list[Product]:
        return list(self._products.values())

    def get_product(self, product_id: int) -> Product | None:
        return self._products.get(product_id)

    def add_to_cart(self, cart_id: str, product_id: int, quantity: int) -> dict[int, int]:
        with self._lock:
            product = self._products.get(product_id)
            if product is None:
                raise KeyError(product_id)
            cart = self._carts.setdefault(cart_id, {})
            if cart.get(product_id, 0) + quantity > product.stock:
                raise ValueError("Stock insuficiente")
            cart[product_id] = cart.get(product_id, 0) + quantity
            return dict(cart)

    def get_cart(self, cart_id: str) -> dict[int, int]:
        return dict(self._carts.get(cart_id, {}))

    def cart_total(self, cart_id: str) -> float:
        cart = self._carts.get(cart_id, {})
        return round(sum(self._products[pid].price * qty for pid, qty in cart.items()), 2)

    def checkout(self, cart_id: str) -> OrderOut:
        with self._lock:
            cart = self._carts.get(cart_id)
            if not cart:
                raise ValueError("El carrito está vacío")
            for pid, qty in cart.items():
                if self._products[pid].stock < qty:
                    raise ValueError("Stock insuficiente")
            total = round(sum(self._products[pid].price * qty for pid, qty in cart.items()), 2)
            for pid, qty in cart.items():
                self._products[pid].stock -= qty
            del self._carts[cart_id]
            return OrderOut(order_id=next(self._order_ids), cart_id=cart_id, total=total, items=cart)
