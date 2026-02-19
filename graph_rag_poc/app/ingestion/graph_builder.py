"""
Neo4j graph builder for regulatory structure: Article, Clause, Chunk and REFERENCES.
Uses Cypher MERGE for idempotent insertion.
"""
import logging
from typing import Iterable

from app.config import get_neo4j_client
from app.models.schema import Article, Chunk

#Set up the logger
logger = logging.getLogger(__name__)

#Define the function to build the Neo4j graph
def build_graph(articles: Iterable[Article], chunks: Iterable[Chunk]) -> None:
    """
    Populate the Neo4j graph with Article, Clause, and Chunk nodes and relationships.

    Nodes:
    - Article: article_number, title
    - Clause: clause_id, article_number, text
    - Chunk: chunk_id, clause_id, article_number, text

    Structural edges:
    - (Article)-[:HAS_CLAUSE]->(Clause)
    - (Clause)-[:HAS_CHUNK]->(Chunk)

    Reference edges:
    - (Clause)-[:REFERENCES]->(Clause)
    - (Clause)-[:REFERENCES]->(Article)

    All operations use MERGE for idempotency.
    """
    client = get_neo4j_client()
    articles_list = list(articles)

    try:
        for article in articles_list:
            _merge_article(client, article.article_number, article.title)
            for clause in article.clauses:
                _merge_clause(
                    client,
                    clause_id=clause.clause_number,
                    article_number=article.article_number,
                    text=clause.text or "",
                )
                _merge_has_clause(client, article.article_number, clause.clause_number)

        chunks_list = list(chunks)
        for chunk in chunks_list:
            _merge_chunk(
                client,
                chunk_id=chunk.chunk_id,
                clause_id=chunk.clause or "",
                article_number=chunk.article or "",
                text=chunk.text or "",
            )
            if chunk.clause:
                _merge_has_chunk(client, chunk.clause, chunk.chunk_id)

            if chunk.clause and chunk.references:
                for ref in chunk.references:
                    if ref.startswith("Article "):
                        target_article = ref.split()[1]
                        _merge_references_article(client, chunk.clause, target_article)
                    else:
                        # Clause reference (e.g. "7.3")
                        _merge_references_clause(client, chunk.clause, ref)

        logger.info(
            "Neo4j graph build completed: %s articles, %s chunks",
            len(articles_list),
            len(chunks_list),
        )
    except Exception as e:
        logger.exception("Neo4j graph build failed")
        raise RuntimeError("Graph build failed") from e

#Define the function to merge the Article node
#This function is used to merge the Article node into the Neo4j graph
def _merge_article(client, article_number: str, title: str) -> None:
    query = """
    MERGE (a:Article {article_number: $article_number})
    SET a.title = $title
    """
    client.execute(query, {"article_number": article_number, "title": title or ""})
    logger.debug("Merged Article %s", article_number)

#Define the function to merge the Clause node
#This function is used to merge the Clause node into the Neo4j graph
def _merge_clause(
    client,
    clause_id: str,
    article_number: str,
    text: str,
) -> None:
    query = """
    MERGE (c:Clause {clause_id: $clause_id})
    SET c.article_number = $article_number,
        c.text = $text
    """
    client.execute(
        query,
        {"clause_id": clause_id, "article_number": article_number, "text": text},
    )
    logger.debug("Merged Clause %s", clause_id)

#Define the function to merge the HAS_CLAUSE relationship
#This function is used to merge the HAS_CLAUSE relationship into the Neo4j graph
def _merge_has_clause(client, article_number: str, clause_id: str) -> None:
    query = """
    MATCH (a:Article {article_number: $article_number})
    MATCH (c:Clause {clause_id: $clause_id})
    MERGE (a)-[:HAS_CLAUSE]->(c)
    """
    client.execute(query, {"article_number": article_number, "clause_id": clause_id})

#Define the function to merge the Chunk node
#This function is used to merge the Chunk node into the Neo4j graph
def _merge_chunk(
    client,
    chunk_id: str,
    clause_id: str,
    article_number: str,
    text: str,
) -> None:
    query = """
    MERGE (ch:Chunk {chunk_id: $chunk_id})
    SET ch.clause_id = $clause_id,
        ch.article_number = $article_number,
        ch.text = $text
    """
    client.execute(
        query,
        {
            "chunk_id": chunk_id,
            "clause_id": clause_id,
            "article_number": article_number,
            "text": text,
        },
    )
    logger.debug("Merged Chunk %s", chunk_id)

#Define the function to merge the HAS_CHUNK relationship
#This function is used to merge the HAS_CHUNK relationship into the Neo4j graph
def _merge_has_chunk(client, clause_id: str, chunk_id: str) -> None:
    query = """
    MATCH (c:Clause {clause_id: $clause_id})
    MATCH (ch:Chunk {chunk_id: $chunk_id})
    MERGE (c)-[:HAS_CHUNK]->(ch)
    """
    client.execute(query, {"clause_id": clause_id, "chunk_id": chunk_id})

#Define the function to merge the REFERENCES relationship for a clause
#This function is used to merge the REFERENCES relationship for a clause into the Neo4j graph
def _merge_references_clause(client, source_clause_id: str, target_clause_id: str) -> None:
    query = """
    MATCH (c1:Clause {clause_id: $source})
    MATCH (c2:Clause {clause_id: $target})
    MERGE (c1)-[:REFERENCES]->(c2)
    """
    client.execute(query, {"source": source_clause_id, "target": target_clause_id})
    logger.debug("Merged REFERENCES Clause %s -> %s", source_clause_id, target_clause_id)


#Define the function to merge the REFERENCES relationship for a clause to an Article
#This function is used to merge the REFERENCES relationship for a clause to an Article into the Neo4j graph
def _merge_references_article(client, source_clause_id: str, target_article_number: str) -> None:
    query = """
    MATCH (c:Clause {clause_id: $source})
    MATCH (a:Article {article_number: $target})
    MERGE (c)-[:REFERENCES]->(a)
    """
    client.execute(
        query,
        {"source": source_clause_id, "target": target_article_number},
    )
    logger.debug(
        "Merged REFERENCES Clause %s -> Article %s",
        source_clause_id,
        target_article_number,
    )
