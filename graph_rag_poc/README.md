## Graph-Enhanced Hybrid RAG POC (Azure)

This project is a proof-of-concept Graph-Enhanced Hybrid RAG system for **regulatory documents** (articles, clauses, sub-clauses, and cross references) using **Azure** services.

### Architecture Overview

- **Ingestion pipeline** (`app/ingestion/`):
  - `pdf_parser.py`: extract cleaned text from `data/regulation.pdf` using pdfminer.six.
  - `structure_extractor.py`: regex-based detection of Articles, Clauses, and Sub-clauses, outputting a structured hierarchy.
  - `reference_extractor.py`: regex-based reference extraction for each clause (`Article X`, `X.Y`, `Regulation X`).
  - `chunker.py`: paragraph-level chunking, preserving regulatory hierarchy.
  - `embedding_generator.py`: Azure OpenAI `text-embedding-3-large` embeddings per chunk.
  - `azure_search_uploader.py`: create Azure AI Search index and upload embedded chunks.
  - `graph_builder.py`: build a Neo4j graph of Articles, Clauses, Chunks, and `REFERENCES` relationships.

- **Retrieval pipeline** (`app/retrieval/`):
  - `hybrid_search.py`: Azure AI Search hybrid retrieval (vector + keyword + semantic).
  - `graph_expansion.py`: Neo4j Cypher traversals for 1–2 hop expansion around retrieved clauses.
  - `reranker.py`: merge vector and graph results, LLM-based reranking via Azure OpenAI.

- **Serving**:
  - `app/main.py`: FastAPI app exposing `POST /query` with the full hybrid + graph + rerank + answer pipeline.
  - `streamlit_app.py`: Streamlit frontend talking to the FastAPI backend.

- **Shared models / config**:
  - `app/config.py`: environment-driven configuration (Azure OpenAI, Azure Search, Neo4j).
  - `app/models/schema.py`: Pydantic models for articles, clauses, chunks, requests, and responses.

Logging is enabled across modules and uses environment-controlled log level (`LOG_LEVEL`).

### Project Structure

- `app/`
  - `main.py` – FastAPI query endpoint.
  - `config.py` – centralized settings from environment variables.
  - `ingestion/` – ingestion and indexing pipeline.
  - `retrieval/` – search, graph expansion, and reranking.
  - `models/schema.py` – Pydantic models.
- `data/`
  - `regulation.pdf` – source regulation document (you provide this).
- `.env` – environment variables (sample values).
- `requirements.txt` – Python dependencies.
- `streamlit_app.py` – Streamlit UI.

### Azure Resources Required

- **Azure OpenAI**
  - Deployed chat model (e.g., `gpt-4o`) for answering and reranking.
  - Deployed embedding model `text-embedding-3-large`.

- **Azure AI Search**
  - Search service with an index for regulation chunks.
  - Vector search + semantic search enabled.

- **Neo4j (Community Edition)**
  - Graph database for Articles, Clauses, Chunks, and cross-references (REFERENCES edges).

### Environment Variables

Configured via `.env` (already included as a template):

- **General**
  - `APP_ENV` – `development` or `production`.
  - `LOG_LEVEL` – e.g., `INFO`, `DEBUG`.

- **Azure OpenAI**
  - `AZURE_OPENAI_ENDPOINT`
  - `AZURE_OPENAI_API_KEY`
  - `AZURE_OPENAI_API_VERSION` (e.g., `2024-05-01-preview`)
  - `AZURE_OPENAI_CHAT_DEPLOYMENT` (e.g., `gpt-4o`)
  - `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` (`text-embedding-3-large`)

- **Azure AI Search**
  - `AZURE_SEARCH_ENDPOINT`
  - `AZURE_SEARCH_API_KEY`
  - `AZURE_SEARCH_INDEX_NAME` (e.g., `regulation-chunks`)

- **Neo4j**
  - `NEO4J_URI` (e.g. `bolt://localhost:7687`)
  - `NEO4J_USER` (e.g. `neo4j`)
  - `NEO4J_PASSWORD`

- **Frontend**
  - `RAG_API_URL` – URL to FastAPI, default `http://localhost:8000/query`.

### Setup & Installation

1. **Use Python 3.10, 3.11, or 3.12** (recommended). Python 3.14 can require Visual Studio/Rust for some packages. Create and activate virtual environment:

```powershell
cd "c:\AppLab\Qatar Civil Aviation Project\graph_rag_poc"
py -3.12 -m venv .venv
.venv\Scripts\activate
```

