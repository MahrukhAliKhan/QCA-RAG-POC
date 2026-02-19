"""Rerank the retrieved chunks using an LLM"""
#Import the necessary libraries
import json
import logging
from typing import Dict, List
from openai import AzureOpenAI
from app.config import get_azure_openai_settings
from app.models.schema import RetrievedChunk

#Set up the logger
logger = logging.getLogger(__name__)

#Define the function to get the Azure OpenAI client
def _get_client() -> AzureOpenAI:
    settings = get_azure_openai_settings()
    if not settings.endpoint or not settings.api_key:
        raise ValueError("Azure OpenAI configuration is missing. Check environment variables.")
    client = AzureOpenAI(
        api_key=settings.api_key,
        api_version=settings.api_version,
        azure_endpoint=settings.endpoint,
    )
    return client

#Define the function to merge the hybrid and graph results, remove duplicates, and rerank using an LLM
def merge_and_rerank(
    query: str,
    hybrid_results: List[RetrievedChunk],
    graph_results: List[RetrievedChunk],
    top_k: int = 5,
) -> List[RetrievedChunk]:
    """
    Combine hybrid and graph-expanded results, remove duplicates, and rerank using an LLM.

    - De-duplicates on chunk_id
    - Uses Azure OpenAI with a scoring prompt to rank relevance
    """
    combined: Dict[str, RetrievedChunk] = {}
    #Merge the hybrid and graph results, remove duplicates, and rerank using an LLM
    for c in hybrid_results + graph_results:
        if c.chunk_id in combined:
            # Prefer higher score and mark as hybrid+graph if both
            existing = combined[c.chunk_id]
            if c.score > existing.score:
                existing.score = c.score
            if existing.source != c.source:
                existing.source = "hybrid+graph"
        else:
            combined[c.chunk_id] = c

    candidates = list(combined.values())
    if not candidates:
        return []

    logger.info("Reranking %s combined candidates", len(candidates))

    ranking = _llm_rank(query, candidates)

    # Apply ranking scores
    for idx, chunk_id in enumerate(ranking):
        if chunk_id in combined:
            combined[chunk_id].score = float(len(ranking) - idx)

    # Return top-k by reranked score
    reranked = sorted(combined.values(), key=lambda c: c.score, reverse=True)
    return reranked[:top_k]

#Reranking Function using LLM
def _llm_rank(query: str, candidates: List[RetrievedChunk]) -> List[str]:
    """
    Use Azure OpenAI to rank candidates by relevance.
    Returns a list of chunk_ids ordered from most to least relevant.
    """
    client = _get_client()
    settings = get_azure_openai_settings()

    items = [
        {
            "chunk_id": c.chunk_id,
            "text": c.text,
            "article": c.article,
            "clause": c.clause,
            "source": c.source,
        }
        for c in candidates
    ]

    system_prompt = (
        "You are an AI assistant that ranks regulation clauses by relevance to a user query.\n"
        "You will be given a query and a list of candidate chunks from regulations.\n"
        "Return ONLY a JSON list of chunk_ids ordered from most to least relevant.\n"
        "Example output: [\"A5_C5.2_P1\", \"A3_C3.1_P2\"]"
    )
    user_prompt = json.dumps(
        {
            "query": query,
            "candidates": items,
        },
        ensure_ascii=False,
    )

    response = client.chat.completions.create(
        model=settings.chat_deployment,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.0,
    )

    content = response.choices[0].message.content
    try:
        ranking = json.loads(content)
        if isinstance(ranking, list):
            return [str(c) for c in ranking]
    except Exception:
        logger.warning("Failed to parse LLM ranking output, falling back to original order")
        return [c.chunk_id for c in candidates]

    return [c.chunk_id for c in candidates]

