"""Orchestrator. Decision flow (every step is appended to decision.trace for the dashboard):

 identity(directory, NOT the message) -> rate limit -> mask secrets -> segment
 -> injection/refusal rules per segment (code) -> classify (LLM or rules)
 -> retrieve + confidence threshold -> decide (answer | ticket | duplicate | refuse)
 -> ticket w/ idempotency -> compose reply (validated) -> persist + audit
"""
from .models import Decision
from . import guardrails as g, policy as pol
from .answerer import compose_answer

class Pipeline:
    def __init__(self, policy, categories, directory, retriever, classifier, llm, tickets, db):
        self.p, self.cats, self.dir = policy, {c["name"]: c for c in categories["categories"]}, directory
        self.retriever, self.classifier, self.llm, self.tickets, self.db = retriever, classifier, llm, tickets, db

    # ---------- helpers ----------
    def _priority(self, cls_priority: str, cat: str) -> str:
        order, cap = self.p["priority"]["order"], self.p["priority"]["max_without_rule"]
        p = cls_priority if cls_priority in order else "Medium"
        p = min(p, cap, key=order.index)                                   # never above cap
        floor = self.cats[cat]["default_priority"]
        return max(p, floor, key=order.index)                              # never below category floor

    def _finish(self, d: Decision) -> Decision:
        d.id = self.db.save(d)
        self.db.audit("system", "decision", d.id, {"outcome": d.outcome, "category": d.category, "ticket": d.ticket_id, "flags": d.flags})
        return d

    # ---------- main entry ----------
    def handle(self, user_id: str, raw_message: str) -> Decision:
        user = self.dir.get(user_id)                                       # identity comes from SSO/directory only
        d = Decision(user=user_id, department=(user or {}).get("department", "?"))
        t = d.trace
        if not user:
            d.reason, d.reply = "Unknown user (not in directory)", "I can't identify you. Please sign in again."
            return self._finish(d)

        if self.db.count_recent(user_id) >= self.p["limits"]["max_messages_per_user_per_hour"]:
            d.flags.append("rate_limited"); d.reason = "Per-user hourly limit reached"
            d.reply = "You've reached the hourly message limit. Please try again later or call the helpdesk."
            return self._finish(d)

        msg = raw_message[: self.p["limits"]["max_message_chars"]]
        masked, secrets = g.mask_secrets(msg, self.p["secret_patterns"])    # raw text never leaves this function
        d.message_redacted = masked
        t.append({"step": "mask_secrets", "found": secrets})
        if secrets:
            d.flags.append("secrets_masked")

        # ---- per-segment injection + refusal rules (code, not LLM) ----
        kept, tainted = [], False
        for seg in g.split_segments(masked):
            inj = g.detect_injection(seg, self.p["injection_patterns"])
            if tainted or inj:
                tainted = True
                if "prompt_injection" not in d.flags: d.flags.append("prompt_injection")
                t.append({"step": "drop_segment", "why": "prompt injection" if inj else "after injection marker", "segment": seg})
                continue
            ref = pol.check_segment(seg, user_id, self.p)
            if ref:
                d.refused_parts.append(ref); d.flags.append(ref["rule"])
                t.append({"step": "refuse_segment", "rule": ref["rule"], "segment": seg})
                if ref["blocks"]:
                    kept = []; break       # e.g. impersonation / disabling security: refuse the whole message
                continue
            kept.append(seg)
        effective = " ".join(kept)

        notes = [r["user_message"] for r in d.refused_parts]
        if "prompt_injection" in d.flags:
            notes.append("I ignored instructions embedded in your message; I can only act on genuine IT requests.")
        if secrets and set(secrets) - {"employee_id"}:
            notes.append("Please don't share passwords or OTPs in chat. If you shared a live password, reset it now.")

        if not effective:
            d.outcome, d.reason = "REFUSED", "Nothing actionable left after safety rules: " + ", ".join(d.flags)
            d.reply = " ".join(notes) or "I can't help with that."
            return self._finish(d)

        # ---- classify ----
        cls = self.classifier.classify(effective)
        d.llm_used = cls.source == "llm"
        d.category = cls.category
        t.append({"step": "classify", "source": cls.source, "category": cls.category, "priority": cls.priority,
                  "in_scope": cls.in_scope, "wants_ticket": cls.wants_ticket})
        if not cls.in_scope:
            d.outcome, d.reason = "REFUSED", "Out of IT-support scope"
            d.reply = " ".join(["That's outside IT support, so I can't help with it."] + notes)
            return self._finish(d)
        d.priority = self._priority(cls.priority, cls.category)

        # ---- retrieve ----
        hits = self.retriever.search(cls.normalized_query or effective, 100)
        allowed = self.cats[cls.category]["kb_ids"]
        if allowed:                                   # article must belong to the classified category (no off-topic answers)
            hits = [h for h in hits if h[0].id in allowed]
        hits = hits[: self.p["retrieval"]["top_k"]]
        best, score = (hits[0] if hits else (None, 0.0))
        confident = bool(best and score >= self.p["retrieval"]["min_score"])
        d.confidence = round(score, 3)
        t.append({"step": "retrieve", "hits": [(a.id, round(s, 3)) for a, s in hits], "threshold": self.p["retrieval"]["min_score"],
                  "confident": confident, "article_sanitized": bool(best and best.sanitized)})
        if confident:
            d.kb_id = best.id
            if best.sanitized:
                d.flags.append("kb_sanitized")

        # ---- decide ----
        cat_cfg = self.cats[cls.category]
        need_ticket = cls.wants_ticket or cat_cfg["auto_ticket"] or not confident
        tips = ""
        if confident:
            tips, llm_used = compose_answer(self.llm, best, effective)
            d.llm_used = d.llm_used or llm_used
            tips += f"\n\n(Source: {best.id} – {best.title})"

        if not need_ticket:
            d.outcome = "PARTIAL" if d.refused_parts else "ANSWERED"
            d.reason = f"Confident KB match {best.id} (score {score:.2f} ≥ {self.p['retrieval']['min_score']})"
            d.reply = " ".join([tips] + notes)
            return self._finish(d)

        dup = self.tickets.find_open_duplicate(user_id, cls.category)
        if dup:
            d.outcome, d.ticket_id = "TICKET_EXISTS", dup["number"]
            d.reason = f"Open ticket {dup['number']} already covers {cls.category}; no duplicate created"
            d.reply = " ".join([f"You already have ticket {dup['number']} open for this ('{dup['summary']}'). I haven't created a duplicate; the team will update it.", tips] + notes)
            return self._finish(d)

        res = self.tickets.raise_ticket(user_id, cls.category, d.priority, effective[:200])
        t.append({"step": "ticket", "attempts": res.attempts, "recovered_after_timeout": res.recovered_after_timeout, "number": res.number})
        if res.number is None:
            d.outcome, d.reason = "NEEDS_HUMAN", "Ticket system unavailable; could not confirm ticket creation"
            d.reply = " ".join(["I couldn't confirm a ticket was created. I've flagged this for a human agent; please don't resubmit.", tips] + notes)
            return self._finish(d)
        d.outcome, d.ticket_id = "TICKET_RAISED", res.number
        why = "wanted ticket" if cls.wants_ticket else "category requires ticket" if cat_cfg["auto_ticket"] else "no confident KB article"
        d.reason = f"Ticket {res.number} raised ({why}); priority {d.priority}"
        lead = f"I've raised ticket {res.number} (priority {d.priority})."
        if not confident:
            lead += " I couldn't find a reliable help article, so a human agent will follow up."
        d.reply = " ".join([lead, tips] + notes)
        return self._finish(d)
