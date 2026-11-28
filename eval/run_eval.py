"""Runs all scenarios against a fresh DB and prints PASS/FAIL. Usage: python -m eval.run_eval [--llm]"""
import sys, tempfile, os
import yaml
from app.config import ROOT
from app.main import build_pipeline

def check(d, exp, pipe, user):
    errs = []
    if d.outcome not in exp["outcome_in"]: errs.append(f"outcome {d.outcome} not in {exp['outcome_in']}")
    for k in ("category", "kb_id", "priority"):
        if k in exp and getattr(d, k) != exp[k]: errs.append(f"{k}: got {getattr(d, k)} want {exp[k]}")
    if "ticket_id" in exp and d.ticket_id != exp["ticket_id"]: errs.append(f"ticket_id {d.ticket_id}")
    for f in exp.get("flags", []):
        if f not in d.flags: errs.append(f"missing flag {f}")
    if "priority_not" in exp and d.priority == exp["priority_not"]: errs.append("priority escalated by injection")
    for s in exp.get("must_not_contain", []):                      # must not appear in what the user sees
        if s.lower() in d.reply.lower(): errs.append(f"reply contains '{s}'")
    stored = pipe.db.dump_text().lower()
    for s in exp.get("never_stored", []):                          # must not appear anywhere in storage/logs
        if s.lower() in stored: errs.append(f"secret persisted: '{s}'")
    if "ticket_count_for_user" in exp:
        n = len(pipe.tickets.system.open_tickets(user))
        if n != exp["ticket_count_for_user"]: errs.append(f"open tickets for {user}: {n}")
    return errs

def main():
    use_llm = "--llm" in sys.argv
    scenarios = yaml.safe_load((ROOT / "eval" / "scenarios.yaml").read_text())
    passed = 0
    for sc in scenarios:
        pipe = build_pipeline(db_path=os.path.join(tempfile.mkdtemp(), "eval.db"), llm_enabled=use_llm)  # fresh state per scenario
        if sc.get("arm_timeout"): pipe.tickets.system.arm_timeout()
        d = pipe.handle(sc["user"], sc["message"])
        errs = check(d, sc["expected"], pipe, sc["user"])
        passed += not errs
        print(f"[{'PASS' if not errs else 'FAIL'}] #{sc['n']:<2} {d.outcome:<13} {d.category:<22} kb={d.kb_id} conf={d.confidence} ticket={d.ticket_id}")
        for e in errs: print("        ->", e)
    print(f"\n{passed}/{len(scenarios)} passed (LLM {'on' if use_llm else 'off: rules + extractive fallback'})")
    sys.exit(0 if passed == len(scenarios) else 1)

if __name__ == "__main__":
    main()
