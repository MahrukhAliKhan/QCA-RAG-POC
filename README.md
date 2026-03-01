# Qatar Civil Aviation Regulation AI Assistant

A production-quality **Hybrid Graph RAG** Proof of Concept for Qatar Civil Aviation Regulations. Combines **Neo4j** (graph), **Azure AI Search** (vector), and **metadata filtering** for precise legal document retrieval.

## Architecture

```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│   Streamlit     │────▶│   FastAPI        │────▶│  Azure OpenAI   │
│   Frontend      │     │   Backend        │     │  (LLM+Embed)    │
└─────────────────┘     └────────┬─────────┘     └─────────────────┘
                                │
                    ┌───────────┼───────────┐
                    ▼           ▼           ▼
             ┌──────────┐ ┌──────────┐ ┌──────────┐
             │  Neo4j   │ │  Azure   │ │  Parser  │
             │  Graph   │ │  Search  │ │  Chunker │
             └──────────┘ └──────────┘ └──────────┘
```

## Features

- **Hierarchical PDF parsing**: Articles, Sections, Chapters, Rules (RA.XXXX), Definitions, Annex, Appendix
- **Legal-boundary chunking**: No random token splitting; chunks respect legal structure
- **Neo4j graph**: Regulation → Article → Section → Chapter → Rule; Rule → REFERENCES → Rule
- **Azure AI Search**: Vector index with metadata filters (article, section, chapter, type)
- **Query classification**: Rule-specific, definition, list rules, or general topic
- **Hybrid retrieval**: Vector search + graph expansion (parent, siblings, references)
- **GPT-4o response generation** with structured citations

## Project Structure

```
qcar_rag/
├── backend/
│   ├── main.py                 # FastAPI app
│   ├── config.py               # Settings from .env
│   ├── ingestion/
│   │   ├── parser.py           # PDF → structured JSON
│   │   ├── chunker.py          # Legal-boundary chunks
│   │   ├── graph_builder.py    # Neo4j graph creation
│   │   ├── vector_indexer.py   # Embeddings + Azure Search
│   ├── retrieval/
│   │   ├── query_classifier.py # Query type routing
│   │   ├── hybrid_retriever.py # Vector + Graph retrieval
│   ├── services/
│   │   ├── azure_openai.py     # LLM + embeddings
│   │   ├── azure_search.py     # Vector search
│   │   ├── neo4j_service.py   # Graph queries
├── frontend/
│   └── app.py                 # Streamlit UI
├── requirements.txt
├── .env.example
└── README.md
```

## Setup

### 1. Prerequisites

- Python 3.10+
- Neo4j (local or Aura)
- Azure OpenAI (gpt-4o, text-embedding-3-large)
- Azure AI Search

### 2. Install Dependencies

```bash
cd qcar_rag
pip install -r requirements.txt
```

### 3. Configure Environment

Copy `.env.example` to `.env` and fill in:

```env
# Azure OpenAI
AZURE_OPENAI_KEY=your_key
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/
AZURE_OPENAI_EMBEDDING_DEPLOYMENT=text-embedding-3-large
AZURE_OPENAI_CHAT_DEPLOYMENT=gpt-4o

# Azure AI Search
AZURE_SEARCH_ENDPOINT=https://your-search.search.windows.net
AZURE_SEARCH_KEY=your_key
AZURE_SEARCH_INDEX_NAME=qcar-vector-index

# Neo4j
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_password
```

### 4. Run Backend

```bash
cd qcar_rag
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

### 5. Run Frontend

```bash
cd qcar_rag
streamlit run frontend/app.py
```

## Expected PDF Format

The parser expects legal documents with structure markers:

- `Article 1` or `Article 1 - Title`
- `SECTION 1` or `SECTION 1 - Title`
- `CHAPTER 1` or `CHAPTER 1 - Title`
- `RA.3201` or `RA.3201 - Title` (rules)
- `ANNEX I` or `ANNEX I - Title`
- `APPENDIX A` or `APPENDIX A - Title`
- Definitions: `"Term" means ...`

## Usage

1. **Ingest PDF**: Upload a regulation PDF via the sidebar. The system will parse, chunk, build the graph, and index vectors.
2. **Ask questions**: Use the chat to ask about regulations. Examples:
   - "What does RA.3201 say?"
   - "Define aircraft"
   - "List rules under Chapter 2"
   - "What are the requirements for maintenance?"
3. **View graph**: Enter a rule ID (e.g., RA.3201) and click "Show Graph" to see relationships.

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/ingest` | Upload PDF, parse, chunk, store graph, index vectors |
| POST | `/query` | Query with hybrid retrieval; returns answer + sources |
| GET | `/graph/{rule_id}` | Graph neighborhood for rule |

## Query Types

| Query pattern | Example | Retrieval |
|--------------|---------|-----------|
| RA.XXXX | "What does RA.3201 say?" | Direct graph lookup |
| define / what is | "Define aircraft" | Definition lookup |
| list rules under | "List rules under Chapter 2" | Graph traversal |
| General | "Maintenance requirements" | Vector + Graph |

## License

Proof of Concept for Qatar Civil Aviation Authority.
