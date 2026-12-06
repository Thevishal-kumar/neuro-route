import sys
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.api.router import api_router, rag_engine
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.database.mongodb import mongo_manager
from app.database.repository import repository

settings = get_settings()
setup_logging(settings.log_level)

_RATE_WINDOWS: dict[str, deque[float]] = defaultdict(deque)
_RATE_LIMITED_PATHS = ("/api/v1/query", "/api/v1/query/start", "/api/v1/benchmarks/run")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await mongo_manager.connect()
    if not mongo_manager.connected:
        repository.load_local_fallback()
    chunks = await repository.list_document_chunks()
    if chunks:
        rag_engine.load_chunks(chunks)
    yield
    await mongo_manager.close()


app = FastAPI(
    title="NeuroRoute API",
    description="Self-Optimizing AI Inference Architecture (SNH-AI-02) — MongoDB + Groq",
    version="1.1.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def enforce_rate_limit(request: Request, call_next):
    if "pytest" not in sys.modules and request.method == "POST" and request.url.path in _RATE_LIMITED_PATHS:
        client_ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        win = _RATE_WINDOWS[client_ip]
        while win and (now - win[0]) > 60.0:
            win.popleft()
        if len(win) >= settings.rate_limit_per_minute:
            return JSONResponse(
                status_code=429,
                content={"detail": f"Rate limit exceeded ({settings.rate_limit_per_minute} requests/minute)."},
            )
        win.append(now)
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "NeuroRoute",
        "mongodb_connected": mongo_manager.connected,
        "persistence_mode": "mongodb" if mongo_manager.connected else "local_fallback",
        "groq_configured": settings.has_groq,
    }
