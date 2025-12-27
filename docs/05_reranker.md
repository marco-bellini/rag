# Reranking with Cross-Encoders

Once a candidate set of chunks has been retrieved (via vector or lexical search), a **Reranker** can be used to reorder them based on a more precise (but computationally more expensive) model.

The goal of reranking is to improve **Precision** and **MRR** by ensuring that the most relevant chunk is ranked at position 1.

## How it Works

Unlike retrievers that use bi-encoders (encoding query and documents separately to compare embeddings), a **Cross-Encoder** processes the query and each candidate chunk together in a single pass through the model. This allows for deep attention between the query terms and the document terms.

### Core Logic

1.  **Input**: A search query and a list of `k` candidate hits from a first-stage retriever.
2.  **Filter/Truncate**: Optional pre-filtering and truncation to a budget (e.g., rerank only the top 50 hits).
3.  **Score**: For each pair `(query, document_text)`, the model produces a relevance score.
4.  **Sort**: Hits are reordered by the new cross-encoder score.
5.  **Output**: An updated list of hits with new ranks and scores.

## Implementation

### `CrossEncoderReranker`
Located in `retrievers/reranker.py`, this class wraps the `sentence-transformers` library.

- **Model**: Default is `cross-encoder/ms-marco-MiniLM-L-6-v2`.
- **Latency**: Reranking typically adds 10-50ms per candidate on CPU, making it much slower than vector search but acceptable for 5-10 candidates.

### Runner Script
The script `scripts/run/retrieval/run_crossentropy_reranker.py` supports **Hybrid Reranking** by merging candidates from both vector and lexical retrieval runs.

```bash
python scripts/run/retrieval/run_crossentropy_reranker.py \
  --vector-file scripts/run/retrieval/results/demo_run_vector.json \
  --lexical-file scripts/run/retrieval/results/demo_run_lexical.json \
  --output-file scripts/run/retrieval/results/test_rerank.json \
  --top-k 5 \
  --max-candidates 50
```

## Guardrails

- **No Hallucination**: Only reorders existing `chunk_id`s from the input set.
- **Explainable**: Stores the original rank and score in the metadata of the output hits.
- **Budgeted**: Enforcement of `max_candidates` to prevent excessive latency.

## Evaluation

To evaluate the impact of reranking, you can run the evaluation script on the reranked output:

```bash
python scripts/run/retrieval/evaluate_retrieval.py \
  --run-file scripts/run/retrieval/results/test_rerank.json \
  --queries-file scripts/run/retrieval/queries/test_queries.json \
  --output-file scripts/run/retrieval/results/eval_test_rerank.json
```

Comparing the evaluation reports of the baseline vector search and the reranked version will show the improvement in **MRR** (Mean Reciprocal Rank).

## When to Use

- When top-k precision (MRR) is low.
- When the bi-encoder (vector)/BM25 (lexical) retrieval is too "fuzzy".
- When you have a small enough candidate set (typically < 100).
