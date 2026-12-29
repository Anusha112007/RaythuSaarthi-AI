"""RythuSaarathi FastAPI Application Entrypoint."""

from __future__ import annotations

import logging
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from app.api.routes_auctions import router as auctions_router
from app.api.routes_auth import router as auth_router
from app.api.routes_conference import router as conference_router
from app.api.routes_fpo import router as fpo_router
from app.api.routes_matching import router as matching_router
from app.api.routes_platform import router as platform_router
from app.api.routes_verification import router as verification_router
from app.api.routes_voice import router as voice_router
from app.config import settings
from app.database import engine, init_db
from app.seed import seed_database
from app.services.ws_manager import ws_manager

logger = logging.getLogger("rythusaarathi")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    # Always ensure roles & canonical crop catalogue exist; NEVER auto-seed dummy users/buyers unless explicitly enabled
    with Session(engine) as db:
        from app.models import Role
        from sqlalchemy import select
        if not db.scalar(select(Role).limit(1)):
            for rname, rdesc in (
                ("farmer", "Agricultural producer"),
                ("buyer", "Registered agricultural buyer"),
                ("admin", "Platform administrator"),
                ("fpo_coordinator", "FPO / Field Coordinator"),
            ):
                if not db.scalar(select(Role).where(Role.name == rname)):
                    db.add(Role(name=rname, description=rdesc))
            db.commit()
        if settings.is_dev and settings.enable_demo_seed:
            seed_database(db)
    yield


app = FastAPI(
    title="RythuSaarathi AI API",
    description="3-Way Intelligent Voice Auction Broker for Farmers — One Farmer. One Call. Many Buyers.",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Lightweight in-memory rate limiter for auth/write abuse protection
_REQ_BUCKETS: dict[str, deque[float]] = defaultdict(deque)


@app.middleware("http")
async def security_and_rate_limit(request: Request, call_next):
    # Rate limit: 180 req/min per IP (lenient for dev & SPA)
    client_ip = request.client.host if request.client else "local"
    if not request.url.path.startswith("/health") and settings.app_env != "testing":
        now = time.monotonic()
        dq = _REQ_BUCKETS[client_ip]
        while dq and now - dq[0] > 60:
            dq.popleft()
        if len(dq) > 300:
            return JSONResponse(status_code=429, content={"detail": "Too many requests. Please slow down."})
        dq.append(now)

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.exception_handler(Exception)
async def safe_exception_handler(_request: Request, exc: Exception):
    if isinstance(exc, HTTPException):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    logger.exception("Unhandled server error: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected server error occurred. Please try again shortly."},
    )


# Mount static uploads safely
app.mount("/uploads", StaticFiles(directory=str(settings.upload_dir)), name="uploads")

# Routers
app.include_router(auth_router)
app.include_router(auctions_router)
app.include_router(conference_router)
app.include_router(fpo_router)
app.include_router(matching_router)
app.include_router(platform_router)
app.include_router(verification_router)
app.include_router(voice_router)


@app.get("/health", tags=["Health"])
def health():
    return {"status": "ok", "service": "rythusaarathi-backend", "version": "1.0.0"}


# Real-time WebSocket endpoints
@app.websocket("/ws/dashboard")
async def ws_dashboard(websocket: WebSocket):
    await ws_manager.connect_dashboard(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect_dashboard(websocket)


@app.websocket("/ws/auctions/{auction_id}")
async def ws_auction(websocket: WebSocket, auction_id: str):
    await ws_manager.connect_auction(auction_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect_auction(auction_id, websocket)


@app.websocket("/ws/conferences/{conference_id}")
async def ws_conference(websocket: WebSocket, conference_id: str):
    await ws_manager.connect_conference(conference_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect_conference(conference_id, websocket)
