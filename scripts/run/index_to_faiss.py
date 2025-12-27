
"""
Script to index ingested JSON chunks into a local FAISS vector store using LlamaIndex.
Bridges the custom ingestion pipeline (ingest_docs.py) with LlamaIndex.
"""

import argparse
import logging
import sys
import json
import faiss
from pathlib import Path
from typing import List

# LlamaIndex Imports
from llama_index.core import VectorStoreIndex, Document, StorageContext, load_index_from_storage
from llama_index.core.schema import TextNode, NodeRelationship, RelatedNodeInfo
from llama_index.core.ingestion import IngestionPipeline
from llama_index.core.extractors import TitleExtractor, QuestionsAnsweredExtractor
from llama_index.vector_stores.faiss import FaissVectorStore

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
    parser = argparse.ArgumentParser(description="Index ingested JSON chunks into FAISS.")
    parser.add_argument(
        "--ingestion-dir", "-i",
        required=True,
        type=Path,
        help="Directory containing ingestion.json files (output of ingest_docs.py)."
    )
    parser.add_argument(
        "--storage-dir", "-s",
        type=Path,
        default=Path("storage"),
        help="Directory to save/load the FAISS index and docstore."
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="If set, creates a fresh index deleting existing storage."
    )
    return parser.parse_args()


def load_chunks_to_nodes(ingestion_dir: Path) -> List[TextNode]:
    """
    Scans ingestion directory for JSON files and converts ChunkRecords to LlamaIndex TextNodes.
    Establishes Next/Prev relationships.
    """
    nodes = []
    
    # glob all ingestion.json files
    # Structure: ingestion_dir / <doc_name> / ingestion.json
    json_files = sorted(list(ingestion_dir.glob("**/ingestion.json")))
    
    if not json_files:
        logger.warning(f"No ingestion.json files found in {ingestion_dir}")
        return []

    logger.info(f"Found {len(json_files)} documents to process.")

    for json_path in json_files:
        try:
            with open(json_path, "r") as f:
                data = json.load(f)
                
            # Use pydantic model to validate/parse
            record = ic.DocumentIngestionRecord(**data)
            
            doc_nodes = []
            
            # Create Nodes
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
                
                # Add extra tags
                if chunk.tags:
                    metadata["tags"] = ",".join(chunk.tags)

                node = TextNode(
                    text=chunk.text,
                    id_=chunk.chunk_id, # Stable ID from upstream
                    metadata=metadata,
                    excluded_embed_metadata_keys=["doc_id", "doc_version", "chunk_index", "kind", "tags"],
                    excluded_llm_metadata_keys=["doc_id", "doc_version", "chunk_index", "kind", "tags"]
                )
                doc_nodes.append(node)
                
            # Establish Relationships (Next/Prev)
            # Since chunks are ordered list, this is straightforward
            for i, node in enumerate(doc_nodes):
                # Use relationships dict to set source instead of ref_doc_id setter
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

    # 2. Setup Vector Store (FAISS)
    d = 1536
    
    if args.refresh and args.storage_dir.exists():
        import shutil
        logger.info(f"Refreshing storage at {args.storage_dir}")
        shutil.rmtree(args.storage_dir)

    # Check if exists
    if not args.refresh and (args.storage_dir / "default__vector_store.json").exists():
        logger.info("Loading existing index from storage...")
        # Proper way to load persisted FAISS store:
        vector_store = FaissVectorStore.from_persist_dir(str(args.storage_dir))
        storage_context = StorageContext.from_defaults(
            vector_store=vector_store, persist_dir=str(args.storage_dir)
        )
        index = load_index_from_storage(storage_context)
    else:
        logger.info("Creating new index...")
        faiss_index = faiss.IndexFlatL2(d)
        vector_store = FaissVectorStore(faiss_index=faiss_index)
        storage_context = StorageContext.from_defaults(vector_store=vector_store)
        
        # 3. Define Pipeline (No Splitter!)
        pipeline = IngestionPipeline(
            transformations=[
                # NO TokenTextSplitter
                TitleExtractor(nodes=5),
                QuestionsAnsweredExtractor(questions=3),
                # OpenAIEmbedding() # Default if not specified
            ],
        )

        # 4. Run Pipeline (Computes embeddings & metadata extraction)
        logger.info("Running ingestion pipeline (Extractors + Embeddings)...")
        # Ensure OpenAI API Key is present in env, otherwise this will fail
        try:
            nodes = pipeline.run(nodes=nodes)
        except Exception as e:
            logger.error(f"Pipeline failed (likely missing API KEY for OpenAI): {e}")
            return

        # 5. Build Index
        index = VectorStoreIndex(
            nodes, 
            storage_context=storage_context
        )

        # 6. Save
        logger.info(f"Persisting index to {args.storage_dir}")
        index.storage_context.persist(persist_dir=str(args.storage_dir))

    logger.info("Done.")

if __name__ == "__main__":
    main()
