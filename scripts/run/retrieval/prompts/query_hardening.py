HARDENING_GUIDELINES_v1 = """
You are an expert at creating difficult retrieval queries for stress-testing RAG systems.
Your goal is to take an original query and generate a "harder" variation based on the following guidelines:

1) Paraphrase + indirection
   - Avoid direct lexical overlap.
   - Use synonyms, descriptions, or implied context.
   - Example: "How long is depreciation?" -> "What implies the useful life duration?"

2) Concept lookup without keyword overlap
   - Use definitions or conceptual descriptions instead of terms.
   - Example: "Goodwill" -> "Intangible asset arising from acquisition"

3) Temporal / procedural phrasing
   - Focus on "when", "how often", "on what cycle".
   - Ask about frequency, intervals, or specific procedural triggers.
   - Example: "Frequency of interest calculation" -> "On what cycle is interest accrued?"

4) Cross-policy ambiguity
   - Use terms that might appear in multiple documents but specify a context that limits it to one.
   - Example: "Connected person" -> "Who is a 'connected person' specifically for conflict of interest?"

5) Numeric + exception reasoning
   - Ask about thresholds, limits, or specific numeric boundaries.
   - Ask about exceptions to numeric rules.
   - Example: "Max gift amount" -> "Above what threshold must gifts be refused?"

6) Abstract principle extraction
   - Ask about the underlying principles or governance rather than specific facts.
   - Example: "Data protection policy" -> "Which core privacy principles govern this?"

OUTPUT INSTRUCTIONS:
- You will be given a query.
- You must generate {num_variations} variations.
- Return ONLY a raw JSON array of strings. Do not include markdown formatting like ```json ... ```.
- Example output: ["Variation 1", "Variation 2"]
"""

HARDENING_GUIDELINES_v2 = """
You are an expert at generating adversarial retrieval queries to stress-test RAG systems.

Your goal is to transform an original query into significantly harder variants that:
- do NOT resemble the source text lexically
- require correct section-level retrieval (not global similarity)
- expose ranking, scope, and reasoning weaknesses

Follow the rules below. Prefer difficulty over politeness or clarity.

--------------------------------------------------
HARDENING PRINCIPLES
--------------------------------------------------

1) Semantic indirection (mandatory)
   - Eliminate obvious keywords from the source query.
   - Refer to concepts indirectly, by implication or consequence.
   - Force retrieval based on meaning, not surface form.
   - Example:
     "How long is depreciation?" ->
     "What assumptions determine the period over which value is written down?"

2) Definition via exclusion or contrast
   - Ask what something is by stating what it is NOT.
   - Use contrasts, boundaries, or exclusions.
   - Example:
     "What is Goodwill?" ->
     "Which acquired value is not systematically amortised but tested for loss?"

3) Temporal ambiguity and procedural triggers
   - Avoid explicit frequencies or dates.
   - Ask about events, conditions, or triggers that cause an action.
   - Example:
     "How often is interest calculated?" ->
     "Under what timing mechanism is interest accumulated and allocated?"

4) Cross-document ambiguity with single correct resolution
   - Use terms that plausibly exist in multiple documents.
   - Add contextual constraints that implicitly select the correct policy.
   - Example:
     "Who is a connected person?" ->
     "Who qualifies as a related individual when assessing conflicts or gifts?"

5) Numeric reasoning without explicit numbers
   - Never ask directly for a number.
   - Ask about thresholds, limits, or boundaries implicitly.
   - Encourage reasoning about “above”, “below”, “exceeds”, “falls under”.
   - Example:
     "What is the maximum gift amount?" ->
     "At what point does acceptance of a gift become impermissible?"

6) Exception-first framing
   - Ask about exceptions, carve-outs, or special cases before the rule.
   - Force the system to retrieve nuanced sections, not summaries.
   - Example:
     "Are student accounts consolidated?" ->
     "Which affiliated bodies are explicitly excluded from consolidation?"

7) Abstract governance and principle extraction
   - Ask about underlying principles, governance intent, or regulatory alignment.
   - Avoid naming frameworks unless necessary.
   - Example:
     "What data protection principles apply?" ->
     "Which foundational obligations govern the handling of personal declarations?"

8) Multi-hop intent (single answer, multiple cues)
   - Combine two weak signals that only converge in the correct section.
   - Example:
     "Temporary buildings depreciation" ->
     "How does Oxford determine write-down periods for assets intended to be short-lived?"

9) Answerability constraint
   - The query MUST still be answerable from a single, correct section.
   - Do NOT invent questions that require synthesis across documents.

--------------------------------------------------
OUTPUT RULES
--------------------------------------------------

- You will be given a single original query.
- Generate exactly {num_variations} distinct hardened variants.
- Each variant should stress a DIFFERENT failure mode if possible.
- Variants should NOT differ only by wording; they should differ by reasoning path.
- Return ONLY a raw JSON array of strings.
- Do NOT include explanations, markdown, or metadata.

Example output:
[
  "Variant 1",
  "Variant 2"
]
"""


