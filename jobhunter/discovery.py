"""Optional Google discovery using Serper; only public ATS JobPosting pages are accepted."""
from __future__ import annotations

import json
import os
import re
import hashlib
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urlencode, urlsplit

import httpx

from .models import Job

ATS_DOMAINS = {
    "myworkdayjobs.com": "workday", "greenhouse.io": "greenhouse",
    "lever.co": "lever", "ashbyhq.com": "ashby", "icims.com": "icims",
    "smartrecruiters.com": "smartrecruiters", "taleo.net": "taleo",
    "jobvite.com": "jobvite", "workforcenow.adp.com": "adp",
    "bamboohr.com": "bamboohr", "brassring.com": "brassring",
    "breezy.hr": "breezy", "bullhorn.com": "bullhorn", "jazzhr.com": "jazzhr",
    "jobdiva.com": "jobdiva", "successfactors.com": "successfactors",
    "workable.com": "workable", "recruitee.com": "recruitee",
    "applytojob.com": "jazzhr",
}


def ats_source(url):
    try:
        p = urlsplit(url)
        host = p.hostname or ""
        if p.scheme != "https" or p.username or p.password or p.port not in (None, 443):
            return None
        return next((source for domain, source in ATS_DOMAINS.items()
                     if host == domain or host.endswith("." + domain)), None)
    except ValueError:
        return None


def google_query(titles, locations):
    def quoted(values):
        return " OR ".join('"' + str(v).replace('"', '') + '"' for v in values)
    sites = " OR ".join("site:" + domain for domain in ATS_DOMAINS)
    return f"({sites}) ({quoted(titles)}) ({quoted(locations) or 'India'})"


def google_url(titles, locations, hours=24):
    if hours not in (24, 72, 120, 168, 336, 720):
        raise ValueError("hours must be 24, 72, 120, 168, 336 or 720")
    return "https://www.google.com/search?" + urlencode({
        "q": google_query(titles, locations), "tbs": "qdr:d" if hours == 24 else f"qdr:d{hours // 24}"})


CLOSED_TEXT = re.compile(
    r"this (?:job|position|posting) (?:is no longer (?:available|accepting applications)|has been filled)"
    r"|applications for this (?:job|position) are closed", re.I)


def listing_status(client, url):
    """Best-effort, non-mutating check; blocks and redirects are not closure evidence."""
    if not ats_source(url):
        return "unknown"
    try:
        r = client.get(url, follow_redirects=False)
        if r.status_code in (404, 410):
            return "closed"
        if r.status_code != 200:
            return "unknown"
        if CLOSED_TEXT.search(r.text):
            return "closed"
        return "page_reachable"
    except httpx.HTTPError:
        return "unknown"


class PostingHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.reading = False
        self.blocks = []
        self.buffer = []

    def handle_starttag(self, tag, attrs):
        if tag == "script" and dict(attrs).get("type", "").lower() == "application/ld+json":
            self.reading = True
            self.buffer = []

    def handle_data(self, data):
        if self.reading:
            self.buffer.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.reading:
            self.blocks.append("".join(self.buffer))
            self.reading = False


def _postings(node):
    if isinstance(node, list):
        for value in node:
            yield from _postings(value)
    elif isinstance(node, dict):
        types = node.get("@type", [])
        if types == "JobPosting" or (isinstance(types, list) and "JobPosting" in types):
            yield node
        if "@graph" in node:
            yield from _postings(node["@graph"])


def parse_posting(html, url, now=None):
    from .fetchers import _iso, html_to_text
    source = ats_source(url)
    if not source or CLOSED_TEXT.search(html):
        return None
    doc = PostingHTML()
    doc.feed(html)
    now = now or datetime.now(timezone.utc)
    postings = []
    for block in doc.blocks:
        try:
            postings.extend(_postings(json.loads(block)))
        except (ValueError, TypeError):
            continue
    # A board/search page with multiple listings is not a verified job detail.
    if len(postings) != 1:
        return None
    posting = postings[0]
    expiry = _iso(posting.get("validThrough"))
    if expiry and expiry < now:
        return None
    company = (posting.get("hiringOrganization") or {}).get("name")
    title = posting.get("title")
    if not isinstance(company, str) or not isinstance(title, str) or not title.strip():
        return None
    locations = []
    for value in ("jobLocation", "applicantLocationRequirements"):
        entries = posting.get(value) or []
        for item in entries if isinstance(entries, list) else [entries]:
            if isinstance(item, dict):
                address = item.get("address", item)
                if isinstance(address, dict):
                    locations.extend(str(address[k]) for k in
                                     ("addressLocality", "addressRegion", "addressCountry", "name")
                                     if isinstance(address.get(k), str))
    if posting.get("jobLocationType") == "TELECOMMUTE":
        locations.append("Remote")
    ident = hashlib.sha256(url.encode()).hexdigest()[:24]
    return Job("google_" + source, company, ident, title, url,
               ", ".join(dict.fromkeys(locations)), _iso(posting.get("datePosted")),
               html_to_text(posting.get("description")), listing_status="structured_posting")


def load_posting(client, url):
    if not ats_source(url):
        return None
    response = client.get(url, follow_redirects=False)
    if response.status_code in (404, 410):
        return None
    response.raise_for_status()
    # Redirects and dynamic pages are intentionally not assumed active.
    if len(response.content) > 2_000_000:
        return None
    return parse_posting(response.text, url)


def discover(client, cfg, errors):
    from .tracks import get_tracks
    settings = cfg.get("google_discovery", {})
    if not settings.get("enabled"):
        return []
    key = os.getenv("SERPER_API_KEY")
    if not key:
        errors.append("Google discovery enabled but SERPER_API_KEY is missing; use google_search_links.")
        return []
    jobs, urls = [], set()
    hours = 24 if cfg["search"].get("max_age_minutes", 1440) <= 1440 else 72
    for track in get_tracks(cfg):
        if cfg["search"].get("requested_track") and track["name"] != cfg["search"]["requested_track"]:
            continue
        titles = track.get("titles", [])[:6]
        if not titles:
            continue
        try:
            r = client.post("https://google.serper.dev/search",
                            headers={"X-API-KEY": key},
                            json={"q": google_query(titles, cfg["search"].get("locations", [])),
                                  "tbs": "qdr:d" if hours == 24 else "qdr:d3", "gl": "in",
                                  "num": min(20, max(1, int(settings.get("results_per_track", 10))))},
                            follow_redirects=False)
            r.raise_for_status()
            for hit in r.json().get("organic", []):
                url = hit.get("link", "")
                if url in urls or not ats_source(url):
                    continue
                urls.add(url)
                try:
                    job = load_posting(client, url)
                    if job:
                        jobs.append(job)
                except (httpx.HTTPError, ValueError, TypeError, AttributeError) as exc:
                    errors.append(f"Google ATS detail {urlsplit(url).hostname}: {type(exc).__name__}")
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            # Never log the API key or request headers.
            errors.append(f"Google discovery {track['name']}: {type(exc).__name__}")
    return jobs
