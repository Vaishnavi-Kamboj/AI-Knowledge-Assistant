
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    documents,
    chat,
    conversations,
    settings,
    dashboard
)

from app.services.database import init_db


app = FastAPI(
    title="AI Knowledge Assistant API",
    description="RAG-powered AI Knowledge Assistant",
    version="1.0.0"
)


# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


# Initialize SQLite database when application starts
@app.on_event("startup")
def startup_event():
    init_db()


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
