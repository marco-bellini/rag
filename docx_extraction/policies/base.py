
"""
Base protocol for ingestion policies.
"""
from typing import Protocol, Optional
import docx_extraction.ingestion_contract as ic

class IngestionPolicy(Protocol):
    """
    Protocol for an ingestion strategy.
    
    Attributes:
        name (str): The logical name of the policy (e.g. 'default', 'smart_lists').
        version (str): The version of the logic (e.g. '1.0.0').
    """
    name: str
    version: str

    def process(self, doc_id: str, doc_version: str, file_path: str, force: bool = False) -> Optional[ic.DocumentIngestionRecord]:
        """
        Orchestrates the parsing, chunking, and enrichment flow.
        Returns the record if successful, None otherwise.
        """
        ...
