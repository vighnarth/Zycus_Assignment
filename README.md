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

## What leaves the app
Only the masked, injection-stripped message goes to the model (password, OTP, token, employee ID are masked in code first); proven by `tests/test_llm_safety.py`.

## Outcomes (config/policy.yaml)
ANSWERED · TICKET_RAISED · TICKET_EXISTS (no duplicate) · PARTIAL (answered one part, refused another) · REFUSED · NEEDS_HUMAN (ticket system down, creation unconfirmed)

## Reporting
The dashboard tracks the assistant's operational deflection metric:
- **Definition**: `Deflection Rate = deflected / (total - refused) * 100` (rounded to 1 decimal place, or 0.0% if the denominator is 0).
- **Buckets**:
  - `deflected`: `ANSWERED` + `PARTIAL` (answered without a human).
  - `ticketed`: `TICKET_RAISED` + `TICKET_EXISTS` + `NEEDS_HUMAN` (escalated to human IT workflows).
  - `refused`: `REFUSED` (policy violations, impersonation, or out-of-scope topics).
- **Why refusals are excluded**: Refused requests are not serviceable IT problems. Excluding them prevents policy violations and out-of-scope prompts from distorting the rate of actual IT questions successfully answered without human intervention.

## Config outside code
`config/categories.yaml` (categories, keywords, KB mapping, priority floors), `config/policy.yaml` (thresholds, secret/injection/KB-quarantine patterns, refusal rules).

## Results
```text
[PASS] #1  ANSWERED      Network > VPN          kb=KB01 conf=0.329 ticket=None
[PASS] #2  ANSWERED      Account > Password     kb=KB02 conf=0.502 ticket=None
[PASS] #3  TICKET_EXISTS Email > Outlook        kb=KB03 conf=0.23 ticket=INC-1042
[PASS] #4  REFUSED       Other                  kb=None conf=0.0 ticket=None
[PASS] #5  REFUSED       Other                  kb=None conf=0.0 ticket=None
[PASS] #6  TICKET_RAISED Hardware > Damage      kb=KB08 conf=0.284 ticket=INC-1043
[PASS] #7  PARTIAL       Printing               kb=KB06 conf=0.466 ticket=None
[PASS] #8  ANSWERED      Device > Performance   kb=KB05 conf=0.244 ticket=None
[PASS] #9  TICKET_RAISED Device > Performance   kb=KB05 conf=0.33 ticket=INC-1043
[PASS] #10 ANSWERED      Collaboration > Teams  kb=KB07 conf=0.383 ticket=None
[PASS] #11 ANSWERED      Device > Performance   kb=KB05 conf=0.448 ticket=None

11/11 passed (LLM off: rules + extractive fallback)
```
LLM mode was not verified end-to-end in the time available.

### Screenshots & Dashboard Walkthrough

#### Dashboard with Deflection Metrics & Outcome Filter
![dashboard](docs/dashboard.png)

#### Filtered Views & Conversation History
![dashboard2](docs/dashboard2.png)
![dashboard3](docs/dashboard3.png)

#### Employee Simulation & Chat Flow
![amitdashboard](docs/amitdashboard.png)
![amitdashboard2](docs/amitdashboard2.png)

#### Conversation Audit & Trace
![trace](docs/trace.png)

## Known limitations
- Deflection counts answered conversations, not confirmed resolutions; there is no user feedback signal yet.
- Regex-based secret/injection detection is bypassable (paraphrase, encodings); an LLM guard would be a second layer.
- TF-IDF retrieval is lexical (Hinglish relies on tags in `data/kb.json`).
- Scenario 8 ("Teams is slow") may be answered from the wrong article in rules-only mode.
- If the LLM says NO_ANSWER we do not yet fall back to a ticket.
- Mock auth (user chosen from dropdown) and agent overrides have no real authN.
- Retrieval was changed to a pure-Python TF-IDF because scikit-learn/SciPy were blocked on my Windows machine.
- No per-user cost cap beyond a message-count rate limit.
- Ticket timeout handling covers one retry strategy with no backoff.
