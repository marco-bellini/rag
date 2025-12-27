# Document Ingestion Pipeline

This document details the architecture and usage of the DOCX ingestion pipeline designed for RAG (Retrieval-Augmented Generation) systems.

## Overview

The pipeline transforms raw `.docx` documents into structured, retrievable chunks. It is designed for production use with features like:
1.  **Pipeline Versioning**: Selecting different parsing strategies (policies) via `--pipeline-name` (e.g., `default`).
2.  **Versioning & Idempotency**: Tracking document versions (by content hash) and ingestion runs (by pipeline version).
3.  **Custom Property Extraction**: Automatically extracting properties like "Active" or "Confidential" from DOCX metadata.
4.  **Observability**: Detailed structured logging and intermediate JSON artifacts.

## Architecture

### 1. Modular Library (`docx_extraction/`)
The logic is split into focused modules:
-   **`registry.py`**: Manages the SQLite database `doc_registry.db`. Tracks `documents`, `versions`, and `ingestions`.
-   **`parsing.py`**: Handles parsing content with `unstructured` and extracting properties (via `python-docx` and XML parsing).
-   **`policies.py`**: Defines `IngestionPolicy` strategies. Currently ships with `DefaultIngestionPolicy` (v1.0.0).

### 2. Processing Flow
The script `scripts/run/ingest_docx.py` orchestrates the following:

1.  **Identity**: Calculate file hash. If hash matches latest version in registry, reuse `doc_version`.
2.  **Idempotency Check**: Check if `(doc_id, doc_version)` has already been processed by the selected `pipeline_name` and `pipeline_version`. If so, skip (unless `--force`).
3.  **Policy Execution**: 
    -   **Parse**: Extract text and **Custom Properties** (e.g., "Active=True").
    -   **Chunk**: Break structure via Numbered Headers logic.
    -   **Enrich**: Promote custom properties to chunk metadata (e.g., `extra: {"active": true}`).
4.  **Registration**: Record the successful ingestion in the `ingestions` table.

## Usage

### 1. Run Ingestion
```bash
python scripts/run/ingest_docx.py \
  --input-dir ./docx \
  --output-dir ./ingestion_records \
  --pipeline-name default \
  --db-path ./doc_registry.db
```

**Key Arguments**:
-   `--pipeline-name`: Selects the strategy defined in `policies.py`.
-   `--force`: Re-process files even if already ingested by this pipeline version.

### 2. Index to SQLite
Populates the `chunks` table (for retrieval) and `chunks_fts` (for lexical search).
```bash
python scripts/run/index_to_sqlite.py \
  --ingestion-dir ./ingestion_records \
  --db-path ./doc_registry.db \
  --refresh
```
*Note: The `chunks` table now includes `pipeline_version` to allow filtering by ingestion strategy.*

### 3. Querying & Verification
Use the convenience client to inspect the registry:
```python
from docx_extraction.client import RegistryClient

client = RegistryClient("doc_registry.db")
docs = client.list_ingested_docs()
print(docs)
```

## Data Schema

The pipeline produces a JSON object following the `DocumentIngestionRecord` schema. Custom properties are promoted to the `extra` field in chunks:

```json
{
  "doc_id": "9f86d081...",
  "doc_version": "2024-01-01...",
  "provenance": {
    "pipeline_name": "default",
    "pipeline_version": "1.0.0"
  },
  "chunks": [
    {
      "chunk_id": "stable_hash_123",
      "text": "...",
        "extra": {
            "active": true
        }
    }
  ]
}
```

## Features

### Custom Property Extraction
The parser automatically looks for DOCX custom properties (often used for "Active", "Confidential", "Owner"). It uses a robust fallback method (XML parsing) if the standard library fails. These properties are promoted to chunk metadata to enable filtering during retrieval.

### Multi-Version Coexistence
The system is designed so that multiple versions of the *ingestion logic* can coexist. You can ingest a document with `default` v1.0.0, and later with `new_strategy` v2.0.0. Both sets of chunks can exist in the DB (differentiated by `pipeline_version`), allowing you to A/B test retrieval strategies.
