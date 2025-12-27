
import logging
import time
import shutil
from pathlib import Path
from docx import Document
import hashlib
import docx_extraction.ingestion as ingest
import docx_extraction.ingestion_contract as ic

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')

TEST_DOC_PATH = Path('test_ingestion_doc.docx')
DB_PATH = Path("doc_registry.db")

def create_initial_docx(path: Path):
    doc = Document()
    doc.add_heading('Test Document', 0)
    doc.add_heading('1. Introduction', level=1)
    doc.add_paragraph('This is version 1 of the document.')
    doc.save(path)
    logging.info(f"Created initial document at {path}")

def modify_docx(path: Path):
    doc = Document(path)
    doc.add_heading('2. Update', level=1)
    doc.add_paragraph('This is an update in version 2.')
    doc.save(path)
    logging.info(f"Modified document at {path}")

def calculate_file_hash(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()

def run_ingestion_cycle(doc_path: Path, cycle_name: str) -> dict:
    logging.info(f"--- Starting Cycle: {cycle_name} ---")
    
    # 1. Register
    with open(doc_path, "rb") as f:
        file_bytes = f.read()
    
    # Use content-based registration for strictness, or URI based.
    # Let's use CONTENT-based to see if ID changes when content changes?
    # Actually, usually DocID is logical (URI) and Version is content-based.
    # Let's assume URI is stable for the 'file on disk'.
    source_uri = f"file://{doc_path.absolute()}"
    
    # We use URI for identity, bytes for initial ID if needed, but usually ID = hash(URI)
    doc_id = ingest.register_document(source_uri)
    logging.info(f"Registered Doc ID: {doc_id}")

    # 2. Versioning
    # We simulate 'modified_at' from file system
    stats = doc_path.stat()
    modified_at = None # Let the system pick or use file time
    
    file_hash = calculate_file_hash(doc_path)
    
    # Check if this version already exists? 
    # The ingestion lib creates a new version entry for every call to create_document_version 
    # unless we check first. IDEMPOTENCY CHECK:
    latest_v = ingest.get_latest_version(doc_id)
    logging.info(f"Latest Version before processing: {latest_v}")

    # In a real app, we might verify file_hash against latest version hash to skip processing.
    # But here we call create_document_version to see what happens.
    
    # Force a slight sleep to ensure timestamps differ if we are strictly relying on time
    time.sleep(1.1) 
    
    doc_version = ingest.create_document_version(doc_id, file_hash)
    logging.info(f"Created/Retrieved Version: {doc_version}")
    
    # 3. Parse & Chunk
    elements = ingest.parse_document(doc_id, doc_version, doc_path)
    
    params = {
        "max_characters": 500,
        "combine_text_under_n_chars": 50,
        "preserve_list_structure": True,
        "break_on_top_level_sections": True
    }
    
    chunks = ingest.build_chunks(doc_id, doc_version, elements, params)
    
    # 4. Enrich & finalize IDs
    file_meta = ingest.extract_file_metadata(doc_path)
    chunks = ingest.enrich_chunks(chunks, file_meta)
    chunks = ingest.compute_chunk_ids_and_hashes(chunks)
    
    logging.info(f"Generated {len(chunks)} chunks.")
    if chunks:
        logging.info(f"Sample Chunk ID: {chunks[0].chunk_id}")
        logging.info(f"Sample Chunk Text: {chunks[0].text[:50]}...")
        
    return {
        "doc_id": doc_id,
        "doc_version": doc_version,
        "chunk_ids": [c.chunk_id for c in chunks],
        "chunks": chunks
    }

def main():
    # cleanup db for clean test
    if DB_PATH.exists():
        DB_PATH.unlink()
        logging.info("Cleaned up old DB.")
        # Re-init registry since we deleted the file
        ingest.init_registry()

    # Cycle 1: Initial Create
    create_initial_docx(TEST_DOC_PATH)
    result_1 = run_ingestion_cycle(TEST_DOC_PATH, "Initial Ingest")
    
    # Cycle 2: Idempotency (Run again without changes)
    logging.info("Running idempotency check (no file changes)...")
    result_2 = run_ingestion_cycle(TEST_DOC_PATH, "Idempotency Run")
    
    # Assertions for Idempotency
    # Doc ID should be same
    assert result_1['doc_id'] == result_2['doc_id'], "Doc ID changed!"
    
    # Chunk IDs should be identical if version logic is stable or if we are creating new versions?
    # If create_document_version makes a new timestamp version every time, chunk IDs WILL change 
    # because ID = hash(doc_id + VERSION + ...).
    # To achieve true idempotency for *downstream* (vector DB), we usually want to reuse the same version 
    # string if content hasn't changed, OR filter upstream.
    # Let's inspect behaviors.
    
    if result_1['doc_version'] != result_2['doc_version']:
        logging.warning("Note: A new version string was generated. This means Chunk IDs will rotate.")
    else:
        logging.info("Version string preserved.")
        
    # Cycle 3: Modification
    modify_docx(TEST_DOC_PATH)
    result_3 = run_ingestion_cycle(TEST_DOC_PATH, "Modified Document")
    
    assert result_3['doc_id'] == result_1['doc_id'], "Doc ID should remain stable for same URI."
    assert result_3['doc_version'] != result_1['doc_version'], "Version should change on modification."
    
    # Check chunk evolution
    # The first chunk "1. Introduction" might be identical in content, but since version changed,
    # its ID will change. This is "Re-ingestion" mode.
    logging.info("Test Complete.")

if __name__ == "__main__":
    main()
