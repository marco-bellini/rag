
"""
Library for ingesting DOCX documents with robust ID generation, versioning, 
and intermediate representation normalization.

This module provides functions to:
1. Register documents and establish stable identity (backed by SQLite).
2. Parse content into normalized structures.
3. Build and enrich chunks for retrieval.
"""

import hashlib
import json
import sqlite3
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from unstructured.documents.elements import Element
from unstructured.partition.docx import partition_docx

import docx_extraction.ingestion_contract as ic
from docx_extraction.numbered_headers import chunk_by_numbered_header
from docx_extraction.properties import extract_docx_metadata

# -------------------------------------------------------------------------
# Configuration
# -------------------------------------------------------------------------

DB_PATH = "doc_registry.db"

def _get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_registry():
    """Initializes the SQLite registry tables if they don't exist."""
    conn = _get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS documents (
            doc_id TEXT PRIMARY KEY,
            source_uri TEXT,
            created_at TEXT
        )
    """)
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS versions (
            doc_id TEXT,
            version TEXT,
            file_hash TEXT,
            created_at TEXT,
            PRIMARY KEY (doc_id, version),
            FOREIGN KEY(doc_id) REFERENCES documents(doc_id)
        )
    """)
    
    conn.commit()
    conn.close()

# Ensure DB is initialized on module load.
init_registry()


# -------------------------------------------------------------------------
# 1. Document Registration and Identity
# -------------------------------------------------------------------------

def register_document(source_uri: str, file_bytes: Optional[bytes] = None) -> str:
    """
    Registers a document and returns a stable document ID.
    Upserts into the local registry.
    """
    if file_bytes:
        # Content-addressable ID (preferred for strict deduplication)
        doc_id = hashlib.sha256(file_bytes).hexdigest()
    else:
        # Logical ID based on URI
        doc_id = hashlib.sha256(source_uri.encode("utf-8")).hexdigest()
        
    conn = _get_db_connection()
    try:
        conn.execute(
            "INSERT OR IGNORE INTO documents (doc_id, source_uri, created_at) VALUES (?, ?, ?)",
            (doc_id, source_uri, datetime.now(timezone.utc).isoformat())
        )
        conn.commit()
    finally:
        conn.close()
        
    return doc_id


def create_document_version(
    doc_id: str, 
    file_hash: str, 
    modified_at: Optional[datetime] = None, 
    source_uri: Optional[str] = None
) -> str:
    """
    Creates (or retrieves) a version string for the document and records it in the registry.
    
    Idempotency check: matches file_hash against latest version.
    """
    conn = _get_db_connection()
    try:
        # Check latest version first
        cursor = conn.execute(
            "SELECT version, file_hash FROM versions WHERE doc_id = ? ORDER BY version DESC LIMIT 1", 
            (doc_id,)
        )
        row = cursor.fetchone()
        
        if row and row['file_hash'] == file_hash:
            # Content hasn't changed, reuse existing version ID
            return row['version']

        # Determine new version
        if modified_at:
            if modified_at.tzinfo is None:
                modified_at = modified_at.replace(tzinfo=timezone.utc)
            version = modified_at.isoformat()
        else:
            version = datetime.now(timezone.utc).isoformat()
            
        conn.execute(
            "INSERT OR IGNORE INTO versions (doc_id, version, file_hash, created_at) VALUES (?, ?, ?, ?)",
            (doc_id, version, file_hash, datetime.now(timezone.utc).isoformat())
        )
        conn.commit()
        return version
    finally:
        conn.close()


def get_latest_version(doc_id: str) -> Optional[str]:
    """
    Retrieves the latest version for a given doc_id from the DB.
    """
    conn = _get_db_connection()
    try:
        cursor = conn.execute(
            "SELECT version FROM versions WHERE doc_id = ? ORDER BY version DESC LIMIT 1", 
            (doc_id,)
        )
        row = cursor.fetchone()
        return row['version'] if row else None
    finally:
        conn.close()


def list_versions(doc_id: str) -> List[str]:
    """
    Lists all known versions for a doc_id from the DB.
    """
    conn = _get_db_connection()
    try:
        cursor = conn.execute(
            "SELECT version FROM versions WHERE doc_id = ? ORDER BY version DESC", 
            (doc_id,)
        )
        return [row['version'] for row in cursor.fetchall()]
    finally:
        conn.close()


# -------------------------------------------------------------------------
# 2. Parse and Normalize
# -------------------------------------------------------------------------

def parse_document(
    doc_id: str, 
    doc_version: str, 
    file_path: Path
) -> List[Element]:
    """
    Parses a DOCX file into normalized unstructured Elements.
    """
    return partition_docx(
        filename=str(file_path),
        infer_table_structure=True
    )


def extract_file_metadata(file_path: Path) -> ic.DocxCoreProperties:
    """
    Extracts core DOCX properties and maps them to the contract model.
    """
    meta_dict = extract_docx_metadata(str(file_path))['file']
    
    return ic.DocxCoreProperties(
        title=meta_dict.get('title'),
        subject=meta_dict.get('subject'),
        keywords=", ".join(meta_dict.get('keywords', [])) if meta_dict.get('keywords') else None,
        author=meta_dict.get('author'),
        last_modified_by=meta_dict.get('last_modified_by'),
        created=meta_dict.get('created'),
        modified=meta_dict.get('modified'),
        revision=str(meta_dict.get('revision')) if meta_dict.get('revision') else None
    )


