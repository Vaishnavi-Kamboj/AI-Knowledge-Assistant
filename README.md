# AI Knowledge Assistant

An AI-powered conversational knowledge assistant built with **On-Demand Hybrid Retrieval-Augmented Generation (RAG)**. Chat naturally, ask general technical questions, or upload PDF and TXT documents to receive grounded answers with verifiable source citations and page numbers.

An LLM-based query router decides whether each message needs document retrieval, keeping greetings and general questions fast and clean while invoking **BM25 sparse search + Qdrant dense vector search + Reciprocal Rank Fusion (RRF) + Cross-Encoder Reranking** only when the question targets your uploaded knowledge base.

---
## 🚀 Live Demo

**Try it here:** https://ai-knowledge-assistant-omega.vercel.app
## Overview

AI Knowledge Assistant combines a general-purpose conversational AI with a local document RAG pipeline:

- **General Conversation & Q&A:** Responds naturally to greetings, follow-ups, and general knowledge questions without unnecessarily running document retrieval.
- **Document-Grounded RAG:** Retrieves, fuses, deduplicates, and reranks passages from uploaded PDF and TXT files when you ask about your documents.
- **Modern Dual-Theme Workspace:** Clean React + Tailwind CSS interface with full Light and Dark Mode support across Dashboard, AI Chat, Documents, Chat History, and Settings.

---

## Key Features

- **LLM-Based Query Routing:** Classifies each message (with conversation history) into `general_conversation`, `general_knowledge`, or `document_query` before calling Qdrant, BM25, or the reranker.
- **Hybrid Retrieval Pipeline:**
  - Sparse keyword retrieval via `BM25Okapi` (excludes zero-score non-matching chunks)
  - Dense semantic search via local embedded Qdrant (`sentence-transformers/all-MiniLM-L6-v2`)
  - Reciprocal Rank Fusion (`rrf_k = 60`) over unique normalized passages
  - Cross-Encoder Reranking (`cross-encoder/ms-marco-MiniLM-L-6-v2`) over the full fused candidate pool
  - Post-rerank exact/near-duplicate overlap filtering
  - Configurable `retrieval_top_k` setting (default `5`, range `1–20`; scales up conservatively for document summaries)
- **Grounded Answers & Verifiable Citations:** Displays `[Source N]` badges mapped directly to the document name, 1-indexed page number, chunk excerpt, and Cross-Encoder relevance score.
- **Structured Markdown Rendering:** Supports headings, bold/italic text, bullet and numbered lists, comparison tables, fenced code blocks with language headers, blockquotes, and inline code.
- **Document Management:** Upload (single/multiple or drag-and-drop, PDF/TXT up to 50 MB), search, filter, sort, inspect processing metadata, open source files, and delete documents.
- **Conversation Management:** Persistent SQLite history, search, rename, delete, clear all, **Open in New Chat** (clones a conversation into a new independent ID with full context while preserving the original), and fresh blank chats when clicking **AI Chat** or **New chat**.
- **Dashboard & Settings:** Live workspace statistics, recent documents/conversations, persistent theme (`light` / `dark` / `system`), answer style (`balanced` / `concise` / `detailed`), citation display preferences, and backend runtime status.

---

## Screenshots

All screenshots below are captured directly from the running application at `1440×900` in both **Light Mode** and **Dark Mode**.

### Dashboard

| Light Mode | Dark Mode |
| :---: | :---: |
| ![Dashboard — Light Mode](frontend/public/screenshots/dashboard-light.png) | ![Dashboard — Dark Mode](frontend/public/screenshots/dashboard-dark.png) |

### AI Chat

| Light Mode | Dark Mode |
| :---: | :---: |
| ![AI Chat — Light Mode](frontend/public/screenshots/chat-light.png) | ![AI Chat — Dark Mode](frontend/public/screenshots/chat-dark.png) |

### Documents Management

| Light Mode | Dark Mode |
| :---: | :---: |
| ![Documents — Light Mode](frontend/public/screenshots/documents-light.png) | ![Documents — Dark Mode](frontend/public/screenshots/documents-dark.png) |

### Chat History

| Light Mode | Dark Mode |
| :---: | :---: |
| ![Chat History — Light Mode](frontend/public/screenshots/chat-history-light.png) | ![Chat History — Dark Mode](frontend/public/screenshots/chat-history-dark.png) |

### Settings

| Light Mode | Dark Mode |
| :---: | :---: |
| ![Settings — Light Mode](frontend/public/screenshots/settings-light.png) | ![Settings — Dark Mode](frontend/public/screenshots/settings-dark.png) |

