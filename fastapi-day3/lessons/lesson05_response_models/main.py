from fastapi import FastAPI, status
from pydantic import BaseModel, Field

app = FastAPI(title="Sweet Crumbs API")


class CustomerIn(BaseModel):
    name: str
    email: str
    password: str = Field(min_length=8)


class CustomerOut(BaseModel):
    id: int
    name: str
    email: str


@app.post("/customers/", response_model=CustomerOut, status_code=status.HTTP_201_CREATED)
def create_customer(customer: CustomerIn):
    saved = {"id": 7, **customer.model_dump()}
    return saved


class MenuItem(BaseModel):
    id: int
    name: str
    price: float
    cost: float


class MenuItemPublic(BaseModel):
    id: int
    name: str
    price: float


ITEMS = {1: MenuItem(id=1, name="Chocolate Cake", price=18.0, cost=6.5)}


@app.get("/menu/{item_id}", response_model=MenuItemPublic)
def read_item(item_id: int):
    return ITEMS[item_id]
