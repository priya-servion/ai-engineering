from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/menu", tags=["menu"])

MENU = [
    {"name": "Chocolate Cake", "price": 18.0},
    {"name": "Sourdough Loaf", "price": 7.0},
    {"name": "Croissant", "price": 4.0},
]


@router.get("/")
def list_items():
    return MENU


@router.get("/{item_id}")
def read_item(item_id: int):
    if item_id < 1 or item_id > len(MENU):
        raise HTTPException(status_code=404, detail="Menu item not found")
    return MENU[item_id - 1]
