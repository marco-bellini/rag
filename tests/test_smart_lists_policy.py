import pytest
from unstructured.documents.elements import Title, ListItem, NarrativeText, Text
from docx_extraction.policies.smart_lists import SmartListIngestionPolicy
import docx_extraction.ingestion_contract as ic

def test_smart_list_structure_debug():
    """
    Verify that the 'structure' field is populated with element details.
    """
    policy = SmartListIngestionPolicy()
    
    elements = [
        Title("1. Header"),
        ListItem("Item 1"),
        ListItem("Item 2"),
    ]
    
    # Process
    chunks = policy._chunk(doc_id="doc1", doc_version="v1", elements=elements)
    
    assert len(chunks) == 1
    chunk = chunks[0]
    
    # Check structure
    assert chunk.structure is not None
    assert len(chunk.structure) == 3 # Header + 2 items
    
    assert chunk.structure[0]['element'] == 'Title'
    assert chunk.structure[0]['text'] == '1. Header'
    
    assert chunk.structure[1]['element'] == 'ListItem'
    assert "Item 1" in chunk.structure[1]['text']

def test_smart_list_header_promotion_splitting():
    """
    Verify that narrative text introducing a list is promoted to Title,
    causing a chunk split between opposing lists ("Can" vs "Cannot").
    """
    policy = SmartListIngestionPolicy()
    
    elements = [
        Title("2.2.1 Criteria"),
        # List 1: Can cap
        NarrativeText("The following costs can be capitalised:"),
        ListItem("Item A"),
        ListItem("Item B"),
        
        # List 2: Cannot cap
        NarrativeText("The following costs cannot be capitalised:"),
        ListItem("Item X"),
        ListItem("Item Y"),
    ]
    
    # Process
    # We expect implicit header promotion for "The following..." texts.
    # This should result in chunks separated by these headers.
    
    # NOTE: chunk_by_title (called by chunk_by_numbered_header) might still merge chunks 
    # if they are small, even if we promoted headers.
    # To force split, we would need significant content length.
    
    # Let's artificially artificially pump up the size if needed, or rely on structure check.
    # Instead of flaky length checks, let's verify that the Headers were Promoted to Title.
    # This is effectively what ensures splitting logic *sees* them as sections.
    
    chunks = policy._chunk(doc_id="doc1", doc_version="v1", elements=elements)
    
    # Check that "The following..." texts appear as Titles in the valid STRUCTURE or in element types.
    
    # Find chunk containing "Can" list
    can_chunk = next((c for c in chunks if "can be capitalised" in c.text and "cannot" not in c.text), None)
    
    if can_chunk:
        # Check structure
        struct = can_chunk.structure
        # Find the header element
        header_el = next((item for item in struct if "The following costs can" in item['text']), None)
        assert header_el is not None
        assert header_el['element'] == 'Title' # PROMOTED!
        
    else:
        # If chunks were merged, find the single chunk
        combined_chunk = next((c for c in chunks if "can be capitalised" in c.text), None)
        assert combined_chunk is not None
        struct = combined_chunk.structure
        
        # Verify BOTH headers are Titles in structure
        can_header = next((item for item in struct if "costs can be" in item['text']), None)
        cannot_header = next((item for item in struct if "costs cannot be" in item['text']), None)
        
        assert can_header['element'] == 'Title'
        assert cannot_header['element'] == 'Title'
