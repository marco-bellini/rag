# System Architecture

## 1. Directory Structure Overview

The codebase is organized into three main layers: **Library**, **Scripts**, and **Registry**.

```text
basic/rag/
├── docx_extraction/       # [Library] Core logic
│   ├── policies/          # Ingestion strategies (Versioned Pipelines)
│   ├── chunking.py        # Smart splitting utilities
│   ├── parsing.py         # File parsing & Property extraction
│   ├── chunking.py        # Smart splitting utilities
│   ├── hierarchy.py       # [NEW] Hierarchy extraction & stack management
│   ├── numbered_headers.py # [NEW] Structural analysis & Header promotion
│   ├── registry.py        # DB Identity & State management
│   ├── client.py          # Query client for DB
│   └── ingestion_contract.py # Data Models (Pydantic)
│
├── scripts/run/           # [Scripts] Executables & Runners
│   ├── ingest_docx.py     # **MAIN RUNNER**: Policy-aware ingestion
│   ├── ingest_docs.py     # *Legacy* runner (uses monolithic ingestion.py)
│   ├── ingest.sh          # Orchestrator (Bash wrapper)
│   ├── index_to_sqlite.py # Indexer: JSON -> SQLite (Text/Meta)
│   └── index_to_faiss.py  # Indexer: JSON -> FAISS (Vectors)
│
└── doc_registry.db        # [Registry] SQLite Database
```

## 2. The Ingestion Runners

Why are there two?

### `ingest_docx.py` (The Modern Runner)
**Use this for all new work.**
-   **Architecture**: Modular. Uses `docx_extraction.policies` package.
-   **Capabilities**:
    -   Supports **Pipeline Selection** (`--pipeline-name`).
    -   Supports **Pipeline Versioning** (tracks `v1.0.0` vs `v1.1.0`).
    -   Uses `registry.py` for uniform state management.
-   **Logic**:
    1.  Calculates file hash.
    2.  Checks Registry for existing `(doc_id, doc_version, pipeline_name, pipeline_version)`.
    3.  Instantiates the specific Policy class (e.g., `SmartListIngestionPolicy`).
    4.  Runs `policy.process(...)`.
    5.  Saves `ingestion.json` and updates DB.

### Available Ingestion Policies

| Pipeline Name (`--pipeline-name`) | Python File | Description |
| :--- | :--- | :--- |
| **`default`** | `policies/default.py` | **Standard Hierarchy**. Splits only on numbered headers (1.1, 1.2). Can produce very large chunks if a section is long. Good for preserving full context of a clause. |
| **`hierarchy_limited_length`** | `policies/limited_length.py` | **Smart Splitting**. Starts with `default`, but recursively splits large chunks (>1000 chars) at sentence/paragraph boundaries. Preserves section path. |
| **`hierarchy_smart_lists`** | `policies/smart_lists.py` | **List Context Injection**. Detects "List Headers" (e.g. "The following are:") and prepends them to every item in the list. Prevents context loss when lists are split. |

### `ingest_docs.py` (Legacy/Deprecated)
-   **Architecture**: Monolithic. Uses `docx_extraction.ingestion.py`.
-   **Capabilities**: Fixed behavior (no selectable policies).
-   **Status**: Kept for backwards compatibility reference; mostly superseded by `ingest_docx.py` with `default` policy.

## 3. Library Components

### `docx_extraction/`
-   **`registry.py`**: Handles checking if a file has changed (`doc_id`, `version`) and recording successful ingestions (`ingestions` table).
-   **`parsing.py`**: Wraps `unstructured` and `python-docx`. Key feature: **Custom Property Extraction** (e.g., pulling "Active" status from hidden XML props).
-   **`chunking.py`**: Specialized text splitting logic (e.g., `RecursiveCharacterTextSplitter`) used by smart policies.
-   **`policies/`**:
    -   `default.py`: Standard hierarchical chunking.
    -   `limited_length.py`: Enforces max char limits via semantic splitting.
    -   `smart_lists.py`: Injects list headers into items to preserve context.

## 4. Workflows

### Standard Ingestion Flow
1.  **Ingest**: `ingest.sh hierarchy_smart_lists` -> `ingest_docx.py` -> `ingestion_lists/` (JSON artifacts).
2.  **Index (Lexical)**: `index_to_sqlite.py` reads `ingestion_lists/`, populates `chunks` and `chunks_fts` in DB.
3.  **Index (Vector)**: `index_to_faiss.py` reads `ingestion_lists/`, embeds chunks, saves FAISS index.

### Query Flow
1.  **Client**: `client.py` connects to SQLite.
2.  **Retrieval**: Fetches chunks by `chunk_id` or searches text via `FTS5`.
3.  **Filtering**: Can filter by `pipeline_version` to compare how different strategies perform.
