
"""
Unified ingestion runner for DOCX documents.
Supports selectable policies (strategies) and metadata-based filtering.
"""

import argparse
import logging
import sys
import hashlib
from pathlib import Path
from datetime import datetime, timezone

# Ensure we can import from the project root
sys.path.append(str(Path(__file__).resolve().parents[3]))

import docx_extraction.registry as registry
import docx_extraction.policies as policies
import docx_extraction.parsing as parsing

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

def parse_args():
    parser = argparse.ArgumentParser(description="Ingest DOCX files with selectable policies.")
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
        "--pipeline-name", "-p",
        default="default",
        choices=list(policies.POLICY_REGISTRY.keys()),
        help="Ingestion policy to apply."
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
        help="Force re-ingestion even if artifact exists in DB."
    )
    return parser.parse_args()

def main():
    args = parse_args()
    
    # Init DB
    registry.DB_PATH = str(args.db_path)
    registry.init_registry()
    
    args.output_dir.mkdir(parents=True, exist_ok=True)
    
    # Initialize Policy
    PolicyClass = policies.get_policy(args.pipeline_name)
    policy = PolicyClass()
    
    logger.info(f"Using Policy: {policy.name} (v{policy.version})")
    
    files = sorted(list(args.input_dir.glob("*.docx")))
    if not files:
        logger.warning("No files found.")
        return

    success = 0
    skipped = 0
    
    for docx_path in files:
        if docx_path.name.startswith("~"):
            continue
            
        try:
            logger.info(f"Processing: {docx_path.name}")
            
            # 1. Identity
            source_uri = f"file://{docx_path.resolve()}"
            with open(docx_path, "rb") as f:
                file_bytes = f.read()
                file_hash = hashlib.sha256(file_bytes).hexdigest()
                
            doc_id = registry.register_document(source_uri, file_bytes)
            
            # Check version reuse
            # Note: create_document_version upserts if new hash, returns existing if same hash
            doc_version = registry.create_document_version(doc_id, file_hash)
            
            # 2. Check Exists (Idempotency)
            if not args.force and registry.check_ingestion_exists(doc_id, doc_version, policy.name, policy.version):
                logger.info(f"  Skipping {docx_path.name}: Already ingested with {policy.name} v{policy.version}")
                skipped += 1
                continue
                
            # 3. Process via Policy
            record = policy.process(doc_id, doc_version, docx_path, args.force)
            
            if record:
                # 4. Save Artifact
                doc_out_dir = args.output_dir / docx_path.stem
                doc_out_dir.mkdir(parents=True, exist_ok=True)
                
                output_json = doc_out_dir / "ingestion.json"
                with open(output_json, "w") as f:
                    f.write(record.model_dump_json(indent=2))
                    
                # Preview helper (inline or import if complex)
                _generate_preview(record, doc_out_dir / "chunk_preview.md")
                
                success += 1
                
        except Exception as e:
            logger.error(f"Failed to ingest {docx_path.name}: {e}", exc_info=True)

    logger.info(f"Complete. Success: {success}, Skipped: {skipped}, Total: {len(files)}")

def _generate_preview(record, path):
    """Simple markdown preview generator."""
    with open(path, "w") as f:
        f.write(f"# {record.file.file_name}\n")
        f.write(f"- Pipeline: {record.provenance.pipeline_name} v{record.provenance.pipeline_version}\n")
        f.write(f"- Sections: {record.stats.num_sections}\n\n")
        
        # New: List custom properties or policy extras if available
        # (Assuming we might put them in first chunk or just show chunks)
        
        for c in record.chunks:
            tags = f" `tags={c.tags}`" if c.tags else ""
            extras = f" `extra={c.extra}`" if c.extra else ""
            f.write(f"### [{c.chunk_index}] {c.kind.name} {tags}{extras}\n")
            f.write(f"Ref: `{' / '.join(c.section_path)}`\n\n")
            f.write(f"```text\n{c.text}\n```\n\n")

if __name__ == "__main__":
    main()