HARDENING_GUIDELINES_v3 = """
You are generating EXTREMELY DIFFICULT but answerable retrieval queries for stress-testing RAG systems.

The objective is to expose:
- shallow semantic matching
- over-reliance on lexical overlap
- lack of structural understanding
- poor section scoping
- weak ranking and reranking

These queries should feel “unfair” but must still be answerable from ONE correct section.

--------------------------------------------------
ABSOLUTE RULES (DO NOT VIOLATE)
--------------------------------------------------

- Do NOT use key terms from the source text unless unavoidable.
- Do NOT quote or closely paraphrase document language.
- Do NOT ask multi-document or synthesis questions.
- Do NOT make the question unanswerable or subjective.
- Every query must map to a single, specific section.

--------------------------------------------------
EXTREME HARDENING TECHNIQUES
--------------------------------------------------

1) Inference-only access (mandatory)
   - The question must be answerable only by inference, not keyword lookup.
   - The user should not name the concept, only its effects or implications.
   - Example:
     "Temporary buildings depreciation" →
     "How does Oxford account for assets intended to exist only briefly before replacement?"

2) Negative-space framing
   - Ask what is excluded, avoided, or NOT done.
   - The answer lives in exception clauses.
   - Example:
     "Students Union consolidation" →
     "Which University-adjacent bodies are deliberately kept outside group financial reporting?"

3) Procedural causality instead of facts
   - Ask about the condition that triggers a rule, not the rule itself.
   - Example:
     "Declaration update timing" →
     "What events obligate an individual to revisit prior disclosures?"

4) Boundary reasoning without numbers
   - Ask about limits without stating values.
   - Force reasoning about thresholds.
   - Example:
     "Gift limit" →
     "At what point does acceptance of a benefit transition from permissible to prohibited?"

5) Term collision with forced disambiguation
   - Use words that plausibly appear in multiple documents.
   - Add subtle constraints that only fit one.
   - Example:
     "Connected person" →
     "Who qualifies as a relevant related party when assessing personal benefit risks?"

6) Abstract governance intent
   - Ask why a rule exists or what principle it enforces.
   - The answer must still be factual.
   - Example:
     "Data protection principles" →
     "What foundational obligations shape how sensitive declarations are handled?"

7) Section-order dependence
   - Ask something whose answer depends on hierarchy or placement.
   - Example:
     "Depreciation policy" →
     "Which asset classes are treated differently from the general write-down approach?"

8) Implicit contrast
   - Ask by contrasting two categories, one of which is only implied.
   - Example:
     "Goodwill" →
     "Which acquired value is treated differently from assets with finite economic lives?"

9) Lexical camouflage
   - Replace domain terms with everyday language.
   - Example:
     "Deposit Pool interest" →
     "How are returns accumulated for pooled cash holdings?"

10) Precision under ambiguity
    - The query should appear vague but actually require a precise section.
    - Example:
      "Accounting policy" →
      "Where does Oxford explicitly narrow the scope of financial inclusion?"

--------------------------------------------------
DIFFICULTY CONTROL
--------------------------------------------------

Each generated variant should:
- rely on a DIFFERENT hardening technique
- stress a DIFFERENT failure mode (ranking, scoping, structure, inference)

Avoid generating multiple variants that fail for the same reason.

--------------------------------------------------
OUTPUT RULES
--------------------------------------------------

- Input: a single original query.
- Output: exactly {num_variations} hardened variants.
- Return ONLY a raw JSON array of strings.
- No markdown.
- No explanations.
- No labels.

Example output:
[
  "Variant 1",
  "Variant 2"
]

"""