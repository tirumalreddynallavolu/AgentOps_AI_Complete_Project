"""Durable run snapshots and append-only events. SQLite locally, PostgreSQL in Compose."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import uuid4

def now():
    return datetime.now(timezone.utc).isoformat()

class Store:
    def __init__(self, url):
        self.url = url
        self.pg = url.startswith(("postgresql://", "postgres://"))
        self.path = url.removeprefix("sqlite:///")
        if not self.pg and not url.startswith("sqlite:///"):
            raise ValueError("DATABASE_URL must use sqlite:/// or postgresql://")

    @contextmanager
    def connect(self):
        if self.pg:
            import psycopg
            from psycopg.rows import dict_row
            conn = psycopg.connect(self.url, row_factory=dict_row)
        else:
            conn = sqlite3.connect(self.path, timeout=15)
            conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def execute(self, conn, sql, params=()):
        return conn.execute(sql.replace("?", "%s") if self.pg else sql, params)

    def init(self):
        with self.connect() as c:
            if not self.pg:
                c.execute("PRAGMA journal_mode=WAL")
            seq = "BIGSERIAL PRIMARY KEY" if self.pg else "INTEGER PRIMARY KEY AUTOINCREMENT"
            self.execute(c, "CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, status TEXT NOT NULL, workspace TEXT NOT NULL, updated_at TEXT NOT NULL, data TEXT NOT NULL)")
            self.execute(c, f"CREATE TABLE IF NOT EXISTS events (seq {seq}, run_id TEXT NOT NULL, ts TEXT NOT NULL, stage TEXT NOT NULL, level TEXT NOT NULL, message TEXT NOT NULL, detail TEXT NOT NULL)")
            self.execute(c, "CREATE INDEX IF NOT EXISTS events_run_seq ON events(run_id,seq)")
            self.execute(c, "CREATE INDEX IF NOT EXISTS runs_workspace ON runs(workspace,updated_at)")
            self.execute(c, "CREATE TABLE IF NOT EXISTS memory (workspace TEXT NOT NULL, run_id TEXT PRIMARY KEY, ts TEXT NOT NULL, content TEXT NOT NULL)")

    def create(self, req):
        ts = now()
        data = {**req.model_dump(), "id": str(uuid4()), "status": "queued", "stage": "queued",
                "created_at": ts, "updated_at": ts, "plan": None, "results": [], "report": None,
                "evaluation": None, "evaluations": [], "revision": 0, "error": None, "memory_used": 0,
                "approval": None}
        with self.connect() as c:
            self.execute(c, "INSERT INTO runs(id,status,workspace,updated_at,data) VALUES(?,?,?,?,?)",
                         (data["id"], data["status"], data["workspace"], ts, json.dumps(data)))
            self._event(c, data["id"], "queued", "info", "Workflow queued", {})
        return data

    def get(self, rid):
        with self.connect() as c:
            row = self.execute(c, "SELECT data FROM runs WHERE id=?", (rid,)).fetchone()
            return json.loads(row["data"]) if row else None

    def list(self, limit=100):
        with self.connect() as c:
            return [json.loads(r["data"]) for r in self.execute(c, "SELECT data FROM runs ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()]

    def _event(self, c, rid, stage, level, message, detail):
        self.execute(c, "INSERT INTO events(run_id,ts,stage,level,message,detail) VALUES(?,?,?,?,?,?)",
                     (rid, now(), stage, level, message, json.dumps(detail)))

    def event(self, rid, stage, message, level="info", **detail):
        with self.connect() as c:
            self._event(c, rid, stage, level, message, detail)

    def update(self, rid, patch, *, expected=None, event=None):
        """Conditional status transition and audit event in the same DB transaction."""
        with self.connect() as c:
            if not self.pg:
                c.execute("BEGIN IMMEDIATE")
            row = self.execute(c, "SELECT data FROM runs WHERE id=?" + (" FOR UPDATE" if self.pg else ""), (rid,)).fetchone()
            if not row:
                return None
            data = json.loads(row["data"])
            if expected is not None and data["status"] not in expected:
                return None
            data.update(patch)
            data["updated_at"] = now()
            self.execute(c, "UPDATE runs SET status=?,updated_at=?,data=? WHERE id=?",
                         (data["status"], data["updated_at"], json.dumps(data), rid))
            if event:
                stage, level, message, detail = event
                self._event(c, rid, stage, level, message, detail)
            return data

    def events(self, rid, after=0):
        with self.connect() as c:
            rows = self.execute(c, "SELECT * FROM events WHERE run_id=? AND seq>? ORDER BY seq LIMIT 500", (rid, after)).fetchall()
            return [{**dict(r), "detail": json.loads(r["detail"])} for r in rows]

    def remember(self, run):
        content = {"goal": run["goal"], "summary": run["report"]["summary"], "recommendations": run["report"]["recommendations"], "mode": run["mode"]}
        with self.connect() as c:
            self.execute(c, "INSERT INTO memory(workspace,run_id,ts,content) VALUES(?,?,?,?) ON CONFLICT(run_id) DO NOTHING",
                         (run["workspace"], run["id"], now(), json.dumps(content)))

    def recall(self, workspace, mode, limit=3):
        with self.connect() as c:
            rows = self.execute(c, "SELECT content FROM memory WHERE workspace=? ORDER BY ts DESC LIMIT 30", (workspace,)).fetchall()
            return [item for r in rows if (item := json.loads(r["content"]))["mode"] == mode][:limit]

    def recent_memory(self, workspace):
        with self.connect() as c:
            rows = self.execute(c, "SELECT run_id,ts,content FROM memory WHERE workspace=? ORDER BY ts DESC LIMIT 20", (workspace,)).fetchall()
            return [{**dict(r), "content": json.loads(r["content"])} for r in rows]

    def recover_interrupted(self):
        # A single API process owns the in-process runner. Do not run multiple workers.
        with self.connect() as c:
            rows = self.execute(c, "SELECT id FROM runs WHERE status IN ('running','queued')").fetchall()
        for r in rows:
            self.update(r["id"], {"status":"interrupted", "error":"Server stopped before completion. Retry to run again."},
                        expected={"running","queued"}, event=("system","warning","Interrupted by service restart",{}))
