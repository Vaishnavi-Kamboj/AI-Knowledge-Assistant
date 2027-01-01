import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from groq import Groq

BASE_DIR = Path(__file__).resolve().parents[3]
load_dotenv(BASE_DIR / ".env")

VALID_INTENTS = {
    "general_conversation",
    "general_knowledge",
    "document_query",
}

ROUTER_SYSTEM_PROMPT = """
You are a query-routing classifier for an AI Knowledge Assistant that supports:
1. Natural conversation.
2. General knowledge Q&A (without searching uploaded documents).
3. Grounded RAG Q&A over the user's uploaded PDF/TXT documents.

Classify the user's latest message into EXACTLY ONE intent:

- "general_conversation":
  Greetings, small talk, farewells, thanks, pleasantries, questions about the
  assistant's identity/capabilities (e.g. "Hello", "Hi", "How are you?",
  "What can you do?", "Thank you", "Good morning"), OR follow-up requests
  that ONLY rephrase, simplify, shorten, translate, or clarify the PREVIOUS
  assistant message already visible in conversation history without asking
  for new facts from uploaded documents (e.g. "Explain the previous answer
  in simpler language", "Make that shorter", "Give an example of what you
  just explained").

- "general_knowledge":
  General factual, technical, conceptual, coding, math, writing, or comparison
  questions that can be answered from general AI knowledge and do NOT ask
  about the user's uploaded documents (e.g. "What is RAG?", "Explain hybrid
  retrieval.", "What is machine learning?", "Compare BM25 and vector search",
  "Write a Python binary search").
  CRITICAL: Even if the user has uploaded documents, a standalone conceptual
  question like "What is machine learning?" or "Explain RAG." MUST be
  classified as "general_knowledge", NOT "document_query".

- "document_query":
  Questions that explicitly or implicitly require reading/searching the
  user's uploaded documents, PDFs, TXT files, notes, reports, or resumes
  (e.g. "Summarise my uploaded PDF.", "What does my uploaded document say
  about machine learning?", "Explain machine learning according to my
  uploaded notes.", "What is the main topic of the file?", "List the metrics
  from page 3", "Compare my two uploaded files", or a follow-up asking for
  NEW/ADDITIONAL details from the document like "What else does it say about
  neural networks?" or "Does the PDF mention deep learning?").

Additional fields:
- "needs_retrieval": true ONLY when intent is "document_query", else false.
- "is_follow_up": true if the message refers to the prior conversation or
  previous answer (e.g. "it", "that", "previous answer", "above", "elaborate").
- "is_summary": true if the user asks for a summary/overview/main topic of
  their uploaded document(s), else false.
- "retrieval_query": When needs_retrieval is true, write a concise standalone
  search query optimized for BM25 + semantic search (resolve pronouns from
  conversation history; for broad document summaries, use descriptive terms
  like "overview introduction main topic key concepts summary conclusion").
  When needs_retrieval is false, set to "".
- "reason": Brief one-sentence justification.

Respond with a single valid JSON object containing exactly those keys.
""".strip()


@dataclass
class RouteDecision:
    intent: str
    needs_retrieval: bool
    is_follow_up: bool = False
    is_summary: bool = False
    retrieval_query: str = ""
    reason: str = ""
    classifier: str = "llm"

    def to_dict(self) -> dict:
        return {
            "intent": self.intent,
            "needs_retrieval": self.needs_retrieval,
            "is_follow_up": self.is_follow_up,
            "is_summary": self.is_summary,
            "retrieval_query": self.retrieval_query,
            "reason": self.reason,
            "classifier": self.classifier,
        }


def _summarize_history_for_router(
    conversation_history: list[dict] | None,
    limit: int = 4,
) -> str:
    if not conversation_history:
        return "None (first message in conversation)."

    lines = []
    for msg in conversation_history[-limit:]:
        role = msg.get("role", "user")
        content = (msg.get("content") or "").strip()
        if len(content) > 280:
            content = content[:280].rstrip() + "..."

        source_note = ""
        raw_sources = msg.get("sources")
        if role == "assistant" and raw_sources:
            try:
                parsed = (
                    json.loads(raw_sources)
                    if isinstance(raw_sources, str)
                    else raw_sources
                )
                if isinstance(parsed, list) and parsed:
                    names = []
                    for src in parsed:
                        if isinstance(src, dict):
                            name = src.get("file_name") or src.get("filename")
                            if name and name not in names:
                                names.append(name)
                    if names:
                        source_note = f" [grounded in docs: {', '.join(names[:3])}]"
            except Exception:
                pass

        lines.append(f"{role.upper()}{source_note}: {content}")

    return "\n".join(lines) if lines else "None."


