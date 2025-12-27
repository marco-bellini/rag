# Word Document Ingestion & Header Extraction

This document outlines how the ingestion pipeline processes DOCX files to extract structure, hierarchy, and `section_path` metadata.

## Overview

The core logic resides in `docx_extraction/numbered_headers.py`. The goal is to transform a flat list of `unstructured` elements (Text, Title, ListItem) into a hierarchy of sections, allowing for semantic chunking and retrieval key generation.

## Process Flow

### 1. Element Partitioning
We rely on `unstructured.partition.docx.partition_docx` to read the raw .docx file. This gives us a stream of elements where:
- Word "Headings" usually become `Title` elements.
- Regular text becomes `NarrativeText` or `Text`.
- Lists become `ListItem` elements.

### 2. Header Promotion (Heuristics)
Sometimes headers are malformed in the source document (e.g., using a list bullet instead of a Heading style). We apply a heuristic pass to promote `ListItem` elements to `Title` if they meet certain criteria:
- **Length**: Short text (< 60 chars).
- **Format**:
  - Explicit numbering (e.g., "1.", "A.").
  - No trailing period AND Title Case capitalization.

### 3. Hierarchy & Section Path Extraction
We iterate through the elements to build a `section_path` for every element (e.g., `["1. Overview", "1.1 Background"]`).

This is done using a stack-based approach:
- **Numbered Headers**: If a `Title` starts with numbering like `1.`, `1.2`, `1.2.3`, we calculate depth by counting the dots.
  - `1.` -> Depth 1
  - `1.1.` -> Depth 2
- **Unnumbered Headers**: If a `Title` has no numbering (e.g., "Introduction"), it is treated as a **Depth 1 (Top Level)** header.
- **Stack Management**: When a new header is encountered:
  - We pop deeper or equal-level headers from the stack.
  - We push the new header onto the stack.
  - The current state of the stack defines the `section_path` for all subsequent content until the next header.

### 4. List Preservation & Chunking
- **List Preservation**: We optionally merge consecutive `ListItem` elements into a single block to prevent semantic fragmentation of lists. If bullets are missing from the text, we re-inject them.
- **Chunking**: Finally, we use `chunk_by_title`. This respects the boundaries we've established. The `section_path` metadata is propagated from the original elements to the final chunks, ensuring every chunk knows which document section it belongs to.
