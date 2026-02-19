"""Extract the cross-references from a clause text"""
#Import the necessary libraries
import logging
import re
from typing import List
from app.models.schema import Article, Clause, ReferenceInfo

#Set up the logger
logger = logging.getLogger(__name__)

#Define the regular expressions for the Article, Clause and Regulation patterns
ARTICLE_REF_PATTERN = re.compile(r"\bArticle\s+(\d+)\b", re.IGNORECASE)
CLAUSE_REF_PATTERN = re.compile(r"\b(\d+\.\d+)\b")
REGULATION_REF_PATTERN = re.compile(r"\bRegulation\s+(\d+)\b", re.IGNORECASE)

#Define the function to extract the cross-references from a clause text
def extract_references_for_clause(clause: Clause) -> ReferenceInfo:
    """
    Extract explicit cross-references from a single clause text using regex patterns:
    - 'Article X'
    - 'X.Y' clause references
    - 'Regulation X'
    """
    text = clause.text
    references: List[str] = []

    # Article references
    for m in ARTICLE_REF_PATTERN.finditer(text):
        references.append(f"Article {m.group(1)}")

    # Clause references (exclude self-clause)
    for m in CLAUSE_REF_PATTERN.finditer(text):
        candidate = m.group(1)
        if candidate != clause.clause_number:
            references.append(candidate)

    # Regulation references
    for m in REGULATION_REF_PATTERN.finditer(text):
        references.append(f"Regulation {m.group(1)}")

    # Deduplicate while preserving order
    seen = set()
    unique_refs: List[str] = []
    for r in references:
        if r not in seen:
            seen.add(r)
            unique_refs.append(r)

    logger.debug("Extracted %s references for clause %s", len(unique_refs), clause.clause_number)
    return ReferenceInfo(clause_id=clause.clause_number, references=unique_refs)

#Define the function to extract the cross-references from all the clauses of all the articles
def extract_references(articles: List[Article]) -> List[ReferenceInfo]:
    """
    Convenience helper to extract references for all clauses of all articles.
    """
    all_refs: List[ReferenceInfo] = []
    for article in articles:
        for clause in article.clauses:
            info = extract_references_for_clause(clause)
            all_refs.append(info)
    logger.info("Extracted references for %s clauses", len(all_refs))
    return all_refs

