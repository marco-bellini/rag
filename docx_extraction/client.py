
"""
Client module for querying the doc registry and chunks DB.
Provides convenience functions to discover content.
"""

import sqlite3
import json
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional

import docx_extraction.registry as registry

class RegistryClient:
    def __init__(self, db_path: str = "doc_registry.db"):
        self.db_path = db_path

    def _get_conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def list_ingested_docs(self, filter_clause: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Lists documents with basic metadata.
        Args:
            filter_clause: Optional SQL WHEN clause (caution: sql injection risk if exposed to users).
                           Prefer filtering in python for safety if external input.
        """
        conn = self._get_conn()
        try:
            # Join documents and versions to get latest
            sql = """
                SELECT d.doc_id, d.source_uri, v.version, v.created_at, i.pipeline_name, i.pipeline_version
                FROM documents d
                JOIN versions v ON d.doc_id = v.doc_id
                JOIN ingestions i ON d.doc_id = i.doc_id AND v.version = i.doc_version
                ORDER BY v.created_at DESC
            """
            cursor = conn.execute(sql)
            rows = cursor.fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def list_indexing_status(self) -> List[Dict[str, Any]]:
        """
        Queries the 'chunks' table to see what is actually indexed and searchable.
        """
        conn = self._get_conn()
        try:
            # Check if tables exist
            cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='chunks'")
            if not cursor.fetchone():
                return []

            sql = """
                SELECT doc_id, doc_version, pipeline_version, COUNT(*) as chunk_count
                FROM chunks
                GROUP BY doc_id, doc_version, pipeline_version
            """
            cursor = conn.execute(sql)
            return [dict(row) for row in cursor.fetchall()]
        finally:
            conn.close()

    def get_document_metadata(self, doc_id: str) -> Dict[str, Any]:
        """
        Example: Fetch custom metadata stashed in the chunks (brute force or if we had a doc_meta table).
        Since we stash tags in chunks, we can peek at the first chunk.
        """
        conn = self._get_conn()
        try:
            cursor = conn.execute("SELECT metadata FROM chunks WHERE doc_id = ? LIMIT 1", (doc_id,))
            row = cursor.fetchone()
            if row and row['metadata']:
                return json.loads(row['metadata'])
            return {}
        finally:
            conn.close()

    def get_document_versions(self, doc_id: str) -> List[Dict[str, Any]]:
        """
        Returns all known versions of a document and their ingestion details.
        Also checks if they are currently indexed (active).
        """
        conn = self._get_conn()
        try:
            # 1. Get raw versions and ingestions
            sql = """
                SELECT v.version, v.created_at as ver_created, i.pipeline_name, i.pipeline_version, i.created_at as ing_created
                FROM versions v
                LEFT JOIN ingestions i ON v.doc_id = i.doc_id AND v.version = i.doc_version
                WHERE v.doc_id = ?
                ORDER BY v.created_at DESC
            """
            cursor = conn.execute(sql, (doc_id,))
            rows = cursor.fetchall()
            
            # 2. Check which are active (indexed)
            # We can check specific (doc_id, doc_version, pipeline_version) presence in chunks
            # Check if table exists first provided safety
            active_set = set()
            cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='chunks'")
            if cursor.fetchone():
                active_sql = """
                    SELECT DISTINCT doc_version, pipeline_version 
                    FROM chunks 
                    WHERE doc_id = ?
                """
                active_cursor = conn.execute(active_sql, (doc_id,))
                active_set = {(r['doc_version'], r['pipeline_version']) for r in active_cursor.fetchall()}
            
            results = []
            for r in rows:
                d = dict(r)
                # If pipeline_version is None (no ingestion recorded), it can't be active
                is_active = (d['version'], d['pipeline_version']) in active_set if d['pipeline_version'] else False
                d['is_active'] = is_active
                results.append(d)
                
            return results
        finally:
            conn.close()

    def get_document_history(self, doc_id: str) -> Dict[str, Any]:
        """
        Returns a rich view of the document's history.
        """
        conn = self._get_conn()
        try:
            # Basic info
            doc = conn.execute("SELECT * FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
            if not doc:
                return None
            
            return {
                "info": dict(doc),
                "versions": self.get_document_versions(doc_id)
            }
        finally:
            conn.close()

    def get_pipeline_stats(self) -> List[Dict[str, Any]]:
        """
        Summary of which pipelines are being used.
        """
        conn = self._get_conn()
        try:
            sql = """
                SELECT pipeline_name, pipeline_version, COUNT(*) as use_count
                FROM ingestions
                GROUP BY pipeline_name, pipeline_version
                ORDER BY use_count DESC
            """
            return [dict(r) for r in conn.execute(sql).fetchall()]
        finally:
            conn.close()

if __name__ == "__main__":
    # Demo
    client = RegistryClient("doc_registry_v2.db") # Use the verification DB for demo if exists, else default
    if not Path("doc_registry_v2.db").exists():
        client = RegistryClient("doc_registry.db")
    
    print(f"Using DB: {client.db_path}")

    print("\n=== Pipeline Usage ===")
    for stat in client.get_pipeline_stats():
        print(f"Pipeline: {stat['pipeline_name']} v{stat['pipeline_version']} | Uses: {stat['use_count']}")
    
    print("\n=== Ingested Docs Overview ===")
    docs = client.list_ingested_docs()
    seen_ids = set()
    for doc in docs:
        print(f"[Doc] {doc['source_uri']}")
        print(f"      ID: {doc['doc_id'][:8]}... | Ver: {doc['version']} | Pipeline: {doc['pipeline_name']} v{doc['pipeline_version']}")
        seen_ids.add(doc['doc_id'])
        
    print("\n=== History Details (Sample) ===")
    if seen_ids:
        first_doc_id = list(seen_ids)[0]
        hist = client.get_document_history(first_doc_id)
        print(f"Doc: {hist['info']['source_uri']}")
        for v in hist['versions']:
            active_mark = "[ACTIVE]" if v['is_active'] else "[INACTIVE]"
            p_name = v['pipeline_name'] or "N/A"
            p_ver = v['pipeline_version'] or "N/A"
            print(f"  {active_mark} Ver: {v['version']} | Pipeline: {p_name} v{p_ver}")
