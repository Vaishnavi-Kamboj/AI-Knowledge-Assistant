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
EMBEDDING_DIMENSION = 384
EMBEDDING_BACKEND = os.getenv("EMBEDDING_BACKEND", "onnx").strip().lower() or "onnx"
RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
IS_RENDER = os.getenv("RENDER", "").strip().lower() in {"true", "1", "yes"}
ENABLE_RERANKER = os.getenv(
    "ENABLE_RERANKER",
    "false" if IS_RENDER else "true",
).strip().lower() in {"true", "1", "yes"}
COLLECTION_NAME = os.getenv("CHROMA_COLLECTION_NAME", "knowledge_documents").strip() or "knowledge_documents"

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
CHROMA_PATH = Path(
    os.getenv("CHROMA_DB_PATH", str(DATABASE_DIR / "chroma_db"))
).expanduser()

DEFAULT_CORS_ORIGINS = [
    "https://ai-knowledge-assistant-omega.vercel.app",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

CORS_ORIGIN_REGEX = (
    r"^https://ai-knowledge-assistant(-[a-z0-9-]+)?\.(vercel\.app|onrender\.com|netlify\.app)$"
)


def is_allowed_origin(origin: str | None) -> bool:
    """Return True if origin matches configured exact origins or allowed regex."""
    if not origin:
        return False
    import re
    normalized = origin.strip().rstrip("/")
    if normalized in get_cors_origins():
        return True
    return bool(re.match(CORS_ORIGIN_REGEX, normalized))


def get_cors_origins() -> list[str]:
    """Return allowed CORS origins, merging optional CORS_ORIGINS env var."""
    raw = os.getenv("CORS_ORIGINS", "").strip()
    origins = list(DEFAULT_CORS_ORIGINS)
    if raw:
        for origin in raw.split(","):
            cleaned = origin.strip().rstrip("/")
            if cleaned and cleaned not in origins:
                origins.append(cleaned)
    return origins


def is_groq_configured() -> bool:
    api_key = os.getenv("GROQ_API_KEY", GROQ_API_KEY).strip()
    model = os.getenv("GROQ_MODEL", GROQ_MODEL).strip()
    return bool(api_key and model)
