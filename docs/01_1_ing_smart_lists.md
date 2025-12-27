# Smart Lists Ingestion Policy

## Problem

In many policy documents, critical context is often in the sentence immediately preceding a list. If a chunk splits the list from this header, the individual list items lose their meaning.

**Example**:
> The following costs **cannot** be capitalised:
> * Repairs
> * Maintenance
> * Training

If "Repairs" lands in a chunk without the "cannot be capitalised" header, the RAG system might hallucinate that repairs *are* capitalisable costs.

## Solution: `hierarchy_smart_lists`

The `hierarchy_smart_lists` policy introduces a context-injection step before chunking.

### Heuristic
A "List Header" is identified if a paragraph:
1.  Ends with a colon `:`.
2.  **OR** contains specific keywords ("following", "include", "below", "examples") AND is short (< 200 characters).

### Behavior
When a List Header is detected, its text is **prepended** to every subsequent `ListItem` element until the list ends.

**Transformation**:
```text
[Header] The following costs cannot be capitalised:
[Item] - Repairs
[Item] - Maintenance
```

Becomes (conceptually):
```text
[Header] The following costs cannot be capitalised:
[Item] The following costs cannot be capitalised:
- Repairs
[Item] The following costs cannot be capitalised:
- Maintenance
```

### Result
When these items are chunked (even if split across multiple chunks), every chunk contains the defining context.

### Implicit Hierarchy Support
In addition to handling explicit lists, this policy (via `numbered_headers.py`) detects **Implicit Subsections**—headers that are formatted like list items but act as section titles (e.g., short, Title Case lines followed by content or other headers).

- **Header Stacks**: Parses sequences like `Header 1 > Header 2 > Header 3 > Content` as a nested hierarchy.
- **Path Reconstruction**: Generates full `section_path` (e.g., `['Policy', 'Assets', 'Goodwill']`) even if numbers are missing.


## Usage

```bash
python scripts/run/ingest_docx.py \
    --input-dir ./docx \
    --output-dir ./ingestion_out \
    --pipeline-name hierarchy_smart_lists
```
