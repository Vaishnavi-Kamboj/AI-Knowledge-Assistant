import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import (
    chat,
    conversations,
    dashboard,
    documents,
    settings,
)
from app.core.config import (
    CORS_ORIGIN_REGEX,
    get_cors_origins,
    is_allowed_origin,
)
from app.services.database import init_db
from app.services.vector_store import close_vector_store

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield
    close_vector_store()


app = FastAPI(
    title="AI Knowledge Assistant API",
    description="RAG-powered AI Knowledge Assistant",
    version="1.0.0",
    lifespan=lifespan,
)


# Single CORS middleware configuration (covers Vercel production, local dev,
# preview deployments matching the regex, and optional CORS_ORIGINS env var)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_origin_regex=CORS_ORIGIN_REGEX,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    max_age=86400,
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """Ensure unexpected 500 errors still include CORS headers for allowed origins."""
    logger.exception("Unhandled server error on %s %s", request.method, request.url.path)
    response = JSONResponse(
        status_code=500,
        content={"detail": "Internal server error. Please try again later."},
    )
    origin = request.headers.get("origin")
    if is_allowed_origin(origin):
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Vary"] = "Origin"
    return response


# Register API routers
app.include_router(documents.router)
app.include_router(chat.router)
app.include_router(conversations.router)
app.include_router(settings.router)
app.include_router(dashboard.router)


@app.get("/")
def root():
    return {
        "success": True,
        "message": "AI Knowledge Assistant API is running",
        "docs": "/docs",
    }


@app.get("/health")
def health_check():
    return {
        "success": True,
        "status": "healthy",
    }
