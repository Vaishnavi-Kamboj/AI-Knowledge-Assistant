import os
from pathlib import Path
from dotenv import load_dotenv

# Backend root directory
BASE_DIR = Path(__file__).resolve().parents[2]

# Load backend/.env
load_dotenv(BASE_DIR / ".env")

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "").strip()

EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
COLLECTION_NAME = "knowledge_assistant"

CHUNK_SIZE = 500
CHUNK_OVERLAP = 100

# Retrieval configuration
DEFAULT_TOP_K = 5
DEFAULT_FETCH_K = 10
SUMMARY_TOP_K = 8
SUMMARY_FETCH_K = 15
MIN_TOP_K = 1
MAX_TOP_K = 20
RRF_K = 60
MAX_CHUNK_OVERLAP_RATIO = 0.85

ALLOWED_EXTENSIONS = {".pdf", ".txt"}
MAX_UPLOAD_SIZE_MB = 50
MAX_UPLOAD_SIZE_BYTES = MAX_UPLOAD_SIZE_MB * 1024 * 1024

UPLOAD_DIR = BASE_DIR / "uploads"
DATABASE_DIR = BASE_DIR / "database"
DATABASE_PATH = DATABASE_DIR / "assistant.db"
QDRANT_PATH = DATABASE_DIR / "qdrant_db"


def is_groq_configured() -> bool:
    return bool(GROQ_API_KEY and GROQ_MODEL)
