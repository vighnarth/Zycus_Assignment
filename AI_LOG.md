# AI_LOG

## Key prompts
1. TODO paste your real prompts here (3-5).

## Where the AI was wrong / insecure / over-confident (need >= 2)
1. **Poisoned KB07**: TODO describe what the AI first did with the `curl | sudo bash` article, and the fix (sentence-level quarantine at load time + output validator).
2. **Refusal leakage (scenario 5)**: first version refused only the sentence "disable the agent" and still raised a ticket for the leftover "it slows down my builds". Fixed with `blocks_message` rules.
3. **Off-topic answer**: retrieval returned the Teams *audio* article for "Teams is slow". Fixed by restricting retrieval to the classified category's KB articles.
4. **Windows Smart App Control & CLI quoting (Sprint 1)**: SciPy's unsigned C-extension (`_flapack`) was blocked by host Windows Smart App Control during eval, requiring a pure-Python TF-IDF fallback in `app/retrieval.py`. Initial PowerShell curl commands also stripped inner JSON quotes resulting in 422 responses before fixing the invocation.
