from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status
from sqlmodel import Field, Session, SQLModel, create_engine, select


class MenuItem(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    price: float
    available: bool = True


engine = create_engine("sqlite:///database.db", connect_args={"check_same_thread": False})


def get_session():
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


@asynccontextmanager
async def lifespan(app: FastAPI):
    SQLModel.metadata.create_all(engine)
    yield


app = FastAPI(title="Sweet Crumbs API", lifespan=lifespan)


@app.post("/menu/", status_code=status.HTTP_201_CREATED)
def create_item(item: MenuItem, session: SessionDep):
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


@app.get("/menu/")
def list_items(session: SessionDep, limit: int = 10):
    return session.exec(select(MenuItem).limit(limit)).all()


@app.get("/menu/{item_id}")
def read_item(item_id: int, session: SessionDep):
    item = session.get(MenuItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Menu item not found")
    return item


@app.delete("/menu/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(item_id: int, session: SessionDep):
    item = session.get(MenuItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Menu item not found")
    session.delete(item)
    session.commit()
