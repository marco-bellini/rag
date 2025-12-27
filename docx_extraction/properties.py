from collections import Counter
from pathlib import Path
from typing import List, Dict, Any
import xml.etree.ElementTree as ET

from docx import Document
from unstructured.partition.docx import partition_docx
from unstructured.documents.elements import ListItem

def extract_docx_file_metadata(docx_path: str) -> Dict[str, Any]:
    """
    Extracts file-level metadata from a DOCX file using python-docx.
    Includes core properties, custom properties, and extended (app) properties.
    """
    doc = Document(docx_path)
    props = doc.core_properties
    
    # keyword must be split by ; in German DOCX, strip whitespace
    keywords_list = [k.strip() for k in props.keywords.replace(';', ',').split(',') if k.strip()] if props.keywords else []

    # Extract Custom Properties
    custom_props = {}
    try:
        part = next(p for p in doc.part.package.parts if p.partname == '/docProps/custom.xml')
        root = ET.fromstring(part.blob)
        ns = {'cp': 'http://schemas.openxmlformats.org/officeDocument/2006/custom-properties',
              'vt': 'http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes'}
        for p in root.findall('cp:property', ns):
            name = p.get('name')
            if len(p) > 0:
                val_node = p[0] 
                val = val_node.text
                if val_node.tag.endswith('bool'):
                    val = True if val == '1' else False
                custom_props[name] = val
    except StopIteration:
        pass

    # Extract App Properties (Extended Properties)
    app_props = {}
    try:
        part = next(p for p in doc.part.package.parts if p.partname == '/docProps/app.xml')
        root = ET.fromstring(part.blob)
        ns = {'ep': 'http://schemas.openxmlformats.org/officeDocument/2006/extended-properties'}
        for tag in ['Company', 'AppVersion']:
            node = root.find(f'ep:{tag}', ns)
            if node is not None:
                app_props[tag] = node.text
    except StopIteration:
        pass

    return {
        "file_name": Path(docx_path).name,
        "author": props.author,
        "last_modified_by": props.last_modified_by,
        "created": props.created.isoformat() if props.created else None,
        "modified": props.modified.isoformat() if props.modified else None,
        "revision": props.revision,
        "title": props.title,
        "subject": props.subject,
        "keywords": keywords_list,
        "n_keywords": len(keywords_list),
        "custom_properties": custom_props,
        "app_properties": app_props,
    }

def extract_content_metadata(docx_path: str) -> Dict[str, Any]:
    """
    Extracts content statistics from a DOCX file using unstructured.
    Applies logic to correctly identify pseudo-headers masquerading as list items.
    """
    elements = partition_docx(
        filename=docx_path,
        infer_table_structure=True,
    )

    # Calculate statistics
    # Apply heuristic: Count "ListItems" that look like headers as sections
    
    element_types = []
    
    num_sections = 0
    num_paragraphs = 0
    num_list_items = 0
    num_tables = 0
    
    # for el in elements:
    
    for i, el in enumerate(elements):
        el_type = type(el).__name__
        
        # Check heuristic for Title promotion
        is_promoted_title = False
        if isinstance(el, ListItem):
            text = el.text.strip()
            # Same heuristic as in numbered_headers.py
            is_short = len(text) < 60
            no_period = not text.endswith(".")
            
            if is_short and no_period:
                # Check isolation
                prev_is_list = (i > 0) and isinstance(elements[i-1], ListItem)
                next_is_list = (i < len(elements) - 1) and isinstance(elements[i+1], ListItem)
                
                if not prev_is_list and not next_is_list:
                    is_promoted_title = True
        
        if el_type == "Title":
            num_sections += 1
        elif is_promoted_title:
            num_sections += 1
            # We count it as a section, but originally it was a ListItem. 
            # Should we NOT count it as a list item then? 
            # If we are "interpreting" it as a section, we should probably not count it as a list item.
        elif el_type == "ListItem":
            num_list_items += 1
        elif el_type == "Table":
            num_tables += 1
        elif el_type == "NarrativeText" or el_type == "Text":
            num_paragraphs += 1
            
        # Keep track of raw types if needed, but we are aggregating above
        element_types.append(el_type)

    text = "\n".join(el.text for el in elements if el.text)

    return {
        "num_elements": len(elements),
        "num_sections": num_sections,
        "num_paragraphs": num_paragraphs,
        "num_list_items": num_list_items,
        "num_tables": num_tables,
        "num_characters": len(text),
        "num_words": len(text.split()),
    }

def derive_quality_signals(meta: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "avg_words_per_section": (
            meta["num_words"] / meta["num_sections"]
            if meta.get("num_sections", 0) > 0 else None
        ),
        "lists_per_section": (
            meta["num_list_items"] / meta["num_sections"]
            if meta.get("num_sections", 0) > 0 else None
        ),
        "has_tables": meta.get("num_tables", 0) > 0,
    }

def extract_docx_metadata(docx_path: str) -> Dict[str, Any]:
    file_meta = extract_docx_file_metadata(docx_path)
    content_meta = extract_content_metadata(docx_path)
    quality_meta = derive_quality_signals(content_meta)

    return {
        "file": file_meta,
        "content": content_meta,
        "quality": quality_meta,
    }
