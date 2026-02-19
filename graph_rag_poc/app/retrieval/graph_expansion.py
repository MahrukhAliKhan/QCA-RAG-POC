"""
Neo4j-based graph expansion for retrieval: 1-hop and 2-hop traversal via Cypher.
Deduplicates expanded results and limits depth to avoid full graph scans.
"""
#Import the necessary libraries
import logging
from typing import Any, Dict, List
from app.config import get_neo4j_client
from app.models.schema import RetrievedChunk

#Set up the logger
logger = logging.getLogger(__name__)

#Define the function to get a property from a Neo4j Node or dict
def _node_prop(node: Any, key: str, default: str = "") -> str:
    """Get a property from a Neo4j Node or dict. Returns default if missing."""
    if node is None:
        return default
    if hasattr(node, "get"):
        val = node.get(key)
    else:
        val = getattr(node, key, None)
    if val is None:
        return default
    return str(val) if not isinstance(val, str) else val

#Define the function to expand the retrieved chunks using the Neo4j graph
def expand_via_graph(chunks: List[RetrievedChunk], max_depth: int = 1) -> List[RetrievedChunk]:
    """
    Expand retrieved chunks using the Neo4j graph.

    For each clause associated with the chunk:
    - 1-hop: REFERENCES targets (Clause or Article) and parent Article (HAS_CLAUSE).
    - 2-hop (if max_depth >= 2): REFERENCES*1..2 to get related nodes.

    Results are deduplicated by identity (clause_id or article_number).
    """
    if not chunks:
        return []

    clause_ids = {c.clause for c in chunks if c.clause}
    if not clause_ids:
        return []

    client = get_neo4j_client()
    expanded: Dict[str, RetrievedChunk] = {}

    try:
        for clause_id in clause_ids:
            if not clause_id:
                continue
            _expand_for_clause(client, clause_id, expanded, max_depth)
    except Exception as e:
        logger.exception("Neo4j graph expansion failed: %s", e)
        raise RuntimeError("Graph expansion failed") from e

    return list(expanded.values())


def _expand_for_clause(
    client,
    clause_id: str,
    expanded: Dict[str, RetrievedChunk],
    max_depth: int,
) -> None:
    """
    Run Cypher to get related nodes and parent article; optionally 2-hop REFERENCES.
    Uses parameterized queries and avoids full graph scans.
    """
    logger.debug("Expanding graph neighborhood for clause %s", clause_id)

    # 1-hop: REFERENCES and parent Article
    query_one_hop = """
    MATCH (c:Clause {clause_id: $clause_id})
    OPTIONAL MATCH (c)-[:REFERENCES]->(related)
    OPTIONAL MATCH (parent:Article)-[:HAS_CLAUSE]->(c)
    RETURN c, related, parent
    """
    rows = client.execute(query_one_hop, {"clause_id": clause_id})

    for row in rows:
        related = row.get("related")
        parent = row.get("parent")

        if related is not None:
            _add_related_node(related, expanded)
        if parent is not None:
            _add_parent_node(parent, expanded)

    # 2-hop: REFERENCES*1..2 (depth-limited, deduplicated)
    if max_depth >= 2:
        query_two_hop = """
        MATCH (c:Clause {clause_id: $clause_id})
        MATCH (c)-[:REFERENCES*1..2]->(related)
        RETURN DISTINCT related
        """
        rows_2 = client.execute(query_two_hop, {"clause_id": clause_id})
        for row in rows_2:
            related = row.get("related")
            if related is not None:
                _add_related_node(related, expanded)


def _add_related_node(node: Any, expanded: Dict[str, RetrievedChunk]) -> None:
    """Turn a related Clause or Article node into a RetrievedChunk and add to expanded."""
    clause_id = _node_prop(node, "clause_id")
    article_number = _node_prop(node, "article_number")
    text = _node_prop(node, "text") or _node_prop(node, "title")

    key = clause_id or article_number
    if not key or key in expanded:
        return

    expanded[key] = RetrievedChunk(
        chunk_id=key,
        text=text,
        score=0.0,
        article=article_number or None,
        clause=clause_id or None,
        references=[],
        source="graph",
    )


def _add_parent_node(node: Any, expanded: Dict[str, RetrievedChunk]) -> None:
    """Turn a parent Article node into a RetrievedChunk and add to expanded."""
    article_number = _node_prop(node, "article_number")
    title = _node_prop(node, "title")

    if not article_number or article_number in expanded:
        return

    expanded[article_number] = RetrievedChunk(
        chunk_id=article_number,
        text=title,
        score=0.0,
        article=article_number,
        clause=None,
        references=[],
        source="graph",
    )
