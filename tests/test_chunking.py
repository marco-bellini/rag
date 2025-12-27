
import pytest
from unstructured.documents.elements import Title, Text, ListItem
from docx_extraction.numbered_headers import chunk_by_numbered_header

def test_implicit_subsection_splitting():
    """
    Test that isolated ListItems (not strictly numbered) are promoted to Titles
    if they look like headers (short, no period, isolated from other list items).
    """
    elements = [
        Title("Goodwill"),
        Text("Goodwill is based on the difference between the fair value of the consideration given for the undertaking acquired, and the fair value of its separable net assets at the date of acquisition. " * 3), 
        Text("Goodwill is assessed for indicators of impairment at each balance sheet date. " * 3),
        
        ListItem("Other internally generated intangibles"), 
        Text("No internally generated intangibles are capitalised, research and development costs are written off to the I&E statement as incurred. " * 5),
        
        ListItem("Tangible fixed assets"),
        Text("The Financial Accounting Standards state that Tangible Fixed Assets should be initially measured at cost. " * 5),
        
        ListItem("Criteria for capitalisation"),
        Text("The following costs can be capitalised:"),
        ListItem("Acquisition costs"),
        ListItem("Site preparation"),
    ]
    
    chunks = chunk_by_numbered_header(elements, max_characters=2000)
    
    # We expect splits at the implicit headers
    # Chunk 0: Goodwill
    # Chunk 1: Other...
    # Chunk 2: Tangible...
    # Chunk 3: Criteria...
    
    # helper
    def get_chunk_starting_with(text_start):
        for c in chunks:
            if c.text.strip().startswith(text_start):
                return c
        return None

    assert get_chunk_starting_with("Other internally generated intangibles"), "Did not split on 'Other internally generated intangibles'"
    assert get_chunk_starting_with("Tangible fixed assets"), "Did not split on 'Tangible fixed assets'"
    assert get_chunk_starting_with("Criteria for capitalisation"), "Did not split on 'Criteria for capitalisation'"
    
    # Ensure "Criteria" chunk includes the list following it
    criteria_chunk = get_chunk_starting_with("Criteria for capitalisation")
    assert "Acquisition costs" in criteria_chunk.text, "Chunk should include subsequent list items"

def test_huge_list_splitting_preserves_headers():
    """
    Test that if a list is huge and gets split, the header info 
    (which should be injected into items by SmartList policy) is preserved.
    """
    # Simulate elements that have been processed by SmartListIngestionPolicy._inject_list_headers
    # i.e. items have header prepended.
    
    header = "My Giant List"
    items = []
    # Create enough items to exceed max_characters
    # Say max chars = 500.
    for i in range(10):
        # Each item is ~60 chars
        item_text = f"{header}\nItem number {i} with some extra text to make it long."
        items.append(ListItem(text=item_text))
        
    # Total chars = 600+. Max = 300. Should split.
    
    chunks = chunk_by_numbered_header(
        items, 
        max_characters=300, 
        combine_text_under_n_chars=0, # Force strict splitting
        preserve_list_structure=True
    )
    
    assert len(chunks) >= 2, f"Should have split huge list, got {len(chunks)}"
    
    # Verify all chunks have the header
    for c in chunks:
        assert header in c.text, f"Chunk missing header: {c.text[:20]}..."
        
    # Verify items are distributed
    all_text = "".join([c.text for c in chunks])
    assert "Item number 0" in all_text
    assert "Item number 9" in all_text
    
    # Ensure they are not all in one chunk (redundant check)
    assert len(chunks) > 1

def test_hierarchy_explicit_numbering():
    """
    Test that explicit numbering (2, 2.1, 2.1.1) builds correct section_path.
    """
    elements = [
        Title("2. Balance sheet accounting policies"),
        Title("2.1. Intangible fixed assets"),
        Title("2.1.1. Goodwill"),
        Text("Goodwill text content")
    ]
    
    # Use small chars to split so we can check individual chunk metadata
    chunks = chunk_by_numbered_header(elements, max_characters=100, combine_text_under_n_chars=0)
    
    # Find chunk with Goodwill
    goodwill_chunk = next(c for c in chunks if "Goodwill text" in c.text)
    path = goodwill_chunk.metadata.section_path
    
    expected = [
        "2. Balance sheet accounting policies",
        "2.1. Intangible fixed assets",
        "2.1.1. Goodwill"
    ]
    assert path == expected, f"Hierarchy failed: {path}"

def test_hierarchy_implicit_child():
    """
    Test that non-numbered Titles are treated as children of the last numbered section.
    """
    elements = [
        Title("1. Introduction"),
        Title("Background"), # Implicit child (1.1 equivalent)
        Text("Background info")
    ]
    chunks = chunk_by_numbered_header(elements, max_characters=100, combine_text_under_n_chars=0)
    
    bg_chunk = next(c for c in chunks if "Background info" in c.text)
    path = bg_chunk.metadata.section_path
    
    # "Background" should be nested under "1. Introduction"
    expected = ["1. Introduction", "Background"]
    assert path == expected, f"Implicit hierarchy failed: {path}"

def test_hierarchy_from_list_stack():
    """
    Test that a stack of ListItems (Balance -> Intangible -> Goodwill)
    is promoted to Titles and forms a hierarchy, even if they appear as a list.
    """
    elements = [
        ListItem("Balance sheet accounting policies"),
        ListItem("Intangible fixed assets"),
        ListItem("Goodwill"),
        Text("Goodwill is based on...")
    ]
    
    # We expect these to be promoted and form a hierarchy
    chunks = chunk_by_numbered_header(elements, max_characters=100, combine_text_under_n_chars=0)
    
    # Check Goodwill Chunk
    goodwill_chunk = next(c for c in chunks if "Goodwill is based" in c.text)
    path = goodwill_chunk.metadata.section_path
    
    # Expected: All 3 promoted and nested
    # Note: Since they have no numbers, the HierarchyBuilder tracks them as nesting implicit headers.
    expected = [
        "Balance sheet accounting policies",
        "Intangible fixed assets",
        "Goodwill"
    ]
    assert path == expected, f"Stack promotion failed: {path}"
