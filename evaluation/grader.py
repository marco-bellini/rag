from typing import List
from basic.rag.evaluation.models import RetrievalHit, AcceptableTarget, HitGrade

def match_section(hit: RetrievalHit, target: AcceptableTarget) -> bool:
    """
    Checks if hit matches the target doc_id and section_path_prefix.
    """
    if hit.doc_id != target.doc_id:
        return False
    
    if target.section_path_prefix:
        # Strict prefix check: hit.section_path must start with target.section_path_prefix
        if len(hit.section_path) < len(target.section_path_prefix):
            return False
        return hit.section_path[:len(target.section_path_prefix)] == target.section_path_prefix
    
    # If no section prefix is required, doc_id match is sufficient for this check
    return True

def match_evidence(hit: RetrievalHit, target: AcceptableTarget) -> bool:
    """
    Checks if hit text contains all strings in target.must_contain.
    Case-insensitive.
    """
    if not target.must_contain:
        return True
    
    hit_text_lower = hit.text.lower()
    for phrase in target.must_contain:
        if phrase.lower() not in hit_text_lower:
            return False
    return True

def grade_hit(hit: RetrievalHit, targets: List[AcceptableTarget]) -> HitGrade:
    """
    Grades a single hit against a list of acceptable targets.
    A hit is correct if it matches ANY target (OR logic).
    """
    for i, target in enumerate(targets):
        is_section_ok = match_section(hit, target)
        is_evidence_ok = match_evidence(hit, target)
        
        # Combined Logic:
        # If section_path_prefix IS provided: Must match Section AND Evidence.
        # If section_path_prefix is NOT provided: Must match Evidence (and DocID via match_section).
        
        passed = False
        if target.section_path_prefix:
            passed = is_section_ok and is_evidence_ok
        else:
            # If we only have evidence or doc_id, section check is implicit doc_id check
            passed = is_section_ok and is_evidence_ok

        if passed:
            return HitGrade(
                rank=hit.rank,
                chunk_id=hit.chunk_id,
                doc_id=hit.doc_id,
                is_correct=True,
                reason="Matched target",
                matched_target_index=i,
                scores={"section_match": 1.0 if is_section_ok else 0.0, "evidence_match": 1.0 if is_evidence_ok else 0.0}
            )
            
    # If loop finishes without returning, no target matched
    return HitGrade(
        rank=hit.rank,
        chunk_id=hit.chunk_id,
        doc_id=hit.doc_id,
        is_correct=False,
        reason="No target matched",
        scores={"section_match": 0.0, "evidence_match": 0.0} # Approximate, details lost in aggregate
    )
