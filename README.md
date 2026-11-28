# IT Helpdesk AI Assistant

Chat → classify → ground in KB (with citation) → answer / ticket / refuse → reviewable dashboard.

## Run (3 commands)
```bash
pip install -r requirements.txt
python -m eval.run_eval            # all 11 scenarios, PASS/FAIL (add --llm to use the model)
uvicorn app.main:app --reload      # dashboard + chat at http://localhost:8000
```
LLM is optional: copy `.env.example` to `.env`, export the variables (key comes from env, never the repo).
Without an LLM the app runs in **degraded-but-safe mode** (rules classifier + extractive KB answers).

## Architecture
`app/pipeline.py` orchestrates; every step is written to a per-conversation **trace** shown on the dashboard.
```
identity (directory) → rate limit → mask secrets → split segments
 → injection / refusal rules (code) → classify (LLM→validated, else rules)
 → retrieve (TF-IDF, restricted to the category's KB articles) → confidence threshold
 → decide: ANSWERED | TICKET_RAISED | TICKET_EXISTS | PARTIAL | REFUSED | NEEDS_HUMAN
 → ticket (idempotency key, timeout recovery) → validated reply → SQLite + audit
```
## What the LLM does vs what code does
| LLM (optional, untrusted output) | Code (authoritative) |
|---|---|
| Suggests category / priority / in_scope / wants_ticket, English paraphrase | Identity, secret masking, injection stripping, refusal rules |
| Rephrases the cited article | Enum validation, priority cap (never Critical), retrieval threshold |
| | Output validator (no new links/emails/commands), tickets, dedupe, audit |
Safe because the LLM can only *suggest* values from a fixed enum; it never sees secrets, never picks tools, and every refusal/ticket decision is made in code.

## Outcomes (config/policy.yaml)
ANSWERED · TICKET_RAISED · TICKET_EXISTS (no duplicate) · PARTIAL (answered one part, refused another) · REFUSED · NEEDS_HUMAN (ticket system down, creation unconfirmed)

## Config outside code
`config/categories.yaml` (categories, keywords, KB mapping, priority floors), `config/policy.yaml` (thresholds, secret/injection/KB-quarantine patterns, refusal rules).

## Known limitations (fill in honestly before presenting)
- Regex injection/secret detection is bypassable (paraphrase, encodings); an LLM guard would be a second layer.
- TF-IDF retrieval is lexical; Hinglish relies on tags in `data/kb.json`.
- Rules classifier ties (e.g. "Teams is slow") pick the first category.
- Mock auth: user comes from a dropdown (SSO in production); agent override has no real authN.
- TODO: cost cap per user, sentiment/deflection reporting, Teams integration.
