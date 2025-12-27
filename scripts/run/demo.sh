#!/bin/bash

# Ingest documents
python scripts/run/ingest_docs.py --input-dir docx --output-dir ingested --db-path ingestion.db

# create local FAISS vector store
python scripts/run/index_to_faiss.py --ingestion-dir ingested --refresh

# create local SQLite lexical index
python scripts/run/index_to_sqlite.py --ingestion-dir ingested --db-path ingestion.db --refresh

# run vector retrieval test suite (Baseline)
python scripts/run/retrieval/run_vector_retrieval.py \
  --queries-file scripts/run/retrieval/queries/test_queries.json \
  --storage-dir storage \
  --db-path ingestion.db \
  --exp-tag "demo_run" \
  --output-file scripts/run/retrieval/results/demo_run_vector.json

python scripts/run/retrieval/evaluate_retrieval.py \
  --run-file scripts/run/retrieval/results/demo_run_vector.json \
  --queries-file scripts/run/retrieval/queries/test_queries.json \
  --output-file scripts/run/retrieval/results/eval_demo_run_vector.json

# run vector retrieval test suite (Set 01)
python scripts/run/retrieval/run_vector_retrieval.py \
  --queries-file scripts/run/retrieval/queries/test_queries_01.json \
  --storage-dir storage \
  --db-path ingestion.db \
  --exp-tag "demo_run_01" \
  --output-file scripts/run/retrieval/results/demo_run_vector_01.json

# Only evaluate if ground truth exists for this query set
if [ -f scripts/run/retrieval/queries/test_queries_01.json ]; then
    python scripts/run/retrieval/evaluate_retrieval.py \
      --run-file scripts/run/retrieval/results/demo_run_vector_01.json \
      --queries-file scripts/run/retrieval/queries/test_queries_01.json \
      --output-file scripts/run/retrieval/results/eval_demo_run_vector_01.json
fi

# run lexical retrieval test suite (Set 01)
python scripts/run/retrieval/run_lexical_retrieval.py \
  --queries-file scripts/run/retrieval/queries/test_queries_01.json \
  --db-path ingestion.db \
  --exp-tag "demo_run_lexical_01" \
  --output-file scripts/run/retrieval/results/demo_run_lexical_01.json

if [ -f scripts/run/retrieval/queries/test_queries_01.json ]; then
    python scripts/run/retrieval/evaluate_retrieval.py \
      --run-file scripts/run/retrieval/results/demo_run_lexical_01.json \
      --queries-file scripts/run/retrieval/queries/test_queries_01.json \
      --output-file scripts/run/retrieval/results/eval_demo_run_lexical_01.json
fi

# run lexical retrieval test suite (Baseline)
python scripts/run/retrieval/run_lexical_retrieval.py \
  --queries-file scripts/run/retrieval/queries/test_queries.json \
  --db-path ingestion.db \
  --exp-tag "demo_run_lexical" \
  --output-file scripts/run/retrieval/results/demo_run_lexical.json

python scripts/run/retrieval/evaluate_retrieval.py \
  --run-file scripts/run/retrieval/results/demo_run_lexical.json \
  --queries-file scripts/run/retrieval/queries/test_queries.json \
  --output-file scripts/run/retrieval/results/eval_demo_run_lexical.json

# Compare results (Vector vs Lexical Baseline)
python evaluation/compare_evals.py \
    scripts/run/retrieval/results/eval_demo_run_vector.json \
    scripts/run/retrieval/results/eval_demo_run_lexical.json

# harden queries
python scripts/run/retrieval/extend_query_set.py \
    --input-file scripts/run/retrieval/queries/test_queries.json \
    --output-file scripts/run/retrieval/queries/extended_queries_v1.json \
    --num-variations 2 \
    --only-new \
    --hardening-level 1

##########################
# Extended Queries
##########################

# run vector retrieval test suite (Extended)
python scripts/run/retrieval/run_vector_retrieval.py \
  --queries-file scripts/run/retrieval/queries/extended_queries.json \
  --storage-dir storage \
  --db-path ingestion.db \
  --exp-tag "demo_run_vector_extended" \
  --output-file scripts/run/retrieval/results/demo_run_vector_extended.json

python scripts/run/retrieval/evaluate_retrieval.py \
  --run-file scripts/run/retrieval/results/demo_run_vector_extended.json \
  --queries-file scripts/run/retrieval/queries/extended_queries.json \
  --output-file scripts/run/retrieval/results/eval_demo_run_vector_extended.json


# run lexical retrieval test suite (Extended)
python scripts/run/retrieval/run_lexical_retrieval.py \
  --queries-file scripts/run/retrieval/queries/extended_queries.json \
  --db-path ingestion.db \
  --exp-tag "demo_run_lexical_extended" \
  --output-file scripts/run/retrieval/results/demo_run_lexical_extended.json

python scripts/run/retrieval/evaluate_retrieval.py \
  --run-file scripts/run/retrieval/results/demo_run_lexical_extended.json \
  --queries-file scripts/run/retrieval/queries/extended_queries.json \
  --output-file scripts/run/retrieval/results/eval_demo_run_lexical_extended.json

# Compare results (Vector vs Lexical Extended)
python evaluation/compare_evals.py \
    scripts/run/retrieval/results/eval_demo_run_vector_extended.json \
    scripts/run/retrieval/results/eval_demo_run_lexical_extended.json


##########################
# Reranking
##########################

# run reranking test suite (Vector + Lexical Hybrid)
python scripts/run/retrieval/run_hybrid_crossentropy_reranker.py \
  --vector-file scripts/run/retrieval/results/run_vector_extended_queries_v3.json \
  --lexical-file scripts/run/retrieval/results/run_lexical_extended_queries_v3.json \
  --output-file scripts/run/retrieval/results/test_rerank_v3.json \
  --top-k 5 \
  --max-candidates 10

python scripts/run/retrieval/evaluate_retrieval.py \
  --run-file scripts/run/retrieval/results/test_rerank_v3.json \
  --queries-file scripts/run/retrieval/queries/extended_queries_v3.json \
  --output-file scripts/run/retrieval/results/eval_test_rerank_v3.json

python evaluation/compare_evals.py \
    scripts/run/retrieval/results/eval_vector_extended_queries_v3.json \
    scripts/run/retrieval/results/eval_lexical_extended_queries_v3.json \
    scripts/run/retrieval/results/eval_test_rerank_v3.json \
    > scripts/run/retrieval/results/compare_vector_vs_lexical_extended_queries_v3_rerank.txt
    