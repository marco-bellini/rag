# RAG Evaluation

This document describes the evaluation harness used to measure the performance of the retrieval system.

## Overview

The evaluation framework allows us to objectively measure the quality of our retrieval pipeline (Vector, Lexical, or Hybrid) against a set of ground truth queries. It produces quantitative metrics like Recall and MRR (Mean Reciprocal Rank) and detailed grading for each retrieved hit.

## Ground Truth Data

Evaluation relies on a "Golden Dataset" of queries (e.g., `test_queries.json`). Each test case defines:
- **Query**: The user's question.
- **Expected Targets**: One or more "correct" answers.

We use a "Chunking-Resistant" approach for defining targets. Instead of relying on unstable Chunk IDs, we identify correct answers by:
1. **Document ID**: The persistent ID of the source document.
2. **Section Path**: The hierarchical path to the specific section (e.g., `["2. Guidelines", "2.1 specific exclusions"]`).
3. **Evidence Text**: Key phrases that must be present in the text (case-insensitive).

Example `TestCase`:
```json
{
    "id": "q1",
    "query": "What is the policy on gifts?",
    "expected": [
        {
            "doc_id": "policy_abc",
            "section_path_prefix": ["Gifts and hospitality"],
            "must_contain": ["under £100"]
        }
    ]
}
```

## Grading Logic

A retrieved hit is graded as **Correct** if it matches ANY of the `expected` targets for the query.

### Matching Criteria
- **Doc ID Match**: The hit's `doc_id` must match the target's `doc_id`.
- **Section Match**: If the target specifies `section_path_prefix`, the hit's `section_path` must start with that prefix.
- **Evidence Match**: If the target specifies `must_contain`, the hit's text must contain ALL those phrases.

If a target specifies both Section and Evidence, both must match. If only Doc ID is persistent and Evidence is provided, Section matching is skipped (implicit doc match).

## Metrics

The evaluation script calculates the following metrics per query and aggregates them for the entire run:

- **Recall@K**: (Binary) 1 if at least one correct hit is found in the top K results; 0 otherwise. This measures "Did we find the answer?".
- **MRR (Mean Reciprocal Rank)**: `1 / Rank` of the first correct hit. Measures "How high was the answer ranked?".
    - Rank 1 -> MRR 1.0
    - Rank 2 -> MRR 0.5
    - Not found -> MRR 0.0

## Usage

### 1. Run Retrieval
First, execute a retrieval run (Vector or Lexical) to generate a results file.

**Vector Retrieval:**
```bash
python scripts/run/retrieval/run_vector_retrieval.py \
  --queries-file scripts/run/retrieval/queries/test_queries.json \
  --output-file scripts/run/retrieval/results/my_vector_run.json
```

**Lexical Retrieval:**
```bash
python scripts/run/retrieval/run_lexical_retrieval.py \
  --queries-file scripts/run/retrieval/queries/test_queries.json \
  --output-file scripts/run/retrieval/results/my_lexical_run.json
```

### 2. Run Evaluation
Then, run the evaluation script against that result file.

```bash
python scripts/run/retrieval/evaluate_retrieval.py \
  --run-file scripts/run/retrieval/results/my_vector_run.json \
  --queries-file scripts/run/retrieval/queries/test_queries.json \
  --output-file scripts/run/retrieval/results/eval_report.json
```

### 3. Automated Demo
You can run the full suite (Ingestion -> Vector/Lexical Indexing -> Retrieval -> Evaluation) using the demo script:
```bash
bash scripts/run/demo.sh
```

### 4. Compare Results
To compare multiple runs side-by-side:

```bash
python evaluation/compare_evals.py \
    scripts/run/retrieval/results/eval_demo_run_vector.json \
    scripts/run/retrieval/results/eval_demo_run_lexical.json
```
