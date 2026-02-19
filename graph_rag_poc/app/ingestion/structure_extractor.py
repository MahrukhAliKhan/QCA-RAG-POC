"""Extract the hierarchical structure of Articles, Clauses and Sub-clauses from raw PDF text"""
#Import the necessary libraries
import logging
import re #re is a library for regular expressions
from typing import List
from app.models.schema import Article, Clause, SubClause #Article, Clause and SubClause are the models for the hierarchical structure

#Set up the logger
logger = logging.getLogger(__name__)

#Define the regular expressions for the Article, Clause and Sub-clause patterns
ARTICLE_PATTERN = re.compile(r"^\s*Article\s+(\d+)\b(?:\s*[-:]\s*(.*))?$", re.IGNORECASE)
CLAUSE_PATTERN = re.compile(r"^\s*(\d+\.\d+)\b(.*)$")
SUBCLAUSE_INLINE_PATTERN = re.compile(r"\(([a-z])\)")

#Define the function to extract the hierarchical structure of Articles, Clauses and Sub-clauses from raw PDF text
def extract_structure(raw_text: str) -> List[Article]:
    """
    Extract a hierarchical structure of Articles, Clauses and Sub-clauses from raw PDF text.

    Detection strategy (pure regex / heuristic, no manual steps):
    - Article lines start with 'Article X' optionally followed by a title
    - Clause lines start with 'X.Y'
    - Sub-clauses are detected inline via '(a)', '(b)', ... within a clause body
    """
    logger.info("Starting structure extraction from raw text (len=%s)", len(raw_text))
    lines = [line.rstrip() for line in raw_text.splitlines()]

    articles: List[Article] = []
    current_article: Article | None = None
    current_clause: Clause | None = None
    clause_body_lines: List[str] = []

#This function is used to flush the clause body lines and add the clause to the article
    def flush_clause():
        nonlocal current_clause, clause_body_lines 
        if current_clause is None:
            return
        body = "\n".join(clause_body_lines).strip()
        current_clause.text = body
        current_clause.sub_clauses = _extract_subclauses(body)
        if current_article is not None:
            current_article.clauses.append(current_clause)
        logger.debug("Flushed clause %s", current_clause.clause_number)
        current_clause = None
        clause_body_lines = []

    for line in lines:
        # Check for article heading
        art_match = ARTICLE_PATTERN.match(line)
        if art_match:
            flush_clause()
            article_number, title = art_match.groups()
            title = (title or "").strip()

            current_article = Article(article_number=article_number, title=title, clauses=[])
            articles.append(current_article)
            logger.debug("Detected article %s - %s", article_number, title)
            continue

        # Check for clause heading
        clause_match = CLAUSE_PATTERN.match(line)
        if clause_match and current_article is not None:
            flush_clause()
            clause_number, rest = clause_match.groups()
            current_clause = Clause(
                clause_number=clause_number.strip(),
                text="",
                sub_clauses=[],
            )
            # Remaining part of the line is part of the clause body
            remaining = rest.strip()
            if remaining:
                clause_body_lines.append(remaining)
            logger.debug("Detected clause %s under article %s", clause_number, current_article.article_number)
            continue

        # Otherwise, it's part of the current clause (if any)
        if current_clause is not None:
            clause_body_lines.append(line)

    # Flush last clause if any
    flush_clause()

    logger.info("Completed structure extraction. Articles=%s", len(articles))
    return articles

#Define the function to extract the sub-clauses from a clause body
def _extract_subclauses(body: str) -> List[SubClause]:
    """
    Extract sub-clauses from a clause body using patterns like '(a)', '(b)', ...
    """
    matches = list(SUBCLAUSE_INLINE_PATTERN.finditer(body))
    if not matches:
        return []

    subclauses: List[SubClause] = []
    for idx, match in enumerate(matches):
        label = match.group(1)
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(body)
        text_segment = body[start:end].strip(" \n-;:")
        subclauses.append(SubClause(label=label, text=text_segment.strip()))
    return subclauses

