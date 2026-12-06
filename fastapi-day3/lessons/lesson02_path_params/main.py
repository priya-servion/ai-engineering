from enum import Enum

from fastapi import FastAPI

app = FastAPI(title="Sweet Crumbs API")

ORDERS = {
    1001: {"item": "Chocolate Cake", "status": "baking"},
    1002: {"item": "Sourdough Loaf", "status": "ready"},
}

MENU = {
    "cakes": ["Chocolate Cake", "Carrot Cake"],
    "breads": ["Sourdough Loaf", "Baguette"],
    "drinks": ["Flat White", "Hot Chocolate"],
}


@app.get("/orders/latest")
def latest_order():
    return {"order_id": 1002, **ORDERS[1002]}


@app.get("/orders/{order_id}")
def read_order(order_id: int):
    return {"order_id": order_id, **ORDERS.get(order_id, {"item": None, "status": "unknown"})}


class Category(str, Enum):
    cakes = "cakes"
    breads = "breads"
    drinks = "drinks"


@app.get("/menu/{category}")
def read_menu(category: Category):
    return {"category": category, "items": MENU[category.value]}


@app.get("/receipts/{file_path:path}")
def read_receipt(file_path: str):
    return {"file_path": file_path}