def _extract_json_object(text: str) -> dict | None:
    if not text:
        return None
    cleaned = text.strip()
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        pass

    match = re.search(r"\{[\s\S]*\}", cleaned)
    if not match:
        return None
    try:
        parsed = json.loads(match.group(0))
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def _fallback_classify(
    question: str,
    conversation_history: list[dict] | None = None,
) -> RouteDecision:
    """Safe conservative fallback used only if the LLM router call fails."""
    q = question.strip().lower()
    has_history = bool(conversation_history)

    greeting_pattern = re.compile(
        r"^(hi|hello|hey|good morning|good afternoon|good evening|how are you|"
        r"what can you do|who are you|thanks|thank you|bye|goodbye)[!.?\s]*$"
    )
    if greeting_pattern.match(q):
        return RouteDecision(
            intent="general_conversation",
            needs_retrieval=False,
            is_follow_up=False,
            is_summary=False,
            retrieval_query="",
            reason="Fallback matched conversational greeting/capability query.",
            classifier="fallback",
        )

    followup_rephrase_pattern = re.compile(
        r"\b(previous answer|last answer|what you just said|simpler language|"
        r"explain that again|rephrase|shorter version|eli5)\b"
    )
    if has_history and followup_rephrase_pattern.search(q):
        return RouteDecision(
            intent="general_conversation",
            needs_retrieval=False,
            is_follow_up=True,
            is_summary=False,
            retrieval_query="",
            reason="Fallback matched follow-up rephrasing of previous answer.",
            classifier="fallback",
        )

    doc_pattern = re.compile(
        r"\b(my|the|this|uploaded|attached|selected)\s+"
        r"(pdf|pdfs|doc|docs|document|documents|file|files|notes|paper|report|resume|book)\b"
        r"|\baccording to my\b|\bin the (pdf|document|file|notes|report)\b"
        r"|\bfrom my (pdf|document|file|notes|uploaded)\b"
    )
    if doc_pattern.search(q):
        is_summary = bool(re.search(r"\b(summari[sz]e|summary|overview|main topic|tldr)\b", q))
        return RouteDecision(
            intent="document_query",
            needs_retrieval=True,
            is_follow_up=False,
            is_summary=is_summary,
            retrieval_query=(
                "overview summary main topic introduction key concepts conclusion"
                if is_summary
                else question
            ),
            reason="Fallback matched explicit reference to uploaded documents.",
            classifier="fallback",
        )

    return RouteDecision(
        intent="general_knowledge",
        needs_retrieval=False,
        is_follow_up=False,
        is_summary=False,
        retrieval_query="",
        reason="Fallback defaulted to general knowledge without unnecessary retrieval.",
        classifier="fallback",
    )


class QueryRouter:
    """Lightweight LLM-based intent classifier for on-demand RAG routing."""

    def __init__(self, client: Groq | None = None, model: str | None = None):
        api_key = os.getenv("GROQ_API_KEY", "").strip()
        self.model = (model or os.getenv("GROQ_MODEL", "")).strip()
        if client is not None:
            self.client = client
        elif api_key:
            self.client = Groq(api_key=api_key)
        else:
            self.client = None

    def classify(
        self,
        question: str,
        conversation_history: list[dict] | None = None,
        has_documents: bool = True,
    ) -> RouteDecision:
        cleaned_question = (question or "").strip()
        if not cleaned_question:
            return RouteDecision(
                intent="general_conversation",
                needs_retrieval=False,
                reason="Empty query.",
                classifier="guard",
            )

        if not self.client or not self.model:
            return _fallback_classify(cleaned_question, conversation_history)

        history_summary = _summarize_history_for_router(conversation_history)
        user_content = (
            f"Documents available in workspace: {'yes' if has_documents else 'no'}\n"
            f"Recent conversation history:\n{history_summary}\n\n"
            f"Latest user message:\n{cleaned_question}"
        )

        messages = [
            {"role": "system", "content": ROUTER_SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ]

        try:
            kwargs = {
                "model": self.model,
                "messages": messages,
                "temperature": 0.0,
                "max_tokens": 500,
                "response_format": {"type": "json_object"},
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
                return _fallback_classify(cleaned_question, conversation_history)
            raw = (response.choices[0].message.content or "").strip()
            data = _extract_json_object(raw)

            if not data:
                return _fallback_classify(cleaned_question, conversation_history)

            intent = str(data.get("intent", "")).strip().lower()
            if intent not in VALID_INTENTS:
                return _fallback_classify(cleaned_question, conversation_history)

            needs_retrieval = intent == "document_query"
            is_follow_up = bool(data.get("is_follow_up", False))
            is_summary = bool(data.get("is_summary", False)) if needs_retrieval else False
            retrieval_query = str(data.get("retrieval_query") or "").strip()
            if needs_retrieval and not retrieval_query:
                retrieval_query = cleaned_question
            if not needs_retrieval:
                retrieval_query = ""

            return RouteDecision(
                intent=intent,
                needs_retrieval=needs_retrieval,
                is_follow_up=is_follow_up,
                is_summary=is_summary,
                retrieval_query=retrieval_query,
                reason=str(data.get("reason") or "").strip(),
                classifier="llm",
            )

        except Exception as error:
            print(f"[QueryRouter] LLM routing failed, using fallback: {error}")
            return _fallback_classify(cleaned_question, conversation_history)
