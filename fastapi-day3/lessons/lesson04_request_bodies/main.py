from fastapi import FastAPI
from pydantic import BaseModel, Field

app = FastAPI(title="Sweet Crumbs API")


class OrderItem(BaseModel):
    name: str
    quantity: int = Field(ge=1, le=20)


class Customer(BaseModel):
    name: str = Field(min_length=2)
    phone: str | None = None


class Order(BaseModel):
    customer: Customer
    items: list[OrderItem]
    pickup_time: str = "as soon as possible"
    note: str | None = None


@app.post("/orders/")
def create_order(order: Order):
    total_items = sum(i.quantity for i in order.items)
    return {"order_id": 1003, "total_items": total_items, "order": order}
