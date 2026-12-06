from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel

app = FastAPI(title="Sweet Crumbs API")


class MenuItem(BaseModel):
    name: str
    price: float
    available: bool = True


class MenuItemUpdate(BaseModel):
    name: str | None = None
    price: float | None = None
    available: bool | None = None


menu: dict[int, MenuItem] = {
    1: MenuItem(name="Chocolate Cake", price=18.0),
    2: MenuItem(name="Sourdough Loaf", price=7.0),
}
next_id = 3


@app.get("/menu/")
def list_items():
    return menu


@app.get("/menu/{item_id}")
def read_item(item_id: int):
    if item_id not in menu:
        raise HTTPException(status_code=404, detail="Menu item not found")
    return menu[item_id]


@app.post("/menu/", status_code=status.HTTP_201_CREATED)
def create_item(item: MenuItem):
    global next_id
    menu[next_id] = item
    next_id += 1
    return {"id": next_id - 1, **item.model_dump()}


@app.put("/menu/{item_id}")
def replace_item(item_id: int, item: MenuItem):
    if item_id not in menu:
        raise HTTPException(status_code=404, detail="Menu item not found")
    menu[item_id] = item
    return item


@app.patch("/menu/{item_id}")
def update_item(item_id: int, changes: MenuItemUpdate):
    if item_id not in menu:
        raise HTTPException(status_code=404, detail="Menu item not found")
    menu[item_id] = menu[item_id].model_copy(update=changes.model_dump(exclude_unset=True))
    return menu[item_id]


@app.delete("/menu/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(item_id: int):
    if item_id not in menu:
        raise HTTPException(status_code=404, detail="Menu item not found")
    del menu[item_id]
