
"""
Script to compare multiple evaluation reports (JSON) side-by-side.
Usage: python compare_evals.py path/to/eval1.json path/to/eval2.json ... --output-file report.txt
"""

import argparse
import json
import logging
from pathlib import Path
from typing import List, Dict, Any

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(message)s' # Clean output for readability
)
logger = logging.getLogger(__name__)

def parse_args():
    parser = argparse.ArgumentParser(description="Compare RAG Evaluation Reports.")
    parser.add_argument(
        "report_files",
        nargs="+",
        type=Path,
        help="List of evaluation report JSON files to compare."
    )
    parser.add_argument(
        "--output-file",
        type=Path,
        help="Path to save the comparison output. If not provided, only prints to console."
    )
    return parser.parse_args()

def load_report(path: Path) -> Dict[str, Any]:
    try:
        with open(path, "r") as f:
            return json.load(f)
    except Exception as e:
        logger.error(f"Error loading {path}: {e}")
        return None

def get_run_name(report: Dict[str, Any], path: Path) -> str:
    # Try to use run_id or exp_tag if available in meta, else filename
    meta = report.get("meta", {})
    run_id = meta.get("run_id")
    if run_id:
        return run_id
    return path.stem

def main():
    args = parse_args()
    
    reports = []
    headers = []
    
    # 1. Load all reports
    for path in args.report_files:
        data = load_report(path)
        if data:
            reports.append(data)
            headers.append(get_run_name(data, path))
    
    if not reports:
        logger.error("No valid reports loaded.")
        return

    # 2. Prepare Data Structure
    summary_metrics = ["mrr", "recall", "pass_rate", "passed_queries", "total_queries"]
    row_format = "{:<20} " + " | ".join(["{:<25}"] * len(reports))
    
    all_query_ids = set()
    query_data_map = {} # query_id -> index -> metrics output
    
    for i, report in enumerate(reports):
        results = report.get("results", [])
        for res in results:
            qid = res.get("query_id")
            if not qid: continue
            
            all_query_ids.add(qid)
            
            metrics = res.get("metrics", {})
            mrr = metrics.get("mrr", 0.0)
            recall = metrics.get("recall", 0.0)
            rank = metrics.get("first_correct_rank", 0)
            
            # Format: MRR=X, Rank=Y, Rec=Z
            fmt_str = f"MRR={mrr:.2f}, Rank={rank}, Rec={recall:.0f}"
            
            if qid not in query_data_map:
                query_data_map[qid] = ["N/A"] * len(reports)
            query_data_map[qid][i] = fmt_str
            
    sorted_qids = sorted(list(all_query_ids))

    # 3. Final Output Construction
    output_lines = []
    
    output_lines.append("\n=== GLOBAL SUMMARY COMPARISON ===\n")
    output_lines.append(row_format.format("Metric", *headers))
    output_lines.append("-" * (20 + 28 * len(reports)))
    
    for metric in summary_metrics:
        values = []
        for r in reports:
            val = r.get("summary", {}).get(metric, "N/A")
            if isinstance(val, float):
                val = f"{val:.4f}"
            values.append(str(val))
        output_lines.append(row_format.format(metric, *values))

    output_lines.append("\n\n=== PER-QUERY METRICS COMPARISON ===\n")
    output_lines.append(row_format.format("Query ID", *headers))
    output_lines.append("-" * (20 + 28 * len(reports)))
    
    for qid in sorted_qids:
        row = query_data_map.get(qid, ["N/A"] * len(reports))
        output_lines.append(row_format.format(qid, *row))

    # Print to console
    final_output = "\n".join(output_lines)
    print(final_output)

    # Save to file if requested
    if args.output_file:
        try:
            with open(args.output_file, "w") as f:
                f.write(final_output)
            # Use print instead of logger for the final message to avoid cluttering formatted output if redirected
            print(f"\nComparison report saved to {args.output_file}")
        except Exception as e:
            logger.error(f"Failed to save report to {args.output_file}: {e}")

if __name__ == "__main__":
    main()
