
"""
Runner script for Vector Retrieval experiments.
Executes a suite of queries defined in a JSON file against the Vector Retriever.
Captures detailed metadata and results for analysis.
"""

import argparse
import logging
import sys
import json
import time
from pathlib import Path
from datetime import datetime, timezone
import uuid

# Ensure imports from project root work
sys.path.append(str(Path(__file__).resolve().parents[4]))

from retrievers.vector_retriever import VectorRetriever
from retrievers.contracts import RetrievalRequest, RetrievalMode

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

def parse_args():
    parser = argparse.ArgumentParser(description="Run Vector Retrieval Experiment.")
    parser.add_argument(
        "--queries-file", "-q",
        required=True,
        type=Path,
        help="JSON file containing list of queries to run."
    )
    parser.add_argument(
        "--output-file", "-o",
        type=Path,
        help="Path to save the JSON output. Defaults to ./results/run_<timestamp>.json"
    )
    parser.add_argument(
        "--storage-dir", "-s",
        type=Path,
        default=Path("storage"),
        help="Path to FAISS storage directory."
    )
    # Changed from ingestion-dir to db-path
    parser.add_argument(
        "--db-path", "-d",
        type=Path,
        default=Path("doc_registry.db"),
        help="Path to SQLite registry for content resolution."
    )
    parser.add_argument(
        "--exp-tag", 
        type=str,
        default="vector_baseline",
        help="Label for this experiment run."
    )
    return parser.parse_args()

def load_queries(path: Path) -> list:
    with open(path, "r") as f:
        return json.load(f)

def main():
    args = parse_args()
    
    # 1. Setup Environment
    start_time = datetime.now(timezone.utc)
    run_id = f"run_{start_time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    
    if not args.output_file:
        output_dir = Path("scripts/run/retrieval/results")
        output_dir.mkdir(parents=True, exist_ok=True)
        args.output_file = output_dir / f"{run_id}.json"
    else:
        args.output_file.parent.mkdir(parents=True, exist_ok=True)

    logger.info(f"Starting Experiment: {args.exp_tag} (ID: {run_id})")
    
    queries = load_queries(args.queries_file)
    logger.info(f"Loaded {len(queries)} queries.")

    # 2. Init Retriever
    logger.info(f"Initializing VectorRetriever from {args.storage_dir}...")
    try:
        retriever = VectorRetriever(str(args.storage_dir))
    except Exception as e:
        logger.error(f"Failed to init retriever: {e}")
        return

    # Init SQLiteResolver
    from retrievers.resolver import SQLiteResolver
    logger.info(f"Initializing SQLiteResolver from {args.db_path}...")
    resolver = SQLiteResolver(str(args.db_path))

    # 3. Execution Loop
    results = []
    
    for q_idx, q_item in enumerate(queries):
        query_text = q_item.get("query")
        limit = q_item.get("limit", 10)
        query_id = q_item.get("id", f"q{q_idx}")
        
        logger.info(f"Running Q{q_idx+1}: '{query_text}' (k={limit})")
        
        req = RetrievalRequest(
            query=query_text,
            limit=limit,
            mode=RetrievalMode.VECTOR
        )
        
        t0 = time.perf_counter()
        try:
            # A. Retrieve
            raw_hits = retriever.retrieve(req)
            
            # B. Resolve
            resolved_hits = resolver.resolve(raw_hits)
            
            latency_ms = (time.perf_counter() - t0) * 1000
            
            # Serialize Hits
            # resolved_hits are Pydantic models
            serialized_hits = [
                h.model_dump() for h in resolved_hits
            ]
            
            results.append({
                "query_id": query_id,
                "query": query_text,
                "latency_ms": round(latency_ms, 2),
                "hits": serialized_hits,
                "error": None
            })
            
        except Exception as e:
            logger.error(f"Error executing query '{query_text}': {e}", exc_info=True)
            results.append({
                "query_id": query_id,
                "query": query_text,
                "latency_ms": 0,
                "hits": [],
                "error": str(e)
            })

    # 4. Save Artifacts
    meta = {
        "experiment_id": run_id,
        "tag": args.exp_tag,
        "timestamp": start_time.isoformat(),
        "config": {
            "storage_dir": str(args.storage_dir),
            "db_path": str(args.db_path),
            "retriever_type": "VectorRetriever(FAISS) + SQLiteResolver",
            "query_file": str(args.queries_file)
        },
        "summary": {
            "total_queries": len(queries),
            "total_hits": sum(len(r["hits"]) for r in results)
        }
    }
    
    final_output = {
        "meta": meta,
        "results": results
    }
    
    with open(args.output_file, "w") as f:
        json.dump(final_output, f, indent=2)
        
    logger.info(f"Experiment complete. Results saved to {args.output_file}")

if __name__ == "__main__":
    main()
