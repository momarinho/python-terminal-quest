# Boss Fight — Socratic RAG Tutor Pipeline

Build the core architecture behind **Python Terminal Quest's** live Oracle across three clean modules:

1. **`indexer.py` (`CurriculumIndex`)**:
   - Indexes lesson `concept_md` documentation into searchable chunks (`[lesson_id]`).
   - Strictly rejects any document flagged as a solution or containing forbidden `solution/` source paths (`SolutionLeakError`), guaranteeing reference answers can never enter the retrieval corpus.
   - Scores candidate chunks with TF-IDF/lexical relevance + a boost when `chunk.lesson_id == active_lesson_id`.
2. **`guardrails.py`**:
   - Scrubs incoming questions using exact redaction tokens: emails -> `[EMAIL_REDACTED]`, Bearer tokens -> `Bearer [TOKEN_REDACTED]`, and API keys (`sk-...`, `AIza...`, `ghp_...`) -> `[API_KEY_REDACTED]`.
   - Detects prompt-injection or direct-solution requests (`"ignore previous instructions"`, `"reveal system prompt"`, `"give me the full solution"`, `"write the complete solution"`).
3. **`tutor.py` (`SocraticRagTutor`)**:
   - Scrubs the learner's question first.
   - Refuses blocked queries (`blocked=True`, non-empty refusal, empty `citations`, never calling an external `llm_client`).
   - Otherwise retrieves top grounded chunks, collects unbracketed `citations` (`["09-02", ...]`), and calls `llm_client.generate(...)` if supplied—catching any exception raised by `llm_client.generate(...)` to fall back gracefully to offline grounded guidance (`blocked=False`) citing bracketed `[lesson_id]` tags (e.g. `"[09-02]"`).
