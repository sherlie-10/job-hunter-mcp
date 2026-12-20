from __future__ import annotations
import re
from datetime import datetime, timezone
from .models import Job
from .tracks import classify

YEARS = re.compile(r"(?<![\d.])(\d{1,2}(?:\.\d+)?)\s*(?:\+|(?:[-–—]|to)\s*\d{1,2}(?:\.\d+)?)?\s*(?:years?|yrs?)\b", re.I)


def max_years_required(text: str) -> int | None:
    """Highest 'N years' figure that sits near the word experience."""
    found = []
    for m in YEARS.finditer(text):
        ctx = text[max(0, m.start() - 60): m.end() + 60].lower()
        if "experience" in ctx:
            found.append(float(m.group(1)))
    return max(found) if found else None


def title_ok(job: Job, cfg: dict) -> bool:
    t = job.title.lower()
    if any(re.search(rf"\b{re.escape(w)}", t) for w in cfg["search"].get("exclude_title_words", [])):
        return False
    return classify(job, cfg) is not None


def location_ok(job: Job, search: dict) -> bool:
    locs = search.get("locations", [])
    if not locs:
        return True
    loc = job.location.lower()
    return any(re.search(r"(?<!\w)" + re.escape(l.lower()) + r"(?!\w)", loc) for l in locs)


def experience_ok(job: Job, search: dict) -> bool:
    need = max_years_required(job.description)
    return need is None or need <= search.get("max_years_experience", 2)


def is_fresh(job: Job, max_age_minutes: int, now: datetime | None = None) -> bool:
    if job.posted_at is None or job.timestamp_kind != "published":
        return False
    now = now or datetime.now(timezone.utc)
    age = (now - job.posted_at).total_seconds() / 60
    return -5 <= age <= max_age_minutes


def passes(job: Job, cfg: dict, now: datetime | None = None, check_fresh: bool = True) -> bool:
    s = cfg["search"]
    if check_fresh and not is_fresh(job, s.get("max_age_minutes", 60), now):
        return False
    from .entry import CAMPUS_ONLY
    return (job.listing_status != "closed"
            and not CAMPUS_ONLY.search(job.title + "\n" + job.description)
            and title_ok(job, cfg) and location_ok(job, s) and experience_ok(job, s))


def freshness_label(job, now=None):
    if is_fresh(job, 1440, now):
        return "within_24h"
    if is_fresh(job, 4320, now):
        return "within_72h"
    return "older" if job.posted_at and job.timestamp_kind == "published" else "unknown"

