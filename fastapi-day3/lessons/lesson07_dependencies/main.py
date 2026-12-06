from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException

app = FastAPI(title="Sweet Crumbs API")

MENU = {
    1: {"name": "Chocolate Cake", "price": 18.0},
    2: {"name": "Sourdough Loaf", "price": 7.0},
    3: {"name": "Croissant", "price": 4.0},
    4: {"name": "Flat White", "price": 5.0},
}
ORDERS = [
    {"id": 1001, "item": "Chocolate Cake"},
    {"id": 1002, "item": "Sourdough Loaf"},
    {"id": 1003, "item": "Croissant"},
]


def pagination(skip: int = 0, limit: int = 2):
    return {"skip": skip, "limit": limit}


PageDep = Annotated[dict, Depends(pagination)]


def get_item_or_404(item_id: int):
    item = MENU.get(item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Menu item not found")
    return item


ItemDep = Annotated[dict, Depends(get_item_or_404)]


def get_db():
    print("opening database connection")
    db = {"connected": True}
    try:
        yield db
    finally:
        print("closing database connection")


DbDep = Annotated[dict, Depends(get_db)]


@app.get("/menu/")
def list_menu(page: PageDep):
    items = list(MENU.values())
    return items[page["skip"] : page["skip"] + page["limit"]]


@app.get("/menu/{item_id}")
def read_item(item: ItemDep):
    return item


@app.get("/orders/")
def list_orders(page: PageDep, db: DbDep):
    start = page["skip"]
    return {"db_connected": db["connected"], "orders": ORDERS[start : start + page["limit"]]}