---

## System Architecture

```text
                    User Message
                         |
                         v
              LLM Query Router (Groq)
          (intent + conversation context)
                         |
        +----------------+----------------+
        |                |                |
        v                v                v
  Conversation    General Knowledge   Document Query
 (no retrieval)    (no retrieval)          |
        |                |                 v
        |                |       +---------+---------+
        |                |       |                   |
        |                |       v                   v
        |                |  BM25 Sparse       Qdrant Dense
        |                |  (score > 0)     (MiniLM-L6-v2)
        |                |       |                   |
        |                |       +---------+---------+
        |                |                 |
        |                |                 v
        |                |     Reciprocal Rank Fusion
        |                |            (rrf_k = 60)
        |                |                 |
        |                |                 v
        |                |      Cross-Encoder Reranker
        |                |     (ms-marco-MiniLM-L-6-v2)
        |                |                 |
        |                |                 v
        |                |    Dedup + Top-K Selection
        |                |          (default k = 5)
        |                |                 |
        +----------------+-----------------+
                         |
                         v
                Groq LLM Generation
            (formatted Markdown response)
                         |
                         v
             Answer + Source Citations
```

### Document Ingestion Flow

1. Upload a PDF or TXT file via `POST /documents/upload` (validated up to 50 MB).
2. Extract text per page (`PyMuPDF` for PDFs, UTF-8 text loader for TXT files) with `document_id`, `file_name`, `source`, and 1-indexed `page` metadata.
3. Split text with `RecursiveCharacterTextSplitter` (`chunk_size = 500`, `chunk_overlap = 100`) and assign `chunk_id = "<document_id>_<idx>"`.
4. Embed chunks with `sentence-transformers/all-MiniLM-L6-v2` and persist vectors + metadata in local Qdrant (`backend/database/qdrant_db`).
5. Invalidate the cached BM25/hybrid index so subsequent queries immediately reflect uploads and deletions.

---

## Technology Stack

| Component | Technologies |
|---|---|
| **Frontend** | React 19, JavaScript, Vite, React Router |
| **Styling** | Tailwind CSS (Light & Dark Mode) |
| **Backend** | Python, FastAPI, Uvicorn, Pydantic |
| **LLM & Routing** | Groq API (`GROQ_MODEL`, e.g., `openai/gpt-oss-20b`) |
| **Document Parsing** | PyMuPDF (`pymupdf`), LangChain Text Splitters |
| **Embeddings** | `sentence-transformers/all-MiniLM-L6-v2` |
| **Sparse Retrieval** | `rank-bm25` (`BM25Okapi`) |
| **Vector Database** | Embedded Qdrant (`qdrant-client`, local storage) |
| **Fusion & Reranking** | Reciprocal Rank Fusion (RRF), `cross-encoder/ms-marco-MiniLM-L-6-v2` |
| **Application Database** | SQLite (conversations, messages, settings) |

---

## Project Structure

```text
AI-Knowledge-Assistant/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── routes/
│   │   │       ├── chat.py
│   │   │       ├── conversations.py
│   │   │       ├── dashboard.py
│   │   │       ├── documents.py
│   │   │       └── settings.py
│   │   ├── core/
│   │   │   └── config.py
│   │   ├── rag_engine/
│   │   │   ├── generation/
│   │   │   │   ├── llm.py
│   │   │   │   ├── prompts.py
│   │   │   │   └── router.py
│   │   │   ├── ingestion/
│   │   │   │   ├── chunking.py
│   │   │   │   └── loader.py
│   │   │   └── retrieval/
│   │   │       ├── dense_retriever.py
│   │   │       ├── hybrid_retriever.py
│   │   │       ├── reranker.py
│   │   │       └── sparse_retriever.py
│   │   ├── services/
│   │   │   ├── database.py
│   │   │   ├── document_service.py
│   │   │   ├── retrieval_service.py
│   │   │   └── vector_store.py
│   │   └── main.py
│   ├── database/                    # Created automatically (SQLite + local Qdrant)
│   ├── uploads/                     # Created automatically (uploaded PDF/TXT files)
│   ├── requirements.txt
│   └── test_retrieval.py
│
├── frontend/
│   ├── public/
│   │   └── screenshots/
│   │       ├── dashboard-light.png
│   │       ├── dashboard-dark.png
│   │       ├── chat-light.png
│   │       ├── chat-dark.png
│   │       ├── documents-light.png
│   │       ├── documents-dark.png
│   │       ├── chat-history-light.png
│   │       ├── chat-history-dark.png
│   │       ├── settings-light.png
│   │       └── settings-dark.png
│   ├── src/
│   │   ├── designs/
│   │   │   ├── ai_chat.html
│   │   │   ├── chat_history.html
│   │   │   ├── dashboard.html
│   │   │   ├── documents.html
│   │   │   └── settings.html
│   │   ├── App.jsx
│   │   ├── StitchPage.jsx
│   │   ├── index.css
│   │   └── main.jsx
│   ├── package.json
│   └── vite.config.js
│
├── .gitignore
├── requirements.txt
└── README.md
```

