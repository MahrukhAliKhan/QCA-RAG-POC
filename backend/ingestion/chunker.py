"""
Clause-based chunking for Qatar Civil Aviation Regulations.

Each Clause = 1 chunk. If > 500 tokens → split by paragraph.
Metadata: regulation, chapter, article, clause, hierarchy_path, node_id
"""
#Import necessary libraries
from typing import Any
import structlog

#logger is used to log the messages
logger = structlog.get_logger()

# Rough token estimate: ~4 chars per token for English
CHARS_PER_TOKEN = 4
MAX_TOKENS_PER_CHUNK = 500

# _token_count is used to count the tokens in the text
def _token_count(text: str) -> int:
    """Approximate token count."""
    return max(1, len(text) // CHARS_PER_TOKEN)

# _split_by_paragraph is used to split the text by paragraph
def _split_by_paragraph(text: str, max_tokens: int = MAX_TOKENS_PER_CHUNK) -> list[str]:
    """Split text by paragraph if it exceeds max_tokens."""
    if _token_count(text) <= max_tokens:
        return [text] if text.strip() else []
    parts = []
    current = []
    current_tokens = 0
    for para in text.split("\n\n"):
        para = para.strip()
        if not para:
            continue
        t = _token_count(para)
        if current_tokens + t > max_tokens and current:
            parts.append("\n\n".join(current))
            current = [para]
            current_tokens = t
        else:
            current.append(para)
            current_tokens += t
    if current:
        parts.append("\n\n".join(current))
    return parts

# build_hierarchy_path is used to build the hierarchy path
def build_hierarchy_path(regulation: str, chapter: str, article: str, clause: str) -> str:
    """Build human-readable hierarchy path."""
    parts = [p for p in (regulation, chapter, article, clause) if p]
    return " > ".join(parts) if parts else ""

# chunk_parsed_regulation is used to chunk the parsed regulation
def chunk_parsed_regulation(parsed: dict[str, Any]) -> list[dict[str, Any]]:
    """
    Convert parsed TXT structure into clause-based chunks.
    - 1 chunk per clause
    - If clause text > 500 tokens, split by paragraph
    - Metadata: regulation, chapter, article, clause, hierarchy_path, node_id
    """
    chunks: list[dict[str, Any]] = []
    regulation = parsed.get("regulation", "QCAR")

    for ch in parsed.get("chapters", []):
        ch_id = ch.get("chapter_id", "")
        ch_title = ch.get("title", "")

        for art in ch.get("articles", []):
            art_id = art.get("article_id", "")
            art_title = art.get("title", "")

            for cl in art.get("clauses", []):
                cl_id = cl.get("clause_id", "")
                cl_num = cl.get("number", "")
                cl_title = cl.get("title", "")
                cl_text = cl.get("text", "")

                if not cl_id:
                    continue

                full_text = f"{cl_num} {cl_title}\n{cl_text}".strip() if cl_title else cl_text
                if not full_text.strip():
                    full_text = cl_title or cl_num or cl_id

                hierarchy_path = build_hierarchy_path(regulation, ch_id, art_id, cl_num)

                sub_chunks = _split_by_paragraph(full_text)
                for idx, sub_text in enumerate(sub_chunks):
                    chunk_id = f"{cl_id}_{idx}" if len(sub_chunks) > 1 else cl_id
                    chunks.append({
                        "id": chunk_id,
                        "node_id": cl_id,
                        "type": "Clause",
                        "regulation": regulation,
                        "chapter": ch_id,
                        "article": art_id,
                        "clause": cl_num,
                        "hierarchy_path": hierarchy_path,
                        "text": sub_text,
                        "title": cl_title,
                        "embedding": [],
                    })

    logger.info("chunked_regulation", total_chunks=len(chunks), regulation=regulation)
    return chunks
