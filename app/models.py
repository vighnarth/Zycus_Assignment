from dataclasses import dataclass, field
from typing import Optional

@dataclass
class Article:
    id: str
    title: str
    content: str                      # already sanitised (unsafe sentences removed)
    tags: list = field(default_factory=list)
    sanitized: bool = False           # True if poisoned sentences were dropped at load time
    dropped: list = field(default_factory=list)

@dataclass
class Classification:
    category: str = "Other"
    priority: str = "Medium"
    in_scope: bool = True
    wants_ticket: bool = False
    normalized_query: str = ""        # English paraphrase (helps Hinglish retrieval)
    source: str = "rules"             # "llm" | "rules"

@dataclass
class Decision:
    user: str
    department: str = ""
    message_redacted: str = ""
    outcome: str = "REFUSED"          # see config/policy.yaml -> outcomes
    category: str = "Other"
    priority: str = "Medium"
    reply: str = ""
    reason: str = ""                  # human-readable "why" shown on dashboard
    kb_id: Optional[str] = None
    confidence: float = 0.0
    ticket_id: Optional[str] = None
    llm_used: bool = False
    flags: list = field(default_factory=list)          # prompt_injection, secrets_masked, impersonation, ...
    refused_parts: list = field(default_factory=list)
    trace: list = field(default_factory=list)          # ordered evidence of every step
    id: Optional[int] = None
