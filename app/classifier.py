"""LLM classifies (structured JSON, validated). Rules classifier is the safe fallback."""
import json, re
from .models import Classification
from .llm import LLMClient, LLMUnavailable
from .prompts import classifier_system

class Classifier:
    def __init__(self, categories_cfg: dict, policy: dict, llm: LLMClient):
        self.cfg = {c["name"]: c for c in categories_cfg["categories"]}
        self.policy, self.llm = policy, llm

    def classify(self, text: str) -> Classification:
        try:
            raw = self.llm.chat(classifier_system(list(self.cfg)), f"<user_message>\n{text}\n</user_message>", json_mode=True)
            return self._validate(json.loads(raw), text)
        except (LLMUnavailable, ValueError, KeyError, TypeError):
            return self._rules(text)

    def _validate(self, d: dict, text: str) -> Classification:
        cat = d.get("category") if d.get("category") in self.cfg else "Other"       # enum check
        pr = d.get("priority") if d.get("priority") in self.policy["priority"]["order"] else "Medium"
        return Classification(cat, pr, bool(d.get("in_scope", True)), bool(d.get("wants_ticket", False)),
                              str(d.get("normalized_query") or text)[:300], "llm")

    def _rules(self, text: str) -> Classification:
        t = text.lower()
        scores = {n: sum(k in t for k in c["keywords"]) for n, c in self.cfg.items()}
        best = max(scores, key=scores.get)
        cat = best if scores[best] > 0 else "Other"
        wants = bool(re.search(r"\b(raise|open|create|log|file)\b.{0,30}\bticket\b", t))
        return Classification(cat, self.cfg[cat]["default_priority"], cat != "Other", wants, text, "rules")
