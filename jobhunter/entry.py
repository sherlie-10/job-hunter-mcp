"""Eligibility signals for the inbox's entry-level search."""
import re

from . import filters

EARLY_TITLE = re.compile(
    r"\b(?:entry[ -]level|junior|jr\.?|graduate|new grad|fresher|trainee|apprentice|associate|early career)\b", re.I
)
EARLY_DESCRIPTION = re.compile(
    r"\b(?:freshers? (?:welcome|may apply|can apply|are encouraged)|fresh graduates? (?:welcome|may apply|can apply|are encouraged)|"
    r"no (?:prior |work )?experience (?:required|needed)|open to freshers)\b", re.I
)
CAMPUS_ONLY = re.compile(
    r"\bcampus[- ]only\b|\bon[- ]campus (?:drive|recruitment|hiring)\b|"
    r"\bonly (?:for|open to) (?:students|candidates) from\b", re.I
)
SENIOR_TITLE = re.compile(r"\b(?:senior|sr|lead|manager|staff|principal|director|head|vp|intern|internship)\b", re.I)
DURATION = re.compile(
    r"(?<![\d.])(?P<minimum>\d{1,2}(?:\.\d+)?)\s*"
    r"(?:(?P<plus>\+)|(?:[-–—]|to)\s*(?P<maximum>\d{1,2}(?:\.\d+)?))?\s*"
    r"(?P<unit>years?|yrs?|months?|mos?|yoe)\b", re.I
)
OPTIONAL = re.compile(r"\b(?:preferred|desirable|nice to have|bonus|advantage|a plus|optional)\b", re.I)
REQUIRED = re.compile(r"\b(?:required|must have|minimum|at least|mandatory)\b", re.I)
ORG_CONTEXT = re.compile(r"\b(?:company|organisation|organization|we|our team)\s+(?:has|have|with|brings?|boasts?)\b", re.I)
NO_EXP = re.compile(r"\bno (?:prior |work |professional )?experience (?:is )?(?:required|needed)\b", re.I)


def experience_evidence(job):
    """Extract dated requirements conservatively; no invented minimums."""
    text = job.description or ""
    required, preferred = [], []
    for match in DURATION.finditer(text):
        # Prefer a nearby clause over unrelated years in company descriptions or benefits.
        left = text[max(0, match.start()-65):match.start()]
        right = text[match.end():match.end()+65]
        # Experience headings may sit on a separate line in a careers page.
        preceding = re.split(r"\n", left)
        heading = preceding[-2].strip() if len(preceding) > 1 else ""
        left = re.split(r"[;!\n]|\.(?!\d)", left)[-1]
        if re.fullmatch(r"(?:relevant |work |professional )?experience(?: required)?\s*[:–-]?", heading, re.I):
            left = heading + " " + left
        right = re.split(r"[;!\n]|\.(?!\d)", right)[0]
        context = left + match.group() + right
        if match["unit"].lower() != "yoe" and not re.search(r"\b(?:experience|exp)\b", context, re.I) and not (
            re.search(r"\b(?:minimum|at least|work experience|professional experience)\b", left, re.I)
            or re.search(r"^\s+(?:of |in |working with |building )", right, re.I) and REQUIRED.search(left)):
            continue
        if ORG_CONTEXT.search(left):
            continue
        unit = 12 if re.match(r"y", match["unit"], re.I) else 1
        minimum = float(match["minimum"]) * unit
        maximum = float(match["maximum"]) * unit if match["maximum"] else None
        if re.search(r"\b(?:up to|maximum(?: of)?)\s*$", left, re.I):
            maximum, minimum = minimum, 0
        optional = bool(OPTIONAL.search(context)) and not bool(REQUIRED.search(context))
        item = {"minimum_months": minimum, "maximum_months": maximum,
                "evidence": " ".join(context.split())[:180]}
        (preferred if optional else required).append(item)
    if required:
        selected = max(required, key=lambda x: x["minimum_months"])
        return {"kind": "explicit", **selected, "preferred": preferred[:3]}
    if NO_EXP.search(text):
        return {"kind":"explicit", "minimum_months":0, "maximum_months":None,
                "evidence":NO_EXP.search(text).group(), "preferred":preferred[:3]}
    signal = EARLY_TITLE.search(job.title) or EARLY_DESCRIPTION.search(text)
    if signal:
        return {"kind":"early_signal", "minimum_months":None, "maximum_months":None,
                "evidence":signal.group(), "preferred":preferred[:3]}
    return {"kind":"unknown", "minimum_months":None, "maximum_months":None,
            "evidence":"", "preferred":preferred[:3]}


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
    """Keep existing labels for local MCP compatibility; expose evidence separately."""
    if CAMPUS_ONLY.search(f"{job.title}\n{job.description}"):
        return None
    result = experience_evidence(job)
    if result["kind"] == "explicit":
        months = result["minimum_months"]
        if months > max_years * 12:
            return None
        if months and months < 12:
            return f"Stated minimum: {months:g} month" + ("" if months == 1 else "s")
        years = months / 12
        return f"Stated minimum: {years:g} year" + ("" if years == 1 else "s")
    return "Entry-level signal" if result["kind"] == "early_signal" else "Experience unclear"
