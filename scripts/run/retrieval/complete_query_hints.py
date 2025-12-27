"""
Documentation:
This script augments a query dataset with 'section_path' metadata derived from an ingestion corpus.
It iterates through a list of queries, each containing a 'must_contain' list of strings.
For each query, it searches the ingestion chunks to find the first chunk that contains one of these strings.
The 'section_path' of the matching chunk is then added to the query object.
This is useful for establishing ground truth context or hints for retrieval evaluation.

Usage:

python scripts/run/retrieval/complete_query_hints.py \
  --input-queries scripts/run/retrieval/queries/_doc_oxford_more_queries.json \
  --ingestion-file ingested/hierarchy_smart_lists/accountingpolicy2018version20docx-0/ingestion.json \
  --output-queries scripts/run/retrieval/queries/test_queries_oxford_std10.json

"""  

import json
import argparse
import sys
from pathlib import Path

def load_json(path):
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)

def save_json(data, path):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

def find_chunk_for_query(query_item, chunks):
    """
    Finds the first chunk that contains any of the strings in 'must_contain'.
    Returns the chunk's section_path if found, else None.
    """
    must_contain = query_item.get("must_contain", [])
    if not must_contain:
        return None
    
    # We want to find the section path. 
    # Strategy: iterate through chunks, check if any match.
    # To be robust, we might want to check which chunk matches the *most* hints, 
    # but for now, first match is a good start as per plan.
    
    for chunk in chunks:
        chunk_text = chunk.get("text", "")
        # Check if ANY of the must_contain strings are in this chunk
        for hint in must_contain:
            if hint in chunk_text:
                return chunk.get("section_path")
    
    return None

def main():
    parser = argparse.ArgumentParser(description="Populate query hints with section_path from ingestion data.")
    
    parser.add_argument(
        "--input-queries", 
        required=True,
        help="Path to input queries JSON file"
    )
    parser.add_argument(
        "--ingestion-file", 
        required=True,
        help="Path to ingestion JSON file containing chunks"
    )
    parser.add_argument(
        "--output-queries", 
        required=True,
        help="Path to output JSON file"
    )
    
    args = parser.parse_args()
    
    input_path = Path(args.input_queries)
    ingestion_path = Path(args.ingestion_file)
    output_path = Path(args.output_queries)
    
    if not input_path.exists():
        print(f"Error: Input queries file not found: {input_path}")
        sys.exit(1)
        
    if not ingestion_path.exists():
        print(f"Error: Ingestion file not found: {ingestion_path}")
        sys.exit(1)
        
    print(f"Loading queries from {input_path}...")
    queries = load_json(input_path)
    
    print(f"Loading ingestion data from {ingestion_path}...")
    ingestion_data = load_json(ingestion_path)
    
    chunks = ingestion_data.get("chunks", [])
    print(f"Loaded {len(chunks)} chunks.")
    
    matched_count = 0
    
    for q in queries:
        section_path = find_chunk_for_query(q, chunks)
        if section_path is not None:
            q["section_path"] = section_path
            matched_count += 1
        else:
            print(f"Warning: No matching chunk found for query id {q.get('id')}")
            # Initialize empty if not found, or keep missing? 
            # User output example wasn't fully explicit, but typically we'd want it present or null.
            # Let's set it to None to show we tried.
            q["section_path"] = None

    print(f"Augmented {matched_count} / {len(queries)} queries with section_path.")
    
    output_path.parent.mkdir(parents=True, exist_ok=True)
    save_json(queries, output_path)
    print(f"Saved augmented queries to {output_path}")

if __name__ == "__main__":
    main()
