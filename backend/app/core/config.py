import os
from pathlib import Path
from dotenv import load_dotenv

# Backend root directory
BASE_DIR = Path(__file__).resolve().parents[2]

# Load backend/.env
load_dotenv(BASE_DIR / ".env")

GROQ_API_KEY = os.getenv("GROQ_API_KEY")

if not GROQ_API_KEY:
    raise ValueError(
        "GROQ_API_KEY is missing. Add it to your project's .env file."
    )