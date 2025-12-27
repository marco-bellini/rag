
import logging
import sqlite3
import string
from typing import List
from pathlib import Path

from retrievers.contracts import BaseRetriever, RetrievalRequest, SearchResult, RetrievalMode

logger = logging.getLogger(__name__)

class LexicalRetriever(BaseRetriever):
    """
    Retriever backed by SQLite FTS5.
    """
    def __init__(self, db_path: str):
        self.db_path = Path(db_path)
        self.retriever_id = "lexical_sqlite_fts"
        
        if not self.db_path.exists():
            logger.warning(f"SQLite DB not found at {self.db_path}")

    def retrieve(self, request: RetrievalRequest) -> List[SearchResult]:
        if request.mode != RetrievalMode.LEXICAL and request.mode != RetrievalMode.HYBRID:
             logger.warning(f"LexicalRetriever called with mode {request.mode}")

        query_str = request.query
        
        # FTS5 Sanitation:
        # Punctuation (especially ?, *, (, ), ", OR, AND) can trigger syntax errors or operator logic.
        # For a simple "Natural Language" lexical search, treating it as Bag of Words 
        # by stripping punctuation is usually valid and safe.
        
        # 1. Replace all punctuation with space
        # This breaks specific boolean queries (e.g. "term1" AND "term2") but fixes the "crash on ?" issue.
        tr = str.maketrans(string.punctuation, ' ' * len(string.punctuation))
        sanitized_query = query_str.translate(tr)
        
        # 2. Normalize whitespace and Tokenize
        tokens = sanitized_query.split()
        if not tokens:
            return []
            
        # 3. Construct FTS5 OR query for Bag-of-Words behavior
        # "term1 OR term2 OR term3"
        # This allows partial matches to score, rather than requiring ALL terms (default AND).
        fts_query = " OR ".join(tokens)
        
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        results = []
        
        try:
            # We select bm25 score by default in FTS5
            # rank is the score column in FTS5
            sql = f"""
                SELECT chunk_id, rank 
                FROM chunks_fts 
                WHERE chunks_fts MATCH ? 
                ORDER BY rank 
                LIMIT ?
            """
            
            cursor = conn.execute(sql, (fts_query, request.limit))
            
            for i, row in enumerate(cursor.fetchall()):
                raw_score = row['rank']
                
                res = SearchResult(
                    chunk_id=row['chunk_id'],
                    score=raw_score * -1.0, # Flip sign so higher is better? FTS5 default bm25 is negative.
                    rank=i + 1,
                    retriever_id=self.retriever_id,
                    debug_info={
                        "raw_fts_rank": raw_score
                    }
                )
                results.append(res)
                
        except sqlite3.OperationalError as e:
            logger.error(f"FTS Query failed: {e} | Query: '{fts_query}'")
        finally:
            conn.close()
            
        return results
