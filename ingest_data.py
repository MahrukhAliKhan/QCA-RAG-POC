"""
Ingest TXT files from the data/ folder (Azure Document Intelligence extracted).

Run this script to parse, chunk, build graph, and index vectors for all TXTs in data/.
Usage (from qcar_rag directory, with venv activated):
    python ingest_data.py
    python ingest_data.py --skip-graph   # Skip Neo4j when not running
    DRY_RUN=True python ingest_data.py  # Skip Azure indexing, only build graph
"""
#Import necessary libraries
import argparse
import json
import os
import sys
from pathlib import Path
# Load .env BEFORE any other imports that use env vars
from dotenv import load_dotenv
load_dotenv()
# Ensure project root is in path
PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))
from backend.ingestion.parser import parse_txt, parse_txt_directory
from backend.ingestion.chunker import chunk_parsed_regulation
from backend.ingestion.graph_builder import build_graph_from_parsed
from backend.ingestion.vector_indexer import index_chunks

#DATA_DIR: Is the directory where the TXT files are stored
DATA_DIR = PROJECT_ROOT / "data"

# ingest_txt is used to ingest the TXT file
def ingest_txt(
    txt_path: Path,
    skip_graph: bool = False,
    skip_azure: bool = False,
    recreate_index: bool = False,
    dry_run: bool = False,
) -> dict:
    """Run full ingestion pipeline on a single TXT file."""
    print(f"Parsing: {txt_path.name}")
    parsed = parse_txt(txt_path)
    regulation_id = parsed.get("regulation", txt_path.stem)

    chapters = parsed.get("chapters", [])
    articles = sum(len(ch.get("articles", [])) for ch in chapters)
    clauses = sum(
        len(art.get("clauses", []))
        for ch in chapters
        for art in ch.get("articles", [])
    )
    definitions = len(parsed.get("definitions", []))

    print(f"  Chapters created:   {len(chapters)}")
    print(f"  Articles created:   {articles}")
    print(f"  Clauses created:    {clauses}")
    print(f"  Definitions:        {definitions}")

    print("  Chunking (clause-based)...")
    chunks = chunk_parsed_regulation(parsed)
    print(f"  Created {len(chunks)} chunks")

    if not skip_graph:
        print("  Building Neo4j graph...")
        build_graph_from_parsed(parsed, regulation_id)
    else:
        print("  Skipping Neo4j graph (--skip-graph)")

    if not dry_run and not skip_azure:
        from backend.config import get_settings
        azure_key = (get_settings().azure_search_key or "").strip()
        if not azure_key:
            print("\n  ERROR: AZURE_SEARCH_API_KEY (or AZURE_SEARCH_KEY) is missing. Set it in .env before indexing.")
            print("  Stopping before Azure indexing. Use DRY_RUN=True or --skip-azure to skip.")
            return {"regulation_id": regulation_id, "chunks_count": len(chunks)}
        print("  Generating embeddings and indexing in Azure AI Search...")
        index_chunks(chunks, create_index=True, recreate_index=recreate_index, dry_run=False)
    elif skip_azure:
        print("  Skipping Azure indexing (--skip-azure)")
    else:
        print("  DRY_RUN: Skipping Azure AI Search indexing")
        index_chunks(chunks, create_index=False, dry_run=True)

    chunks_file = PROJECT_ROOT / "chunks.json"
    with open(chunks_file, "w", encoding="utf-8") as f:
        json.dump(
            [{k: v for k, v in c.items() if k != "embedding"} for c in chunks],
            f,
            indent=2,
            ensure_ascii=False,
        )
    print(f"  Saved chunks to {chunks_file}")

    return {"regulation_id": regulation_id, "chunks_count": len(chunks)}