def extract_content_stats(
    file_path: Path, 
    elements: Optional[List[Element]] = None
) -> Tuple[ic.ContentStats, ic.QualitySignals]:
    """
    Computes content statistics and quality signals.
    """
    if elements is None:
        elements = partition_docx(str(file_path), infer_table_structure=True)
        
    meta_dict = extract_docx_metadata(str(file_path))
    content = meta_dict['content']
    quality = meta_dict['quality']
    
    stats = ic.ContentStats(
        num_characters=content.get('num_characters', 0),
        num_words=content.get('num_words', 0),
        num_sections=content.get('num_sections', 0),
        num_paragraphs=content.get('num_paragraphs', 0),
        num_list_items=content.get('num_list_items', 0),
        num_tables=content.get('num_tables', 0)
    )
    
    # Enhanced quality signals
    signals = ic.QualitySignals(
        headings_detected=quality.get('headings_detected', content.get('num_sections', 0) > 0),
        avg_words_per_section=quality.get('avg_words_per_section'),
        has_tables=quality.get('has_tables', False)
    )
    
    return stats, signals


def validate_structure(
    stats: ic.ContentStats, 
    quality: ic.QualitySignals
) -> List[str]:
    """
    Validates document structure and returns a list of warnings.
    Designed to be easily extensible.
    """
    warnings = []
    
    # Rule 1: Minimum structure check
    if stats.num_sections == 0:
        warnings.append("StructureCheck: No headings/sections detected.")
    
    # Rule 2: Chunking suitability (huge paragraphs/sections)
    if quality.avg_words_per_section and quality.avg_words_per_section > 2000:
        warnings.append(f"StructureCheck: Average words per section is very high ({int(quality.avg_words_per_section)}).")
        
    # Rule 3: Table detection integrity
    if stats.num_tables > 0 and not quality.has_tables:
        warnings.append("StructureCheck: Tables detected but quality signal 'has_tables' is False.")
    elif stats.num_tables > 10:
        warnings.append(f"ComplexDoc: Document contains significant tabular data ({stats.num_tables} tables).")

    return warnings


# -------------------------------------------------------------------------
# 3. Chunking and Enrichment
# -------------------------------------------------------------------------

def build_chunks(
    doc_id: str, 
    doc_version: str, 
    elements: List[Element], 
    params: Dict[str, Any]
) -> List[ic.ChunkRecord]:
    """
    Chunks elements using the numbered headers strategy and builds basic ChunkRecords.
    """
    # Extract params with defaults
    chunks = chunk_by_numbered_header(
        elements,
        max_characters=params.get("max_characters", 1500),
        combine_text_under_n_chars=params.get("combine_text_under_n_chars", 200),
        preserve_list_structure=params.get("preserve_list_structure", True),
        break_on_top_level_sections=params.get("break_on_top_level_sections", True)
    )

    records = []
    for i, c in enumerate(chunks):
        c_text = c.text
        
        # Determine kind
        kind = ic.ChunkKind.section
        if "Table" in str(type(c)):
            kind = ic.ChunkKind.table

        # Extract element types
        orig_elements = getattr(c.metadata, 'orig_elements', [])
        element_types = [type(el).__name__ for el in orig_elements] if orig_elements else []
        
        # Recover section path
        section_path = getattr(c.metadata, 'section_path', [])

        rec = ic.ChunkRecord(
            chunk_id="", # Populated in compute step
            doc_id=doc_id,
            doc_version=doc_version,
            kind=kind,
            text=c_text,
            chunk_index=i,
            section_path=section_path,
            chunk_sha256="", # Populated in compute step
            element_types=element_types
        )
        records.append(rec)
        
    return records


def enrich_chunks(
    chunks: List[ic.ChunkRecord], 
    doc_meta: ic.DocxCoreProperties
) -> List[ic.ChunkRecord]:
    """
    Enriches chunk records with domain-specific metadata, tags, or computed fields.
    """
    for c in chunks:
        # Example Enrichment: Add specific tags if document is a certain type
        if doc_meta.title and "Policy" in doc_meta.title:
            c.tags.append("policy")
        
        # Example: Propagate authors
        if doc_meta.author:
             c.extra["author"] = doc_meta.author

    return chunks


def compute_chunk_ids_and_hashes(
    chunks: List[ic.ChunkRecord]
) -> List[ic.ChunkRecord]:
    """
    Finalizes chunk IDs and hashes for idempotency.
    """
    for c in chunks:
        # Compute Content Hash
        c_hash = hashlib.sha256(c.text.encode("utf-8")).hexdigest()
        c.chunk_sha256 = c_hash
        
        # Compute Stable Chunk ID
        # Format: hash(doc_id + doc_version + section_path_str + index + content_hash)
        section_path_str = "/".join(c.section_path)
        raw_id = f"{c.doc_id}{c.doc_version}{section_path_str}{c.chunk_index}{c_hash}"
        c.chunk_id = hashlib.md5(raw_id.encode("utf-8")).hexdigest()
        
    return chunks
