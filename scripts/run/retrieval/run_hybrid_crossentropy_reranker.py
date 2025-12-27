"""
Runner script for Cross-Encoder Reranking (Hybrid Support).
Consumes output from vector and/or lexical retrieval (JSON), merges candidates, and produces a reranked JSON output.
"""

import argparse
import logging
import sys
import json
import time
from pathlib import Path
from datetime import datetime, timezone
import uuid
from typing import List, Dict, Any, Optional

# Ensure imports from project root work
sys.path.append(str(Path(__file__).resolve().parents[4]))

from retrievers.resolved_contracts import ResolvedHit
from retrievers.reranker import CrossEncoderReranker

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

def parse_args():
    parser = argparse.ArgumentParser(description="Run Cross-Encoder Reranker Experiment (Hybrid).")
    
    # Input sources (at least one required)
    parser.add_argument(
        "--vector-file", "-v",
        type=Path,
        help="JSON file containing vector retrieval results."
    )
    parser.add_argument(
        "--lexical-file", "-l",
        type=Path,
        help="JSON file containing lexical retrieval results."
    )
    
    parser.add_argument(
        "--output-file", "-o",
        type=Path,
        help="Path to save the reranked JSON output."
    )
    parser.add_argument(
        "--model-name", "-m",
        type=str,
        default="cross-encoder/ms-marco-MiniLM-L-6-v2",
        help="CrossEncoder model name."
    )
    parser.add_argument(
        "--top-k", "-k",
        type=int,
        default=10,
        help="Number of results to keep in final output."
    )
    
    # Budget control
    parser.add_argument(
        "--top-n-vector", 
        type=int,
        default=50,
        help="Max candidates to take from vector source."
    )
    parser.add_argument(
        "--top-n-lexical", 
        type=int,
        default=50,
        help="Max candidates to take from lexical source."
    )
    parser.add_argument(
        "--max-candidates", 
        type=int,
        default=50,
        help="Total max unique candidates to rerank (budget)."
    )
    
    args = parser.parse_args()
    if not args.vector_file and not args.lexical_file:
        parser.error("At least one of --vector-file or --lexical-file is required.")
    return args

def load_results(path: Path) -> Dict[str, Any]:
    with open(path, "r") as f:
        return json.load(f)

def extract_hits_map(data: Dict[str, Any]) -> Dict[str, Any]:
    """Returns a map of query_id -> dict of query data (query text, hits, etc)."""
    if "results" in data:
        return {item["query_id"]: item for item in data["results"]}
    # Fallback for raw list
    return {item.get("query_id", f"q{i}"): item for i, item in enumerate(data)}

def merge_candidates(
    vec_hits: List[Dict], 
    lex_hits: List[Dict], 
    max_candidates: int
) -> List[ResolvedHit]:
    """
    Merge and deduplicate hits from vector and lexical sources.
    """
    merged_map: Dict[str, ResolvedHit] = {}
    
    # Process Vector Hits
    for h in vec_hits:
        try:
            rh = ResolvedHit(**h)
            # Annotate with vector score
            rh.metadata["vector_score"] = rh.score
            rh.metadata["vector_rank"] = rh.rank
            merged_map[rh.chunk_id] = rh
        except Exception as e:
            logger.warning(f"Skipping malformed vector hit: {e}")

    # Process Lexical Hits
    for h in lex_hits:
        try:
            rh_lex = ResolvedHit(**h)
            if rh_lex.chunk_id in merged_map:
                # Merge into existing
                existing = merged_map[rh_lex.chunk_id]
                existing.metadata["lexical_score"] = rh_lex.score
                existing.metadata["lexical_rank"] = rh_lex.rank
                # Metadata merge?
                # Maybe mark as hybrid source?
                existing.retriever_id = "hybrid"  # Or keep original?
            else:
                # New hit
                rh_lex.metadata["lexical_score"] = rh_lex.score
                rh_lex.metadata["lexical_rank"] = rh_lex.rank
                merged_map[rh_lex.chunk_id] = rh_lex
        except Exception as e:
            logger.warning(f"Skipping malformed lexical hit: {e}")
            
    # Convert back to list
    candidates = list(merged_map.values())
    
    # Truncation strategy:
    # 1. Ideally we'd use Reciprocal Rank Fusion or similar to prioritize "best of both" if we exceed budget.
    # 2. For now, we took top N from each (controlled by args) so we have at most N_v + N_l candidates.
    # 3. If len > max_candidates, we need to drop some.
    #    Simple heuristic: Prioritize by lowest min(rank)?
    #    Let's just take the first 'max_candidates' from the merged list?
    #    The merged list order depends on dict insertion order (Vector first, then appended Lexical).
    #    So this favors Vector hits, then leftover Lexical hits.
    
    if len(candidates) > max_candidates:
        # Proposed improvement: simple interleaving or rank-based filtering?
        # Let's stick to insertion order (Vector prioritization) for simplicity unless RRF is requested.
        # Although user said: "Truncate to max_candidates_rerank using base rank/score."
        # Since we have mixed scores, rank is the only common denominator.
        
        # Helper for sorting by best available rank
        def get_best_rank(h: ResolvedHit):
            vr = h.metadata.get("vector_rank", 999999)
            lr = h.metadata.get("lexical_rank", 999999)
            return min(vr, lr)
            
        candidates.sort(key=get_best_rank)
        candidates = candidates[:max_candidates]
        
    return candidates

