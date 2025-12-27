
"""
Chunking utilities for smart text splitting.
"""
from typing import List, Optional
from copy import deepcopy

from unstructured.documents.elements import Element, Text
try:
    from langchain_text_splitters import RecursiveCharacterTextSplitter
except ImportError:
    # Fallback or older langchain structure
    from langchain.text_splitter import RecursiveCharacterTextSplitter

def split_large_chunks(
    chunks: List[Element], 
    max_characters: int = 1500,
    chunk_overlap: int = 0
) -> List[Element]:
    """
    Refines a list of chunks by splitting any chunk larger than max_characters
    into smaller sub-chunks using semantic boundaries (RecursiveCharacterTextSplitter).
    
    Preserves metadata (especially section_path) from the original chunk.
    """
    refined_chunks = []
    
    # Configure splitter
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=max_characters,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ".", " ", ""],
        length_function=len
    )
    
    for chunk in chunks:
        text = chunk.text
        
        if len(text) <= max_characters:
            refined_chunks.append(chunk)
            continue
            
        # Split large chunk
        splits = splitter.split_text(text)
        
        for i, split_text in enumerate(splits):
            # Create new element preserving type if possible, or generic Text
            # We clone the original to keep metadata
            new_el = deepcopy(chunk)
            # unstructured elements sometimes cache text, best to reconstruct if complex
            # but simple assignment works for basics.
            new_el.text = split_text
            
            # Optional: Add metadata about split?
            # new_el.metadata.is_split = True
            # new_el.metadata.split_index = i
            
            refined_chunks.append(new_el)
            
    return refined_chunks
