from pydantic import BaseModel, Field


class Product(BaseModel):
    id: int
    name: str
    price: float = Field(gt=0)
    stock: int = Field(ge=0)


class CartItemIn(BaseModel):
    product_id: int
    quantity: int = Field(gt=0, le=100)


class OrderOut(BaseModel):
    order_id: int
    cart_id: str
    total: float
    items: dict[int, int]
