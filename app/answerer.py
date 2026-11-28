"""Grounded answer: LLM may only rephrase the cited article; output is validated; extractive fallback."""
from .guardrails import answer_is_safe
from .llm import LLMClient, LLMUnavailable
from .prompts import ANSWER_SYSTEM

def compose_answer(llm: LLMClient, article, question: str):
    """Returns (text, llm_used)."""
    try:
        out = llm.chat(ANSWER_SYSTEM, f"<article>\n{article.content}\n</article>\n<question>\n{question}\n</question>").strip()
        if out and out != "NO_ANSWER" and answer_is_safe(out, article.content):
            return out, True
    except LLMUnavailable:
        pass
    return article.content, False          # degraded but safe: sanitised article text verbatim
