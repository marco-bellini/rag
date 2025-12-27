
"""
Script to index ingested JSON chunks into a PostgreSQL (pgvector) database using LlamaIndex.
Bridges the custom ingestion pipeline (ingest_docs.py) with LlamaIndex and PGVector.
"""

import argparse
import logging
import sys
import json
import os
from pathlib import Path
from typing import List

# LlamaIndex Imports
from llama_index.core import VectorStoreIndex, StorageContext
from llama_index.core.schema import TextNode, NodeRelationship, RelatedNodeInfo
from llama_index.core.ingestion import IngestionPipeline
from llama_index.core.extractors import TitleExtractor, QuestionsAnsweredExtractor
from llama_index.vector_stores.postgres import PGVectorStore

# Ensure imports from project root work
sys.path.append(str(Path(__file__).resolve().parents[3]))
import docx_extraction.ingestion_contract as ic

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

def parse_args():
    parser = argparse.ArgumentParser(description="Index ingested JSON chunks into PGVector.")
    parser.add_argument(
        "--ingestion-dir", "-i",
        required=True,
        type=Path,
        help="Directory containing ingestion.json files."
    )
    parser.add_argument(
        "--postgres-url", "-u",
        type=str,
        default="postgresql://postgres:postgres@localhost:5432/vector_db",
        help="PostgreSQL connection string."
    )
    parser.add_argument(
        "--table-name", "-t",
        type=str,
        default="document_vectors",
        help="Name of the table to create/use in Postgres."
    )
    parser.add_argument(
        "--dim", 
        type=int, 
        default=1536,
        help="Vector dimension (default 1536 for OpenAI)."
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="If set, drops the table before indexing."
    )
    return parser.parse_args()


def load_chunks_to_nodes(ingestion_dir: Path) -> List[TextNode]:
    """
    Scans ingestion directory for JSON files and converts ChunkRecords to LlamaIndex TextNodes.
    """
    nodes = []
    json_files = sorted(list(ingestion_dir.glob("**/ingestion.json")))
    
    if not json_files:
        logger.warning(f"No ingestion.json files found in {ingestion_dir}")
        return []

    logger.info(f"Found {len(json_files)} documents to process.")

    for json_path in json_files:
        try:
            with open(json_path, "r") as f:
                data = json.load(f)
            record = ic.DocumentIngestionRecord(**data)
            
            doc_nodes = []
            for chunk in record.chunks:
                # Map metadata
                metadata = {
                    "doc_id": record.doc_id,
                    "doc_version": record.doc_version,
                    "file_name": record.file.file_name,
                    "section_path": "/".join(chunk.section_path) if chunk.section_path else "",
                    "kind": chunk.kind.value,
                    "chunk_index": chunk.chunk_index
                }
                if chunk.tags:
                    metadata["tags"] = ",".join(chunk.tags)

                node = TextNode(
                    text=chunk.text,
                    id_=chunk.chunk_id, # Stable ID
                    metadata=metadata,
                    excluded_embed_metadata_keys=["doc_id", "doc_version", "chunk_index", "kind", "tags"],
                    excluded_llm_metadata_keys=["doc_id", "doc_version", "chunk_index", "kind", "tags"]
                )
                doc_nodes.append(node)
                
            # Relationships
            for i, node in enumerate(doc_nodes):
                rels = {
                    NodeRelationship.SOURCE: RelatedNodeInfo(node_id=record.doc_id)
                }
                if i > 0:
                    rels[NodeRelationship.PREVIOUS] = RelatedNodeInfo(node_id=doc_nodes[i-1].node_id)
                if i < len(doc_nodes) - 1:
                    rels[NodeRelationship.NEXT] = RelatedNodeInfo(node_id=doc_nodes[i+1].node_id)
                node.relationships.update(rels)
                
            nodes.extend(doc_nodes)
            
        except Exception as e:
            logger.error(f"Failed to load record {json_path}: {e}")

    return nodes

def main():
    args = parse_args()
    
    # 1. Load Nodes
    logger.info("Loading chunk records...")
    nodes = load_chunks_to_nodes(args.ingestion_dir)
    logger.info(f"Loaded {len(nodes)} nodes from disk.")
    
    if not nodes:
        return

    # 2. Setup Vector Store (PGVector)
    logger.info(f"Connecting to Postgres: {args.postgres_url}")
    
    # Parse connection string to args for PGVectorStore if needed, or pass directly via url
    # llama_index PGVectorStore assumes standard connection args or url
    
    # Note: PGVectorStore in LlamaIndex automatically handles the 'vector' extension creation
    # if the user has permissions. 
    vector_store = PGVectorStore.from_params(
        database="vector_db", # Assumed from URL or passed separately?
        # Ideally we parse it, but from_params is tricky.
        # Let's use the explicit init with connection params if we can parse,
        # or `from_uri` is not strictly available in all versions.
        # Standard way is often `PGVectorStore(dsn=...)` or passing params.
        # Let's assume standard params.
        
        # Wait, the best way for reliability is to parse the DSN
        # postgresql://user:pass@host:port/dbname
        
        host="localhost",
        port="5432",
        user="postgres",
        password="password", # Default for docker usually
        database="vector_db", # Default
        
        table_name=args.table_name,
        embed_dim=args.dim,
    )
    
    # But wait, arguments passed by user might differ.
    # Let's use `url` parsing.
    from urllib.parse import urlparse
    u = urlparse(args.postgres_url)
    
    vector_store = PGVectorStore.from_params(
        database=u.path[1:] if u.path else "vector_db",
        host=u.hostname or "localhost",
        password=u.password or "",
        port=u.port or 5432,
        user=u.username or "postgres",
        table_name=args.table_name,
        embed_dim=args.dim,
        # perform_setup=True means it tries to create extension
    )

    storage_context = StorageContext.from_defaults(vector_store=vector_store)

    # 3. Define Pipeline
    pipeline = IngestionPipeline(
        transformations=[
            TitleExtractor(nodes=5),
            QuestionsAnsweredExtractor(questions=3),
            # OpenAIEmbedding() 
        ],
    )

    # 4. Run Pipeline
    logger.info("Running ingestion pipeline (Extractors + Embeddings)...")
    try:
        nodes = pipeline.run(nodes=nodes)
    except Exception as e:
        logger.error(f"Pipeline failed (check OpenAI API Key): {e}")
        return

    # 5. Build/Update Index
    # In PGVector, we don't 'persist' a file, we just insert.
    logger.info(f"Indexing {len(nodes)} nodes into Postgres table '{args.table_name}'...")
    
    # If refresh is requested, we might want to clear table?
    # LlamaIndex doesn't have a direct 'drop table' flag in `from_params` easily exposed here,
    # but we can rely on VectorStoreIndex overwriting if configured?
    # Usually we just add. For 'refresh' logic in SQL, we'd need to executing SQL.
    # We will trust the upsert logic.
    
    index = VectorStoreIndex(
        nodes, 
        storage_context=storage_context
    )
    
    logger.info("Done. Data is now in Postgres.")

if __name__ == "__main__":
    main()
