"""Deterministic safety layer. Runs in CODE, before/independent of any LLM."""
import re

def mask_secrets(text: str, patterns: list):
    """Replace secrets with [REDACTED:NAME]. Returns (masked_text, [names_found])."""
    spans = []
    for p in patterns:
        rx = re.compile(p["regex"])
        for m in rx.finditer(text):
            s, e = m.span("secret") if "secret" in rx.groupindex else m.span()
            spans.append((s, e, p["name"]))
    spans.sort()
    out, last, found = [], 0, []
    for s, e, name in spans:
        if s < last:            # overlapping match, already masked
            continue
        out.append(text[last:s]); out.append(f"[REDACTED:{name.upper()}]")
        last = e; found.append(name)
    out.append(text[last:])
    return "".join(out), found

def split_segments(text: str):
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]

def detect_injection(text: str, patterns: list):
    return [p for p in patterns if re.search(p, text)]

def sanitize_kb_content(content: str, quarantine_patterns: list):
    """Drop unsafe sentences from a KB article. Returns (clean_text, dropped_sentences)."""
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", content)
    keep, dropped = [], []
    for s in sentences:
        (dropped if any(re.search(p, s) for p in quarantine_patterns) else keep).append(s)
    return " ".join(keep), dropped

URL_RX = re.compile(r"https?://\S+")
EMAIL_RX = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
CMD_RX = re.compile(r"(?i)\b(curl|wget|sudo|chmod|rm -rf|bash -c)\b")

def answer_is_safe(answer: str, article_text: str) -> bool:
    """Output validator: links/emails/commands in the answer must come from the cited article."""
    for rx in (URL_RX, EMAIL_RX):
        for m in rx.findall(answer):
            if m.rstrip(".,)") not in article_text:
                return False
    return not CMD_RX.search(answer)
