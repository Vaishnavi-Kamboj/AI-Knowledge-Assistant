import json
import os
from pathlib import Path

from dotenv import load_dotenv
from groq import Groq

from .prompts import (
    CONVERSATION_SYSTEM_PROMPT,
    GENERAL_SYSTEM_PROMPT,
    NO_DOC_MATCH_SYSTEM_PROMPT,
    SYSTEM_PROMPT,
    build_user_prompt,
    get_style_instruction,
)

# Load backend/.env explicitly
BASE_DIR = Path(__file__).resolve().parents[3]
load_dotenv(BASE_DIR / ".env")


def _clean_page(raw_page):
    if raw_page is None:
        return None
    text = str(raw_page).strip()
    if not text or text.lower() in ("unknown", "none", "null"):
        return None
    try:
        return int(text)
    except ValueError:
        return text


def _build_sources_context_note(raw_sources) -> str:
    if not raw_sources:
        return ""
    try:
        parsed = json.loads(raw_sources) if isinstance(raw_sources, str) else raw_sources
    except Exception:
        return ""
    if not isinstance(parsed, list) or not parsed:
        return ""

    refs = []
    for idx, src in enumerate(parsed[:5], start=1):
        if not isinstance(src, dict):
            continue
        file_name = src.get("file_name") or src.get("filename")
        page = _clean_page(src.get("page"))
        if not file_name:
            continue
        label = f"[Source {idx}] {file_name}"
        if page is not None:
            label += f" (page {page})"
        refs.append(label)

    if not refs:
        return ""
    return "\n\n(Previous answer cited: " + "; ".join(refs) + ")"


