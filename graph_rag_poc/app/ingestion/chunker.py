"""Chunk the regulation at paragraph level, respecting the regulatory hierarchy"""
#Import the necessary libraries
import logging
from typing import Dict, List
from app.models.schema import Article, Chunk

#Set up the logger
logger = logging.getLogger(__name__)

#Define the function to chunk the regulation at paragraph level, respecting the regulatory hierarchy
def chunk_articles(
    articles: List[Article],
    references_by_clause: Dict[str, List[str]] | None = None,
) -> List[Chunk]:
    """
    Chunk the regulation at paragraph level, respecting the regulatory hierarchy.

    - Each paragraph within a clause becomes a chunk
    - Chunk IDs use the pattern 'A{article}_C{clause}_P{idx}'
    - Includes article, clause, and references metadata
    """
    references_by_clause = references_by_clause or {}
    chunks: List[Chunk] = []

    for article in articles:
        for clause in article.clauses:
            raw_text = clause.text.strip()
            if not raw_text:
                continue

            # Split into paragraphs using blank lines as separators.
            paragraphs = _split_into_paragraphs(raw_text)
            for p_idx, paragraph in enumerate(paragraphs, start=1):
                if not paragraph.strip():
                    continue
                chunk_id = f"A{article.article_number}_C{clause.clause_number}_P{p_idx}"
                refs = references_by_clause.get(clause.clause_number, [])

                chunk = Chunk(
                    chunk_id=chunk_id,
                    text=paragraph.strip(),
                    article=article.article_number,
                    clause=clause.clause_number,
                    references=refs,
                )
                chunks.append(chunk)

    logger.info("Created %s chunks from structured articles", len(chunks))
    return chunks

#Define the function to split the text into paragraphs based on blank lines, without using fixed token boundaries
def _split_into_paragraphs(text: str) -> List[str]:
    """
    Split text into paragraphs based on blank lines,
    without using fixed token boundaries.
    """
    paragraphs: List[str] = []
    current: List[str] = []

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            if current:
                paragraphs.append(" ".join(current).strip())
                current = []
        else:
            current.append(stripped)

    if current:
        paragraphs.append(" ".join(current).strip())

    return paragraphs

