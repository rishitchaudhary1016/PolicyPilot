"""PolicyPilot API - the FastAPI application.

Run locally:  uvicorn app.main:app --reload   (from the backend/ folder)
In production the same process also serves the built React app, so the whole
product is one URL.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .db import SessionLocal, engine, init_db
from .routers import auth, documents, insights, questions, team
from .services.ai import get_ai

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("policypilot")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    if settings.jwt_secret.startswith("dev-only-secret") and settings.is_postgres:
        log.warning("JWT_SECRET is the development default - set a long random JWT_SECRET in production!")
    if settings.seed_demo:
        from .seed import seed_if_empty

        with SessionLocal() as db:
            seed_if_empty(db)
    log.info("PolicyPilot ready - database: %s, AI mode: %s", engine.dialect.name, get_ai().name)
    yield


app = FastAPI(title="PolicyPilot API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    return response


for r in (auth.router, team.router, documents.router, questions.router, insights.router):
    app.include_router(r)


@app.get("/api/health")
def health():
    return {"status": "ok", "database": engine.dialect.name, "ai_mode": get_ai().name}


@app.get("/api/demo-accounts")
def demo_accounts():
    """Shown on the login page so visitors can try the demo without signing up."""
    if not settings.show_demo_accounts:
        return []
    from .seed import DEMO_PASSWORD, demo_accounts_present

    with SessionLocal() as db:
        return [{**a, "password": DEMO_PASSWORD} for a in demo_accounts_present(db)]


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    log.exception("Unhandled error: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "Something went wrong on our side. Please try again."})


# ----- Serve the built React app (frontend/dist) if it exists -----
dist = settings.frontend_dist
if dist.exists() and (dist / "index.html").exists():
    if (dist / "assets").exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Not found"})
        candidate = (dist / full_path).resolve()
        if full_path and candidate.is_file() and dist.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(dist / "index.html")  # React Router handles the page
