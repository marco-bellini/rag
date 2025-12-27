
"""
Production ingestion script for DOCX documents.
Orchestrates the extraction, parsing, chunking, and registration of documents.
"""

import argparse
import logging
import sys
import json
from pathlib import Path
from datetime import datetime, timezone

# Ensure we can import from the project root
sys.path.append(str(Path(__file__).resolve().parents[2]))

import docx_extraction.ingestion as ingest
import docx_extraction.ingestion_contract as ic

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

def parse_args():
    parser = argparse.ArgumentParser(description="Ingest DOCX files into the RAG pipeline.")
    parser.add_argument(
        "--input-dir", "-i", 
        required=True, 
        type=Path,
        help="Directory containing .docx files to ingest."
    )
    parser.add_argument(
        "--output-dir", "-o", 
        required=True, 
        type=Path,
        help="Directory to store resulting JSON ingestion records."
    )
    parser.add_argument(
        "--db-path", "-d", 
        type=Path, 
        default=Path("doc_registry.db"),
        help="Path to the SQLite registry database."
    )
    parser.add_argument(
        "--force", 
        action="store_true", 
        help="Force re-ingestion even if version is unchanged (bypasses idempotency check if possible)."
    )
    return parser.parse_args()

def process_single_document(
    docx_path: Path, 
    output_dir: Path, 
    force: bool = False
) -> bool:
    """
    Ingests a single document.
    Returns True if successful, False otherwise.
    """
    try:
        logger.info(f"Processing: {docx_path.name}")
        
        # 1. Identity & Registration
        # We use the absolute path as the source_uri
        source_uri = f"file://{docx_path.resolve()}"
        
        # Calculate file hash for versioning check
        with open(docx_path, "rb") as f:
            file_bytes = f.read()
            file_hash = ingest.hashlib.sha256(file_bytes).hexdigest()

        # Register document (creates entry in 'documents' table if new)
        doc_id = ingest.register_document(source_uri)
        
        # Check version (idempotency)
        # Note: create_document_version already checks if file_hash matches latest
        # to reuse version ID.
        latest_version_before = ingest.get_latest_version(doc_id)
        doc_version = ingest.create_document_version(doc_id, file_hash)
        
        logger.info(f"  DocID: {doc_id[:8]}... | Version: {doc_version}")

        # Idempotency Skip
        if not force and latest_version_before == doc_version:
             logger.info("  Content unchanged. Proceeding to regenerate artifacts (stable ID).")

        # 2. Extraction & Stats
        elements = ingest.parse_document(doc_id, doc_version, docx_path)
        file_meta = ingest.extract_file_metadata(docx_path)
        stats, quality = ingest.extract_content_stats(docx_path, elements)
        
        # 3. Validation
        warnings = ingest.validate_structure(stats, quality)
        for w in warnings:
            logger.warning(f"  Validation Warning: {w}")

        # 4. Chunking
        chunk_params = {
            "max_characters": 1500,
            "combine_text_under_n_chars": 200,
            "preserve_list_structure": True,
            "break_on_top_level_sections": True
        }
        chunks = ingest.build_chunks(doc_id, doc_version, elements, chunk_params)
        
        # 5. Enrichment & ID Computation
        chunks = ingest.enrich_chunks(chunks, file_meta)
        chunks = ingest.compute_chunk_ids_and_hashes(chunks)
        
        # 6. Assemble Contract Record
        # Create FileDescriptor
        file_desc = ic.FileDescriptor(
            source_type=ic.SourceType.docx,
            file_name=docx_path.name,
            source_uri=source_uri,
            size_bytes=docx_path.stat().st_size,
            sha256=file_hash
        )
        
        # Provenance
        provenance = ic.ProcessingProvenance(
            pipeline_version="1.0.0",
            ingested_at=datetime.now(timezone.utc),
            parameters=chunk_params
        )
        
        record = ic.DocumentIngestionRecord(
            doc_id=doc_id,
            doc_version=doc_version,
            file=file_desc,
            docx_properties=file_meta,
            stats=stats,
            quality=quality,
            provenance=provenance,
            chunks=chunks,
            warnings=warnings
        )
        
        # 7. Write Output
        doc_out_dir = output_dir / docx_path.stem
        doc_out_dir.mkdir(parents=True, exist_ok=True)
        
        output_json = doc_out_dir / "ingestion.json"
        with open(output_json, "w") as f:
            f.write(record.model_dump_json(indent=2))
            
        # Optional: Preview
        _generate_preview(record, doc_out_dir / "chunk_preview.md")
        
        logger.info(f"  Success! Artifacts saved to {doc_out_dir}")
        return True

    except Exception as e:
        logger.error(f"  Failed to process {docx_path.name}", exc_info=True)
        return False

def _generate_preview(record: ic.DocumentIngestionRecord, path: Path):
    """Helper to generate a human-readable MD preview."""
    with open(path, "w") as f:
        f.write(f"# Ingestion Preview: {record.file.file_name}\n\n")
        f.write(f"- **DocID**: `{record.doc_id}`\n")
        f.write(f"- **Version**: `{record.doc_version}`\n")
        f.write(f"- **Total Chunks**: {len(record.chunks)}\n")
        if record.warnings:
            f.write("\n**Warnings**:\n")
            for w in record.warnings:
                f.write(f"- ⚠️ {w}\n")
        f.write("\n---\n\n")
        
        for c in record.chunks:
            f.write(f"### Chunk {c.chunk_index} (`{c.chunk_id[:8]}...`)\n")
            if c.section_path:
                f.write(f"**Path**: `{' / '.join(c.section_path)}`\n\n")
            f.write(f"```text\n{c.text}\n```\n\n")
            f.write(f"*Type: {c.kind} | Length: {len(c.text)} chars*\n")
            f.write("---\n")

def main():
    args = parse_args()
    
    # Setup DB Path (Runtime configuration)
    ingest.DB_PATH = str(args.db_path)
    # Re-init registry to ensure tables exist in the specified DB
    ingest.init_registry()
    
    if not args.input_dir.exists():
        logger.error(f"Input directory not found: {args.input_dir}")
        sys.exit(1)
        
    args.output_dir.mkdir(parents=True, exist_ok=True)
    
    logger.info(f"Starting ingestion from {args.input_dir}")
    logger.info(f"Registry DB: {args.db_path}")
    
    files = sorted(list(args.input_dir.glob("*.docx")))
    if not files:
        logger.warning("No .docx files found in input directory.")
        return

    success_count = 0
    for docx_file in files:
        if docx_file.name.startswith("~"):
            continue
        if process_single_document(docx_file, args.output_dir, args.force):
            success_count += 1
            
    logger.info(f"Ingestion complete. Processed {success_count}/{len(files)} documents successfully.")

if __name__ == "__main__":
    main()