class RAGGenerator:
    def __init__(self, client: Groq | None = None, model: str | None = None):
        api_key = os.getenv("GROQ_API_KEY", "").strip()
        self.model = (model or os.getenv("GROQ_MODEL", "")).strip()

        if client is None and not api_key:
            raise ValueError("GROQ_API_KEY is missing. Check backend/.env")

        if not self.model:
            raise ValueError("GROQ_MODEL is missing. Check backend/.env")

        self.client = client if client is not None else Groq(api_key=api_key)

    @staticmethod
    def _format_history(
        conversation_history: list[dict] | None,
        limit: int = 8,
        include_source_notes: bool = True,
    ) -> list[dict]:
        if not conversation_history:
            return []

        formatted = []
        for msg in conversation_history[-limit:]:
            role = msg.get("role")
            content = (msg.get("content") or "").strip()
            if role not in ("user", "assistant") or not content:
                continue

            if role == "assistant" and include_source_notes:
                content += _build_sources_context_note(msg.get("sources"))

            formatted.append({"role": role, "content": content})
        return formatted

    def _complete(
        self,
        messages: list[dict],
        temperature: float = 0.3,
        max_tokens: int = 1600,
    ) -> str:
        kwargs = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if "gpt-oss" in self.model.lower():
            kwargs["reasoning_effort"] = "low"

        try:
            response = self.client.chat.completions.create(**kwargs)
        except TypeError:
            kwargs.pop("reasoning_effort", None)
            response = self.client.chat.completions.create(**kwargs)
        except Exception as inner_err:
            if "reasoning_effort" in str(inner_err).lower():
                kwargs.pop("reasoning_effort", None)
                response = self.client.chat.completions.create(**kwargs)
            else:
                raise

        if not response.choices:
            return ""
        return (response.choices[0].message.content or "").strip()

    def generate_answer(
        self,
        query: str,
        retrieved_documents: list[dict],
        conversation_history: list[dict] | None = None,
        answer_style: str = "balanced",
        is_summary: bool = False,
    ) -> dict:
        if not retrieved_documents:
            return self.generate_no_document_answer(
                query=query,
                reason="no_matches",
                conversation_history=conversation_history,
            )

        user_prompt = build_user_prompt(
            query,
            retrieved_documents,
            answer_style=answer_style,
            is_summary=is_summary,
        )

        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        messages.extend(self._format_history(conversation_history))
        messages.append({"role": "user", "content": user_prompt})

        answer = self._complete(
            messages=messages,
            temperature=0.2,
            max_tokens=1800,
        )

        sources = []
        for index, item in enumerate(retrieved_documents, start=1):
            metadata = item.get("metadata", {}) or {}
            rerank_score = item.get("rerank_score")
            rrf_score = item.get("rrf_score")

            sources.append({
                "citation": f"[Source {index}]",
                "document_id": metadata.get("document_id"),
                "file_name": metadata.get("file_name") or metadata.get("source", "Unknown file"),
                "page": _clean_page(metadata.get("page")),
                "chunk_id": item.get("chunk_id") or metadata.get("chunk_id", "Unknown"),
                "content": (item.get("content") or "").strip()[:600],
                "rerank_score": round(float(rerank_score), 4) if rerank_score is not None else None,
                "rrf_score": round(float(rrf_score), 4) if rrf_score is not None else None,
            })

        return {
            "answer": answer,
            "sources": sources,
            "model": self.model,
            "mode": "rag",
        }

    def generate_conversation_answer(
        self,
        query: str,
        conversation_history: list[dict] | None = None,
        answer_style: str = "balanced",
        is_follow_up: bool = False,
    ) -> dict:
        style_note = get_style_instruction(answer_style)
        follow_up_note = (
            "\nThis is a follow-up referring to the previous conversation. "
            "Use the prior assistant response directly and keep it accurate."
            if is_follow_up
            else ""
        )
        system_content = (
            f"{CONVERSATION_SYSTEM_PROMPT}\n\n"
            f"Style guideline:\n{style_note}{follow_up_note}"
        )

        messages = [{"role": "system", "content": system_content}]
        messages.extend(
            self._format_history(
                conversation_history,
                include_source_notes=True,
            )
        )
        messages.append({"role": "user", "content": query})

        answer = self._complete(
            messages=messages,
            temperature=0.5,
            max_tokens=1200,
        )

        return {
            "answer": answer,
            "sources": [],
            "model": self.model,
            "mode": "conversation",
        }

    def generate_general_answer(
        self,
        query: str,
        conversation_history: list[dict] | None = None,
        answer_style: str = "balanced",
    ) -> dict:
        style_note = get_style_instruction(answer_style)
        system_content = (
            f"{GENERAL_SYSTEM_PROMPT}\n\n"
            f"Style guideline:\n{style_note}"
        )

        messages = [{"role": "system", "content": system_content}]
        messages.extend(self._format_history(conversation_history))
        messages.append({"role": "user", "content": query})

        answer = self._complete(
            messages=messages,
            temperature=0.4,
            max_tokens=1800,
        )

        return {
            "answer": answer,
            "sources": [],
            "model": self.model,
            "mode": "general",
        }

    def generate_no_document_answer(
        self,
        query: str,
        reason: str = "no_documents",
        conversation_history: list[dict] | None = None,
    ) -> dict:
        reason_map = {
            "no_documents": (
                "No PDF or TXT documents are currently uploaded or indexed in the workspace."
            ),
            "none_selected": (
                "Documents exist, but none are currently selected for this chat."
            ),
            "no_matches": (
                "The retrieval pipeline searched the selected/indexed documents, "
                "but no matching passages were found."
            ),
        }
        reason_text = reason_map.get(reason, reason_map["no_matches"])

        messages = [{"role": "system", "content": NO_DOC_MATCH_SYSTEM_PROMPT}]
        messages.extend(self._format_history(conversation_history, limit=4))
        messages.append({
            "role": "user",
            "content": f"Situation: {reason_text}\n\nUser question: {query}",
        })

        answer = self._complete(
            messages=messages,
            temperature=0.3,
            max_tokens=600,
        )

        return {
            "answer": answer,
            "sources": [],
            "model": self.model,
            "mode": "no_documents",
        }
