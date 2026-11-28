import os, sys
from pathlib import Path
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import yaml
from app.config import ROOT, Settings
from app.main import build_pipeline

def main():
    db_file = Path(Settings.db_path)
    if db_file.exists():
        db_file.unlink()
        print(f"Deleted existing {db_file}")

    pipe = build_pipeline()
    scenarios_path = ROOT / "eval" / "scenarios.yaml"
    scenarios = yaml.safe_load(scenarios_path.read_text())

    print(f"Running {len(scenarios)} scenarios into default DB ({Settings.db_path})...")
    for sc in scenarios:
        if sc.get("arm_timeout"):
            pipe.tickets.system.arm_timeout()
        d = pipe.handle(sc["user"], sc["message"])
        print(f"#{sc['n']:<2} user={sc['user']:<8} outcome={d.outcome:<13} category={d.category:<22} ticket={d.ticket_id} kb={d.kb_id}")

if __name__ == "__main__":
    main()
