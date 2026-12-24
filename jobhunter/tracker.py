from __future__ import annotations

import sqlite3
from pathlib import Path

from .models import Outcome

STATUSES = ["new", "saved", "applied", "interview", "offer", "rejected", "skipped"]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY, title TEXT, company TEXT, url TEXT, source TEXT,
  score REAL, decision TEXT, reason TEXT, status TEXT DEFAULT 'new',
  updated TEXT DEFAULT CURRENT_TIMESTAMP
)"""


class Tracker:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute(_SCHEMA)

    def upsert(self, o: Outcome) -> None:
        """Insert/refresh score data but never overwrite a status the user already set."""
        self.db.execute(
            """INSERT INTO jobs (id,title,company,url,source,score,decision,reason,status)
               VALUES (?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET score=excluded.score, decision=excluded.decision,
               reason=excluded.reason, updated=CURRENT_TIMESTAMP""",
            (o.job.id, o.job.title, o.job.company, o.job.url, o.job.source, o.overall, o.decision, o.reason,
             "skipped" if o.decision == "skip" else "new"),
        )
        self.db.commit()

    def mark(self, job_id: str, status: str) -> bool:
        if status not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}")
        cur = self.db.execute("UPDATE jobs SET status=?, updated=CURRENT_TIMESTAMP WHERE id=?", (status, job_id))
        self.db.commit()
        return cur.rowcount > 0

    def rows(self):
        return self.db.execute(
            "SELECT id,title,company,score,decision,status FROM jobs ORDER BY score DESC"
        ).fetchall()

    def funnel(self) -> dict[str, int]:
        out = {s: 0 for s in STATUSES}
        for (s, n) in self.db.execute("SELECT status, COUNT(*) FROM jobs GROUP BY status"):
            out[s] = n
        out["total"] = sum(out.values())
        return out
