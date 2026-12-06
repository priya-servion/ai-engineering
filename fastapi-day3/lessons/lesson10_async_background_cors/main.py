import asyncio
import time

from fastapi import BackgroundTasks, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Sweet Crumbs API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Process-Time"] = f"{time.perf_counter() - start:.3f}"
    return response


@app.get("/oven")
async def oven():
    await asyncio.sleep(1)
    return {"baked": True}


def send_confirmation(email: str):
    time.sleep(2)
    with open("emails.log", "a") as log:
        log.write(f"confirmation sent to {email}\n")


@app.post("/orders/{order_id}/confirm")
def confirm_order(order_id: int, email: str, background: BackgroundTasks):
    background.add_task(send_confirmation, email)
    return {"order_id": order_id, "message": "Confirmation will be sent shortly"}
