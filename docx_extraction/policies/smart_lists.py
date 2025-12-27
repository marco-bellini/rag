
"""
Smart Lists Ingestion Policy.
"""
from typing import List, Dict, Any, Optional
import re
import logging
from copy import deepcopy

from unstructured.documents.elements import Element, ListItem, Title, Text

logger = logging.getLogger(__name__)

import docx_extraction.ingestion_contract as ic
import docx_extraction.chunking as chunking
from docx_extraction.numbered_headers import chunk_by_numbered_header
from docx_extraction.policies.default import DefaultIngestionPolicy

class SmartListIngestionPolicy(DefaultIngestionPolicy):
    """
    Inherits from Default but adds logic to identifying list introductions
    and injecting them into list chunks to preserve semantic context.
    """
    name: str = "hierarchy_smart_lists"
    version: str = "1.0.0"

    def __init__(self, chunk_params: Optional[Dict[str, Any]] = None):
        defaults = {
            "max_characters": 1500,
            "combine_text_under_n_chars": 200,
            # We must set this to False in the base chunker because we want to handle 
            # list merging ourselves or let the base chunker do it but we need to intervene first?
            # Actually, standard chunker merges lists if preserve_list_structure=True.
            # But we want to inject headers BEFORE chunking merges them blindly. 
            "preserve_list_structure": True,
            "break_on_top_level_sections": True
        }
        if chunk_params:
            defaults.update(chunk_params)
        super().__init__(defaults)
        
    def _chunk(self, doc_id: str, doc_version: str, elements: List[Element]) -> List[ic.ChunkRecord]:
        # 1. Inject List Context (Pre-process Elements)
        # We modify the elements list IN PLACE (or copy) to attach prompt text to ListItems
        enriched_elements = self._inject_list_headers(elements)
        
        # 2. Structural Chunking
        # Now we let standard chunking happen. Since we modified ListItems to include their header,
        # even if they get split across chunks, the header info is embedded (if we prepend it to text).
        structural_chunks = chunk_by_numbered_header(enriched_elements, **self.chunk_params)
        
        # 3. Smart Split (Optional, can inherit from LimitedLength if desired, but for now stick to Default loop)
        # If we want to split lists that are too long, we can use the same split logic 
        # but ensure the header is repeated.
        
        # For now, just map to records.
        records = []
        for i, c in enumerate(structural_chunks):
            kind = ic.ChunkKind.section
            if "Table" in str(type(c)):
                kind = ic.ChunkKind.table

            def get_structure_recursive(element: Element) -> List[Dict[str, Any]]:
                # Check if this element has orig_elements (e.g. Merged ListItem)
                # But careful: CompositeElement's orig_elements are the children.
                # A MergedListItem's orig_elements (my custom metadata) are the original list items.
                
                # Check meta first
                meta_origs = getattr(element.metadata, 'orig_elements', [])
                if not meta_origs:
                    # Check instance attribute (e.g. MergedListItem)
                    meta_origs = getattr(element, 'orig_elements', [])
                
                if meta_origs:
                     flat = []
                     for child in meta_origs:
                         flat.extend(get_structure_recursive(child))
                     return flat
                
                # Base case
                return [{
                     "element": type(element).__name__,
                     "text": element.text
                }]

            structure_info = []
            # The chunk itself might be CompositeElement (with orig_elements) 
            # OR a simple element.
            # However, unstructured Chunk's .metadata.orig_elements is the source of truth for the composition.
            
            main_origs = getattr(c.metadata, 'orig_elements', [])
            if main_origs:
                 for el in main_origs:
                     structure_info.extend(get_structure_recursive(el))
            else:
                 structure_info.extend(get_structure_recursive(c))

            rec = ic.ChunkRecord(
                chunk_id="", # Placeholder
                doc_id=doc_id,
                doc_version=doc_version,
                kind=kind,
                text=c.text,
                chunk_index=i,
                section_path=getattr(c.metadata, 'section_path', []),
                chunk_sha256="", 
                element_types=[item['element'] for item in structure_info], # Use flattened types
                structure=structure_info
            )
            records.append(rec)
        return records

    def _inject_list_headers(self, elements: List[Element]) -> List[Element]:
        """
        Iterates through elements. identifies 'List Headers' and prepends them 
        to subsequent ListItems. Also promotes them to Title to enforce hierarchy.
        """
        new_elements = deepcopy(elements)
        
        current_list_header: Optional[str] = None
        
        for i, el in enumerate(new_elements):
            if isinstance(el, ListItem):
                if current_list_header:
                    # Prepend context!
                    el.text = f"{current_list_header}\n{el.text}"
            else:
                # Narrative text. Check if it's a header for a FUTURE list.
                text = el.text.strip()
                if self._is_list_header(text):
                    current_list_header = text
                    logger.info(f"Detected Smart List Header: '{text}' -> Promoting to Title")
                    
                    # PROMOTE TO TITLE
                    # This ensures chunk_by_numbered_header treats it as a structural boundary.
                    # It will be an Implicit Header (no number), so it nests under current section
                    # or starts a new subsection (sibling of previous implicit).
                    # 'Can' -> List. 'Cannot' -> List.
                    # 'Cannot' will be seen as sibling of 'Can' (depth maintained or incremented).
                    # Crucially, it forces a chunk split.
                    
                    # We modify the element in place (in new_elements)
                    # We must preserve metadata
                    new_title = Title(text)
                    new_title.metadata = el.metadata
                    new_elements[i] = new_title
                    
                else:
                    # Reset if we hit a non-list-header narrative (broken chain)
                    if text:
                        current_list_header = None
                        
        return new_elements

    def _is_list_header(self, text: str) -> bool:
        """
        Heuristic to determine if text introduces a list.
        """
        if not text:
            return False
            
        # 1. Ends with colon
        if text.endswith(":"):
            return True
            
        # 2. Keywords + Short length
        # e.g. "The following items are included." (no colon)
        # But allow some flexibility.
        lower = text.lower()
        keywords = ["following", "include", "below", "examples"]
        
        if len(text) < 200:
             has_keyword = any(k in lower for k in keywords)
             # Maybe typically ends with no punctuation or a period?
             return has_keyword
             
        return False
