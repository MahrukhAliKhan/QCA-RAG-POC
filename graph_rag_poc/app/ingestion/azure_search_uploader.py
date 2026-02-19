"""Upload the chunks to Azure AI Search"""

#Import the necessary libraries
import logging
from typing import Iterable, List
from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    SearchIndex,
    SimpleField,
    SearchField,
    SearchFieldDataType,
    VectorSearch,
    VectorSearchAlgorithmConfiguration,
    SemanticConfiguration,
    SemanticField,
    SemanticSearch,
)  # Azure AI Search SDK Models for the index and search
from app.config import get_azure_search_settings
from app.models.schema import Chunk

#Set up the logger
logger = logging.getLogger(__name__)

#Define the function to get the Azure AI Search index client
def _get_index_client() -> SearchIndexClient:
    settings = get_azure_search_settings()
    if not settings.endpoint or not settings.api_key:
        raise ValueError("Azure Search configuration is missing. Check environment variables.")

    credential = AzureKeyCredential(settings.api_key)
    return SearchIndexClient(endpoint=settings.endpoint, credential=credential)

#Define the function to get the Azure AI Search search client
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

#Define the function to create or update the Azure AI Search index for regulation chunks
def create_or_update_index(vector_dimensions: int) -> None:
    """
    Create (or update) the Azure AI Search index for regulation chunks.
    """
    settings = get_azure_search_settings()
    index_client = _get_index_client()

    logger.info("Creating/updating Azure Search index '%s'", settings.index_name)

    fields = [
        SimpleField(name="chunk_id", type=SearchFieldDataType.String, key=True, filterable=True),
        SearchField(
            name="text",
            type=SearchFieldDataType.String,
            searchable=True,
        ),
        SimpleField(name="article", type=SearchFieldDataType.String, filterable=True, facetable=True),
        SimpleField(name="clause", type=SearchFieldDataType.String, filterable=True, facetable=True),
        SearchField(
            name="references",
            type=SearchFieldDataType.Collection(SearchFieldDataType.String),
            searchable=True,
        ),
        SearchField(
            name="embedding",
            type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
            searchable=True,
            vector_search_dimensions=vector_dimensions,
            vector_search_configuration="default-vector-config",
        ),
    ]
#Define the vector search configuration for the Azure AI Search index
    vector_search = VectorSearch(
        algorithms=[
            VectorSearchAlgorithmConfiguration(
                name="default-vector-config",
                kind="hnsw",  # use HNSW algorithm with the generic configuration type
            )
        ]
    )
#Define the semantic configuration for the Azure AI Search index
    semantic_config = SemanticConfiguration(
        name="regulation-semantic-config", 
        prioritized_fields=SemanticField(field_name="text"), 
    )
    semantic_search = SemanticSearch(configurations=[semantic_config]) 

#Define the Azure AI Search index for regulation chunks
    index = SearchIndex( 
        name=settings.index_name,
        fields=fields,
        vector_search=vector_search,
        semantic_search=semantic_search,
    )

    index_client.create_or_update_index(index)
    logger.info("Index '%s' is ready", settings.index_name)

#Define the function to upload the chunks to Azure AI Search
def upload_chunks(chunks: Iterable[Chunk]) -> None:
    """
    Upload chunk documents (with embeddings) into Azure AI Search.
    """
    search_client = _get_search_client()

    documents: List[dict] = []
    for chunk in chunks:
        if chunk.embedding is None:
            raise ValueError(f"Chunk {chunk.chunk_id} has no embedding.")

        doc = {
            "chunk_id": chunk.chunk_id,
            "text": chunk.text,
            "article": chunk.article,
            "clause": chunk.clause,
            "references": chunk.references,
            "embedding": chunk.embedding,
        }
        documents.append(doc)

    logger.info("Uploading %s documents to Azure Search", len(documents))
    result = search_client.upload_documents(documents=documents)

    failed = [r for r in result if not r.succeeded]
    if failed:
        logger.error("Failed to upload %s documents to Azure Search", len(failed))
        raise RuntimeError("Failed to upload some documents to Azure Search")

    logger.info("Successfully uploaded all documents to Azure Search")

