"""Eligibility signals for the inbox's entry-level search."""
import re

from . import filters

EARLY_TITLE = re.compile(
    r"\b(?:entry[ -]level|junior|jr\.?|graduate|new grad|fresher|trainee|apprentice|associate|early career)\b", re.I
)
EARLY_DESCRIPTION = re.compile(
    r"\b(?:freshers? (?:welcome|may apply|can apply|are encouraged)|"
    r"no (?:prior |work )?experience (?:required|needed)|open to freshers)\b", re.I
)
CAMPUS_ONLY = re.compile(
    r"\bcampus[- ]only\b|\bon[- ]campus (?:drive|recruitment|hiring)\b|"
    r"\bonly (?:for|open to) (?:students|candidates) from\b", re.I
)
SENIOR_TITLE = re.compile(r"\b(?:senior|sr|lead|manager|staff|principal|director|head|vp|intern|internship)\b", re.I)
YEARS = re.compile(
    r"(?<![\d.])(?P<minimum>\d{1,2}(?:\.\d+)?)\s*"
    r"(?:\+|(?:[-–—]|to)\s*\d{1,2}(?:\.\d+)?)?\s*"
    r"(?:years?|yrs?)\b", re.I
)


def location_matches(job, settings):
    if settings.get("all_india"):
        return bool(re.search(
            r"\b(?:india|pune|mumbai|bengaluru|bangalore|hyderabad|chennai|delhi|noida|"
            r"gurugram|gurgaon|kolkata|ahmedabad|kochi|coimbatore|indore|jaipur|"
            r"chandigarh|trivandrum|thiruvananthapuram|bhubaneswar|nagpur|vadodara|"
            r"mysuru|mysore|lucknow|visakhapatnam|vizag|surat|mangaluru|mangalore)\b",
            job.location, re.I,
        ))
    return filters.location_ok(job, settings)


def eligible_listing(job, cfg, now=None):
    settings = cfg["search"]
    return (
        not SENIOR_TITLE.search(job.title)
        and location_matches(job, settings)
        and job.listing_status != "closed"
        and (filters.is_fresh(job, settings.get("max_age_minutes", 43200), now)
             or (settings.get("include_unknown_dates", False)
                 and (job.posted_at is None or job.timestamp_kind != "published")))
    )


def experience_label(job, max_years=1):
    """Return a display label, an unknown marker, or None for excluded postings."""
    description = job.description
    if CAMPUS_ONLY.search(f"{job.title}\n{description}"):
        return None
    minimums = []
    for match in YEARS.finditer(description):
        start, end = match.span()
        context = description[max(0, start - 30):end + 35]
        if re.search(r"\bexperience\b", context, re.I):
            minimums.append(float(match["minimum"]))
    if minimums:
        minimum = max(minimums)
        if minimum > max_years:
            return None
        return f"Stated minimum: {minimum:g} year" + ("" if minimum == 1 else "s")
    if EARLY_TITLE.search(job.title) or EARLY_DESCRIPTION.search(description):
        return "Entry-level signal"
    return "Experience unclear"
