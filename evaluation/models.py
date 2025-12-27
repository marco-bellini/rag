from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any

# --- Data Loading Models (Inputs) ---

class RetrievalHit(BaseModel):
    """Represents a single retrieved chunk from the run file."""
    chunk_id: str
    doc_id: str
    score: float
    rank: int
    text: str
    section_path: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)

class RetrievalResult(BaseModel):
    """Represents the full result for a single query from the run file."""
    query_id: str
    query: str
    hits: List[RetrievalHit]
    latency_ms: float
    error: Optional[str] = None

class ExperimentRun(BaseModel):
    """Represents the top-level structure of the run file."""
    meta: Dict[str, Any]
    results: List[RetrievalResult]

class AcceptableTarget(BaseModel):
    """Ground truth definition (from test_queries.json)."""
    doc_id: str
    section_path_prefix: Optional[List[str]] = None
    must_contain: Optional[List[str]] = None

class TestCase(BaseModel):
    """A single test case with ground truth."""
    id: str
    query: str
    expected: List[AcceptableTarget]
    must_not: List[Dict[str, Any]] = Field(default_factory=list) 

# --- Evaluation Models (Outputs) ---

class HitGrade(BaseModel):
    """Grading detail for a single hit."""
    rank: int
    chunk_id: str
    doc_id: str
    is_correct: bool
    reason: str
    matched_target_index: Optional[int] = None
    scores: Dict[str, float] # e.g., {"section_match": 1.0, "evidence_match": 1.0}

class QueryEvaluation(BaseModel):
    """Evaluation results for a single query."""
    query_id: str
    is_passed: bool # Derived from metrics (e.g., Recall@10 > 0)
    metrics: Dict[str, float] # Recall@K, MRR, etc.
    grades: List[HitGrade] 

class EvaluationReport(BaseModel):
    """Final output report."""
    meta: Dict[str, Any] # Copy of run meta + eval config
    summary: Dict[str, float] # Aggregated MAP, MRR, Fail Rate
    results: List[QueryEvaluation]
