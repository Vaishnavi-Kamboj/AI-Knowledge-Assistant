
import os
from pathlib import Path
from dotenv import load_dotenv
from groq import Groq

from .prompts import SYSTEM_PROMPT, build_user_prompt

# Load backend/.env explicitly
BASE_DIR = Path(__file__).resolve().parents[3]
load_dotenv(BASE_DIR / ".env")


class RAGGenerator:
    def __init__(self):
        api_key = os.getenv("GROQ_API_KEY")
        self.model = os.getenv("GROQ_MODEL")

        if not api_key:
            raise ValueError("GROQ_API_KEY is missing. Check backend/.env")

        if not self.model:
            raise ValueError("GROQ_MODEL is missing. Check backend/.env")

        self.client = Groq(api_key=api_key)

    def generate_answer(self, query: str, retrieved_documents: list[dict]) -> dict:
        if not retrieved_documents:
            return {
                "answer": "I could not find relevant information in the documents.",
                "sources": []
            }

        user_prompt = build_user_prompt(query, retrieved_documents)

        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.2,
            max_tokens=1000,
        )

        answer = response.choices[0].message.content or ""

        sources = []
        for index, item in enumerate(retrieved_documents, start=1):
            metadata = item.get("metadata", {}) or {}
            sources.append({
                "citation": f"[Source {index}]",
                "file_name": metadata.get("file_name") or metadata.get("source", "Unknown file"),
                "page": metadata.get("page", "Unknown"),
                "chunk_id": item.get("chunk_id", "Unknown"),
            })

        return {
            "answer": answer.strip(),
            "sources": sources,
            "model": self.model,
        }
