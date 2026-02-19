""" Main file code """
#Import libraries
import logging
import os
from contextlib import asynccontextmanager
from typing import List
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from openai import AzureOpenAI 
from app.config import get_azure_openai_settings, get_neo4j_client, get_neo4j_settings
from app.models.schema import QueryAnswer, QueryRequest, RetrievedChunk
from app.retrieval.graph_expansion import expand_via_graph
from app.retrieval.hybrid_search import hybrid_search
from app.retrieval.reranker import merge_and_rerank

#Logger configuration
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

#Function to create Neo4j indexes
def _ensure_neo4j_indexes() -> None:
    """Create Neo4j indexes if they do not exist. Use parameterized-safe DDL where supported."""
    try:
        client = get_neo4j_client()
        if not client.verify_connectivity():
            logger.warning("Neo4j connectivity check failed")
            return
        client.execute(
            "CREATE INDEX clause_id_index IF NOT EXISTS FOR (c:Clause) ON (c.clause_id)"
        )
        client.execute(
            "CREATE INDEX article_number_index IF NOT EXISTS FOR (a:Article) ON (a.article_number)"
        )
        logger.info("Neo4j connected and indexes ensured")
    except Exception as e:
        logger.warning("Neo4j index creation failed: %s", e)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: check Neo4j connection and create indexes. Shutdown: no-op (shared driver)."""
    settings = get_neo4j_settings()
    if settings.password:
        _ensure_neo4j_indexes()
    else:
        logger.info("Neo4j not configured (NEO4J_PASSWORD unset), skipping graph startup")
    yield

#FastAPI Instance
app = FastAPI(title="Graph-Enhanced Hybrid RAG POC", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

#Function to get Azure credentials
def _get_chat_client() -> AzureOpenAI:
    settings = get_azure_openai_settings()
    if not settings.endpoint or not settings.api_key:
        raise RuntimeError("Azure OpenAI configuration missing. Set environment variables.")

    client = AzureOpenAI(
        api_key=settings.api_key,
        api_version=settings.api_version,
        azure_endpoint=settings.endpoint,
    )
    return client

#Function to build context for LLM
def _build_context(chunks: List[RetrievedChunk]) -> str:
    """
    Build a textual context for the final LLM answer from retrieved chunks.
    """
    context_parts = []
    for c in chunks:
        header = f"[Article {c.article or '-'} | Clause {c.clause or '-'} | Source: {c.source}]"
        context_parts.append(f"{header}\n{c.text}")
    return "\n\n".join(context_parts)

#POST Function: query
@app.post("/query", response_model=QueryAnswer)
def query_regulation(request: QueryRequest) -> QueryAnswer:
    """
    End-to-end pipeline:
    - Hybrid search (Azure AI Search)
    - Graph expansion (Neo4j)
    - Merge & rerank (Azure OpenAI)
    - Final answer generation (Azure OpenAI)
    """
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question must not be empty.")

    try:
        # 1. Hybrid search
        hybrid_results = hybrid_search(question, top_k=request.top_k)

        # 2. Graph expansion (1-hop or 2-hop)
        graph_results = expand_via_graph(hybrid_results, max_depth=1)

        # 3. Merge and rerank
        reranked = merge_and_rerank(
            query=question,
            hybrid_results=hybrid_results,
            graph_results=graph_results,
            top_k=request.top_k,
        )

        if not reranked:
            raise HTTPException(status_code=404, detail="No relevant clauses found.")

        # 4. Build context
        context = _build_context(reranked)

        # 5. Final answer from Azure OpenAI
        client = _get_chat_client()
        settings = get_azure_openai_settings()


        system_prompt = (
    "You are a legal assistant specialized in aviation regulations.\n\n"
    "You must answer the user's question using ONLY the provided regulation context.\n"
    "Do NOT use any external knowledge.\n"
    "Do NOT make assumptions.\n"
    "If the answer is not explicitly supported by the provided context, respond with: "
    "\"The provided regulation text does not contain sufficient information to answer this question.\"\n\n"
    "When answering:\n"
    "1. Base your reasoning strictly on the provided clauses.\n"
    "2. Clearly cite relevant Article and Clause numbers in parentheses (e.g., Article 5.2, Clause 3(a)).\n"
    "3. If multiple clauses apply, explain how they relate to each other.\n"
    "4. If an exception or dependency is mentioned in the context, include it in the explanation.\n"
    "5. Do not summarize beyond what is written in the regulation.\n\n"
    "Structure your response as:\n"
    "- Direct Answer\n"
    "- Supporting Clauses (with citations)\n"
    "- Notes on Exceptions or Conditions (if applicable)"
)

        user_prompt = (
            f"User question:\n{question}\n\n"
            f"Regulation context:\n{context}"
        )

        response = client.chat.completions.create(
            model=settings.chat_deployment,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.2,
        )

        answer_text = response.choices[0].message.content

        return QueryAnswer(answer=answer_text, context_chunks=reranked)
    except HTTPException:
        raise
    except Exception as exc:  # pragma: no cover - defensive
        logger.exception("Query pipeline failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}

