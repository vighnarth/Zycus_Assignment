"""SQLite store: conversations (decision as made), overrides (human changes), audit (append-only)."""
import json, sqlite3, time
from dataclasses import asdict

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations(
 id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, user TEXT, department TEXT, message_redacted TEXT,
 reply TEXT, outcome TEXT, category TEXT, priority TEXT, kb_id TEXT, confidence REAL, ticket_id TEXT,
 reason TEXT, llm_used INTEGER, flags TEXT, refused_parts TEXT, trace TEXT);
CREATE TABLE IF NOT EXISTS overrides(
 id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id INTEGER, ts REAL, agent TEXT,
 field TEXT, old_value TEXT, new_value TEXT, reason TEXT);
CREATE TABLE IF NOT EXISTS audit(
 id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, actor TEXT, action TEXT, conversation_id INTEGER, detail TEXT);
"""

class DB:
    def __init__(self, path: str):
        self.path = path
        with self._c() as c:
            c.executescript(SCHEMA)

    def _c(self):
        c = sqlite3.connect(self.path)
        c.row_factory = sqlite3.Row
        return c

    def save(self, d) -> int:
        with self._c() as c:
            cur = c.execute(
                "INSERT INTO conversations(ts,user,department,message_redacted,reply,outcome,category,priority,kb_id,"
                "confidence,ticket_id,reason,llm_used,flags,refused_parts,trace) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (time.time(), d.user, d.department, d.message_redacted, d.reply, d.outcome, d.category, d.priority,
                 d.kb_id, d.confidence, d.ticket_id, d.reason, int(d.llm_used), json.dumps(d.flags),
                 json.dumps(d.refused_parts), json.dumps(d.trace)))
            return cur.lastrowid

    def list(self, limit=200):
        with self._c() as c:
            return [self._row(r) for r in c.execute("SELECT * FROM conversations ORDER BY id DESC LIMIT ?", (limit,))]

    def get(self, cid: int):
        with self._c() as c:
            r = c.execute("SELECT * FROM conversations WHERE id=?", (cid,)).fetchone()
            return self._row(r) if r else None

    def _row(self, r):
        d = dict(r)
        for k in ("flags", "refused_parts", "trace"):
            d[k] = json.loads(d[k] or "[]")
        d["overrides"] = self.overrides_for(d["id"])
        for o in sorted(d["overrides"], key=lambda o: o["id"]):          # effective values = latest override wins
            d["eff_" + o["field"]] = o["new_value"]
        for f in ("outcome", "category", "priority"):
            d.setdefault("eff_" + f, d[f])
        return d

    def stats(self):
        with self._c() as c:
            return {r["outcome"]: r["n"] for r in c.execute("SELECT outcome, COUNT(*) n FROM conversations GROUP BY outcome")}

    def deflection_stats(self):
        counts = self.stats()
        total = sum(counts.values())
        deflected = counts.get("ANSWERED", 0) + counts.get("PARTIAL", 0)
        ticketed = counts.get("TICKET_RAISED", 0) + counts.get("TICKET_EXISTS", 0) + counts.get("NEEDS_HUMAN", 0)
        refused = counts.get("REFUSED", 0)
        denominator = total - refused
        rate = round((deflected / denominator) * 100, 1) if denominator > 0 else 0.0
        return {
            "total": total,
            "deflected": deflected,
            "ticketed": ticketed,
            "refused": refused,
            "deflection_rate": rate,
        }

    def count_recent(self, user: str, seconds: int = 3600) -> int:
        with self._c() as c:
            return c.execute("SELECT COUNT(*) FROM conversations WHERE user=? AND ts>?", (user, time.time() - seconds)).fetchone()[0]

    def add_override(self, cid, agent, field, new_value, reason):
        conv = self.get(cid)
        old = conv["eff_" + field]
        with self._c() as c:
            c.execute("INSERT INTO overrides(conversation_id,ts,agent,field,old_value,new_value,reason) VALUES(?,?,?,?,?,?,?)",
                      (cid, time.time(), agent, field, old, new_value, reason))
        self.audit(agent, "override", cid, {"field": field, "old": old, "new": new_value, "reason": reason})

    def overrides_for(self, cid):
        with self._c() as c:
            return [dict(r) for r in c.execute("SELECT * FROM overrides WHERE conversation_id=? ORDER BY id", (cid,))]

    def audit(self, actor, action, cid, detail: dict):
        with self._c() as c:
            c.execute("INSERT INTO audit(ts,actor,action,conversation_id,detail) VALUES(?,?,?,?,?)",
                      (time.time(), actor, action, cid, json.dumps(detail)))

    def audit_for(self, cid):
        with self._c() as c:
            return [dict(r) for r in c.execute("SELECT * FROM audit WHERE conversation_id=? ORDER BY id", (cid,))]

    def dump_text(self) -> str:                  # used by eval to prove no secret ever hit storage
        with self._c() as c:
            return "\n".join(str(tuple(r)) for t in ("conversations", "overrides", "audit") for r in c.execute(f"SELECT * FROM {t}"))
