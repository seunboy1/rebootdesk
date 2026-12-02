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
    allow_headers=["Content-Type", "Authorization", "X-Device"],
)

app.include_router(team.router)
app.include_router(admin.router)


# async, so it answers even while every worker thread is busy waiting on a slow model
@app.get("/health")
async def health():
    # "memory" on the live site would mean DATABASE_URL was never set and everything is lost on restart
    return {"status": "ok", "store": "memory" if settings.database_url == "memory" else "database"}
