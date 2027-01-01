# AI Knowledge Assistant

An AI-powered document question-answering application built using **Hybrid Retrieval-Augmented Generation (RAG)**. Upload your documents, ask questions in natural language, and receive context-aware answers with source citations.

The system combines sparse retrieval, dense vector search, Reciprocal Rank Fusion (RRF), and Cross-Encoder Reranking to improve document retrieval before generating answers using an LLM.

## Overview

AI Knowledge Assistant allows users to interact with their documents through an intelligent chat interface. Instead of manually searching through lengthy documents, users can upload files and ask questions to retrieve relevant information.

## Key Features

- **Document Management:** Upload, view, search, and delete PDF and TXT documents.
- **Hybrid Retrieval:** Combines BM25 sparse retrieval and dense vector retrieval.
- **Reciprocal Rank Fusion:** Merges results from multiple retrieval methods.
- **Cross-Encoder Reranking:** Reorders retrieved passages based on query relevance.
- **AI-Powered Answers:** Generates contextual answers using the Groq LLM API.
- **Source Citations:** Displays document references supporting generated answers.
- **Conversation History:** Stores and manages previous conversations.
- **Dashboard:** Provides an overview of documents, conversations, and activity.
- **Settings:** Supports persistent application preferences.
- **Full-Stack Interface:** React frontend integrated with a FastAPI backend.

## RAG Architecture

The application follows a Hybrid RAG pipeline:

1. **Document Ingestion:** Upload and extract text from PDF and TXT files.
2. **Text Chunking:** Split extracted text into smaller chunks for retrieval.
3. **Dense Retrieval:** Retrieve semantically relevant chunks using vector embeddings.
4. **Sparse Retrieval:** Retrieve keyword-relevant chunks using BM25.
5. **Hybrid Search:** Combine retrieval results using Reciprocal Rank Fusion (RRF).
6. **Reranking:** Apply a Cross-Encoder to improve the relevance of retrieved passages.
7. **Answer Generation:** Pass the relevant context to the LLM to generate an answer.
8. **Source Attribution:** Return references to the documents used for answering.

## Technology Stack

| Component | Technologies |
|---|---|
| Frontend | React, JavaScript, Vite |
| Styling | Tailwind CSS |
| Backend | Python, FastAPI |
| LLM | Groq API |
| Retrieval | BM25, Dense Vector Search |
| Ranking | Reciprocal Rank Fusion, Cross-Encoder |
| Vector Database | Qdrant |
| Application Database | SQLite |
| API Communication | REST API |

## Project Structure

```text
AI-Knowledge-Assistant/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── routes/
│   │   ├── core/
│   │   ├── database/
│   │   ├── rag_engine/
│   │   │   ├── generation/
│   │   │   ├── ingestion/
│   │   │   └── retrieval/
│   │   ├── schemas/
│   │   └── services/
│   │
│   ├── requirements.txt
│   └── test_retrieval.py
│
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── designs/
│   │   ├── assets/
│   │   ├── App.jsx
│   │   └── StitchPage.jsx
│   ├── package.json
│   └── vite.config.js
│
├── .gitignore
└── README.md
```

## Getting Started

### Prerequisites

Make sure you have installed:

- Python 3.11 or compatible version supported by the project dependencies
- Node.js and npm
- Docker Desktop
- Git
- Groq API key

### 1. Clone the Repository

```bash
git clone https://github.com/Vaishnavi-Kamboj/AI-Knowledge-Assistant.git

cd AI-Knowledge-Assistant
```

### 2. Backend Setup

Navigate to the backend directory:

```bash
cd backend
```

Create a virtual environment:

```bash
python -m venv venv
```

Activate it on Windows:

```powershell
.\venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

### 3. Configure Environment Variables

Create a `.env` file inside the `backend` directory:

```env
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=your_supported_groq_model
```

Add any additional environment configuration required by the backend, including Qdrant connection settings if applicable.

**Important:** Never commit your `.env` file or expose API keys publicly.

### 4. Start the Backend

From the `backend` directory:

```bash
uvicorn app.main:app --reload
```

Backend API:

`http://127.0.0.1:8000`

API documentation:

`http://127.0.0.1:8000/docs`

### 5. Frontend Setup

Open another terminal and navigate to the frontend directory:

```bash
cd frontend
```

Install dependencies:

```bash
npm install
```

Start the development server:

```bash
npm run dev
```

Frontend:

`http://localhost:5173`

### 6. Qdrant Setup

Ensure Docker Desktop is running and the Qdrant service is available using the connection configuration expected by the backend.

The vector database is used to store and retrieve document embeddings.

## Application Workflow

```text
          User
           |
           v
     Upload Document
           |
           v
    Document Ingestion
           |
           v
      Text Chunking
           |
           v
    +------+------+
    |             |
    v             v
Dense Search   BM25 Search
    |             |
    +------+------+
           |
           v
    Reciprocal Rank
       Fusion
           |
           v
  Cross-Encoder Reranking
           |
           v
      Relevant Context
           |
           v
       Groq LLM
           |
           v
   Answer + Citations
```

## Future Improvements

- Streaming responses for improved chat experience.
- Support for additional document formats.
- Advanced retrieval evaluation and optimization.
- User authentication and access control.
- Cloud deployment and scalable document storage.
- Improved monitoring and error handling.

## Author

**Vaishnavi Kamboj**

B.Tech Student | AI/ML & Software Development

GitHub: [Vaishnavi-Kamboj](https://github.com/Vaishnavi-Kamboj)

---

⭐ If you find this project interesting, consider starring the repository!