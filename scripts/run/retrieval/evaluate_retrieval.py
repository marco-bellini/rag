
"""
Evaluation script for RAG retrieval results.
Reads a run output file (JSON) and a ground truth file (JSON),
grades the hits, computes metrics, and produces an evaluation report.
"""

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import List, Dict, Any

# Ensure imports from project root work
sys.path.append(str(Path(__file__).resolve().parents[5]))

from basic.rag.evaluation.models import (
    ExperimentRun, TestCase, RetrievalResult, 
    HitGrade, QueryEvaluation, EvaluationReport
)
from basic.rag.evaluation.grader import grade_hit
from basic.rag.evaluation.metrics import calculate_query_metrics, aggregate_metrics

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

def parse_args():
    parser = argparse.ArgumentParser(description="Evaluate RAG Retrieval Results.")
    parser.add_argument(
        "--run-file", "-r",
        required=True,
        type=Path,
        help="Path to the run JSON file (e.g. run_20251226_...json)."
    )
    parser.add_argument(
        "--queries-file", "-q",
        type=Path,
        help="Path to the ground truth queries JSON file. If not provided, tries to find it based on config in run file."
    )
    parser.add_argument(
        "--output-file", "-o",
        type=Path,
        help="Path to save the evaluation report. Defaults to evaluation_report_<run_id>.json."
    )
    return parser.parse_args()

def load_run_file(path: Path) -> ExperimentRun:
    logger.info(f"Loading run file: {path}")
    with open(path, "r") as f:
        data = json.load(f)
    return ExperimentRun(**data)

def load_test_cases(path: Path) -> List[TestCase]:
    logger.info(f"Loading queries file: {path}")
    with open(path, "r") as f:
        data = json.load(f)
    return [TestCase(**item) for item in data]

def main():
    args = parse_args()
    
    # 1. Load Data
    try:
        run_data = load_run_file(args.run_file)
    except Exception as e:
        logger.error(f"Failed to load run file: {e}")
        return

    # Try to determine queries file if not provided
    queries_path = args.queries_file
    if not queries_path:
        # User defined heuristic or config lookup could go here
        # For now, require it or default to a sibling path if encoded in config
        if run_data.meta.get("config", {}).get("query_file"):
            # Attempt to resolve relative to project root
            potential_path = Path(__file__).resolve().parents[4] / run_data.meta["config"]["query_file"]
            if potential_path.exists():
                queries_path = potential_path
            else:
                 # Try relative to run file
                 pass
        
    if not queries_path or not queries_path.exists():
         logger.warning("Could not automatically resolve queries file. Please provide --queries-file.")
         if not queries_path:
             logger.error("No queries file specified.")
             return

    test_cases = load_test_cases(queries_path)
    test_case_map = {tc.id: tc for tc in test_cases}
    
    # 2. Grade Hits
    logger.info("Grading entries...")
    query_evals = []
    
    for result in run_data.results:
        test_case = test_case_map.get(result.query_id)
        
        if not test_case:
            logger.warning(f"No ground truth found for query_id: {result.query_id}. Skipping metrics.")
            continue
            
        grades = []
        for hit in result.hits:
            grade = grade_hit(hit, test_case.expected)
            grades.append(grade)
            
        # 3. Compute Metrics
        metrics = calculate_query_metrics(grades)
        
        # Pass/Fail determination (Simple policy: Recall@K > 0)
        is_passed = metrics["recall"] > 0
        
        query_evals.append(QueryEvaluation(
            query_id=result.query_id,
            is_passed=is_passed,
            metrics=metrics,
            grades=grades
        ))
        
    # 4. Aggregate
    summary = aggregate_metrics(query_evals)
    
    # 5. Output Results
    if not args.output_file:
         # Default naming: evaluation_report_<run_id>.json
         run_id = run_data.meta.get("experiment_id", args.run_file.stem)
         args.output_file = args.run_file.parent / f"evaluation_report_{run_id}.json"
         
    report = EvaluationReport(
        meta={
            "run_id": run_data.meta.get("experiment_id"),
            "run_file": str(args.run_file),
            "queries_file": str(queries_path),
            "eval_config": {}
        },
        summary=summary,
        results=query_evals
    )
    
    with open(args.output_file, "w") as f:
        f.write(report.model_dump_json(indent=2))
        
    logger.info(f"Evaluation complete.")
    logger.info(f"Summary: Pass Rate={summary.get('pass_rate', 0):.2%}, MRR={summary.get('mrr', 0):.4f}")
    logger.info(f"Report saved to: {args.output_file}")

if __name__ == "__main__":
    main()
