"""
TXT Parser for Qatar Civil Aviation Regulations.

Line-by-line structured detection (no fragile full-document regex).
Builds: Regulation → Chapter → Article → Clause
Source: Azure Document Intelligence extracted .txt files in /data
"""
#Import necessary libraries
import re
from pathlib import Path
from typing import Any
import structlog

#logger is used to log the messages
logger = structlog.get_logger()

# Line-by-line detection patterns
PAGE_MARKER = re.compile(r"^---\s*Page\s+\d+\s*---\s*$")
CHAPTER_HEADING = re.compile(r"^(\d+)\s+(.+)$")  # "1 Guidelines for..." or "2 Guidelines for..."
ARTICLE_PATTERN = re.compile(r"^Article\s*\((\d+)\)\s*(.*)$", re.IGNORECASE)
CLAUSE_NUMERIC = re.compile(r"^(\d+)\.(\d+)\s*(.*)$")  # 1.1, 1.2, 1.3 Title
CLAUSE_DOT = re.compile(r"^(\d+)\.\s+(.+)$")  # 1. Text or 2. Text
CLAUSE_LETTER = re.compile(r"^\(([a-z])\)\s*(.*)$", re.IGNORECASE)  # (a), (b)
CLAUSE_LETTER_DOT = re.compile(r"^([a-z])\.\s+(.+)$", re.IGNORECASE)  # a. Text
DEFINITION_PATTERN = re.compile(r"^[\"']?([A-Za-z][A-Za-z0-9\s\-/]+)[\"']?\s+means\s+", re.IGNORECASE)
ANNEX_PATTERN = re.compile(r"^Annex\s+([A-Z0-9]+)\s*[:\.]?\s*(.*)$", re.IGNORECASE)
APPENDIX_PATTERN = re.compile(r"^Appendix\s+([A-Z0-9]+)\s*[:\.]?\s*(.*)$", re.IGNORECASE)
REGULATION_TITLE = re.compile(r"(QCAR|Qatar\s+Civil\s+Aviation|Civil\s+Aviation\s+Authority)", re.IGNORECASE)
PAGE_NUMBER_LINE = re.compile(r"^(\d+)(?:\s+of\s+\d+)?\s*$")  # "3" or "3 of 26"

# _is_chapter_line is used to detect the chapter line
def _is_chapter_line(
    line: str, next_line: str | None = None, line_after: str | None = None
) -> tuple[bool, str | None, str | None]:
    """
    Detect chapter:
    - Single line: "1 Guidelines for..." or "2 Guidelines for..."
    - Multi-line: "1" on one line, "Guidelines for..." on next (common in body)
    Skip TOC: if line_after title is page number ("3" or "3 of 26"), reject.
    Returns (is_chapter, chapter_num, title).
    """
    stripped = line.strip()
    # Single-line: "1 Guidelines for..."
    if len(stripped) >= 3:
        match = CHAPTER_HEADING.match(stripped)
        if match:
            num, rest = match.group(1), match.group(2).strip()
            if rest and len(rest) > 5 and not rest.isdigit():
                return True, num, rest
    # Multi-line: "1" or "2" alone, next line is title
    if stripped.isdigit() and len(stripped) <= 2 and next_line is not None:
        next_stripped = next_line.strip()
        if (
            next_stripped
            and len(next_stripped) > 15
            and not next_stripped.isdigit()
            and not next_stripped.startswith("---")
            and not PAGE_NUMBER_LINE.match(next_stripped)  # skip "3" or "3 of 26"
        ):
            # Skip TOC: line after title is page number
            if line_after is not None:
                la = line_after.strip()
                if PAGE_NUMBER_LINE.match(la):
                    return False, None, None
            return True, stripped, next_stripped
    return False, None, None

# _is_article_line is used to detect the article line
def _is_article_line(line: str) -> tuple[bool, str | None, str | None]:
    """Detect Article (1), Article (2). Returns (is_article, num, title)."""
    match = ARTICLE_PATTERN.match(line.strip())
    if match:
        return True, match.group(1), match.group(2).strip() or ""
    return False, None, None


