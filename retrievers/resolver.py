
from typing import List, Dict, Optional
import sqlite3
import json
import logging
from pathlib import Path

# Ensure imports work if run as script or module
try:
    from retrievers.contracts import SearchResult
    from retrievers.resolved_contracts import ResolvedHit
except ImportError:
    pass

logger = logging.getLogger(__name__)

class SQLiteResolver:
    """
    Resolver that looks up chunk details from the SQLite 'chunks' table.
    """
    
    def __init__(self, db_path: str):
        self.db_path = Path(db_path)
        if not self.db_path.exists():
            logger.warning(f"SQLiteResolver DB not found at {self.db_path}")

    def resolve(self, hits: List[SearchResult]) -> List[ResolvedHit]:
        if not hits:
            return []
            
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        
        resolved = []
        try:
            # We want to maintain the order of hits. 
            # SQL IN clause does not guarantee order.
            # We fetch all matching IDs then map them back in Python.
            
            chunk_ids = [h.chunk_id for h in hits]
            placeholders = ",".join("?" for _ in chunk_ids)
            
            sql = f"""
                SELECT 
                    chunk_id, doc_id, doc_version, chunk_index, 
                    text, section_path, element_types, metadata 
                FROM chunks 
                WHERE chunk_id IN ({placeholders})
            """
            
            cursor = conn.execute(sql, chunk_ids)
            rows = cursor.fetchall()
            row_map = {row['chunk_id']: row for row in rows}
            
            for h in hits:
                row = row_map.get(h.chunk_id)
                if not row:
                    logger.warning(f"Resolver: chunk_id {h.chunk_id} not found in DB.")
                    continue
                
                # Deserialization
                meta = json.loads(row['metadata']) if row['metadata'] else {}
                sec_path = json.loads(row['section_path']) if row['section_path'] else []
                el_types = json.loads(row['element_types']) if row['element_types'] else []
                
                # Get debug info from hit result, merge with meta? 
                # Contract says 'h.debug_info' is from retrieval.
                
                rh = ResolvedHit(
                    chunk_id=h.chunk_id,
                    doc_id=row['doc_id'],
                    doc_version=row['doc_version'],
                    rank=h.rank,
                    score=h.score,
                    retriever_id=h.retriever_id,
                    text=row['text'],
                    section_path=sec_path,
                    element_types=el_types,
                    metadata={
                        **meta,
                        **h.debug_info 
                    },
                    source_uri=meta.get("source_uri")
                )
                resolved.append(rh)
                
        except Exception as e:
            logger.error(f"SQLiteResolver failed: {e}")
        finally:
            conn.close()
            
        return resolved
