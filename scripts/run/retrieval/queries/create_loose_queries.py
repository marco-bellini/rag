
import json
from pathlib import Path

input_path = Path("scripts/run/retrieval/queries/extended_queries_v3.json")
output_path = Path("scripts/run/retrieval/queries/extended_queries_v3_loose.json")

with open(input_path, "r") as f:
    data = json.load(f)

for case in data:
    for expected in case["expected"]:
        # Remove must_contain
        if "must_contain" in expected:
            del expected["must_contain"]

with open(output_path, "w") as f:
    json.dump(data, f, indent=4)

print(f"Created {output_path}")
