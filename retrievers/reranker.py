from typing import List, Optional
import logging
from retrievers.resolved_contracts import ResolvedHit

logger = logging.getLogger(__name__)

class CrossEncoderReranker:
    """
    Reranks a list of ResolvedHit candidates using a Cross-Encoder model.
    """
    def __init__(self, model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2", device: str = None):
        """
        Initialize the CrossEncoder model.
        
        Args:
            model_name: HuggingFace model ID for the cross-encoder.
            device: 'cpu', 'cuda', etc. If None, auto-detects.
        """
        try:
            from sentence_transformers import CrossEncoder
        except ImportError:
            raise ImportError("sentence-transformers is not installed. Please install it to use CrossEncoderReranker.")
            
        self.model_name = model_name
        logger.info(f"Loading CrossEncoder model: {model_name}")
        self.model = CrossEncoder(model_name, device=device)

    def rerank(self, query: str, candidates: List[ResolvedHit], top_k: int = 10) -> List[ResolvedHit]:
        """
        Rerank candidates based on relevance to the query.
        
        Args:
            query: The search query.
            candidates: List of candidates to rerank.
            top_k: Number of results to return.
            
        Returns:
            List of ResolvedHit reordered by score, limited to top_k.
        """
        if not candidates:
            return []

        # Prepare pairs for the model
        # using candidate.text for scoring
        pairs = [[query, c.text] for c in candidates]
        
        # Predict scores
        # scores is a numpy array of floats
        scores = self.model.predict(pairs)
        
        # Update scores and sort
        # We start with the existing candidates, update their scores
        # Note: We are modifying the objects in place or creating copies? 
        # Modifying in place is unsafe if caller expects original list to persist unchanged.
        # But ResolvedHit might be mutable. Pydantic models are mutable by default unless frozen.
        
        # Let's create a list of tuples (score, candidate) to sort
        scored_candidates = []
        for i, score in enumerate(scores):
            original_cand = candidates[i]
            # Create a copy or just update new fields?
            # It's better to update a copy if we don't want to affect the input list ref
            # But resolved_hits are likely transient.
            
            # We need to return ResolvedHits with UPDATED score and rank.
            # Using model_copy() to avoid mutating original list elements if they are used elsewhere
            new_cand = original_cand.model_copy()
            new_cand.score = float(score)
            # Store original score/rank in metadata for explainability?
            new_cand.metadata["base_rank"] = original_cand.rank
            new_cand.metadata["base_score"] = original_cand.score
            new_cand.metadata["reranker"] = self.model_name
            
            scored_candidates.append(new_cand)
            
        # Sort descending by score
        scored_candidates.sort(key=lambda x: x.score, reverse=True)
        
        # Truncate to top_k
        top_results = scored_candidates[:top_k]
        
        # Update ranks
        for i, res in enumerate(top_results):
            res.rank = i + 1
            
        return top_results
