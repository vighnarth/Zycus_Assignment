"""Loads config/data files and env settings. No secrets in code: everything sensitive comes from env vars."""
import json, os
from pathlib import Path
import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

def load_yaml(name: str):
    return yaml.safe_load((ROOT / "config" / name).read_text())

def load_json(name: str):
    return json.loads((ROOT / "data" / name).read_text())

class Settings:
    llm_enabled = os.getenv("LLM_ENABLED", "false").lower() == "true"
    llm_base_url = os.getenv("LLM_BASE_URL", "")
    llm_api_key = os.getenv("LLM_API_KEY", "")
    llm_model = os.getenv("LLM_MODEL", "")
    db_path = os.getenv("DB_PATH", str(ROOT / "helpdesk.db"))
    sim_timeout_users = [u for u in os.getenv("SIMULATE_TICKET_TIMEOUT_USERS", "").split(",") if u]
