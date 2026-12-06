from typing import Annotated

from fastapi import FastAPI, Query

app = FastAPI(title="Sweet Crumbs API")

MENU = [
    {"name": "Chocolate Cake", "category": "cakes", "price": 18.0},
    {"name": "Carrot Cake", "category": "cakes", "price": 16.0},
    {"name": "Sourdough Loaf", "category": "breads", "price": 7.0},
    {"name": "Baguette", "category": "breads", "price": 4.5},
    {"name": "Croissant", "category": "pastries", "price": 4.0},
    {"name": "Cinnamon Roll", "category": "pastries", "price": 5.0},
    {"name": "Flat White", "category": "drinks", "price": 5.0},
    {"name": "Hot Chocolate", "category": "drinks", "price": 4.5},
]


@app.get("/menu/")
def list_menu(skip: int = 0, limit: int = 3):
    return MENU[skip : skip + limit]


@app.get("/search/")
def search_menu(
    q: Annotated[str | None, Query(min_length=3, max_length=30)] = None,
    category: str | None = None,
    max_price: Annotated[float, Query(gt=0, le=100)] = 100,
    vegan: bool = False,
):
    results = [
        item
        for item in MENU
        if (q is None or q.lower() in item["name"].lower())
        and (category is None or item["category"] == category)
        and item["price"] <= max_price
    ]
    return {"query": q, "category": category, "vegan": vegan, "results": results}
