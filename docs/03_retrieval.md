# Retrieval Architecture

This document describes the retrieval layer, which is designed to be **ID-centric** and strictly decoupled from content resolution.

## Philosophy

The retrieval process is split into two distinct phases:

1.  **Candidate Generation (Retrieval)**: Given a query, find the most relevant `chunk_id`s using various indexing strategies (Vector, Lexical). This step returns *only* IDs and raw scores.
2.  **Resolution (SQLite)**: Fetch the actual text/metadata for the winning IDs from the authoritative `chunks` table in SQLite.

This separation allows for:
*   Flexible Hybrid search (merging results from different engines).
*   Lightweight re-ranking.
*   Debugging transparency (inspecting *why* a chunk was picked before fetching text).

## Retrievers

### 1. Vector Retriever (FAISS)
*   **Backing Store**: Local FAISS index (via LlamaIndex adapter).
*   **Metric**: Cosine Similarity / Distance.
*   **Scores**: Ranges typically 0.0-1.0 (depending on index type).
*   **Implementation**: `retrievers.vector_retriever.VectorRetriever`

### 2. Lexical Retriever (SQLite FTS5)
*   **Backing Store**: SQLite `chunks_fts` virtual table.
*   **Metric**: BM25 (via FTS5 `rank` function).
*   **Scores**: Unbounded negative values (FTS5 convention: more negative = better).
*   **Implementation**: `retrievers.lexical_retriever.LexicalRetriever`

## Content Resolution

After IDs are retrieved, the `SQLiteResolver` hydrates them into full `ResolvedHit` objects.
*   **Source**: `chunks` table in `ingestion.db`.
*   **Fields**: `text`, `section_path`, `element_types`, `metadata`, `source_uri`.

## Setup & Indexing

Before retrieving, you must populate the indexes.

### 1. Ingest Documents
(See `01_ingestion.md`)
```bash
python scripts/run/ingest_docs.py -i docx -o ingested
```

### 2. Build Vector Index (FAISS)
(See `02_indexing.md` - or use local FAISS for dev)
```bash
python scripts/run/index_to_faiss.py -i ingested -s storage --refresh
```

### 3. Build Lexical & Resolution Index (SQLite)
This pushes the text into `chunks_fts` (lexical search) AND populates the `chunks` table (resolution).
```bash
python scripts/run/index_to_sqlite.py -i ingested -d ingestion.db --refresh
```

## Usage (Code)

```python
from retrievers.vector_retriever import VectorRetriever
from retrievers.resolver import SQLiteResolver
from retrievers.contracts import RetrievalRequest

# Init
v_retriever = VectorRetriever("storage")
resolver = SQLiteResolver("ingestion.db")

# 1. Retrieve IDs
req = RetrievalRequest(query="safety protocol", limit=5)
raw_hits = v_retriever.retrieve(req)

# 2. Resolve Content
resolved_hits = resolver.resolve(raw_hits)
```

## Experimentation

You can run automated retrieval experiments using the runner script.

### 1. Define Queries
Create a JSON file (e.g., `test_queries.json`) with your test cases:
```json
[
  { "id": "q1", "query": "depreciation period", "limit": 10 },
  { "id": "q2", "query": "who signs the policy?", "limit": 5 }
]
```

### 2. Run Experiment
```bash
python scripts/run/retrieval/run_vector_retrieval.py \
  --queries-file scripts/run/retrieval/queries/test_queries.json \
  --storage-dir storage \
  --db-path ingestion.db \
  --exp-tag "baseline_v1"
```

### 3. Analyze Results
Results are saved to `scripts/run/retrieval/results/` as a JSON file containing:
-   **Meta**: Config, timestamp, run ID.
-   **Results**: Per-query hits (fully resolved with text/metadata), scores, latency, and debug info.
