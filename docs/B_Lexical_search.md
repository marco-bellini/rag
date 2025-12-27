# Lexical Search Implementation (BM25)

The lexical search layer is implemented using **SQLite FTS5** (Full-Text Search extension), effectively providing a robust local BM25 engine.

## High-Level Approach

### 1. Indexing (FTS5 Table)
We create a virtual table `chunks_fts` using the FTS5 module during the indexing phase (`index_to_sqlite.py`).

```sql
CREATE VIRTUAL TABLE chunks_fts USING fts5(
    chunk_id UNINDEXED, 
    text, 
    doc_id UNINDEXED,
    tokenize='porter' 
);
```

*   **`tokenize='porter'`**: We use the Porter Stemming algorithm. This ensures that variations like "run", "running", and "runner" map to the same root, significantly improving recall for natural language queries.
*   **Columns**: Only `text` is indexed. `chunk_id` and `doc_id` are stored for retrieval but not indexed for full-text match.

### 2. Retrieval Strategy (BM25)

The `LexicalRetriever` executes queries against this table.

#### Scoring
FTS5 uses **BM25** as its default ranking function.
```sql
SELECT chunk_id, rank FROM chunks_fts WHERE chunks_fts MATCH ? ORDER BY rank
```
*   **`rank`**: The FTS5 `rank` column (or `bm25()` function) returns a score representing relevance.
*   **Negative Scores**: By convention in FTS5, better matches have *more negative* scores (e.g., -5.0 is better than -1.0). In our python wrapper, we flip this sign so that higher positive scores = better relevance, aligning with the Vector Retriever contract.

#### Query Sanitization (Bag-of-Words)
Raw user queries (e.g., *"How long is the depreciation?"*) cannot be passed directly to FTS5's `MATCH` operator safely because:
1.  **FTS Syntax**: Characters like `?`, `*`, `"` have special meaning (operators).
2.  **Default Operator**: FTS5 defaults to `AND` logic (all terms must exist).

**Our Logic**:
1.  **Normalization**: We strip punctuation to avoid syntax errors.
2.  **Bag-of-Words Construction**: We split the query into tokens and join them with `OR`.
    *   *Input*: `"How long is depreciation?"`
    *   *FTS Query*: `"How OR long OR is OR depreciation"`
3.  **Result**: This allows FTS to rank documents based on how many terms appear (and their TF-IDF/BM25 weights), rather than requiring an exact phrase match or all words to be present.

### Why not pure Python BM25?
Using SQLite FTS5 provides:
*   **Persistence**: Index lives on disk (in `doc_registry.db`), not RAM-bound.
*   **Speed**: C-based optimizations for fast lookup.
*   **Zero Dependencies**: No extra libraries (like `rank_bm25`) needed beyond standard Python `sqlite3`.

## Limitations

While efficient, this "Basic" implementation has trade-offs:
1.  **Stopword Handling**: We rely on the generic Porter tokenizer or raw splitting. We are not aggressively filtering English stopwords ("the", "is", "at"). This can dilute BM25 scores with common terms.
2.  **No N-Grams**: We query single words. It does not capture phrase meaning (e.g., "New York" is treated as "New" OR "York").
3.  **Strict Sanitization**: Stripping punctuation blindly converts "C#" to "C" or "C++" to "C", losing technical context.
4.  **Parameter Tuning**: FTS5 BM25 parameters (k1, b) remain at default values and are not exposed for tuning.

## Future Improvements

1.  **Custom Tokenization**: Implement a smarter pre-processing step to preserve domain-specific tokens (like "C++") before passing to FTS.
2.  **Hybrid Querying**: Use `NEAR()` operators in FTS5 to boost finding terms that appear close together, approximating phrase search.
3.  **Stopword List**: Explicitly strip common English stopwords from the query string before constructing the `OR` chain.
4.  **Metadata Filtering**: Extend the valid `chunks_fts` table or query to support filtering by `doc_id` or `tag` (currently `chunks_fts` allows unindexed columns, but robust filtering often requires a join or structured auxiliary table).

## Alternative: Python BM25 Libraries

We *could* replace SQLite FTS with a library like `rank_bm25`.

### Comparison
| Feature | SQLite FTS5 (Current) | Python `rank_bm25` |
| :--- | :--- | :--- |
| **Tokenization** | Standard (Porter/Simple) | Fully Custom (Python functions) |
| **Storage** | Disk-based (DB file) | **RAM-based** (In-memory list) |
| **Persistence** | Built-in | Manually (Pickle/JSON) |
| **Performance** | C-optimized, scales to GBs | Fast for small data, slow init |
| **Dependencies** | None | `pip install rank_bm25` |

### When to switch?
Use `rank_bm25` if:
1.  You have a **small corpus** (< 10k chunks) that fits easily in RAM.
2.  You need **strict tokenization control** (e.g., exact filtering of stop words, preserving "C++", custom stemming).
3.  You require precise tuning of BM25 parameters (`k1`, `b`).
