
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, ConfigDict

from retrievers.contracts import SearchResult

class ResolvedHit(BaseModel):
    """
    Features the full content of a retrieved chunk 
    for consumption by LLMs or Eval UI.
    """
    model_config = ConfigDict(extra="ignore")

    # Identity
    chunk_id: str
    doc_id: str
    doc_version: str
    rank: int
    
    # Scores
    score: float
    retriever_id: str
    
    # Enrichment
    text: str
    section_path: List[str]
    element_types: List[str]
    
    # Metadata
    metadata: Dict[str, Any] = {}
    
    # Pointer (Provenance)
    source_uri: Optional[str] = None


class ContentResolver:
    """
    Hydrates SearchResults into ResolvedHits by looking up 
    content in the Ingestion Contract (JSON records).
    """
    def resolve(self, hits: List[SearchResult]) -> List[ResolvedHit]:
        raise NotImplementedError
