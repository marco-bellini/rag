
"""
Default ingestion implementation.
"""
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
import hashlib
import logging

from unstructured.documents.elements import Element

import docx_extraction.ingestion_contract as ic
import docx_extraction.parsing as parsing
import docx_extraction.registry as registry
from docx_extraction.numbered_headers import chunk_by_numbered_header

logger = logging.getLogger(__name__)

class DefaultIngestionPolicy:
    """
    The standard ingestion logic.
    - Parses DOCX with unstructured.
    - Chunks by numbered headers.
    - Promotes 'Active' custom property to metadata.
    """
    name: str = "default"
    version: str = "1.0.0"

    def __init__(self, chunk_params: Optional[Dict[str, Any]] = None):
        self.chunk_params = chunk_params or {
            "max_characters": 1500,
            "combine_text_under_n_chars": 200,
            "preserve_list_structure": True,
            "break_on_top_level_sections": True
        }

    def process(self, doc_id: str, doc_version: str, file_path: str, force: bool = False) -> Optional[ic.DocumentIngestionRecord]:
        try:
            # 1. Parse & Extract
            elements = parsing.parse_docx_elements(file_path)
            core_props, custom_props, stats, quality = parsing.extract_metadata_and_stats(file_path, elements)

            # 2. Validation
            warnings = self._validate(stats, quality)

            # 3. Chunking
            chunks = self._chunk(doc_id, doc_version, elements)

            # 4. Enrich & Finalize
            # Update chunks with IDs and custom props
            chunks = self._finalize_chunks(chunks, custom_props)

            # 5. Build Record
            file_desc = ic.FileDescriptor(
                source_type=ic.SourceType.docx,
                file_name=file_path.name,
                source_uri=f"file://{file_path.resolve()}",
                size_bytes=file_path.stat().st_size
            )

            provenance = ic.ProcessingProvenance(
                pipeline_name=self.name,
                pipeline_version=self.version,
                ingested_at=datetime.now(timezone.utc),
                parameters=self.chunk_params
            )
            
            record = ic.DocumentIngestionRecord(
                doc_id=doc_id,
                doc_version=doc_version,
                file=file_desc,
                docx_properties=core_props,
                stats=stats,
                quality=quality,
                provenance=provenance,
                chunks=chunks,
                warnings=warnings
            )
            
            # Record this ingestion run in DB
            registry.record_ingestion(doc_id, doc_version, self.name, self.version)
            
            return record

        except Exception as e:
            logger.error(f"Policy {self.name} failed on {file_path.name}: {e}", exc_info=True)
            return None

    def _validate(self, stats: ic.ContentStats, quality: ic.QualitySignals) -> List[str]:
        warnings = []
        if stats.num_sections == 0:
            warnings.append("StructureCheck: No headings/sections detected.")
        if quality.avg_words_per_section and quality.avg_words_per_section > 2000:
            warnings.append(f"StructureCheck: Average words per section is high ({int(quality.avg_words_per_section)}).")
        return warnings

    def _chunk(self, doc_id: str, doc_version: str, elements: List[Element]) -> List[ic.ChunkRecord]:
        raw_chunks = chunk_by_numbered_header(elements, **self.chunk_params)
        records = []
        for i, c in enumerate(raw_chunks):
            # Kind detection
            kind = ic.ChunkKind.section
            if "Table" in str(type(c)):
                kind = ic.ChunkKind.table

            rec = ic.ChunkRecord(
                chunk_id="", # Placeholder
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

    def _finalize_chunks(self, chunks: List[ic.ChunkRecord], custom_props: Dict[str, Any]) -> List[ic.ChunkRecord]:
        for c in chunks:
            # Promote "Active" property to chunk tags/extra for filtering
            if "Active" in custom_props:
                c.extra["active"] = custom_props["Active"] 
                if custom_props["Active"] is True or custom_props["Active"] == "Yes":
                     c.tags.append("active")

            # Hash and ID 
            c_hash = hashlib.sha256(c.text.encode("utf-8")).hexdigest()
            c.chunk_sha256 = c_hash
            
            section_path_str = "/".join(c.section_path)
            raw_id = f"{c.doc_id}{c.doc_version}{section_path_str}{c.chunk_index}{c_hash}"
            c.chunk_id = hashlib.md5(raw_id.encode("utf-8")).hexdigest()
            
        return chunks
