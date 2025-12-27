
import argparse
import json
import logging
import os
import copy
from pathlib import Path
from typing import List, Dict, Any
from openai import OpenAI
from prompts.query_hardening import (
    HARDENING_GUIDELINES_v1,
    HARDENING_GUIDELINES_v2,
    HARDENING_GUIDELINES_v3
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


def parse_args():
    parser = argparse.ArgumentParser(description="Extend retrieval query set with LLM-generated variations.")
    parser.add_argument(
        "--input-file", "-i",
        required=True,
        type=Path,
        help="Path to the input JSON file containing queries."
    )
    parser.add_argument(
        "--output-file", "-o",
        required=True,
        type=Path,
        help="Path to save the extended query set JSON."
    )
    parser.add_argument(
        "--model",
        default="gpt-4o",
        help="OpenAI model to use (default: gpt-4o)."
    )
    parser.add_argument(
        "--only-new",
        action="store_true",
        help="If set, the output will contain ONLY the generated variations, excluding original queries."
    )
    parser.add_argument(
        "--hardening-level",
        type=int,
        choices=[1, 2, 3],
        default=1,
        help="Hardening level (1-3) defining the complexity and style of variations."
    )
    parser.add_argument(
        "--num-variations",
        type=int,
        default=2,
        help="Number of variations to generate for each query."
    )
    return parser.parse_args()

GUIDELINES_MAP = {
    1: HARDENING_GUIDELINES_v1,
    2: HARDENING_GUIDELINES_v2,
    3: HARDENING_GUIDELINES_v3
}

def generate_variations(client: OpenAI, query: str, model: str, num_variations: int, hardening_level: int = 1) -> List[str]:
    """Generates variations for a single query using OpenAI."""
    prompt = f"Original Query: \"{query}\"\n\nGenerate {num_variations} harder variations complying with the guidelines."
    
    guidelines = GUIDELINES_MAP.get(hardening_level, HARDENING_GUIDELINES_v1)
    
    try:
        response = client.chat.completions.create(
            model=model,
                messages=[
                {"role": "system", "content": guidelines.format(num_variations=num_variations)},
                {"role": "user", "content": prompt}
            ],
            temperature=0.7,
        )
        content = response.choices[0].message.content.strip()
        
        # Strip markdown code blocks if present
        if content.startswith("```json"):
            content = content[7:]
        if content.startswith("```"):
            content = content[3:]
        if content.endswith("```"):
            content = content[:-3]
        
        try:
            variations = json.loads(content)
            if isinstance(variations, list):
                return [v for v in variations if isinstance(v, str)][:num_variations]
            else:
                logger.warning(f"Unexpected JSON format: {content}")
                return []
        except json.JSONDecodeError:
            logger.warning(f"Failed to parse JSON response: {content}")
            return []
            
    except Exception as e:
        logger.error(f"Error generating variations for query '{query}': {e}")
        return []

def main():
    args = parse_args()
    
    if not args.input_file.exists():
        logger.error(f"Input file not found: {args.input_file}")
        return

    # Check for API Key
    if not os.environ.get("OPENAI_API_KEY"):
        logger.error("OPENAI_API_KEY environment variable not set.")
        return

    client = OpenAI() # Uses env var automatically

    logger.info(f"Loading queries from {args.input_file}")
    with open(args.input_file, "r") as f:
        original_data = json.load(f)

    max_existing_id = 0
    # Simple heuristic to handle integer ids or string ids like "q1"
    # We will append _hard_X to the original ID
    
    extended_data = []
    
    total = len(original_data)
    logger.info(f"Processing {total} queries with model {args.model}...")

    for idx, item in enumerate(original_data):
        original_query = item.get("query")
        original_id = item.get("id")
        
        if not original_query:
            logger.warning(f"Skipping item without query: {item}")
            continue

        # Add original item first unless requested otherwise
        if not args.only_new:
            extended_data.append(item)
        
        logger.info(f"[{idx+1}/{total}] Generating {args.num_variations} variations for: {original_id}")
        
        variations = generate_variations(client, original_query, args.model, args.num_variations, args.hardening_level)
        
        for v_idx, variation in enumerate(variations):
            new_item = copy.deepcopy(item)
            new_item["id"] = f"{original_id}_hard_{v_idx+1}"
            new_item["query"] = variation
            # We assume 'expected' and 'scope' remain valid for the harder query
            extended_data.append(new_item)

    logger.info(f"Writing {len(extended_data)} total queries to {args.output_file}")
    
    # Ensure parent dir exists
    args.output_file.parent.mkdir(parents=True, exist_ok=True)
    
    with open(args.output_file, "w") as f:
        json.dump(extended_data, f, indent=4)
        
    logger.info("Done.")

if __name__ == "__main__":
    main()
