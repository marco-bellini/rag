from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, ConfigDict


# -----------------------------
# Enums
# -----------------------------

class SourceType(str, Enum):
    docx = "docx"
    pdf = "pdf"
    html = "html"
    txt = "txt"


class ChunkKind(str, Enum):
    summary = "summary"
    section = "section"
    table = "table"
    list_block = "list_block"
    appendix = "appendix"
    other = "other"


# -----------------------------
# ACL / Security (optional but recommended)
# -----------------------------

class AccessControl(BaseModel):
    """
    Keep this generic: downstream can map to Entra ID groups, roles, tenants, etc.
    """
    model_config = ConfigDict(extra="forbid")

    visibility: Literal["public", "internal", "restricted"] = "internal"
    allow_groups: list[str] = Field(default_factory=list)
    deny_groups: list[str] = Field(default_factory=list)
    data_classification: Optional[str] = None  # e.g. "Confidential", "Internal"


# -----------------------------
# Provenance / Processing info
# -----------------------------

class ProcessingProvenance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pipeline_name: str = "doc_ingestion"
    pipeline_version: str  # bump when logic changes
    ingested_at: datetime
    partitioner: str = "unstructured.partition.docx.partition_docx"
    chunker: str = "unstructured.chunking.title.chunk_by_title"
    libraries: dict[str, str] = Field(default_factory=dict)  # {"unstructured": "x.y.z", "python-docx": "a.b.c"}
    parameters: dict[str, Any] = Field(default_factory=dict)  # store max_characters, combine_under_n_chars, etc.


# -----------------------------
# File-level DOCX properties
# -----------------------------

class DocxCoreProperties(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Optional[str] = None
    subject: Optional[str] = None
    keywords: Optional[str] = None
    author: Optional[str] = None
    last_modified_by: Optional[str] = None
    created: Optional[datetime] = None
    modified: Optional[datetime] = None
    revision: Optional[str] = None


class FileDescriptor(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_type: SourceType = SourceType.docx
    file_name: str
    source_uri: Optional[str] = None  # SharePoint URL, blob URI, etc.
    size_bytes: Optional[int] = None
    sha256: Optional[str] = Field(default=None, description="Hash of raw file bytes for idempotency/dedupe")


# -----------------------------
# Content stats and quality signals
# -----------------------------

class ContentStats(BaseModel):
    model_config = ConfigDict(extra="forbid")

    num_characters: int
    num_words: int
    num_sections: int
    num_paragraphs: int
    num_list_items: int
    num_tables: int

    # optional extras if you compute them
    num_pages: Optional[int] = None


class QualitySignals(BaseModel):
    model_config = ConfigDict(extra="forbid")

    headings_detected: bool
    avg_words_per_section: Optional[float] = None
    has_tables: bool = False

    # useful flags for routing fallback logic
    likely_fake_headings: bool = False
    needs_secondary_split: bool = False


# -----------------------------
# Domain metadata (your policy-specific fields)
# -----------------------------

class PolicyMetadata(BaseModel):
    """
    Domain layer - keep optional because not all docs have these.
    Extract with rules or LLM later.
    """
    model_config = ConfigDict(extra="forbid")

    policy_id: Optional[str] = None
    policy_title: Optional[str] = None
    effective_date: Optional[datetime] = None
    expires_date: Optional[datetime] = None
    owner_function: Optional[str] = None  # e.g. HR, Compliance
    jurisdiction: Optional[str] = None     # e.g. CH, EU
    language: Optional[str] = None         # e.g. "en", "de"


# -----------------------------
# Chunk model (what you upsert into vector DB)
# -----------------------------

class ChunkRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Stable identifiers
    chunk_id: str = Field(
        description="Stable ID for upsert. Typically hash(doc_id + doc_version + section_path + chunk_index + chunk_sha256)"
    )
    doc_id: str = Field(description="Stable logical ID for the document across versions")
    doc_version: str = Field(description="Version label (date, revision, semver, etc.)")

    # Content
    kind: ChunkKind = ChunkKind.section
    text: str

    # Section structure
    section_path: list[str] = Field(default_factory=list, description='E.g. ["Policy", "Eligibility", "Exceptions"]')
    heading: Optional[str] = None
    chunk_index: int = Field(ge=0)

    # Provenance within doc
    page_start: Optional[int] = None
    page_end: Optional[int] = None

    # Integrity / idempotency
    chunk_sha256: str = Field(description="Hash of normalized chunk text (not the whole file)")

    # Retrieval controls
    importance: Optional[float] = Field(default=None, ge=0.0, le=1.0, description="Optional boost signal")
    tags: list[str] = Field(default_factory=list)

    # ACL
    acl: Optional[AccessControl] = None

    # Embedding bookkeeping (optional, depends on your infra)
    embedding_model: Optional[str] = None
    embedding_dim: Optional[int] = None

    # Free-form element metadata (keep small)
    element_types: list[str] = Field(default_factory=list, description='E.g. ["Title","NarrativeText","ListItem"]')
    structure: Optional[list[dict[str, Any]]] = Field(default=None, description="Debug info about original elements")
    extra: dict[str, Any] = Field(default_factory=dict)


# -----------------------------
# Document ingestion envelope
# -----------------------------

class DocumentIngestionRecord(BaseModel):
    """
    This is what your ingestion pipeline emits per document.
    It can be stored in a docstore and used for re-ingestion decisions.
    """
    model_config = ConfigDict(extra="forbid")

    doc_id: str
    doc_version: str

    file: FileDescriptor
    docx_properties: Optional[DocxCoreProperties] = None

    policy: Optional[PolicyMetadata] = None
    stats: ContentStats
    quality: QualitySignals

    acl: Optional[AccessControl] = None
    provenance: ProcessingProvenance

    # The actual payload you push to your vector store
    chunks: list[ChunkRecord]

    # Optional: ingestion outcome
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
