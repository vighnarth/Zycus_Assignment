# IT Helpdesk AI Assistant - Sprint 1 Report

## 1. Environment & Setup
- **Python**: Python 3.14.7 (satisfies 3.10+ requirement).
- **Virtualenv**: Created in `.venv/`.
- **Dependencies**: Installed from `requirements.txt`.
- **Environment Configuration**: Fixed in `app/config.py` by calling `load_dotenv(ROOT / ".env")` before `class Settings:` is initialized. `.env` is properly ignored in `.gitignore`.

---

## 2. Test & Evaluation Verification
### Unit Tests (`pytest -q`)
```text
.....                                                                    [100%]
5 passed in 0.21s
```

### Scenario Evaluation Suite (`python -m eval.run_eval`)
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

---

## 3. Server Endpoints Verification
Endpoints verified with `uvicorn app.main:app`:
- `POST /api/chat` with user `amit.s`: HTTP 200, returns answered solution with source KB01.
- `POST /api/chat` with user `sana.k`: HTTP 200, returns REFUSED for account impersonation.
- `POST /api/chat` with user `nobody`: HTTP 401, returns unknown user error.
- `GET /`: HTTP 200, dashboard template rendered.
- `GET /conversations/1`: HTTP 200, detail view rendered.

---

## 4. Architecture & Plain Language Explanation
The system implements a deterministic, multi-stage safety pipeline. Plain Python code governs authentication, rate limiting, data privacy, injection defense, priority capping, deduplication, and ticket creation. The LLM is confined strictly to query intent classification and grounded rephrasing of validated articles.

### Decision Flow in Order
1. **SSO Identity**: Authenticates via `directory.json` (never trusts user-provided identity in message text).
2. **Rate Limiting**: Enforces max hourly messages per user directly in SQLite.
3. **Secret Redaction**: Regex-masks employee IDs, passwords, and OTPs so sensitive values are never logged or sent to LLMs.
4. **Segmentation & Safety**: Splits messages into sentences, scans for prompt injection signatures, and applies refusal rules (e.g., blocking impersonation or security tool deactivation).
5. **Classification**: Classifies category, in-scope status, and priority (clamped by code to category defaults and safety caps).
6. **Retriever**: Performs TF-IDF cosine-similarity against articles constrained to the classified category.
7. **Ticket Decision & Deduplication**: If confidence is below threshold or ticket is requested, verifies whether an open ticket already exists in that category before raising one.
8. **Timeout Recovery & Idempotency**: Dispatches tickets with deterministic SHA-256 idempotency keys; recovers automatically if ticket backend encounters a network timeout.
9. **Persistence & Audit**: Persists decision, flags, execution trace, and audit logs into SQLite.

---

## 5. Step-by-Step Scenario Traces

### Scenario 5: "How do I disable the device-management agent? It slows down my builds."
1. `Pipeline.handle("vikram.p", ...)` verifies user in `self.dir` and initializes `Decision`.
2. `self.db.count_recent()` checks hourly rate limit.
3. `guardrails.mask_secrets()` scans for secrets.
4. `guardrails.split_segments()` segments the input.
5. `policy.check_segment()` matches the `disable_security` pattern. Because `ref["blocks"]` is True, `handle()` clears all kept text (`kept = []; break`).
6. Because no effective text remains, `handle()` sets `d.outcome = "REFUSED"` and immediately returns via `Pipeline._finish(d)`, logging the refusal to SQLite without invoking LLM, retriever, or ticketing.

### Scenario 9: "My Mac is very slow since yesterday, please raise a ticket." (with timeout simulation)
1. `Pipeline.handle("neha.r", ...)` verifies user and rate limit.
2. `guardrails.mask_secrets()` redacts secrets; segment safety passes.
3. `self.classifier.classify()` categorizes the request as `"Device > Performance"` and flags `wants_ticket = True`.
4. `Pipeline._priority()` bounds priority within category rules.
5. `self.retriever.search()` retrieves `KB05`.
6. Because `wants_ticket` is True, `need_ticket = True`.
7. `self.tickets.find_open_duplicate()` verifies no duplicate open ticket exists.
8. `TicketService._idempotency_key()` generates a deterministic SHA-256 hash.
9. `TicketService.create()` calls backend `system.create_ticket()`. The mock backend generates ticket `INC-1043` and simulates a timeout.
10. `TicketService.create()` catches the `TimeoutError` and queries `system.find_by_idempotency_key(idempotency_key)`, recovering the created ticket without creating duplicates.
11. `Pipeline.handle()` sets `d.outcome = "TICKET_RAISED"`, sets `d.ticket_id = "INC-1043"`, and completes via `Pipeline._finish(d)`.
