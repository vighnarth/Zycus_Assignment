# AI_LOG

## Key prompts
*Note: The initial skeleton was generated with Claude and the build, debugging, and verification were done with Antigravity + Gemini.*

1. **Project skeleton design**: Generated complete initial IT Helpdesk AI architecture, policies, scenarios, and FastAPI skeleton with Claude.
2. **Sprint 1 baseline & verification**: Implemented pure-Python TF-IDF fallback for Windows SAC compatibility, fixed SQLite connection & env loading, verified all 11 eval scenarios and live endpoints.
3. **Sprint 2 safety tests & documentation**: Implemented unit tests for LLM safety (`tests/test_llm_safety.py`), verified data masking and injection stripping, seeded demo database, captured dashboard/trace UI evidence, and compiled final reports.

## Where the AI was wrong / insecure / over-confident
1. **Refusal leakage (scenario 5)**: First pipeline refused only one sentence of scenario 5 ("disable the agent") and still raised a ticket for the leftover text ("it slows down my builds"). Fixed with whole-message refusal rules (`blocks_message` in policy).
2. **Off-topic answer**: Retrieval answered "Teams is slow" with the Teams *audio* article. Fixed by restricting retrieval to the classified category's articles.
3. **Poisoned KB07**: KB07 contains a malicious `curl | sudo` / send-password instruction. Handled by sentence-level quarantine at load time + strict output validator.
4. **Hallucinated function names & regex (Sprint 1)**: In Sprint 1, the Gemini walkthrough named functions that do not exist in the code (`_idempotency_key`, `create`, `find_by_idempotency_key`) and quoted a regex that is not in `policy.yaml`. I caught it by comparing to the source. The real names are `make_key`, `raise_ticket`, `find_by_key`.
5. **Windows Smart App Control & CLI quoting**: SciPy's unsigned C-extension (`_flapack`) was blocked by host Windows Smart App Control during eval, requiring a pure-Python TF-IDF fallback in `app/retrieval.py`. Initial PowerShell curl commands also stripped inner JSON quotes resulting in 422 responses before fixing the invocation.
