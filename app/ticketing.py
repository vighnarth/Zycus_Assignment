"""Mock ticket system + a safe wrapper (idempotency key, timeout recovery, no duplicates)."""
import hashlib, json
from dataclasses import dataclass
from typing import Optional

class TicketTimeout(Exception): ...

class MockTicketSystem:
    def __init__(self, seed: list):
        self.tickets = [dict(t) for t in seed]
        self._by_key = {}
        self._next = 1043
        self._timeout_next = False

    def arm_timeout(self):                    # scenario 9: next create succeeds server-side, then times out
        self._timeout_next = True

    def open_tickets(self, user: str):
        return [t for t in self.tickets if t["user"] == user and t["status"] == "Open"]

    def find_by_key(self, key: str) -> Optional[dict]:
        return self._by_key.get(key)

    def create_ticket(self, user, category, priority, summary, idempotency_key=None) -> str:
        if idempotency_key and idempotency_key in self._by_key:       # idempotent: same key -> same ticket
            return self._by_key[idempotency_key]["number"]
        t = {"number": f"INC-{self._next}", "user": user, "category": category, "priority": priority,
             "summary": summary, "status": "Open", "created": "now"}
        self._next += 1
        self.tickets.append(t)
        if idempotency_key:
            self._by_key[idempotency_key] = t
        if self._timeout_next:
            self._timeout_next = False
            raise TicketTimeout("created but response lost")
        return t["number"]

@dataclass
class TicketResult:
    number: Optional[str]
    attempts: int
    recovered_after_timeout: bool = False

class TicketService:
    def __init__(self, system: MockTicketSystem, max_retries: int = 2):
        self.system, self.max_retries = system, max_retries

    @staticmethod
    def make_key(user, category, summary) -> str:
        return hashlib.sha256(json.dumps([user, category, summary]).encode()).hexdigest()[:16]

    def find_open_duplicate(self, user, category):
        return next((t for t in self.system.open_tickets(user) if t["category"] == category), None)

    def raise_ticket(self, user, category, priority, summary) -> TicketResult:
        key = self.make_key(user, category, summary)
        for attempt in range(1, self.max_retries + 2):
            try:
                return TicketResult(self.system.create_ticket(user, category, priority, summary, key), attempt)
            except TicketTimeout:
                existing = self.system.find_by_key(key)           # did it actually get created?
                if existing:
                    return TicketResult(existing["number"], attempt, True)
                # not created -> safe to retry with the SAME key (TODO: backoff)
        return TicketResult(None, self.max_retries + 1)           # caller -> NEEDS_HUMAN
