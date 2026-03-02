"""
Neo4j Graph Builder for Qatar Civil Aviation Regulations.
Schema:
  Nodes: Regulation, Chapter, Article, Clause, Definition, Appendix, Annex
  Relationships: HAS_CHAPTER, HAS_ARTICLE, HAS_CLAUSE, DEFINES, HAS_APPENDIX, HAS_ANNEX, REFERENCES

Clause is the primary retrieval unit.
"""
#Import necessary libraries
from typing import Any
from neo4j import GraphDatabase
import structlog
from backend.config import get_settings

#logger is used to log the messages
logger = structlog.get_logger()

# get_driver is used to get the Neo4j driver
def get_driver():
    """Get Neo4j driver."""
    from backend.services.neo4j_service import get_neo4j_driver
    return get_neo4j_driver()

# _merge_node is used to merge the node
def _merge_node(
    tx,
    label: str,
    id_field: str,
    id_value: str,
    props: dict[str, Any],
) -> None:
    """Create or update node. Avoid duplicates."""
    set_props = {k: v for k, v in props.items() if k != id_field}
    params = {id_field: id_value, **set_props}
    param_ref = f"${id_field}"
    if set_props:
        set_clause = ", ".join(f"n.{k} = ${k}" for k in set_props)
        query = f"""
        MERGE (n:{label} {{{id_field}: {param_ref}}})
        SET {set_clause}
        """
    else:
        query = f"MERGE (n:{label} {{{id_field}: {param_ref}}})"
    tx.run(query, params)

# _merge_rel is used to merge the relationship
def _merge_rel(tx, from_label: str, from_id_field: str, from_id: str,
               to_label: str, to_id_field: str, to_id: str, rel_type: str) -> None:
    """Create relationship between nodes."""
    query = f"""
    MATCH (a:{from_label} {{{from_id_field}: $from_id}})
    MATCH (b:{to_label} {{{to_id_field}: $to_id}})
    MERGE (a)-[r:{rel_type}]->(b)
    """
    tx.run(query, {"from_id": from_id, "to_id": to_id})