# _is_clause_line is used to detect the clause line
def _is_clause_line(line: str, next_line: str | None = None) -> tuple[bool, str | None, str | None, bool]:
    """
    Detect clause numbering: 1.1, 1.2, (a), (b), 1. Text, a. Text.
    Multi-line: "1.3" + "Grant of Commercial Licence" on next line.
    Returns (is_clause, clause_id, rest_of_line, consumed_next).
    """
    stripped = line.strip()
    if not stripped:
        return False, None, None, False

    # 1.1, 1.2, 2.3 Title (single-line or multi-line)
    m = CLAUSE_NUMERIC.match(stripped)
    if m:
        rest = m.group(3).strip()
        if rest:
            return True, f"{m.group(1)}.{m.group(2)}", rest, False
        next_stripped = (next_line or "").strip()
        if next_stripped and len(next_stripped) > 2 and not next_stripped.isdigit() and not PAGE_NUMBER_LINE.match(next_stripped):
            return True, f"{m.group(1)}.{m.group(2)}", next_stripped, True
        return False, None, None, False  # "1.1" alone in TOC

    # (a), (b)
    m = CLAUSE_LETTER.match(stripped)
    if m:
        return True, f"({m.group(1).lower()})", m.group(2).strip(), False

    # 1. Text or 2. Text (short lines like "1." alone are ambiguous)
    m = CLAUSE_DOT.match(stripped)
    if m and len(stripped) > 4:
        return True, f"{m.group(1)}.", m.group(2).strip(), False

    # a. Text
    m = CLAUSE_LETTER_DOT.match(stripped)
    if m and len(stripped) > 4:
        return True, f"{m.group(1).lower()}.", m.group(2).strip(), False

    return False, None, None, False


# _is_definition_line is used to detect the definition line
def _is_definition_line(line: str) -> tuple[bool, str | None]:
    """Detect definition: "term" means ..."""
    match = DEFINITION_PATTERN.match(line.strip())
    if match:
        term = match.group(1).strip().strip('"\'')
        if len(term) > 2:
            return True, term
    return False, None

