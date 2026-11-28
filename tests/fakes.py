from app.llm import LLMUnavailable
import app.main

class FakeLLM:
    def __init__(self, classify_reply="{}", answer_reply=""):
        self.available = True
        self.classify_reply = classify_reply
        self.answer_reply = answer_reply
        self.calls = []

    def chat(self, system: str, user: str, json_mode: bool = False) -> str:
        self.calls.append((system, user))
        reply = self.classify_reply if json_mode else self.answer_reply
        if isinstance(reply, Exception):
            raise reply
        return reply

def make_pipe(fake, tmp_path):
    pipe = app.main.build_pipeline(db_path=str(tmp_path / "t.db"), llm_enabled=False)
    pipe.llm = fake
    pipe.classifier.llm = fake
    return pipe
