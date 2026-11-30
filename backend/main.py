from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from config import get_settings
from routers import admin, team
from services import db

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init()
    yield


app = FastAPI(
    title="RebootDesk API",
    description="Backend for RebootDesk, the Reboot Camp info desk",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[u.strip() for u in settings.frontend_url.split(",")],
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
)

app.include_router(team.router)
app.include_router(admin.router)


@app.get("/health")
def health():
    return {"status": "ok"}
