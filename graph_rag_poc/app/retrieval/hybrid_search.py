"""Perform hybrid retrieval (vector + keyword + semantic) against Azure AI Search"""
import logging
from typing import List

from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizedQuery

from app.config import get_azure_search_settings
from app.ingestion.embedding_generator import generate_embedding
from app.models.schema import RetrievedChunk


logger = logging.getLogger(__name__)


def _get_search_client() -> SearchClient:
    settings = get_azure_search_settings()
    if not settings.endpoint or not settings.api_key:
        raise ValueError("Azure Search configuration is missing. Check environment variables.")

    credential = AzureKeyCredential(settings.api_key)
    return SearchClient(
        endpoint=settings.endpoint,
        index_name=settings.index_name,
        credential=credential,
    )


def hybrid_search(query: str, top_k: int = 5) -> List[RetrievedChunk]:
    """
    Perform hybrid retrieval (vector + keyword + semantic) against Azure AI Search.

    Returns the top-k chunks with metadata.
    """
    search_client = _get_search_client()

    logger.info("Running hybrid search for query: %s", query)
    query_vector = generate_embedding(query)

    vector_query = VectorizedQuery(
        vector=query_vector,
        fields=["embedding"],
    )

    results = search_client.search(
        search_text=query,
        vector_queries=[vector_query],
        top=top_k,
        query_type="semantic",
        semantic_configuration_name="regulation-semantic-config",
    )

    chunks: List[RetrievedChunk] = []
    for r in results:
        doc = r  # search result is dict-like
        chunks.append(
            RetrievedChunk(
                chunk_id=doc["chunk_id"],
                text=doc["text"],
                score=r["@search.score"],
                article=doc.get("article"),
                clause=doc.get("clause"),
                references=doc.get("references") or [],
                source="hybrid",
            )
        )

    logger.info("Hybrid search returned %s chunks", len(chunks))
    return chunks

