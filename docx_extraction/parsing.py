
"""
Parsing module for extracting content and metadata from DOCX files.
Handles both unstructured partitioning and python-docx property extraction.
"""

from pathlib import Path
from typing import List, Tuple, Dict, Any, Optional
from datetime import datetime
import logging
import xml.etree.ElementTree as ET

from unstructured.documents.elements import Element
from unstructured.partition.docx import partition_docx
from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE as RT

import docx_extraction.ingestion_contract as ic
from docx_extraction.properties import extract_docx_metadata

logger = logging.getLogger(__name__)

def parse_docx_elements(file_path: Path) -> List[Element]:
    """
    Parses a DOCX file into normalized unstructured Elements.
    """
    return partition_docx(
        filename=str(file_path),
        infer_table_structure=True
    )

def extract_custom_properties(doc: Document) -> Dict[str, Any]:
    """
    Extracts custom properties from a python-docx Document object.
    Falls back to manual XML parsing if the high-level API is missing.
    """
    props = {}
    try:
        custom_part = doc.part.package.part_related_by(RT.CUSTOM_PROPERTIES)
    except KeyError:
        # No custom properties part found
        return props

    # check if high-level API exists
    if hasattr(custom_part, 'custom_properties'):
        try:
            for prop in custom_part.custom_properties:
                props[prop.name] = prop.value
            return props
        except Exception as e:
            logger.warning(f"High-level custom_properties access failed: {e}")

    # Fallback: Manual XML parsing
    try:
        xml_blob = custom_part.blob
        root = ET.fromstring(xml_blob)
        
        # Namespaces
        ns = {
            'cp': 'http://schemas.openxmlformats.org/officeDocument/2006/custom-properties',
            'vt': 'http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes'
        }
        
        for prop_el in root.findall('cp:property', ns):
            name = prop_el.get('name')
            if not name:
                continue
                
            val = None
            # Check for various types
            # String
            lpwstr = prop_el.find('vt:lpwstr', ns)
            if lpwstr is not None:
                val = lpwstr.text
            
            # Boolean
            bool_el = prop_el.find('vt:bool', ns)
            if bool_el is not None:
                val = (bool_el.text == 'true' or bool_el.text == '1')
                
            # Integer
            i4 = prop_el.find('vt:i4', ns)
            if i4 is not None:
                try:
                    val = int(i4.text)
                except:
                    pass
            
            # Float
            r8 = prop_el.find('vt:r8', ns)
            if r8 is not None:
                try:
                    val = float(r8.text)
                except:
                    pass
            
            if val is not None:
                props[name] = val
                
    except Exception as e:
        logger.warning(f"Failed to parse custom properties XML: {e}")
        
    return props

def extract_metadata_and_stats(
    file_path: Path, 
    elements: Optional[List[Element]] = None
) -> Tuple[ic.DocxCoreProperties, Dict[str, Any], ic.ContentStats, ic.QualitySignals]:
    """
    Comprehensive extraction of:
    1. Core Properties (Title, Author, etc.)
    2. Custom Properties (Active, etc.)
    3. Content Stats (Word count, sections)
    4. Quality Signals
    """
    
    # 1. Use existing helper for Core/Stats (reuses logic from old ingestion.py)
    # This calls unstructured's metadata extraction under the hood for some stats
    # and python-docx for core props.
    base_meta = extract_docx_metadata(str(file_path))
    file_info = base_meta['file']
    content = base_meta['content']
    quality = base_meta['quality']

    # 2. Extract Custom Properties via python-docx directly
    custom_props = {}
    try:
        doc = Document(str(file_path))
        custom_props = extract_custom_properties(doc)
    except Exception as e:
        logger.warning(f"Failed to open docx for custom properties: {e}")

    # Map to Contract Models
    core_props = ic.DocxCoreProperties(
        title=file_info.get('title'),
        subject=file_info.get('subject'),
        keywords=", ".join(file_info.get('keywords', [])) if file_info.get('keywords') else None,
        author=file_info.get('author'),
        last_modified_by=file_info.get('last_modified_by'),
        created=file_info.get('created'),
        modified=file_info.get('modified'),
        revision=str(file_info.get('revision')) if file_info.get('revision') else None
    )
    
    stats = ic.ContentStats(
        num_characters=content.get('num_characters', 0),
        num_words=content.get('num_words', 0),
        num_sections=content.get('num_sections', 0),
        num_paragraphs=content.get('num_paragraphs', 0),
        num_list_items=content.get('num_list_items', 0),
        num_tables=content.get('num_tables', 0)
    )
    
    signals = ic.QualitySignals(
        headings_detected=quality.get('headings_detected', content.get('num_sections', 0) > 0),
        avg_words_per_section=quality.get('avg_words_per_section'),
        has_tables=quality.get('has_tables', False)
    )
    
    return core_props, custom_props, stats, signals
