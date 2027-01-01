from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    documents,
    chat,
    conversations,
    settings,
    dashboard
)

from app.core.config import get_cors_origins
from app.services.database import init_db
from app.services.vector_store import close_vector_store


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield
    close_vector_store()


app = FastAPI(
    title="AI Knowledge Assistant API",
    description="RAG-powered AI Knowledge Assistant",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://ai-knowledge-assistant-omega.vercel.app",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# CORS configuration (supports local dev, project deployments, and CORS_ORIGINS env var)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_origin_regex=r"^https://ai-knowledge-assistant(-[a-z0-9-]+)?\.(vercel\.app|onrender\.com|netlify\.app)$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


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
        "docs": "/docs"
    }


@app.get("/health")
def health_check():
    return {
        "success": True,
        "status": "healthy"
    }
