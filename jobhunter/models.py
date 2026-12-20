from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime


@dataclass
class Job:
    source: str            # greenhouse | lever | ashby
    company: str
    job_id: str
    title: str
    url: str
    location: str = ""
    posted_at: datetime | None = None   # timezone-aware UTC when known
    description: str = ""
    timestamp_kind: str = "published"
    listing_status: str = "unknown"

    @property
    def uid(self) -> str:
        return f"{self.source}:{self.company}:{self.job_id}"

    def short(self) -> dict:
        return {
            "uid": self.uid, "company": self.company, "title": self.title,
            "location": self.location, "url": self.url,
            "posted_at": self.posted_at.isoformat() if self.posted_at else None,
            "timestamp_kind": self.timestamp_kind if self.posted_at else "unknown",
            "listing_status": self.listing_status,
        }