# parse_txt is used to parse the txt file
def parse_txt(txt_path: str | Path) -> dict[str, Any]:
    """
    Parse TXT file with line-by-line structured detection.
    Builds: Regulation → Chapter → Article → Clause
    """
    txt_path = Path(txt_path)
    if not txt_path.exists():
        raise FileNotFoundError(f"TXT not found: {txt_path}")

    lines = txt_path.read_text(encoding="utf-8", errors="replace").splitlines()
    regulation_id = txt_path.stem
    for line in lines[:30]:
        if REGULATION_TITLE.search(line):
            regulation_id = line.strip()[:80]
            break

    result: dict[str, Any] = {
        "regulation": regulation_id,
        "source_file": str(txt_path.name),
        "chapters": [],
        "definitions": [],
        "annexes": [],
        "appendices": [],
    }

    current_chapter: dict | None = None
    current_article: dict | None = None
    current_clause: dict | None = None
    clause_buffer: list[str] = []
    definition_buffer: list[str] = []
    current_definition_term: str = ""

    def flush_clause() -> None:
        nonlocal clause_buffer, current_clause
        if current_clause and clause_buffer:
            text = "\n".join(clause_buffer).strip()
            if text:
                current_clause["text"] = text
            clause_buffer.clear()

    def flush_definition(term: str | None = None) -> None:
        nonlocal definition_buffer, current_definition_term
        if definition_buffer and current_definition_term:
            text = " ".join(definition_buffer).strip()
            if text:
                result["definitions"].append({"term": current_definition_term, "text": text})
            definition_buffer.clear()
        if term:
            current_definition_term = term

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if PAGE_MARKER.match(line) or not stripped:
            i += 1
            continue

        # Chapter (single-line or multi-line: "1" + next line)
        next_line = lines[i + 1] if i + 1 < len(lines) else None
        line_after = lines[i + 2] if i + 2 < len(lines) else None
        is_ch, ch_num, ch_title = _is_chapter_line(line, next_line, line_after)
        if is_ch and ch_num and ch_title and len(ch_title) > 10:
            # Skip TOC: only accept chapters after we've seen Page 3 (body content)
            if not any("--- Page 3 ---" in lines[j] for j in range(i + 1)):
                i += 1
                continue
            flush_clause()
            flush_definition()
            current_chapter = {
                "chapter_id": f"Ch{ch_num}",
                "chapter_number": ch_num,
                "title": ch_title,
                "articles": [],
            }
            result["chapters"].append(current_chapter)
            current_article = None
            current_clause = None
            logger.info("chapter_detected", chapter_id=current_chapter["chapter_id"])
            # Multi-line: "1" + next line; single-line: "1 Guidelines..."
            step = 2 if stripped.isdigit() and len(stripped) <= 2 and next_line else 1
            i += step
            continue

        # Article
        is_art, art_num, art_title = _is_article_line(line)
        if is_art and art_num and current_chapter:
            flush_clause()
            flush_definition()
            current_article = {
                "article_id": f"Art{art_num}",
                "article_number": art_num,
                "title": art_title,
                "clauses": [],
            }
            current_chapter["articles"].append(current_article)
            current_clause = None
            logger.info("article_detected", article_id=current_article["article_id"])
            i += 1
            continue

        # Clause (1.1, 1.2, (a), 1. Text)
        clause_next = lines[i + 1] if i + 1 < len(lines) else None
        is_cl, clause_id, rest, consumed_next = _is_clause_line(line, clause_next)
        if is_cl and clause_id:
            flush_clause()
            flush_definition()
            if current_article:
                current_clause = {
                    "clause_id": f"{current_article['article_id']}_{clause_id.replace('.', '_').replace('(', '').replace(')', '')}",
                    "number": clause_id,
                    "title": rest or "",
                    "text": "",
                }
                current_article["clauses"].append(current_clause)
                clause_buffer.clear()
                if rest:
                    clause_buffer.append(rest)
                logger.info("clause_detected", clause_id=current_clause["clause_id"])
            elif current_chapter and not current_chapter["articles"]:
                current_article = {
                    "article_id": f"Art0",
                    "article_number": "0",
                    "title": "",
                    "clauses": [],
                }
                current_chapter["articles"].append(current_article)
                current_clause = {
                    "clause_id": f"Ch{current_chapter['chapter_number']}_{clause_id.replace('.', '_')}",
                    "number": clause_id,
                    "title": rest or "",
                    "text": "",
                }
                current_article["clauses"].append(current_clause)
                clause_buffer.clear()
                if rest:
                    clause_buffer.append(rest)
            i += 2 if consumed_next else 1
            continue

        # Definition
        is_def, term = _is_definition_line(line)
        if is_def and term:
            flush_clause()
            flush_definition(term)
            definition_buffer = [line.strip()]
            i += 1
            continue

        # Annex
        annex_m = ANNEX_PATTERN.match(stripped)
        if annex_m:
            flush_clause()
            result.setdefault("annexes", []).append({
                "annex_id": f"Annex_{annex_m.group(1)}",
                "title": annex_m.group(2).strip(),
            })
            i += 1
            continue

        # Appendix
        app_m = APPENDIX_PATTERN.match(stripped)
        if app_m:
            flush_clause()
            result.setdefault("appendices", []).append({
                "appendix_id": f"Appendix_{app_m.group(1)}",
                "title": app_m.group(2).strip(),
            })
            i += 1
            continue

        # Accumulate content
        if definition_buffer:
            definition_buffer.append(stripped)
        elif current_clause:
            clause_buffer.append(line)
        i += 1

    flush_clause()
    flush_definition()

    # Summary
    chapters = result.get("chapters", [])
    articles = sum(len(ch.get("articles", [])) for ch in chapters)
    clauses = sum(
        len(art.get("clauses", []))
        for ch in chapters
        for art in ch.get("articles", [])
    )
    defs = len(result.get("definitions", []))

    print("\n--- Parsing Summary ---")
    print(f"Chapters created:   {len(chapters)}")
    print(f"Articles created:  {articles}")
    print(f"Clauses created:   {clauses}")
    print(f"Definitions:       {defs}")
    print("------------------------\n")

    return result

# parse_txt_directory is used to parse the txt files in the directory
def parse_txt_directory(data_dir: Path) -> dict[str, Any]:
    """Parse all TXT files in directory and merge into single regulation structure."""
    txt_files = sorted(data_dir.glob("*.txt"))
    if not txt_files:
        raise FileNotFoundError(f"No TXT files in {data_dir}")

    merged: dict[str, Any] = {
        "regulation": "QCAR Air Transport",
        "source_files": [],
        "chapters": [],
        "definitions": [],
        "annexes": [],
        "appendices": [],
    }

    for txt_path in txt_files:
        parsed = parse_txt(txt_path)
        merged["source_files"].append(parsed["source_file"])
        merged["chapters"].extend(parsed.get("chapters", []))
        merged["definitions"].extend(parsed.get("definitions", []))
        merged["annexes"].extend(parsed.get("annexes", []))
        merged["appendices"].extend(parsed.get("appendices", []))

    return merged
