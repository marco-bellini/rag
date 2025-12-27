
import pytest
from unstructured.documents.elements import Title, Text, ListItem
from docx_extraction.hierarchy import HierarchyBuilder

def test_hierarchy_builder_explicit():
    builder = HierarchyBuilder()
    elements = [
        Title("1. Level One"),
        Text("Content"),
        Title("1.1. Level Two"),
        Title("1.1.1. Level Three"),
    ]
    
    enriched = builder.process(elements)
    
    assert enriched[0].metadata.section_path == ["1. Level One"]
    assert enriched[1].metadata.section_path == ["1. Level One"]
    assert enriched[2].metadata.section_path == ["1. Level One", "1.1. Level Two"]
    assert enriched[3].metadata.section_path == ["1. Level One", "1.1. Level Two", "1.1.1. Level Three"]

def test_hierarchy_builder_reset():
    builder = HierarchyBuilder()
    elements = [
        Title("1. Level One"),
        Title("1.1. Level Two"),
        Title("2. New Top Level"),
    ]
    
    enriched = builder.process(elements)
    
    assert enriched[2].metadata.section_path == ["2. New Top Level"]

def test_hierarchy_implicit_sibling_after_content():
    """
    Test that an implicit header following content maintains the previous depth
    instead of determining depth relative to the last *numbered* section (which might be root).
    Scenario:
        1. Explicit (Depth 1)
        2. Implicit Child (Depth 2)
        3. Content
        4. Implicit Sibling (Depth 2) - Should maintain Depth 2, not reset to 1+1=2?
        Wait, if last numbered is 1. Implicit Child is 1+1=2.
        Implicit Sibling is 1+1=2.
        Result is same.
        
    Scenario 2: Deep Nesting
        1. Implicit (Depth 1)
        2. Implicit (Depth 2)
        3. Content
        4. Implicit Sibling (Depth ...?)
           If reset to numbered+1 (0+1=1), it jumps to Root.
           If maintain depth (max(0+1, 2)=2), it stays at Depth 2.
           Strictly speaking, it should be Depth 2 to be a sibling of the previous header.
    """
    builder = HierarchyBuilder()
    
    # 1. Balance (Implicit d=1)
    el1 = Title("Balance") # Implicit
    builder.process([el1])
    assert builder.stack == [(1, "Balance")]
    
    # 2. Intangible (Implicit d=2)
    el2 = Title("Intangible")
    builder.process([el2])
    assert builder.stack == [(1, "Balance"), (2, "Intangible")]
    
    # 3. Content
    el3 = Text("Some content")
    builder.process([el3])
    # Stack unchanged
    
    # 4. Other (Implicit d=?)
    # Expectation: Sibling of Intangible (d=2) OR Child of Intangible (d=3)?
    # "Other" implies sibling of "Intangible" semantically? 
    # Or sibling of "Goodwill" (d=3) if that was the last one?
    # Let's say last was Intangible (d=2).
    # Next is "Other". 
    # If we reset to root, it becomes d=1. ['Other']. WRONG.
    # If we maintain, it becomes d=2. ['Balance', 'Other']. BETTER.
    
    el4 = Title("Other")
    builder.process([el4])
    
    # We want it to NOT be root.
    assert len(builder.stack) >= 2
    assert builder.stack[-1] == (2, "Other")
    assert builder.stack[0] == (1, "Balance")

def test_hierarchy_builder_implicit_nesting():
    """
    Test that implicit headers nest under the last numbered header,
    AND nest under previous implicit headers if sequential (greedy nesting).
    """
    builder = HierarchyBuilder()
    elements = [
        Title("1. Top"),
        Title("Implicit Child"), # Should be 1.1
        Title("Implicit Grandchild"), # Should be 1.1.1 (Child of previous implicit)
    ]
    
    enriched = builder.process(elements)
    
    assert enriched[1].metadata.section_path == ["1. Top", "Implicit Child"]
    # Updated expectation: Greedy Nesting
    assert enriched[2].metadata.section_path == ["1. Top", "Implicit Child", "Implicit Grandchild"]

def test_hierarchy_builder_implicit_after_deep_explicit():
    builder = HierarchyBuilder()
    elements = [
        Title("1. Top"),
        Title("1.1. Middle"),
        Title("Implicit Child of Middle"),
    ]
    
    enriched = builder.process(elements)
    
    # Last numbered is 1.1 (Depth 2).
    # Implicit should be Depth 3.
    path = enriched[2].metadata.section_path
    assert path == ["1. Top", "1.1. Middle", "Implicit Child of Middle"]

def test_hierarchy_builder_no_numbering_start():
    """
    If document starts with no numbers, treating them as Nested is now the policy
    to support Header Stacks. 
    "Intro" -> "Body" will result in Intro > Body.
    """
    builder = HierarchyBuilder()
    elements = [
        Title("Intro"),
        Title("Body"),
    ]
    
    enriched = builder.process(elements)
    
    # Updated expectation: Greedy Nesting
    assert enriched[0].metadata.section_path == ["Intro"]
    assert enriched[1].metadata.section_path == ["Intro", "Body"]