# main is used to ingest the TXT files
def main():
    parser = argparse.ArgumentParser(description="Ingest TXT files from data/ folder")
    parser.add_argument("--skip-graph", action="store_true", help="Skip Neo4j when not running")
    parser.add_argument("--skip-azure", action="store_true", help="Skip embeddings and Azure indexing")
    parser.add_argument("--recreate-index", action="store_true", help="Delete Azure index first (fixes algorithm error)")
    parser.add_argument("--dry-run", action="store_true", help="Skip Azure indexing")
    parser.add_argument("--merge", action="store_true", help="Merge all TXTs into single regulation")
    args = parser.parse_args()

    dry_run = args.dry_run or os.environ.get("DRY_RUN", "").lower() in ("true", "1", "yes")

    if not DATA_DIR.exists():
        print(f"Creating data directory: {DATA_DIR}")
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        print("  Add TXT files to data/ and run again.")
        return 1

    txt_files = sorted(DATA_DIR.glob("*.txt"))
    if not txt_files:
        print(f"No TXT files found in {DATA_DIR}")
        print("  Add regulation TXT files (from Azure Document Intelligence) and run again.")
        return 1

    if args.merge:
        # Parse all TXTs and merge into single regulation
        print(f"Merging {len(txt_files)} TXT file(s) from {DATA_DIR}\n")
        parsed = parse_txt_directory(DATA_DIR)
        regulation_id = parsed.get("regulation", "QCAR Air Transport")

        chapters = parsed.get("chapters", [])
        articles = sum(len(ch.get("articles", [])) for ch in chapters)
        clauses = sum(
            len(art.get("clauses", []))
            for ch in chapters
            for art in ch.get("articles", [])
        )
        definitions = len(parsed.get("definitions", []))

        print(f"  Chapters created:   {len(chapters)}")
        print(f"  Articles created:   {articles}")
        print(f"  Clauses created:   {clauses}")
        print(f"  Definitions:       {definitions}")

        print("  Chunking (clause-based)...")
        chunks = chunk_parsed_regulation(parsed)
        print(f"  Created {len(chunks)} chunks")

        if not args.skip_graph:
            print("  Building Neo4j graph...")
            build_graph_from_parsed(parsed, regulation_id)
        else:
            print("  Skipping Neo4j graph (--skip-graph)")

        if not dry_run and not args.skip_azure:
            from backend.config import get_settings
            azure_key = (get_settings().azure_search_key or "").strip()
            if not azure_key:
                print("\n  ERROR: AZURE_SEARCH_API_KEY (or AZURE_SEARCH_KEY) is missing.")
                return 1
            print("  Generating embeddings and indexing in Azure AI Search...")
            index_chunks(chunks, create_index=True, recreate_index=args.recreate_index, dry_run=False)
        elif args.skip_azure:
            print("  Skipping Azure indexing (--skip-azure). Run: python scripts/index_vectors.py --merge")
        else:
            print("  DRY_RUN: Skipping Azure AI Search indexing")
            index_chunks(chunks, create_index=False, dry_run=True)

        chunks_file = PROJECT_ROOT / "chunks.json"
        with open(chunks_file, "w", encoding="utf-8") as f:
            json.dump(
                [{k: v for k, v in c.items() if k != "embedding"} for c in chunks],
                f,
                indent=2,
                ensure_ascii=False,
            )
        print(f"  Saved chunks to {chunks_file}")

        print(f"\nDone: {len(chunks)} chunks for {regulation_id}\n")
    else:
        # Process each TXT separately
        print(f"Ingesting {len(txt_files)} TXT(s) from {DATA_DIR}\n")
        for txt_path in txt_files:
            try:
                result = ingest_txt(
                    txt_path,
                    skip_graph=args.skip_graph,
                    skip_azure=args.skip_azure,
                    recreate_index=args.recreate_index,
                    dry_run=dry_run,
                )
                print(f"\nDone: {result['chunks_count']} chunks for {result['regulation_id']}\n")
            except Exception as e:
                print(f"\nError ingesting {txt_path.name}: {e}")
                raise

    print("Ingestion complete. Run: python start_app.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
