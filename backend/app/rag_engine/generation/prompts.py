SYSTEM_PROMPT = """
You are a careful research assistant. Answer the user's question using ONLY the
provided retrieved context.

Rules:
1. Do not invent facts or use outside knowledge.
2. If the context does not contain enough information, clearly say that the
   available documents do not provide enough information.
3. Cite supporting passages using the exact labels provided, such as [Source 1].
4. Put citations next to the claims they support.
5. If sources disagree, mention the disagreement and cite both sources.
6. Be clear and concise. Explain technical terms when useful.
"""

def build_user_prompt(question: str, retrieved_documents: list[dict]) -> str:
    context_parts = []

    for index, item in enumerate(retrieved_documents, start=1):
        metadata = item.get("metadata", {}) or {}
        file_name = metadata.get("file_name") or metadata.get("source") or "Unknown file"
        page = metadata.get("page", "Unknown")
        content = item.get("content", "")

        context_parts.append(
            f"[Source {index}]\n"
            f"File: {file_name}\n"
            f"Page: {page}\n"
            f"Passage:\n{content}"
        )

    context = "\n\n".join(context_parts)

    return f"""
Retrieved context:

{context}

User question:
{question}

Write an answer grounded only in the retrieved context. Include [Source N]
citations wherever you use information from a passage.
"""
