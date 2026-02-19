"""Generate embeddings for the chunks using Azure OpenAI"""
#Import the necessary libraries
import logging
from typing import List
from openai import AzureOpenAI
from app.config import get_azure_openai_settings
from app.models.schema import Chunk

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

#Define the function to generate a single embedding vector for the provided text using Azure OpenAI
def generate_embedding(text: str) -> List[float]:
    """
    Generate a single embedding vector for the provided text using Azure OpenAI.
    """
    client = _get_client()
    settings = get_azure_openai_settings()

    logger.debug("Generating embedding (len=%s)", len(text))
    response = client.embeddings.create(
        model=settings.embedding_deployment,
        input=text,
    )
    vector = response.data[0].embedding
    return vector

#Define the function to generate embeddings for all the chunks
def embed_chunks(chunks: List[Chunk]) -> List[Chunk]:
    """
    Populate the `embedding` field for each chunk.
    """
    client = _get_client()
    settings = get_azure_openai_settings()

    texts = [chunk.text for chunk in chunks]
    logger.info("Generating embeddings for %s chunks", len(chunks))

    response = client.embeddings.create(
        model=settings.embedding_deployment,
        input=texts,
    )

    if len(response.data) != len(chunks):
        logger.error("Embedding count mismatch: got %s, expected %s", len(response.data), len(chunks))
        raise RuntimeError("Embedding count mismatch from Azure OpenAI")

    for chunk, emb in zip(chunks, response.data):
        chunk.embedding = emb.embedding

    logger.info("Successfully generated embeddings for all chunks")
    return chunks