---

## Getting Started

### Prerequisites

- **Python 3.11+** (or compatible version for the project dependencies)
- **Node.js & npm**
- **Git**
- **Groq API key**

> **Note:** Qdrant runs in **embedded local mode** (`backend/database/qdrant_db`), so Docker Desktop is **not** required for local development.

### 1. Clone the Repository

```bash
git clone https://github.com/Vaishnavi-Kamboj/AI-Knowledge-Assistant.git
cd AI-Knowledge-Assistant
```

### 2. Backend Setup

```bash
cd backend
python -m venv venv
```

Activate the virtual environment:

- **Windows (PowerShell):**
  ```powershell
  .\venv\Scripts\Activate.ps1
  ```
- **macOS / Linux:**
  ```bash
  source venv/bin/activate
  ```

Install dependencies:

```bash
pip install -r requirements.txt
```

### 3. Configure Environment Variables

Create a `.env` file inside the `backend/` directory:

```env
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-20b
```

| Variable | Description |
|---|---|
| `GROQ_API_KEY` | Your Groq API key used for query routing and answer generation. |
| `GROQ_MODEL` | Supported Groq chat model identifier (e.g., `openai/gpt-oss-20b`). |

**Important:** Never commit your `.env` file or expose API keys publicly.

Retrieval defaults (`DEFAULT_TOP_K = 5`, `DEFAULT_FETCH_K = 10`, `SUMMARY_TOP_K = 8`, `RRF_K = 60`, `CHUNK_SIZE = 500`, `CHUNK_OVERLAP = 100`) live in `backend/app/core/config.py`, and `retrieval_top_k` (`1–20`) can also be updated at runtime via `PUT /settings/`.

### 4. Run the Backend

From the `backend/` directory (with the virtual environment active):

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- **Backend API:** `http://127.0.0.1:8000`
- **Swagger Docs:** `http://127.0.0.1:8000/docs`
- **Health Check:** `http://127.0.0.1:8000/health`

### 5. Run the Frontend

Open a second terminal and run:

```bash
cd frontend
npm install
npm run dev
```

- **Frontend App:** `http://localhost:5173`

---

## Key API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Backend health check |
| `POST` | `/documents/upload` | Upload, parse, chunk, and index a PDF/TXT document |
| `GET` | `/documents/` | List all indexed documents with metadata |
| `GET` | `/documents/{document_id}/file` | Serve the original uploaded file inline |
| `DELETE` | `/documents/{document_id}` | Delete a document from Qdrant, cache, and disk |
| `POST` | `/chat/` | Route query (conversation / general / RAG) and return formatted answer + citations |
| `GET` | `/conversations/` | List saved conversations with message counts and cited document names |
| `GET` | `/conversations/{id}` | Fetch a conversation and its messages |
| `POST` | `/conversations/{id}/open-in-new-chat` | Clone a conversation into a new independent chat preserving context |
| `PATCH` | `/conversations/{id}` | Rename a conversation |
| `DELETE` | `/conversations/{id}` | Delete a single conversation |
| `DELETE` | `/conversations/` | Clear all conversations |
| `GET` | `/dashboard/stats` | Return workspace stats, recent documents, and recent conversations |
| `GET` / `PUT` | `/settings/` | Fetch or update persistent settings (including `retrieval_top_k`) |
| `GET` | `/settings/info` | Return non-secret runtime model and retrieval configuration |

---

## Future Improvements

- True token-by-token streaming responses for chat answers.
- Support for additional document formats (DOCX, Markdown, CSV).
- Multi-document evaluation suite with larger labeled test corpora.
- Dark mode contrast fix for native `<select>` controls on the Settings page.
- UI controls on the Settings page for adjusting `retrieval_top_k`.
- User authentication, access control, and cloud deployment support.

---

## Author

**Vaishnavi Kamboj**

B.Tech Student | AI/ML & Software Development

GitHub: [Vaishnavi-Kamboj](https://github.com/Vaishnavi-Kamboj)

---

If you find this project helpful, consider starring the repository!
