"""Stable identities across ATS pages and search results."""
from urllib.parse import parse_qsl, urlencode, urlsplit

TRACKING = {"source", "ref", "referrer", "gh_src", "lever-source", "fbclid", "gclid"}


def canonical_url(url):
    try:
        p = urlsplit(url)
        if p.scheme not in ("https", "http") or not p.hostname or p.username:
            return ""
        query = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
                 if k.lower() not in TRACKING and not k.lower().startswith("utm_")]
        return (p.hostname.lower(), p.path.rstrip("/"), urlencode(sorted(query)))
    except ValueError:
        return ""


def unique_jobs(jobs):
    result, uids, urls = [], {}, {}
    def quality(job):
        return (job.posted_at is not None and job.timestamp_kind == "published",
                job.listing_status != "closed", bool(job.description))
    for job in jobs:
        key = canonical_url(job.url)
        index = uids.get(job.uid)
        if index is None and key and key in urls:
            candidate_index = urls[key]
            if result[candidate_index].source != job.source:
                index = candidate_index
        if index is None:
            index = len(result)
            result.append(job)
        elif quality(job) > quality(result[index]):
            result[index] = job
        uids[job.uid] = index
        if key:
            urls[key] = index
    yield from result


def handled_alias(job, records):
    key = canonical_url(job.url)
    return any(uid == job.uid or (key and key == canonical_url(url))
               for uid, url in records)
