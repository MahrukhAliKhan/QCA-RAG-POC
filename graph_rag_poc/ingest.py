import logging
import os
from pathlib import Path

from dotenv import load_dotenv

from app.ingestion.azure_search_uploader import create_or_update_index, upload_chunks
from app.ingestion.chunker import chunk_articles
from app.ingestion.embedding_generator import embed_chunks
from app.ingestion.graph_builder import build_graph
from app.ingestion.pdf_parser import extract_text_from_pdf
from app.ingestion.reference_extractor import extract_references
from app.ingestion.structure_extractor import extract_structure


load_dotenv()

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("ingest")


def main() -> None:
    data_dir = Path("data")
    default_pdf = data_dir / "regulation.pdf"
    pdf_path: Path

    if default_pdf.exists():
        pdf_path = default_pdf
    else:
        # Fallback: pick the first .pdf in data/ if present
        pdf_files = list(data_dir.glob("*.pdf"))
        if not pdf_files:
            raise FileNotFoundError(
                f"No PDF found. Put your regulation PDF in {data_dir} "
                f"(e.g. {default_pdf.name})."
            )
        pdf_path = pdf_files[0]
        logger.info("Using PDF file: %s", pdf_path)

    logger.info("Step 1/7: Parse PDF")
    raw_text = extract_text_from_pdf(pdf_path)

    logger.info("Step 2/7: Extract structure (articles/clauses/sub-clauses)")
    articles = extract_structure(raw_text)

    logger.info("Step 3/7: Extract references")
    refs = extract_references(articles)
    ref_map = {r.clause_id: r.references for r in refs}

    logger.info("Step 4/7: Chunk paragraphs (structure-aware)")
    chunks = chunk_articles(articles, references_by_clause=ref_map)
    if not chunks:
        raise RuntimeError("No chunks produced. Check the PDF parsing/structure extraction patterns.")

    logger.info("Step 5/7: Generate embeddings (Azure OpenAI)")
    chunks = embed_chunks(chunks)
    vector_dim = len(chunks[0].embedding or [])
    if vector_dim == 0:
        raise RuntimeError("Embeddings missing/empty. Check Azure OpenAI embedding deployment settings.")

    logger.info("Step 6/7: Create/update Azure AI Search index and upload documents")
    create_or_update_index(vector_dimensions=vector_dim)
    upload_chunks(chunks)

    logger.info("Step 7/7: Build Neo4j graph (MERGE nodes/edges)")
    build_graph(articles, chunks)

    logger.info("Ingestion complete.")


if __name__ == "__main__":
    main()

