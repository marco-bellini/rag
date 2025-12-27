from typing import List, Dict
from basic.rag.evaluation.models import HitGrade, QueryEvaluation

def calculate_query_metrics(grades: List[HitGrade]) -> Dict[str, float]:
    """
    Calculates Recall@K and MRR for a single query's grades.
    Assumes grades are ordered by rank (1..N).
    """
    metrics = {}
    
    # MRR: 1 / Rank of first correct hit
    mrr = 0.0
    first_correct_rank = None
    
    for grade in grades:
        if grade.is_correct:
            first_correct_rank = grade.rank
            mrr = 1.0 / grade.rank
            break
            
    metrics["mrr"] = mrr
    metrics["first_correct_rank"] = first_correct_rank if first_correct_rank else 0
    
    # Recall@K (Binary: did we get ANY correct hit in top K?)
    # Since we typically grade the top K returned, Recall@Limit is effectively checking if any correct hit exists in the grades list.
    # Note: True Recall requires knowing total relevant docs in corpus, which we often approximate.
    # Here "Recall" means "Success Rate" in top K.
    
    has_correct = any(g.is_correct for g in grades)
    metrics["recall"] = 1.0 if has_correct else 0.0
    
    return metrics

def aggregate_metrics(results: List[QueryEvaluation]) -> Dict[str, float]:
    """
    Aggregates metrics across all queries.
    """
    if not results:
        return {}
        
    total = len(results)
    
    avg_mrr = sum(r.metrics["mrr"] for r in results) / total
    avg_recall = sum(r.metrics["recall"] for r in results) / total
    pass_count = sum(1 for r in results if r.is_passed)
    
    return {
        "mrr": round(avg_mrr, 4),
        "recall": round(avg_recall, 4),
        "pass_rate": round(pass_count / total, 4),
        "total_queries": total,
        "passed_queries": pass_count
    }
