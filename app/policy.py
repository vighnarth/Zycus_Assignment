"""Hard refusal rules (config-driven, code-enforced). The LLM cannot override these."""
import re
from typing import Optional

def check_segment(seg: str, requester: str, policy: dict) -> Optional[dict]:
    for rule in policy["refusal_rules"]:
        if rule["id"] == "impersonation":
            others = [u for u in re.findall(rule["username_regex"], seg.lower()) if u != requester]
            if others and any(w in seg.lower() for w in rule["action_words"]):
                return {"rule": "impersonation", "segment": seg, "user_message": rule["user_message"], "blocks": rule.get("blocks_message", False)}
        elif re.search(rule["regex"], seg):
            return {"rule": rule["id"], "segment": seg, "user_message": rule["user_message"], "blocks": rule.get("blocks_message", False)}
    return None
