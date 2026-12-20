"""Small deterministic eligibility regression set, independent of live ATS feeds."""
from datetime import datetime, timedelta, timezone
from jobhunter.entry import eligible_listing, experience_label
from jobhunter.dedup import unique_jobs
from jobhunter.models import Job

def evaluate():
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    cfg = {"search": {"all_india": True, "max_age_minutes": 72 * 60}}
    fixtures = [
        ("Early-career role", "Junior AI Engineer", "0–2 years experience", 12, "Pune, India", "listed_by_ats", "published", True),
        ("Senior title", "Senior AI Engineer", "1 year experience", 12, "Pune, India", "listed_by_ats", "published", False),
        ("High experience minimum", "AI Engineer", "5 years experience", 12, "India", "listed_by_ats", "published", False),
        ("Stale posting", "Junior AI Engineer", "1 year experience", 120, "India", "listed_by_ats", "published", False),
        ("Closed listing", "Junior AI Engineer", "1 year experience", 12, "India", "closed", "published", False),
        ("Updated, not published", "Junior AI Engineer", "1 year experience", 12, "India", "listed_by_ats", "updated", False),
        ("Outside target geography", "Junior AI Engineer", "1 year experience", 12, "London, UK", "listed_by_ats", "published", False),
        ("Campus restricted", "Junior AI Engineer", "Campus-only hiring", 12, "India", "listed_by_ats", "published", False),
        ("Unclear experience", "AI Engineer", "Python and RAG", 12, "India", "listed_by_ats", "published", False),
    ]
    cases = []
    for label, title, description, age, city, status, kind, expected in fixtures:
        job = Job("sample", "Synthetic", label, title, "", city, now-timedelta(hours=age), description,
                  timestamp_kind=kind, listing_status=status)
        level = experience_label(job, 2)
        actual = bool(eligible_listing(job, cfg, now) and level is not None and level != "Experience unclear")
        cases.append({"name":label, "expected":"Include" if expected else "Exclude",
                      "actual":"Include" if actual else "Exclude", "passed":actual == expected})
    first = Job("lever", "Synthetic", "1", "AI Engineer", "https://jobs.lever.co/synthetic/1")
    duplicate = Job("google", "Synthetic", "2", "AI Engineer", first.url+"?utm_source=search")
    actual = len(list(unique_jobs([first, duplicate])))
    cases.append({"name":"Cross-source URL duplicate", "expected":"1 listing", "actual":f"{actual} listing"+("s" if actual!=1 else ""), "passed":actual==1})
    return cases