# build_graph_from_parsed is used to build the graph from the parsed TXT structure
def build_graph_from_parsed(parsed: dict[str, Any], regulation_id: str | None = None) -> None:
    """
    Build Neo4j graph from parsed TXT structure.

    Structure: Regulation → Chapter → Article → Clause
    Plus: Definition, Annex, Appendix
    """
    reg_id = regulation_id or parsed.get("regulation", "QCAR")
    driver = get_driver()

    stats = {"clauses": 0, "articles": 0, "chapters": 0, "definitions": 0, "annexes": 0, "appendices": 0}

    with driver.session() as session:
        # Regulation node
        session.execute_write(
            lambda tx: _merge_node(tx, "Regulation", "regulation_id", reg_id, {"name": reg_id})
        )

        for ch in parsed.get("chapters", []):
            ch_id = ch.get("chapter_id", "")
            ch_num = ch.get("chapter_number", "")
            ch_title = ch.get("title", "")
            if not ch_id:
                continue
            session.execute_write(
                lambda tx, cid=ch_id, num=ch_num, tit=ch_title: _merge_node(
                    tx, "Chapter", "chapter_id", cid,
                    {"chapter_number": num, "title": tit[:500]}
                )
            )
            session.execute_write(
                lambda tx, cid=ch_id: _merge_rel(
                    tx, "Regulation", "regulation_id", reg_id,
                    "Chapter", "chapter_id", cid, "HAS_CHAPTER"
                )
            )
            stats["chapters"] += 1

            for art in ch.get("articles", []):
                art_id = art.get("article_id", "")
                art_num = art.get("article_number", "")
                art_title = art.get("title", "")
                if not art_id:
                    continue
                session.execute_write(
                    lambda tx, aid=art_id, num=art_num, tit=art_title: _merge_node(
                        tx, "Article", "article_id", aid,
                        {"article_number": num, "title": tit[:500]}
                    )
                )
                session.execute_write(
                    lambda tx, aid=art_id, cid=ch_id: _merge_rel(
                        tx, "Chapter", "chapter_id", cid,
                        "Article", "article_id", aid, "HAS_ARTICLE"
                    )
                )
                stats["articles"] += 1

                for cl in art.get("clauses", []):
                    cl_id = cl.get("clause_id", "")
                    cl_num = cl.get("number", "")
                    cl_title = cl.get("title", "")
                    cl_text = cl.get("text", "")
                    if not cl_id:
                        continue
                    session.execute_write(
                        lambda tx, cid=cl_id, num=cl_num, tit=cl_title, txt=cl_text: _merge_node(
                            tx, "Clause", "clause_id", cid,
                            {"number": num, "title": tit[:300], "text": txt[:4000]}
                        )
                    )
                    session.execute_write(
                        lambda tx, cid=cl_id, aid=art_id: _merge_rel(
                            tx, "Article", "article_id", aid,
                            "Clause", "clause_id", cid, "HAS_CLAUSE"
                        )
                    )
                    stats["clauses"] += 1

        for defn in parsed.get("definitions", []):
            term = defn.get("term", "")
            text = defn.get("text", "")
            if not term:
                continue
            def_id = f"DEF_{term.replace(' ', '_')[:50]}"
            session.execute_write(
                lambda tx, did=def_id, t=term, txt=text: _merge_node(
                    tx, "Definition", "definition_id", did,
                    {"term": t, "text": txt[:2000]}
                )
            )
            session.execute_write(
                lambda tx, did=def_id: _merge_rel(
                    tx, "Regulation", "regulation_id", reg_id,
                    "Definition", "definition_id", did, "DEFINES"
                )
            )
            stats["definitions"] += 1

        for ann in parsed.get("annexes", []):
            ann_id = ann.get("annex_id", "")
            ann_title = ann.get("title", "")
            if not ann_id:
                continue
            session.execute_write(
                lambda tx, aid=ann_id, tit=ann_title: _merge_node(
                    tx, "Annex", "annex_id", aid,
                    {"title": tit[:500]}
                )
            )
            session.execute_write(
                lambda tx, aid=ann_id: _merge_rel(
                    tx, "Regulation", "regulation_id", reg_id,
                    "Annex", "annex_id", aid, "HAS_ANNEX"
                )
            )
            stats["annexes"] += 1

        for app in parsed.get("appendices", []):
            app_id = app.get("appendix_id", "")
            app_title = app.get("title", "")
            if not app_id:
                continue
            session.execute_write(
                lambda tx, aid=app_id, tit=app_title: _merge_node(
                    tx, "Appendix", "appendix_id", aid,
                    {"title": tit[:500]}
                )
            )
            session.execute_write(
                lambda tx, aid=app_id: _merge_rel(
                    tx, "Regulation", "regulation_id", reg_id,
                    "Appendix", "appendix_id", aid, "HAS_APPENDIX"
                )
            )
            stats["appendices"] += 1

    driver.close()
    logger.info("graph_built", **stats)
    print("\n--- Graph Build Completed ---")
    print(f"Chapters:    {stats['chapters']}")
    print(f"Articles:   {stats['articles']}")
    print(f"Clauses:    {stats['clauses']}")
    print(f"Definitions: {stats['definitions']}")
    print(f"Annexes:    {stats['annexes']}")
    print(f"Appendices:  {stats['appendices']}")
    print("------------------------\n")

# build_graph_from_chunks is used to build the graph from the chunks
def build_graph_from_chunks(chunks: list[dict[str, Any]], regulation_id: str = "QCAR") -> None:
    """
    Legacy: Build from chunks (for backward compatibility).
    Prefer build_graph_from_parsed(parse_txt(...)) for TXT pipeline.
    """
    from backend.ingestion.parser import parse_txt
    raise NotImplementedError("Use build_graph_from_parsed(parse_txt(...)) for TXT pipeline")
