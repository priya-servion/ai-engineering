from fastapi import APIRouter, status
from pydantic import BaseModel, Field

router = APIRouter(prefix="/orders", tags=["orders"])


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


orders: dict[int, Order] = {}
next_order_id = 1001


@router.post("/", status_code=status.HTTP_201_CREATED)
def create_order(order: Order):
    global next_order_id
    order_id = next_order_id
    orders[order_id] = order
    next_order_id += 1
    return {"order_id": order_id, "order": order}
