from typing import List, Optional
import re
from copy import deepcopy

from unstructured.documents.elements import Element, ListItem, Title
from unstructured.chunking.title import chunk_by_title
from docx_extraction.hierarchy import HierarchyBuilder

class MergedListItem(ListItem):
    """
    Special ListItem that holds reference to the original elements it was merged from.
    """
    def __init__(self, text: str, orig_elements: List[Element] = None, **kwargs):
        super().__init__(text=text, **kwargs)
        self.orig_elements = orig_elements or []

def chunk_by_numbered_header(
    elements: List[Element],
    max_characters: int = 1500,
    combine_text_under_n_chars: int = 200,
    overlap: int = 0,
    preserve_list_structure: bool = False,
    break_on_top_level_sections: bool = False,
) -> List[Element]:
    """
    Chunks document elements by title, with a heuristic to promote numbered list items to titles.
    
    Also provides:
    - Hierarchy extraction: populates `metadata.section_path` (List[str]) on elements and chunks.
    - Optional strict splitting: `break_on_top_level_sections` ensures top-level headers (e.g. "1.")
      are never merged with previous content, effectively acting as hard split points.

    Args:
        elements (List[Element]): The list of unstructured elements parsed from the document.
        max_characters (int): The hard maximum number of characters per chunk. Default is 1500.
        combine_text_under_n_chars (int): Content under this size can be combined. 
        overlap (int): Overlap between chunks.
        preserve_list_structure (bool): If True, merges consecutive ListItems to avoid fragmentation.
        break_on_top_level_sections (bool): If True, forces a chunk break at every top-level header (X.).

    Returns:
        List[Element]: A list of chunked elements.
    """
    effective_max_characters = max_characters
    elements_copy = deepcopy(elements)
    
    # --- 1. Promote ListItems to Titles (Enhanced with Backward Pass) ---
    # We identify "Candidates" first, then confirm them based on context (look ahead/backward).
    
    promoted_indices = set()
    n = len(elements_copy)
    
    # Pass 1: Identify Candidates (Short, No Period, etc.)
    candidates = [False] * n
    for i, el in enumerate(elements_copy):
        if isinstance(el, ListItem):
             text = el.text.strip()
             is_short = len(text) < 100 # Increased slightly to capture long headers
             no_period = not text.endswith(".")
             is_numbered = bool(re.match(r"^\d+(\.\d+)*\.?\s", text))

             # Heuristic: Check for Title Case density or explicit numbering
             words = text.split()
             upper_count = sum(1 for w in words if w and (w[0].isupper() or not w[0].isalpha()))
             title_score = upper_count / len(words) if words else 0
             is_title_case = title_score > 0.4 # Relaxed slightly
             
             if is_short:
                 if is_numbered:
                     candidates[i] = True
                 elif no_period:
                     # Relaxed: Allow Sentence Case (Starts with Upper)
                     # Check if it starts with upper or digit to filter out pure lowercase lists
                     if text and (text[0].isupper() or text[0].isdigit()):
                         candidates[i] = True

    # Pass 2: Confirm Candidates (Backward Look)
    # A candidate is confirmed if:
    # - It is followed by a Non-ListItem (NarrativeText, etc.)
    # - OR It is followed by a CONFIRMED Promoted Header
    # - OR It is Isolated (Prev is not List, Next is not List) - handled by default check?
    
    # We iterate backwards
    for i in range(n - 1, -1, -1):
        if candidates[i]:
            should_promote = False
            
            # Use original isolated check as fallback/boost
            prev_is_list = (i > 0) and isinstance(elements_copy[i-1], ListItem)
            next_is_list = (i < n - 1) and isinstance(elements_copy[i+1], ListItem)
            
            # Check Next Element
            if i < n - 1:
                next_el = elements_copy[i+1]
                # If next is NOT a ListItem, it's content -> Promote current (Header)
                if not isinstance(next_el, ListItem):
                    should_promote = True
                # If next IS a ListItem but was Promoted -> Promote current (Parent Header)
                elif (i + 1) in promoted_indices:
                    should_promote = True
            
            if not prev_is_list and not next_is_list:
                should_promote = True


                
            if should_promote:
                promoted_indices.add(i)

    # Perform Promotions
    for i in promoted_indices:
        el = elements_copy[i]
        new_el = Title(el.text)
        new_el.metadata = el.metadata
        elements_copy[i] = new_el

    # --- 2. Update Hierarchy Path (Refactored) ---
    builder = HierarchyBuilder()
    elements_copy = builder.process(elements_copy)

    # --- 3. Optional: List Preservation (Modified to inject bullets) ---
    if preserve_list_structure:
        merged_elements = []
        i = 0
        while i < len(elements_copy):
            el = elements_copy[i]
            if isinstance(el, ListItem):
                j = i + 1
                
                # Logic to re-inject bullets if missing
                curr_txt = el.text.strip()
                # Check for numbering "1.", "1)", "A.", "a)" or existing bullets "- ", "* ", "• "
                if not re.match(r"^(\d+|[a-zA-Z])[\.\)]", curr_txt) and not re.match(r"^[-*•]", curr_txt):
                    curr_txt = f"- {curr_txt}"

                # Inherit path from first item
                first_meta = el.metadata
                first_path = getattr(el, 'section_path', [])

                # Buffer for current batch of list items
                batch_texts = [curr_txt]
                batch_elements = [el] # Track originals
                batch_len = len(curr_txt)
                last_j = j # Next candidate
                
                # Try to merge subsequent items as long as they fit in max_characters
                while last_j < len(elements_copy) and isinstance(elements_copy[last_j], ListItem):
                     next_el = elements_copy[last_j]
                     next_el_txt = next_el.text.strip()
                     if not re.match(r"^(\d+|[a-zA-Z])[\.\)]", next_el_txt) and not re.match(r"^[-*•]", next_el_txt):
                        next_el_txt = f"- {next_el_txt}"
                     
                     # 1 extra char for newline
                     if batch_len + len(next_el_txt) + 1 > effective_max_characters:
                         # Stop strict merging here. 
                         break
                     
                     batch_texts.append(next_el_txt)
                     batch_elements.append(next_el)
                     batch_len += len(next_el_txt) + 1
                     last_j += 1
                

                # Create merged element from batch
                joined_text = "\n".join(batch_texts)
                
                # Use MergedListItem to preserve history
                new_li = MergedListItem(text=joined_text, orig_elements=batch_elements)
               
                # Prepare metadata
                from unstructured.documents.elements import ElementMetadata
                new_meta = deepcopy(first_meta) if first_meta else ElementMetadata()
                
                # Also attach to metadata as backup (though it failed before)
                new_meta.orig_elements = batch_elements
                
                new_li.metadata = new_meta 
                new_li.section_path = first_path
                merged_elements.append(new_li)
                
                # Advance i to last_j (start of next batch or non-list)
                i = last_j
            else:
                merged_elements.append(el)
                i += 1
        elements_copy = merged_elements

    # --- 4. Chunking (with explicit splits if requested) ---
    final_chunks = []
    
    if break_on_top_level_sections:
        # Split elements into groups where each group starts with a top-level header (depth 1)
        # Groups: [ [preamble], [1. ...], [2. ...] ]
        current_group = []
        
        for el in elements_copy:
            # Check if this element is a top-level header
            is_top_level = False
            if isinstance(el, Title):
                txt = el.text.strip()
                if re.match(r"^\d+\.?\s", txt) and not re.match(r"^\d+\.\d+", txt):
                    is_top_level = True
            
            if is_top_level and current_group:
                group_chunks = chunk_by_title(
                    current_group,
                    max_characters=effective_max_characters,
                    combine_text_under_n_chars=combine_text_under_n_chars,
                    overlap=overlap
                )
                final_chunks.extend(group_chunks)
                current_group = []
            
            current_group.append(el)
        
        # Flush last group
        if current_group:
             group_chunks = chunk_by_title(
                current_group,
                max_characters=effective_max_characters,
                combine_text_under_n_chars=combine_text_under_n_chars,
                overlap=overlap
            )
             final_chunks.extend(group_chunks)
             
    else:
        # Standard behavior
        final_chunks = chunk_by_title(
            elements_copy,
            max_characters=effective_max_characters,
            combine_text_under_n_chars=combine_text_under_n_chars,
            overlap=overlap,
        )

    # --- 5. Post-process chunks to ensure section_path is present ---
    for chunk in final_chunks:
        # Recover section_path from origin elements if possible
        found_path = []
        
        # Check metadata first (if it survived)
        if hasattr(chunk.metadata, 'section_path'):
            found_path = chunk.metadata.section_path
            
        # If not, check origin elements
        if not found_path and hasattr(chunk.metadata, 'orig_elements'):
             orig = chunk.metadata.orig_elements
             if orig:
                 # Prefer the first element's path
                 if hasattr(orig[0], 'section_path'):
                     found_path = orig[0].section_path
                 elif hasattr(orig[0].metadata, 'section_path'):
                     found_path = orig[0].metadata.section_path
                     
        chunk.metadata.section_path = found_path

    return final_chunks
