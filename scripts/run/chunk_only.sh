
# Usage: ./scripts/run/ingest.sh [pipeline_name]
# 
# pipeline_name: default | hierarchy_limited_length | hierarchy_smart_lists
PIPELINE=${1:-default}
BASE_OUTPUT="ingested"
OUTPUT_DIR="${BASE_OUTPUT}/${PIPELINE}"

echo "Run ingestion with pipeline: $PIPELINE"
echo "Output directory: $OUTPUT_DIR"

# Ingest documents using the unified runner
# We force re-ingestion to ensure artifacts are generated/updated
python scripts/run/ingest_docx.py \
    --input-dir docx \
    --output-dir "$OUTPUT_DIR" \
    --db-path ingestion.db \
    --pipeline-name "$PIPELINE" \
    --force

# # create local FAISS vector store
# # Note: index_to_faiss.py recursively finds ingestion.json, so pointing to BASE_OUTPUT works for all
# python scripts/run/index_to_faiss.py --ingestion-dir "$BASE_OUTPUT" --refresh

# # create local SQLite lexical index
# # We index the entire BASE_OUTPUT so all pipeline versions are in the DB
# python scripts/run/index_to_sqlite.py --ingestion-dir "$BASE_OUTPUT" --db-path ingestion.db --refresh