2. **Install dependencies**

```powershell
pip install -r requirements.txt
```

If install fails with "Visual Studio" or "Rust" errors, see **Technical details.md** (Section 1) for the fix.

3. **Configure environment**

- Copy `.env` and fill in all Azure keys and endpoints.
- Place your regulation PDF as `data/regulation.pdf`.

### Ingestion Pipeline – Step by Step

Below is a typical ingestion script workflow you can run from a notebook or a new `ingest.py` script:

1. **Parse PDF**

```python
from pathlib import Path
from app.ingestion.pdf_parser import extract_text_from_pdf

raw_text = extract_text_from_pdf(Path("data/regulation.pdf"))
```

2. **Extract structure**

```python
from app.ingestion.structure_extractor import extract_structure

articles = extract_structure(raw_text)
```

3. **Extract cross-references**

```python
from app.ingestion.reference_extractor import extract_references

references = extract_references(articles)
ref_map = {r.clause_id: r.references for r in references}
```

4. **Chunk into paragraph-level units**

```python
from app.ingestion.chunker import chunk_articles

chunks = chunk_articles(articles, references_by_clause=ref_map)
```

5. **Generate embeddings**

```python
from app.ingestion.embedding_generator import embed_chunks

chunks = embed_chunks(chunks)
vector_dim = len(chunks[0].embedding)
```

6. **Create Azure AI Search index and upload**

```python
from app.ingestion.azure_search_uploader import create_or_update_index, upload_chunks

create_or_update_index(vector_dimensions=vector_dim)
upload_chunks(chunks)
```

7. **Build Neo4j graph**

```python
from app.ingestion.graph_builder import build_graph

build_graph(articles, chunks)
```

This completes indexing and graph construction.

### Running the FastAPI Backend

Start the API (from project root):

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**Health check:**

```bash
curl http://localhost:8000/health
```

### Query Endpoint

- **Endpoint**: `POST /query`
- **Request body**:

```json
{
  "question": "What are pilot licensing requirements?",
  "top_k": 5
}
```

- **Sample curl request**:

```bash
curl -X POST "http://localhost:8000/query" ^
  -H "Content-Type: application/json" ^
  -d "{\"question\": \"What are pilot licensing requirements?\", \"top_k\": 5}"
```

- **Response**:
  - `answer`: final answer from Azure OpenAI.
  - `context_chunks`: list of chunks (article, clause, text, source, score) used as context.

### Running the Streamlit Frontend

From project root:

```bash
streamlit run streamlit_app.py
```

Make sure `RAG_API_URL` in `.env` points to your FastAPI instance (`http://localhost:8000/query` by default).

### Retrieval & Graph Expansion Details

- **Hybrid Search** (`app/retrieval/hybrid_search.py`):
  - Uses Azure AI Search with:
    - Text query (`search_text`)
    - Vector similarity (`Vector` with embeddings)
    - Semantic configuration (`regulation-semantic-config`)
  - Returns top-k `RetrievedChunk` objects with scores and metadata.

- **Graph Expansion** (`app/retrieval/graph_expansion.py`):
  - For each clause in the retrieved chunks:
    - `out('REFERENCES')` to get referenced Articles/Clauses.
    - `in('HAS_CLAUSE')` to get parent Article.
    - Optional second hop via references when `max_depth >= 2`.

- **Reranking** (`app/retrieval/reranker.py`):
  - Combines hybrid and graph results, deduplicates on `chunk_id`.
  - Uses Azure OpenAI with a ranking prompt:
    - Returns an ordered list of `chunk_id`s.
  - Final top-N used for context in `app/main.py`.

### Design Considerations

- **Environment variables** drive all secrets and endpoints (no keys in code).
- **Logging** is consistent across ingestion and retrieval.
- **Idempotent graph building** uses Neo4j Cypher MERGE to avoid duplicate nodes/edges.
- **Token control**:
  - Chunking at paragraph level.
  - Limited `top_k` and graph `max_depth`.
- **Modularity**:
  - Clean separation of ingestion vs. retrieval vs. serving.

### Optional Evaluation Script (Idea)

For evaluation (not implemented here, but easy to add):

- Create `eval.py` with:
  - A set of queries + gold clauses.
  - Pipeline A: hybrid-only (no graph expansion).
  - Pipeline B: hybrid + graph + rerank.
  - Measure:
    - Recall@k (whether gold clause appears in top-k).
    - MRR / NDCG-style metrics.
  - Compare performance to quantify graph-enhanced gains.

