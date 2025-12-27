
"""
Policies package.
"""
from typing import Dict, Type

from docx_extraction.policies.base import IngestionPolicy
from docx_extraction.policies.default import DefaultIngestionPolicy
from docx_extraction.policies.limited_length import LimitedLengthIngestionPolicy
from docx_extraction.policies.smart_lists import SmartListIngestionPolicy

POLICY_REGISTRY: Dict[str, Type[IngestionPolicy]] = {
    "default": DefaultIngestionPolicy,
    "hierarchy_limited_length": LimitedLengthIngestionPolicy,
    "hierarchy_smart_lists": SmartListIngestionPolicy
}

def get_policy(name: str) -> Type[IngestionPolicy]:
    return POLICY_REGISTRY.get(name, DefaultIngestionPolicy)
