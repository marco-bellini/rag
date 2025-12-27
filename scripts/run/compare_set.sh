#!/bin/bash

# General comparison script for different query sets
# Usage: ./scripts/run/compare_set.sh <SET_NAME>
# Example: ./scripts/run/compare_set.sh extended_queries_v1

SET_NAME=${1:-"extended_queries"}
QUERIES_FILE="scripts/run/retrieval/queries/${SET_NAME}.json"

if [ ! -f "$QUERIES_FILE" ]; then
    echo "Error: Queries file not found: $QUERIES_FILE"
    exit 1
fi

echo "Running comparison for set: $SET_NAME"

# Paths
RESULTS_DIR="scripts/run/retrieval/results"
mkdir -p "$RESULTS_DIR"

VEC_RUN="$RESULTS_DIR/run_vector_${SET_NAME}.json"
VEC_EVAL="$RESULTS_DIR/eval_vector_${SET_NAME}.json"
LEX_RUN="$RESULTS_DIR/run_lexical_${SET_NAME}.json"
LEX_EVAL="$RESULTS_DIR/eval_lexical_${SET_NAME}.json"
COMPARE_OUT="$RESULTS_DIR/compare_vector_vs_lexical_${SET_NAME}.json"

echo "--------------------------------------------------"
echo "1. Running Vector Retrieval"
echo "--------------------------------------------------"
python scripts/run/retrieval/run_vector_retrieval.py \
  --queries-file "$QUERIES_FILE" \
  --storage-dir storage \
  --db-path ingestion.db \
  --exp-tag "vector_${SET_NAME}" \
  --output-file "$VEC_RUN"

python scripts/run/retrieval/evaluate_retrieval.py \
  --run-file "$VEC_RUN" \
  --queries-file "$QUERIES_FILE" \
  --output-file "$VEC_EVAL"

echo "--------------------------------------------------"
echo "2. Running Lexical Retrieval"
echo "--------------------------------------------------"
python scripts/run/retrieval/run_lexical_retrieval.py \
  --queries-file "$QUERIES_FILE" \
  --db-path ingestion.db \
  --exp-tag "lexical_${SET_NAME}" \
  --output-file "$LEX_RUN"

python scripts/run/retrieval/evaluate_retrieval.py \
  --run-file "$LEX_RUN" \
  --queries-file "$QUERIES_FILE" \
  --output-file "$LEX_EVAL"

echo "--------------------------------------------------"
echo "3. Comparing Results"
echo "--------------------------------------------------"
python evaluation/compare_evals.py \
    "$VEC_EVAL" \
    "$LEX_EVAL" \
    --output-file "$COMPARE_OUT"

echo "Done. Comparison saved to $COMPARE_OUT"
