from fastapi import FastAPI

from app.routers import menu, orders

app = FastAPI(title="Sweet Crumbs API")

app.include_router(menu.router)
app.include_router(orders.router)
