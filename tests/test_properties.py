
import pytest
from unittest.mock import MagicMock, patch
from unstructured.documents.elements import Title, Text, ListItem, Table
from docx_extraction.properties import extract_content_metadata, extract_docx_file_metadata, derive_quality_signals

# --- Test extract_content_metadata ---

@patch('docx_extraction.properties.partition_docx')
def test_extract_content_metadata(mock_partition):
    # Setup mock elements
    mock_partition.return_value = [
        Title("Section 1"),
        Text("Paragraph 1"),
        ListItem("Item 1"),
        ListItem(text="Item 2"),
        Table(text="Table Data"),
        # Promoted Title Heuristic: Short list item, no period
        ListItem(text="Implicit Header"), 
    ]
    
    meta = extract_content_metadata("dummy.docx")
    
    # Assertions
    assert meta["num_elements"] == 6
    # Sections: "Section 1" + "Implicit Header" (Promoted)
    assert meta["num_sections"] == 2 
    assert meta["num_paragraphs"] == 1 # "Paragraph 1"
    # ListItems: "Item 1", "Item 2". "Implicit Header" is counted as section?
    # Let's check logic: if promoted, num_sections+=1. elif ListItem -> num_list_items+=1.
    # So Implicit Header should NOT be in num_list_items.
    assert meta["num_list_items"] == 2 
    assert meta["num_tables"] == 1
    assert meta["num_words"] > 0

# --- Test extract_docx_file_metadata ---

@patch('docx_extraction.properties.Document')
def test_extract_docx_file_metadata(mock_document_cls):
    # Mock the Document object hierarchy
    mock_doc = MagicMock()
    mock_document_cls.return_value = mock_doc
    
    # Core Properties
    mock_doc.core_properties.author = "Test Author"
    mock_doc.core_properties.created.isoformat.return_value = "2023-01-01T00:00:00"
    mock_doc.core_properties.keywords = "key1; key2" # German style
    pass
    
    # We won't test XML parsing depth here as it requires complex XML blobs
    # But we can test the fallbacks and core prop extraction
    
    meta = extract_docx_file_metadata("dummy.docx")
    
    assert meta["author"] == "Test Author"
    assert meta["created"] == "2023-01-01T00:00:00"
    assert meta["keywords"] == ["key1", "key2"]
    assert meta["n_keywords"] == 2

# --- Test derive_quality_signals ---

def test_derive_quality_signals():
    meta = {
        "num_words": 1000,
        "num_sections": 5,
        "num_list_items": 10,
        "num_tables": 1
    }
    
    signals = derive_quality_signals(meta)
    
    assert signals["avg_words_per_section"] == 200.0
    assert signals["lists_per_section"] == 2.0
    assert signals["has_tables"] is True

def test_derive_quality_signals_empty():
    meta = {
        "num_words": 0,
        "num_sections": 0,
        "num_list_items": 0,
        "num_tables": 0
    }
    
    signals = derive_quality_signals(meta)
    
    assert signals["avg_words_per_section"] is None
    assert signals["lists_per_section"] is None
    assert signals["has_tables"] is False
