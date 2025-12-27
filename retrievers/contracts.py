
from typing import List, Optional, Dict, Any, Union
from enum import Enum
from pydantic import BaseModel, ConfigDict, Field

class RetrievalMode(str, Enum):
    VECTOR = "vector"
    LEXICAL = "lexical"
    HYBRID = "hybrid"

class SearchFilters(BaseModel):
    """
    Standard filters for retrieval.
    Can be expanded to include tags, ACL lists, etc.
    """
    model_config = ConfigDict(extra="forbid")
    
    doc_ids: Optional[List[str]] = None
    doc_versions: Optional[List[str]] = None
    tags: Optional[List[str]] = None

class RetrievalRequest(BaseModel):
    """
    Input payload for any retriever.
    """
    query: str
    limit: int = 10
    filters: Optional[SearchFilters] = None
    
    # Optional extended params
    mode: RetrievalMode = RetrievalMode.VECTOR 
    min_score: Optional[float] = None

class SearchResult(BaseModel):
    """
    Atomic retrieval unit. 
    Strictly ID-based to decouple retrieval from content resolution.
    """
    chunk_id: str
    score: float
    rank: int
    
    # Metadata about WHERE this came from (crucial for hybrid debugging)
    retriever_id: str = "unknown"
    
    # Optional debug info (e.g., matched terms for lexical)
    debug_info: Dict[str, Any] = Field(default_factory=dict)

class BaseRetriever:
    """
    Abstract interface for all retrievers.
    """
    def retrieve(self, request: RetrievalRequest) -> List[SearchResult]:
        raise NotImplementedError