def main():
    args = parse_args()
    
    # Check dependencies
    try:
        import sentence_transformers
    except ImportError:
        logger.error("sentence-transformers not installed.")
        sys.exit(1)

    start_time = datetime.now(timezone.utc)
    run_id = f"run_rerank_{start_time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    
    if not args.output_file:
        output_dir = Path("scripts/run/retrieval/results")
        output_dir.mkdir(parents=True, exist_ok=True)
        args.output_file = output_dir / f"{run_id}.json"
    else:
        args.output_file.parent.mkdir(parents=True, exist_ok=True)

    logger.info(f"Starting Hybrid Reranking: {run_id}")
    
    # Load inputs
    vec_data = {}
    lex_data = {}
    
    if args.vector_file:
        logger.info(f"Loading Vector: {args.vector_file}")
        vec_data = load_results(args.vector_file)
    if args.lexical_file:
        logger.info(f"Loading Lexical: {args.lexical_file}")
        lex_data = load_results(args.lexical_file)

    # Map query_id -> query_obj
    vec_map = extract_hits_map(vec_data) if vec_data else {}
    lex_map = extract_hits_map(lex_data) if lex_data else {}
    
    # Identify all queries (union of keys)
    all_q_ids = set(vec_map.keys()) | set(lex_map.keys())
    # Sort for deterministic order (e.g. q1, q2...)
    sorted_q_ids = sorted(list(all_q_ids))
    
    logger.info(f"Loaded {len(sorted_q_ids)} distinct queries.")

    # Init Reranker
    try:
        reranker = CrossEncoderReranker(model_name=args.model_name)
    except Exception as e:
        logger.error(f"Failed to init reranker: {e}")
        return

    reranked_results = []
    
    for q_id in sorted_q_ids:
        # Get query text from whoever has it
        q_text = ""
        vec_res = vec_map.get(q_id, {})
        lex_res = lex_map.get(q_id, {})
        
        if vec_res: q_text = vec_res.get("query", "")
        elif lex_res: q_text = lex_res.get("query", "")
        
        # Hits
        v_hits_raw = vec_res.get("hits", [])[:args.top_n_vector]
        l_hits_raw = lex_res.get("hits", [])[:args.top_n_lexical]
        
        logger.info(f"Reranking {q_id}: V-hits={len(v_hits_raw)}, L-hits={len(l_hits_raw)}")
        
        # Merge
        candidates = merge_candidates(v_hits_raw, l_hits_raw, args.max_candidates)
        
        t0 = time.perf_counter()
        try:
            final_hits = reranker.rerank(
                query=q_text,
                candidates=candidates,
                top_k=args.top_k
            )
            latency_ms = (time.perf_counter() - t0) * 1000
            
            serialized_hits = [h.model_dump() for h in final_hits]
            
            reranked_results.append({
                "query_id": q_id,
                "query": q_text,
                "latency_ms": round(latency_ms, 2),
                "rerank_latency_ms": round(latency_ms, 2),
                "hits": serialized_hits,
                "error": None
            })
            
        except Exception as e:
            logger.error(f"Error reranking {q_id}: {e}", exc_info=True)
            reranked_results.append({
                "query_id": q_id,
                "query": q_text,
                "hits": [],
                "error": str(e)
            })

    # Save
    base_meta = vec_data.get("meta", {}) or lex_data.get("meta", {})
    
    meta = {
        "experiment_id": run_id,
        "tag": "hybrid_reranked",
        "timestamp": start_time.isoformat(),
        "config": {
            "reranker_model": args.model_name,
            "max_candidates": args.max_candidates,
            "top_k": args.top_k,
            "vector_file": str(args.vector_file) if args.vector_file else None,
            "lexical_file": str(args.lexical_file) if args.lexical_file else None,
        },
        "summary": {
            "total_queries": len(sorted_q_ids),
            "total_hits": sum(len(r.get("hits", [])) for r in reranked_results)
        }
    }
    
    final_output = {
        "meta": meta,
        "results": reranked_results
    }
    
    with open(args.output_file, "w") as f:
        json.dump(final_output, f, indent=2)
        
    logger.info(f"Results saved to {args.output_file}")

if __name__ == "__main__":
    main()
