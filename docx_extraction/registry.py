
"""
Registry module for managing document identity and versions in SQLite.
"""

import sqlite3
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, List, Tuple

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

    # NEW: Table to track ingestion runs (pipeline versions)
    # Keyed by pipeline_name AND pipeline_version to allow multiple versions of the same policy
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ingestions (
            doc_id TEXT,
            doc_version TEXT,
            pipeline_name TEXT,
            pipeline_version TEXT,
            created_at TEXT,
            PRIMARY KEY (doc_id, doc_version, pipeline_name, pipeline_version),
            FOREIGN KEY(doc_id, doc_version) REFERENCES versions(doc_id, version)
        )
    """)
    
    conn.commit()
    conn.close()

# -------------------------------------------------------------------------
# Identity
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
    modified_at: Optional[datetime] = None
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
    """Retrieves the latest version for a given doc_id from the DB."""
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

# -------------------------------------------------------------------------
# Ingestion Tracking
# -------------------------------------------------------------------------

def check_ingestion_exists(doc_id: str, doc_version: str, pipeline_name: str, pipeline_version: str) -> bool:
    """Returns True if this specific version has already been ingested with this pipeline version."""
    conn = _get_db_connection()
    try:
        cursor = conn.execute(
            "SELECT 1 FROM ingestions WHERE doc_id = ? AND doc_version = ? AND pipeline_name = ? AND pipeline_version = ?",
            (doc_id, doc_version, pipeline_name, pipeline_version)
        )
        return cursor.fetchone() is not None
    finally:
        conn.close()

def record_ingestion(doc_id: str, doc_version: str, pipeline_name: str, pipeline_version: str):
    """Refers to a successful run of a specific pipeline version on a specific doc version."""
    conn = _get_db_connection()
    try:
        conn.execute(
            "INSERT OR IGNORE INTO ingestions (doc_id, doc_version, pipeline_name, pipeline_version, created_at) VALUES (?, ?, ?, ?, ?)",
            (doc_id, doc_version, pipeline_name, pipeline_version, datetime.now(timezone.utc).isoformat())
        )
        conn.commit()
    finally:
        conn.close()
