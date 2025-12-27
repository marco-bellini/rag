
"""
Limited length ingestion policy.
"""
from typing import List, Dict, Any, Optional

from unstructured.documents.elements import Element

import docx_extraction.ingestion_contract as ic
import docx_extraction.chunking as chunking
from docx_extraction.numbered_headers import chunk_by_numbered_header
from docx_extraction.policies.default import DefaultIngestionPolicy

class LimitedLengthIngestionPolicy(DefaultIngestionPolicy):
    """
    Inherits from Default but adds a 'smart split' pass to break large chunks
    at sentence boundaries while preserving section_path.
    """
    name: str = "hierarchy_limited_length"
    version: str = "1.0.0"

    def __init__(self, chunk_params: Optional[Dict[str, Any]] = None):
        defaults = {
            "max_characters": 1000, 
            "combine_text_under_n_chars": 200,
            "preserve_list_structure": True,
            "break_on_top_level_sections": True
        }
        if chunk_params:
            defaults.update(chunk_params)
        super().__init__(defaults)
        
    def _chunk(self, doc_id: str, doc_version: str, elements: List[Element]) -> List[ic.ChunkRecord]:
        # 1. Structural Chunking (Elements)
        structural_chunks = chunk_by_numbered_header(elements, **self.chunk_params)
        
        # 2. Smart Splitting (Elements)
        refined_chunks = chunking.split_large_chunks(
            structural_chunks, 
            max_characters=self.chunk_params["max_characters"]
        )
        
        # 3. Map to Records
        records = []
        for i, c in enumerate(refined_chunks):
            # Kind detection
            kind = ic.ChunkKind.section
            if "Table" in str(type(c)):
                kind = ic.ChunkKind.table

            rec = ic.ChunkRecord(
                chunk_id="", # Placeholder, finalized later
                doc_id=doc_id,
                doc_version=doc_version,
                kind=kind,
                text=c.text,
                chunk_index=i,
                section_path=getattr(c.metadata, 'section_path', []),
                chunk_sha256="", 
                element_types=[type(el).__name__ for el in getattr(c.metadata, 'orig_elements', [])]
            )
            records.append(rec)
            
        return records
