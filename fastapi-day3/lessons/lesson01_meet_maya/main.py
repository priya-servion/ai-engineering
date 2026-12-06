from fastapi import FastAPI

app = FastAPI(title="Sweet Crumbs API")


@app.get("/")
def read_root():
    return {"message": "Welcome to Sweet Crumbs!"}
