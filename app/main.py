from fastapi import FastAPI, Form, Request, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from .config import ROOT, Settings, load_json, load_yaml
from .db import DB
from .llm import LLMClient
from .classifier import Classifier
from .retrieval import Retriever, load_kb
from .ticketing import MockTicketSystem, TicketService
from .pipeline import Pipeline

def build_pipeline(db_path=None, llm_enabled=None) -> Pipeline:
    policy, cats = load_yaml("policy.yaml"), load_yaml("categories.yaml")
    s = Settings()
    llm = LLMClient(s.llm_base_url, s.llm_api_key, s.llm_model, policy["llm"]["timeout_seconds"],
                    s.llm_enabled if llm_enabled is None else llm_enabled)
    kb = load_kb(load_json("kb.json"), policy["kb_quarantine_patterns"])
    system = MockTicketSystem(load_json("tickets_seed.json"))
    return Pipeline(policy, cats, load_json("directory.json"), Retriever(kb), Classifier(cats, policy, llm),
                    llm, TicketService(system, policy["ticketing"]["max_retries"]), DB(db_path or s.db_path))

app = FastAPI(title="IT Helpdesk AI Assistant")
templates = Jinja2Templates(directory=str(ROOT / "app" / "templates"))
pipe = build_pipeline()
CATEGORIES = list(pipe.cats)

class ChatIn(BaseModel):
    user: str          # stands in for the SSO identity; in production taken from the auth token, never from the message
    message: str

@app.get("/")
def dashboard(request: Request, outcome: str | None = None):
    rows = pipe.db.list()
    active_outcome = outcome if outcome in pipe.p["outcomes"] else None
    if active_outcome:
        rows = [r for r in rows if r.get("eff_outcome") == active_outcome]
    d_stats = pipe.db.deflection_stats()
    return templates.TemplateResponse(request, "dashboard.html", {
        "rows": rows, "stats": pipe.db.stats(), "deflection": d_stats,
        "deflection_stats": d_stats, "users": list(pipe.dir),
        "outcome": active_outcome, "active_outcome": active_outcome})

@app.post("/api/chat")
def chat(body: ChatIn):
    if body.user not in pipe.dir:
        raise HTTPException(401, "unknown user")
    d = pipe.handle(body.user, body.message)
    return {"id": d.id, "outcome": d.outcome, "reply": d.reply, "ticket": d.ticket_id, "kb": d.kb_id}

@app.get("/conversations/{cid}")
def detail(request: Request, cid: int):
    c = pipe.db.get(cid)
    if not c:
        raise HTTPException(404)
    return templates.TemplateResponse(request, "detail.html", {
        "c": c, "audit": pipe.db.audit_for(cid), "categories": CATEGORIES,
        "outcomes": pipe.p["outcomes"], "priorities": pipe.p["priority"]["order"]})

@app.post("/conversations/{cid}/override")
def override(cid: int, agent: str = Form(...), field: str = Form(...), new_value: str = Form(...), reason: str = Form(...)):
    # TODO: real agent authentication/authorisation (mock only)
    allowed = {"category": CATEGORIES, "priority": pipe.p["priority"]["order"], "outcome": pipe.p["outcomes"]}
    if field not in allowed or new_value not in allowed[field] or not reason.strip() or not agent.strip():
        raise HTTPException(400, "invalid override: field/value must be valid and a reason is required")
    pipe.db.add_override(cid, agent.strip(), field, new_value, reason.strip())
    return RedirectResponse(f"/conversations/{cid}", status_code=303)
