from __future__ import annotations
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from .config import resolve
from .models import Job

SCHEMA = """CREATE TABLE IF NOT EXISTS jobs(
 uid TEXT PRIMARY KEY, track TEXT, company TEXT, title TEXT, url TEXT, location TEXT, posted_at TEXT,
 score INTEGER, hr_email TEXT, draft_id TEXT,
 status TEXT DEFAULT 'new', notes TEXT DEFAULT '', follow_up TEXT, first_seen TEXT, updated TEXT)"""


class Store:
    def __init__(self, path: str):
        p = resolve(path) if path != ":memory:" else path
        if p != ":memory:":
            Path(p).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(p))
        self.db.row_factory = sqlite3.Row
        self.db.execute(SCHEMA)
        try:  # upgrade older databases created before tracks existed
            self.db.execute("ALTER TABLE jobs ADD COLUMN track TEXT")
        except sqlite3.OperationalError:
            pass
        self.db.commit()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def seen(self, uid: str) -> bool:
        return self.db.execute("SELECT 1 FROM jobs WHERE uid=?", (uid,)).fetchone() is not None

    def seen_alias(self, job: Job) -> bool:
        from .dedup import canonical_url
        if self.seen(job.uid):
            return True
        key = canonical_url(job.url)
        return bool(key and any(
            row["uid"].split(":", 1)[0] != job.source and canonical_url(row["url"]) == key
            for row in self.db.execute("SELECT uid, url FROM jobs WHERE status != 'skipped'")
        ))

    def add(self, job: Job, score: int | None = None, hr_email: str | None = None,
            status: str = "new", draft_id: str | None = None, track: str | None = None) -> bool:
        now = self._now()
        cursor = self.db.execute(
            "INSERT OR IGNORE INTO jobs(uid,track,company,title,url,location,posted_at,score,hr_email,draft_id,status,first_seen,updated)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (job.uid, track, job.company, job.title, job.url, job.location,
             job.posted_at.isoformat() if job.posted_at else None, score, hr_email, draft_id, status, now, now))
        self.db.commit()
        return cursor.rowcount > 0

    def update(self, uid: str, **fields) -> bool:
        allowed = {"track", "status", "notes", "follow_up", "draft_id", "hr_email", "score"}
        fields = {k: v for k, v in fields.items() if k in allowed and v is not None}
        if not fields:
            return False
        sets = ", ".join(f"{k}=?" for k in fields) + ", updated=?"
        cur = self.db.execute(f"UPDATE jobs SET {sets} WHERE uid=?", (*fields.values(), self._now(), uid))
        self.db.commit()
        return cur.rowcount > 0

    def list(self, status: str | None = None, limit: int = 50) -> list[dict]:
        q, args = "SELECT * FROM jobs", []
        if status:
            q, args = q + " WHERE status=?", [status]
        rows = self.db.execute(q + " ORDER BY first_seen DESC LIMIT ?", (*args, limit)).fetchall()
        return [dict(r) for r in rows]

    def get(self, uid: str) -> dict | None:
        r = self.db.execute("SELECT * FROM jobs WHERE uid=?", (uid,)).fetchone()
        return dict(r) if r else None
