
"""
Script to index ingested JSON chunks into a SQLite database.
Populates both a structured 'chunks' table (for resolution) and an FTS5 'chunks_fts' table (for lexical search).
"""

import argparse
import logging
import sys
import json
import sqlite3
from pathlib import Path

# Ensure we can import from the project root
sys.path.append(str(Path(__file__).resolve().parents[3]))
import docx_extraction.ingestion_contract as ic

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

def parse_args():
    parser = argparse.ArgumentParser(description="Index chunks into SQLite.")
    parser.add_argument(
        "--ingestion-dir", "-i",
        required=True,
        type=Path,
        help="Directory containing ingestion.json files."
    )
    parser.add_argument(
        "--db-path", "-d",
        type=Path,
        default=Path("doc_registry.db"),
        help="Path to the SQLite database (same as registry)."
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Drop existing tables before indexing."
    )
    return parser.parse_args()

def init_db(conn: sqlite3.Connection, refresh: bool):
    if refresh:
        logger.info("Dropping existing tables...")
        conn.execute("DROP TABLE IF EXISTS chunks_fts")
        conn.execute("DROP TABLE IF EXISTS chunks")
    
    # 1. Detailed Chunks Table (for Resolution)
    # Stores the full content and metadata found in ingestion contracts
    conn.execute("""
        CREATE TABLE IF NOT EXISTS chunks (
            chunk_id TEXT PRIMARY KEY,
            doc_id TEXT NOT NULL,
            doc_version TEXT NOT NULL,
            pipeline_version TEXT DEFAULT '1.0.0',
            chunk_index INTEGER,
            text TEXT,
            section_path TEXT,    -- JSON serialized
            element_types TEXT,   -- JSON serialized
            metadata TEXT,        -- JSON serialized (tags, debug info)
            FOREIGN KEY(doc_id) REFERENCES documents(doc_id)
        )
    """)

    # 2. FTS Table (for Lexical Search)
    # We map chunk_id to text.
    conn.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
            chunk_id UNINDEXED, 
            text, 
            doc_id UNINDEXED,
            tokenize='porter' 
        );
    """)
    
    conn.commit()

def index_docs(ingestion_dir: Path, conn: sqlite3.Connection):
    json_files = sorted(list(ingestion_dir.glob("**/ingestion.json")))
    if not json_files:
        logger.warning(f"No ingestion.json files found in {ingestion_dir}")
        return

    logger.info(f"Found {len(json_files)} documents. Indexing...")
    
    chunk_count = 0
    
    for json_path in json_files:
        try:
            with open(json_path, "r") as f:
                data = json.load(f)
            record = ic.DocumentIngestionRecord(**data)
            
            # Extract pipeline info
            pipeline_ver = record.provenance.pipeline_version
            
            # Prepare batches
            chunks_rows = []
            fts_rows = []
            
            for c in record.chunks:
                # Prepare metadata json
                # We can store extra info here if needed
                meta_dict = {
                   "kind": c.kind.value,
                   "tags": c.tags,
                   "extra": c.extra,
                   "file_name": record.file.file_name,
                   "source_uri": record.file.source_uri,
                   "pipeline_name": record.provenance.pipeline_name
                }
                
                # 1. Chunks Row
                chunks_rows.append((
                    c.chunk_id,
                    record.doc_id,
                    record.doc_version,
                    pipeline_ver,
                    c.chunk_index,
                    c.text,
                    json.dumps(c.section_path or []),
                    json.dumps(c.element_types or []),
                    json.dumps(meta_dict)
                ))
                
                # 2. FTS Row
                fts_rows.append((c.chunk_id, c.text, record.doc_id))
            
            # Bulk Insert
            if chunks_rows:
                conn.executemany("""
                    INSERT OR REPLACE INTO chunks 
                    (chunk_id, doc_id, doc_version, pipeline_version, chunk_index, text, section_path, element_types, metadata)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, chunks_rows)
                
                conn.executemany("""
                    INSERT INTO chunks_fts (chunk_id, text, doc_id) 
                    VALUES (?, ?, ?)
                """, fts_rows)
                
                chunk_count += len(chunks_rows)
                
        except Exception as e:
            logger.error(f"Failed to process {json_path}: {e}")
            
    conn.commit()
    logger.info(f"Indexed {chunk_count} chunks into DB.")

def main():
    args = parse_args()
    
    conn = sqlite3.connect(args.db_path)
    try:
        init_db(conn, args.refresh)
        index_docs(args.ingestion_dir, conn)
        
        # Optimize FTS
        logger.info("Optimizing FTS index...")
        conn.execute("INSERT INTO chunks_fts(chunks_fts) VALUES('optimize')")
        conn.commit()
    finally:
        conn.close()
        
    logger.info("Done.")

if __name__ == "__main__":
    main()
