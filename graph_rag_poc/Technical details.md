# Technical Details — Graph-Enhanced Hybrid RAG POC

This document explains **how to fix pip install issues**, **how Neo4j works (free, no paid account needed)**, and **how every script and step in the system works**.

---

## 1. Fixing `pip install -r requirements.txt` Issues

### What goes wrong

On **Windows**, with **Python 3.14** (or very new Python), you may see:

- **PyMuPDF**: “Unable to find Visual Studio” — PyMuPDF builds from C and needs **Visual Studio Build Tools** when no pre-built wheel exists for your Python version.
- **pydantic-core**: “Rust not found” or “Cargo not on PATH” — pydantic-core is built in Rust; with Python 3.14 there may be no wheel, so pip tries to compile and needs **Rust**.

So the failures are **not** because of pip itself, but because some packages have **no pre-built wheel** for your Python version and then require **native build tools** (Visual Studio or Rust).

### Recommended fix: use Python 3.10, 3.11, or 3.12

Use a **supported Python version** so that all dependencies install from **wheels** (no compiler needed):

1. Install **Python 3.10, 3.11, or 3.12** from [python.org](https://www.python.org/downloads/) or, on Windows, run `py install 3.12` (or 3.11/3.10) if the Python launcher is installed.
2. Create a new virtual environment with that Python:
   ```powershell
   cd "c:\AppLab\Qatar Civil Aviation Project\graph_rag_poc"
   py -3.12 -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
   (Use `py -3.11` or `py -3.10` if you don’t have 3.12.)

3. If you **must** stay on Python 3.14:
   - Either install [Visual Studio Build Tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/) and [Rust (rustup)](https://rustup.rs/) and retry `pip install -r requirements.txt`,  
   - Or accept that some packages may still fail until they publish 3.14 wheels.

### PDF library change (already done in this project)

The project uses **pdfminer.six** for PDF parsing instead of PyMuPDF. pdfminer.six is **pure Python**, so it does **not** require Visual Studio or any C compiler. That removes one common source of install failure. If you prefer PyMuPDF later, use Python 3.10–3.12 and run: `pip install pymupdf` (and you would need to change the parser code back to use `fitz`).

---

## 2. Neo4j: Free or Paid? Do You Need an Account?

### Short answers

- **Neo4j Community Edition** is **free and open source**.
- You **do not need a paid account** to run Neo4j **on your own machine** (local or server you control).
- You **do not need to create a Neo4j “cloud account”** for local development. You only need a **username and password** that **you** set when you install Neo4j (e.g. user `neo4j` and a password you choose).

### Ways to run Neo4j (all free for this POC)

| Option | What it is | Account? |
|--------|------------|----------|
| **Neo4j Desktop** | GUI app; installs and runs Neo4j locally | Free download; optional free Neo4j account to download the app only |
| **Neo4j Community Edition (manual)** | Download the server, run it yourself | No account; just download the archive |
| **Docker** | Run Neo4j in a container | No account; only Docker installed |
| **Neo4j Aura (cloud)** | Neo4j’s hosted DB | Free tier available; requires free Neo4j account |

For this POC, **local is enough**: Neo4j Desktop or Docker.

### Option A: Neo4j Desktop (simplest on Windows)

1. Go to [Neo4j Download](https://neo4j.com/download/).
2. Download **Neo4j Desktop** for Windows and install it.
3. Open Neo4j Desktop. You may be asked to “Sign in” or “Create account” — you can create a **free** account only to use the Desktop app, or check if there is a “Skip” / use without account (varies by version).
4. Create a **Local DBMS** (e.g. “Neo4j 5.x”), set a **password** (e.g. `yourpassword`), and **Start** it.
5. Bolt URL is usually **`bolt://localhost:7687`**, user **`neo4j`**, password = what you set.

No payment required; Community Edition is free.

### Option B: Docker (no Neo4j account)

If you have Docker:

```powershell
docker run -d --name neo4j -p 7474:7474 -p 7687:7687 -e NEO4J_AUTH=neo4j/yourpassword neo4j:5-community
```

- **Bolt:** `bolt://localhost:7687`  
- **User:** `neo4j`  
- **Password:** `yourpassword`

Use the same values in your `.env` (see below). No Neo4j account needed.

### What to put in `.env`

After Neo4j is running (Desktop or Docker), set in your project’s `.env`:

```env
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=yourpassword
```

Replace `yourpassword` with the password you set in Neo4j Desktop or in `NEO4J_AUTH` for Docker.

### If you don’t have Neo4j yet

- The **API and Streamlit app will still start**; at startup you’ll see a log like: “Neo4j not configured (NEO4J_PASSWORD unset), skipping graph startup.”
- **Query** will work up to the step that needs the graph; if graph expansion is required and Neo4j isn’t configured, that part will fail. So for full behaviour (including graph expansion), you need Neo4j running and `.env` set.

---

## 3. High-Level Architecture

The system has two big parts:

1. **Ingestion**  
   PDF → text → structure (articles/clauses) → references → chunks → embeddings → **Azure AI Search** index + **Neo4j** graph.

2. **Retrieval / query**  
   User question → **Hybrid search** (Azure AI Search) → **Graph expansion** (Neo4j) → **Merge + rerank** (Azure OpenAI) → **Answer** (Azure OpenAI).

Everything that talks to external services uses **environment variables** (see `.env` and Section 4). Logging is done with the standard `logging` module; level is controlled by `LOG_LEVEL`.

---

## 4. Configuration (`app/config.py`)

### What it does

- Loads **environment variables** from `.env` (via `python-dotenv`).
- Exposes **settings classes** and a **shared Neo4j client** so the rest of the app doesn’t read env vars or create drivers everywhere.

### What’s inside

- **AzureOpenAISettings**  
  - `endpoint`, `api_key`, `api_version`, `chat_deployment` (e.g. gpt-4o), `embedding_deployment` (e.g. text-embedding-3-large).

- **AzureSearchSettings**  
  - `endpoint`, `api_key`, `index_name` (e.g. regulation-chunks).

- **Neo4jSettings**  
  - `uri` (e.g. bolt://localhost:7687), `user` (e.g. neo4j), `password`.

- **AppSettings**  
  - Aggregates the above; also `environment`, `log_level`.

- **Neo4jClient**  
  - Wraps `GraphDatabase.driver(uri, auth=(user, password))`.
  - **`execute(query, parameters)`**: runs a Cypher query, returns a list of record dicts.
  - **`verify_connectivity()`**: checks that the DB is reachable.
  - **`close()`**: closes the driver.

- **get_neo4j_client()**  
  - Returns a **cached** Neo4jClient (one driver per process). Used by graph builder, graph expansion, and startup index creation.

All settings are read from `os.getenv(...)` with sensible defaults where it makes sense (e.g. Neo4j URI and user).

---

## 5. Data Models (`app/models/schema.py`)

### What it does

Defines **Pydantic** models used across ingestion and retrieval so that articles, clauses, chunks, and API request/response shapes are consistent.

### Main models

- **SubClause** – label (e.g. "a") and text.
- **Clause** – clause_number, text, list of SubClause.
- **Article** – article_number, title, list of Clause.
- **ReferenceInfo** – clause_id and list of reference strings (e.g. "Article 12", "7.3").
- **Chunk** – chunk_id, text, article, clause, references, optional embedding.
- **QueryRequest** – question, optional top_k (for API).
- **RetrievedChunk** – chunk_id, text, score, article, clause, references, source (e.g. "hybrid", "graph").
- **QueryAnswer** – answer string and context_chunks (list of RetrievedChunk).

These are used by the ingestion pipeline (structure, chunking, search upload) and by the retrieval pipeline (search, graph, rerank, API response).

---

## 6. Ingestion Pipeline (Step-by-Step)

Ingestion turns one PDF into:

- **Azure AI Search**: index of text chunks + vector embeddings (and metadata).
- **Neo4j**: graph of Articles, Clauses, Chunks and HAS_CLAUSE, HAS_CHUNK, REFERENCES.

You run these steps yourself (e.g. from a script or notebook); the FastAPI app does **not** run ingestion automatically.

### Step 1: PDF parsing — `app/ingestion/pdf_parser.py`

- **Input:** Path to a PDF (e.g. `data/regulation.pdf`).
- **Output:** One string = full document text, page by page, in order.
- **How it works:**
  - Uses **pdfminer.six**: `extract_pages(pdf_path)` yields each page; for each page it collects text from `LTTextContainer` elements and joins them.
  - Applies **`_clean_page_text`**: normalizes spaces, keeps paragraph breaks, drops excessive blank lines.
- **No Azure or Neo4j**; pure file + PDF parsing.

### Step 2: Structure extraction — `app/ingestion/structure_extractor.py`

- **Input:** Raw document text (from Step 1).
- **Output:** List of **Article** objects; each has clauses, each clause can have sub_clauses.
- **How it works:**
  - **Regex-based** (no LLM):
    - Lines like `Article 5` or `Article 5 : Title here` → new Article.
    - Lines like `5.1` or `5.2` at start of line → new Clause under current Article.
    - In clause body, patterns like `(a)`, `(b)` → SubClause.
  - Flushes the “current clause” when the next article or clause starts; at the end, flushes the last clause.
- **Result:** Hierarchical structure only from the text; no external API.

### Step 3: Reference extraction — `app/ingestion/reference_extractor.py`

- **Input:** List of Article (with clauses).
- **Output:** List of **ReferenceInfo**: for each clause, list of reference strings (e.g. "Article 12", "7.3", "Regulation 5").
- **How it works:**
  - For each clause, runs **regex** on `clause.text`:
    - `Article \d+` → "Article X"
    - `\d+\.\d+` → clause ref (e.g. "7.3"), excluding the clause’s own number
    - `Regulation \d+` → "Regulation X"
  - Deduplicates and keeps order.
- **Used later** by chunker (metadata) and graph builder (REFERENCES edges).

### Step 4: Chunking — `app/ingestion/chunker.py`

- **Input:** List of Article; optional dict mapping clause_id → list of reference strings (from Step 3).
- **Output:** List of **Chunk**: each has chunk_id, text, article, clause, references (no embedding yet).
- **How it works:**
  - **Paragraph-level** chunking: for each clause, splits its text by blank lines into paragraphs. Each paragraph becomes one chunk.
  - **Chunk ID:** `A{article}_C{clause}_P{index}` (e.g. A5_C5.2_P1).
  - No fixed token size; structure is respected.

### Step 5: Embeddings — `app/ingestion/embedding_generator.py`

- **Input:** List of Chunk (with text).
- **Output:** Same chunks with **embedding** (list of floats) filled using Azure OpenAI.
- **How it works:**
  - Uses **Azure OpenAI** embedding deployment (e.g. text-embedding-3-large).
  - Sends chunk texts in one batch (or single call); assigns each returned vector to the corresponding chunk.
- **Requires:** Azure OpenAI env vars set.

### Step 6: Azure AI Search index and upload — `app/ingestion/azure_search_uploader.py`

- **Input:** Chunks **with embeddings**; vector dimension (e.g. from first chunk’s embedding length).
- **What it does:**
  - **Index:** Creates/updates an index with fields: chunk_id (key), text (searchable), article/clause (filterable), references (searchable collection), embedding (vector). Configures vector search (e.g. HNSW) and semantic configuration for “regulation-semantic-config”.
  - **Upload:** Sends each chunk as a document (chunk_id, text, article, clause, references, embedding).
- **Requires:** Azure AI Search env vars set.

### Step 7: Neo4j graph build — `app/ingestion/graph_builder.py`

- **Input:** List of Article; list of Chunk (with clause, article, references).
- **What it does:** Connects to Neo4j (via **get_neo4j_client()**) and runs **Cypher** with **MERGE** so runs are idempotent:
  - **Nodes:**  
    - Article: `article_number`, `title`.  
    - Clause: `clause_id`, `article_number`, `text`.  
    - Chunk: `chunk_id`, `clause_id`, `article_number`, `text`.
  - **Structural relationships:**  
    - (Article)-[:HAS_CLAUSE]->(Clause)  
    - (Clause)-[:HAS_CHUNK]->(Chunk)
  - **Reference relationships:**  
    - From each chunk’s clause to referenced clauses: (Clause)-[:REFERENCES]->(Clause)  
    - From each chunk’s clause to referenced articles: (Clause)-[:REFERENCES]->(Article)
- **Requires:** Neo4j running and `.env` (NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD) set.

---

## 7. Retrieval Pipeline (What Happens on Each Query)

When a user sends a question to **POST /query**, the following runs in order.

### Step 1: Hybrid search — `app/retrieval/hybrid_search.py`

- **Input:** User question string; top_k (e.g. 5).
- **Output:** List of **RetrievedChunk** (chunk_id, text, score, article, clause, references, source="hybrid").
- **How it works:**
  - Gets a **query embedding** from Azure OpenAI (same embedding model as ingestion).
  - Calls **Azure AI Search** with:  
    - `search_text` = question (keyword),  
    - `vector` = query embedding on the `embedding` field,  
    - `query_type="semantic"` and the regulation semantic config.  
  - Takes top_k results and maps each to RetrievedChunk with `@search.score`.
- **Requires:** Azure OpenAI + Azure AI Search configured.

### Step 2: Graph expansion — `app/retrieval/graph_expansion.py`

- **Input:** List of RetrievedChunk from hybrid search; max_depth (1 or 2).
- **Output:** Additional **RetrievedChunk** with source="graph" (and possibly "graph" for nodes that are only from the graph).
- **How it works:**
  - Collects **clause_id** from the hybrid chunks.
  - For each clause_id, runs **Neo4j Cypher**:
    - **1-hop:**  
      - (Clause)-[:REFERENCES]->(related) and (parent:Article)-[:HAS_CLAUSE]->(c).  
      - Returns related Clause/Article nodes and parent Article.
    - **2-hop (if max_depth >= 2):**  
      - (c)-[:REFERENCES*1..2]->(related), DISTINCT related.
  - Converts each node to RetrievedChunk (using clause_id, article_number, text/title); deduplicates by a single key (clause or article id).
- **Requires:** Neo4j running and configured. Uses indexes on clause_id and article_number to avoid full scans.

### Step 3: Merge and rerank — `app/retrieval/reranker.py`

- **Input:** User question; hybrid_results; graph_results; top_k.
- **Output:** Top-k **RetrievedChunk** after merging and LLM rerank.
- **How it works:**
  - **Merge:** Puts all chunks from hybrid + graph into one dict keyed by chunk_id; keeps higher score and can set source to "hybrid+graph" if same chunk came from both.
  - **Rerank:** Sends the user query and the list of candidates (chunk_id, text, article, clause, source) to **Azure OpenAI** with a prompt that says: “Return a JSON list of chunk_ids ordered by relevance.”
  - Parses the model’s JSON list and assigns new scores by rank position; returns the top_k by this score.
- **Requires:** Azure OpenAI (chat deployment).

### Step 4: Build context and answer — `app/main.py`

- **Input:** User question; reranked list of RetrievedChunk.
- **What it does:**
  - Builds one **context string** from the chunks (e.g. “[Article X | Clause Y | Source]” + text for each).
  - Sends to **Azure OpenAI** chat with a system prompt: answer only from context, cite articles/clauses, say if not in context.
  - Returns **QueryAnswer**: answer text + context_chunks.
- **Requires:** Azure OpenAI (chat deployment).

---

## 8. FastAPI App and Startup (`app/main.py`)

### Endpoints

- **GET /health**  
  - Returns `{"status": "ok"}`. No Neo4j or Azure calls.

- **POST /query**  
  - Body: `QueryRequest` (question, optional top_k).  
  - Runs: hybrid search → graph expansion → merge & rerank → build context → LLM answer.  
  - Returns: `QueryAnswer` (answer, context_chunks).

### Startup (lifespan)

- On **startup:**  
  - If `NEO4J_PASSWORD` is set: gets Neo4j client, calls **verify_connectivity()**, then runs:
    - `CREATE INDEX clause_id_index IF NOT EXISTS FOR (c:Clause) ON (c.clause_id)`
    - `CREATE INDEX article_number_index IF NOT EXISTS FOR (a:Article) ON (a.article_number)`
  - If `NEO4J_PASSWORD` is not set: logs that Neo4j is skipped.
- **No Azure calls** at startup; Azure is used only when a query is made or when you run ingestion.

---

## 9. Streamlit Frontend (`streamlit_app.py`)

- Reads **RAG_API_URL** from env (default `http://localhost:8000/query`).
- Provides a text area for the question and a slider for top_k.
- On “Ask”: **POST**s `{"question": ..., "top_k": ...}` to that URL.
- Displays the **answer** and the **context chunks** (expandable, with chunk_id, article, clause, source, references).

So the frontend only talks to your FastAPI backend; it does not call Azure or Neo4j directly.

---

## 10. Summary Table

| Component | Script / place | What it uses | What it does |
|-----------|----------------|--------------|--------------|
| Config | `app/config.py` | .env | Loads settings; provides Neo4j client |
| Models | `app/models/schema.py` | — | Pydantic models for articles, chunks, API |
| PDF parsing | `app/ingestion/pdf_parser.py` | pdfminer.six | PDF → one text string |
| Structure | `app/ingestion/structure_extractor.py` | regex | Text → Articles/Clauses/SubClauses |
| References | `app/ingestion/reference_extractor.py` | regex | Clauses → reference list |
| Chunking | `app/ingestion/chunker.py` | — | Articles + refs → Chunks (paragraph) |
| Embeddings | `app/ingestion/embedding_generator.py` | Azure OpenAI | Chunks → chunks with vectors |
| Search index | `app/ingestion/azure_search_uploader.py` | Azure AI Search | Create index; upload chunks |
| Graph | `app/ingestion/graph_builder.py` | Neo4j | Articles + Chunks → graph (MERGE) |
| Hybrid search | `app/retrieval/hybrid_search.py` | Azure OpenAI + Azure AI Search | Query → top-k chunks |
| Graph expansion | `app/retrieval/graph_expansion.py` | Neo4j | Chunks → extra related chunks (1–2 hop) |
| Rerank | `app/retrieval/reranker.py` | Azure OpenAI | Merge + LLM rank → top-k |
| API | `app/main.py` | All of the above | Startup indexes; POST /query pipeline |
| UI | `streamlit_app.py` | FastAPI URL | Sends question; shows answer and context |

---

## 11. Quick validation checklist

1. **Python:** Use 3.10, 3.11, or 3.12; create venv; `pip install -r requirements.txt` (no Visual Studio/Rust needed for the default stack).
2. **Neo4j:** Install via Neo4j Desktop or Docker; set `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` in `.env`. No paid account for local.
3. **Ingestion:** Run the 7 steps (PDF → structure → refs → chunks → embed → search upload → graph build); then check Azure Search and Neo4j for data.
4. **Query:** Start API; call POST /query; confirm answer and context_chunks; optionally run Streamlit and test from the UI.

If you hit a specific error (e.g. from pip, Neo4j, or Azure), the message usually indicates which layer failed (install, Neo4j connection, Search, or OpenAI).
