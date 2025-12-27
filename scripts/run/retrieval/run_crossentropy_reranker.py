"""
Runner script for Cross-Encoder Reranking (Single Source).
Consumes output from a single retrieval run (JSON), reranks candidates, and produces a reranked JSON output.
"""

import argparse
import logging
import sys
import json
import time
from pathlib import Path
from datetime import datetime, timezone
import uuid
from typing import List, Dict, Any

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
    parser = argparse.ArgumentParser(description="Run Cross-Encoder Reranker (Single Source).")
    
    parser.add_argument(
        "--input-file", "-i",
        required=True,
        type=Path,
        help="JSON file containing retrieval results to rerank."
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
    
    return parser.parse_args()

def load_results(path: Path) -> Dict[str, Any]:
    with open(path, "r") as f:
        return json.load(f)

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

    logger.info(f"Starting Reranking: {run_id}")
    logger.info(f"Loading Input: {args.input_file}")
    
    data = load_results(args.input_file)
    results = data.get("results", [])
    
    logger.info(f"Loaded {len(results)} queries.")

    # Init Reranker
    try:
        reranker = CrossEncoderReranker(model_name=args.model_name)
    except Exception as e:
        logger.error(f"Failed to init reranker: {e}")
        return

    reranked_results = []
    
    for res in results:
        q_id = res.get("query_id")
        q_text = res.get("query", "")
        hits_raw = res.get("hits", [])
        
        logger.info(f"Reranking {q_id}: {len(hits_raw)} hits")
        
        # Convert to ResolvedHit
        candidates = []
        for h in hits_raw:
            try:
                candidates.append(ResolvedHit(**h))
            except Exception as e:
                logger.warning(f"Skipping malformed hit in {q_id}: {e}")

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
    meta = {
        "experiment_id": run_id,
        "tag": "reranked",
        "timestamp": start_time.isoformat(),
        "config": {
            "reranker_model": args.model_name,
            "top_k": args.top_k,
            "input_file": str(args.input_file)
        },
        "summary": {
            "total_queries": len(results),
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
