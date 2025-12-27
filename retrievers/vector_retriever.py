
import logging
from typing import List, Optional
from pathlib import Path

from llama_index.core import StorageContext, load_index_from_storage
from llama_index.vector_stores.faiss import FaissVectorStore

from retrievers.contracts import BaseRetriever, RetrievalRequest, SearchResult, RetrievalMode

logger = logging.getLogger(__name__)

class VectorRetriever(BaseRetriever):
    """
    Retriever adapter for LlamaIndex + FAISS.
    Returns ID-only results.
    """
    def __init__(self, storage_dir: str):
        self.storage_dir = Path(storage_dir)
        self._index = None
        self._retriever_engine = None
        self.retriever_id = "vector_faiss"
        
        self._load_index()

    def _load_index(self):
        if not self.storage_dir.exists():
            raise FileNotFoundError(f"FAISS storage not found at {self.storage_dir}")
            
        logger.info(f"Loading FAISS index from {self.storage_dir}")
        vector_store = FaissVectorStore.from_persist_dir(str(self.storage_dir))
        storage_context = StorageContext.from_defaults(
            vector_store=vector_store, 
            persist_dir=str(self.storage_dir)
        )
        self._index = load_index_from_storage(storage_context)

    def retrieve(self, request: RetrievalRequest) -> List[SearchResult]:
        if request.mode != RetrievalMode.VECTOR and request.mode != RetrievalMode.HYBRID:
            logger.warning(f"VectorRetriever called with mode {request.mode}, unexpected but proceeding.")

        # LlamaIndex retrieval
        # Note: We create a new retriever per request if we need dynamic k, 
        # or we just get one and configure it.
        # Since 'similarity_top_k' is a param, we instantiated it dynamically.
        
        # Build Metadata Filters if needed
        # LlamaIndex supports MetadataFilters. For now we skip robust filtering 
        # to keep the "Basic" template simple, but this is where it would go.
        
        retriever = self._index.as_retriever(similarity_top_k=request.limit)
        nodes = retriever.retrieve(request.query)
        
        results = []
        for i, node in enumerate(nodes):
            # LlamaIndex returns NodeWithScore
            # node.node.node_id IS our chunk_id (we set it explicitly in index_to_faiss)
            
            res = SearchResult(
                chunk_id=node.node.node_id,
                score=float(node.score) if node.score else 0.0,
                rank=i + 1,
                retriever_id=self.retriever_id,
                debug_info={
                    "vector_label": "text-embedding-ada-002" # or config
                }
            )
            results.append(res)
            
        return results
