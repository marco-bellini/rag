# Indexing with PGVector

This guide explains how to index your processed documents into a PostgreSQL database using the `pgvector` extension.

## 1. Prerequisites (Docker)

You need a PostgreSQL instance with `pgvector` enabled. The easiest way is using Docker.

### Start Postgres with PGVector (Persisted)

Run the following command to start a local container, mapping a local directory to persist data:

```bash
docker run -d \
  --name pgvector-local \
  -e POSTGRES_USER=postgres \
  -e POSTGRES_PASSWORD=password \
  -e POSTGRES_DB=vector_db \
  -p 5432:5432 \
  -v $(pwd)/pgdata:/var/lib/postgresql/data \
  ankane/pgvector
```

Verify it is running:
```bash
docker ps
```

## 2. Indexing Script (PGVector)

Use `scripts/run/index_to_pgvector.py` to index your `ingestion.json` files.

### Usage

```bash
# Ensure OpenAI API Key is set for embeddings
export OPENAI_API_KEY=sk-...

python scripts/run/index_to_pgvector.py \
  --ingestion-dir ingested \
  --postgres-url postgresql://postgres:password@localhost:5432/vector_db \
  --table-name document_vectors
```

### What it does

1.  **Loads Nodes**: Reads `ingestion.json` from the ingestion directory.
2.  **Semantic Extraction**: Runs `TitleExtractor` (5 nodes context) and `QuestionsAnsweredExtractor`.
3.  **Embeddings**: Computes embeddings (OpenAI `text-embedding-ada-002` by default).
4.  **Upsert**: Connects to Postgres and inserts/updates vectors in the specified table.

## 3. Indexing with Local FAISS (Development/Debug)

For simpler development environments without Docker, you can use the FAISS-based indexer. This persists the vector index to a local directory.

### Usage

```bash
python scripts/run/index_to_faiss.py \
  --ingestion-dir ingested \
  --storage-dir storage \
  --refresh
```

### What it does

Similar to the PGVector script, but:
1.  Creates a local FAISS index (default FlatL2).
2.  Persists the index and document store to the `--storage-dir` folder.
3.  Calculates embeddings via OpenAI (requires `OPENAI_API_KEY`).
4.  Establishes `NodeRelationship.SOURCE` for each chunk pointing correctly to the Document ID.

This store is used by the `vector_retriever.py` in the retrieval layer.

## 4. Querying (Verification)

You can inspect the database directly to confirm data presence:

```bash
docker exec -it pgvector-local psql -U postgres -d vector_db -c "SELECT count(*) FROM data_document_vectors;"
```
*(Note: LlamaIndex often prefixes tables with `data_` depending on configuration, or just uses the table name provided. Check `\dt` in psql if unsure).*

## Troubleshooting

-   **Authentication Failed**: Check the password in your connection URL matches the Docker `-e POSTGRES_PASSWORD`.
-   **Missing Extension**: The `ankane/pgvector` image has it pre-installed. If using a standard postgres image, you must run `CREATE EXTENSION vector;`.
-   **API Key Error**: Ensure `OPENAI_API_KEY` is exported.
