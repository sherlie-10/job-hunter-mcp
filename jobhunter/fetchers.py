"""Pull jobs from public ATS job-board APIs (no login, no scraping)."""
from __future__ import annotations
import html
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import httpx
from .company_discovery import BOARD_IDENTIFIER, discovered_boards
from .models import Job

TAG = re.compile(r"<[^>]+>")


def html_to_text(s: str | None) -> str:
    if not s:
        return ""
    s = html.unescape(s)
    s = re.sub(r"</(p|li|div|h\d)>|<br\s*/?>", "\n", s, flags=re.I)
    s = TAG.sub(" ", s)
    return re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n", s)).strip()


def _iso(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError, AttributeError):
        return None


def parse_greenhouse(data: dict, company: str) -> list[Job]:
    out = []
    for j in data.get("jobs", []):
        out.append(Job(
            source="greenhouse", company=company, job_id=str(j["id"]),
            title=j.get("title", ""), url=j.get("absolute_url", ""),
            location=(j.get("location") or {}).get("name", ""),
            # first_published is the true post time when present; updated_at is a fallback
            posted_at=_iso(j.get("first_published") or j.get("updated_at")),
            timestamp_kind="published" if j.get("first_published") else "updated",
            listing_status="listed_by_ats",
            description=html_to_text(j.get("content")),
        ))
    return out


def parse_lever(data: list, company: str) -> list[Job]:
    out = []
    for j in data:
        ts = j.get("createdAt")
        posted = datetime.fromtimestamp(ts / 1000, tz=timezone.utc) if ts else None
        desc = j.get("descriptionPlain") or html_to_text(j.get("description"))
        for lst in j.get("lists", []) or []:
            desc += "\n" + lst.get("text", "") + "\n" + html_to_text(lst.get("content"))
        desc += "\n" + (j.get("additionalPlain") or "")
        out.append(Job(
            source="lever", company=company, job_id=j["id"], title=j.get("text", ""),
            url=j.get("hostedUrl", ""), location=(j.get("categories") or {}).get("location", "") or "",
            posted_at=posted, description=desc.strip(), listing_status="listed_by_ats",
        ))
    return out


def parse_ashby(data: dict, company: str) -> list[Job]:
    out = []
    for j in data.get("jobs", []):
        if j.get("isListed") is False:
            continue
        out.append(Job(
            source="ashby", company=company, job_id=j["id"], title=j.get("title", ""),
            url=j.get("jobUrl") or j.get("applyUrl", ""), location=j.get("location", "") or "",
            posted_at=_iso(j.get("publishedAt")), listing_status="listed_by_ats",
            description=j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml")),
        ))
    return out


def parse_smartrecruiters(data: dict, company: str) -> list[Job]:
    """Parse SmartRecruiters public company posting responses."""
    out = []
    for j in data.get("content", []) or data.get("postings", []):
        loc = j.get("location") or {}
        location = ", ".join(str(x) for x in (
            loc.get("city"), loc.get("region"), loc.get("country")
        ) if x)
        job_ad = j.get("jobAd") or {}
        desc = "\n".join(
            html_to_text(job_ad.get(k))
            for k in ("jobDescription", "qualifications", "additionalInformation")
            if job_ad.get(k)
        )
        posted = _iso(j.get("releasedDate") or j.get("postedDate") or
                      j.get("postingDate") or j.get("createdOn"))
        out.append(Job(
            source="smartrecruiters", company=company,
            job_id=str(j.get("id") or j.get("uuid") or ""),
            title=j.get("name") or j.get("title") or "",
            url=j.get("applyUrl") or j.get("jobAdUrl") or
                f"https://jobs.smartrecruiters.com/{company}/{j.get('id') or j.get('uuid')}",
            location=location, posted_at=posted, description=desc, listing_status="listed_by_ats",
        ))
    return out


def parse_recruitee(data: dict, company: str) -> list[Job]:
    return [
        Job("recruitee", company, str(j["id"]), j.get("title", ""),
            j.get("careers_url") or f"https://{company}.recruitee.com/o/{j.get('slug', '')}",
            ", ".join(str(j[k]) for k in ("city", "state_name", "country") if j.get(k)),
            _iso(j.get("published_at")), html_to_text(j.get("description")) + "\n" +
            html_to_text(j.get("requirements")), listing_status="listed_by_ats")
        for j in data.get("offers", []) if j.get("id") and j.get("slug")
        and j.get("status", "published") == "published"
    ]


URLS = {
    "recruitee": "https://{t}.recruitee.com/api/offers/",
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{t}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{t}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{t}",
    "smartrecruiters": "https://api.smartrecruiters.com/v1/companies/{t}/postings",
}
PARSERS = {"greenhouse": parse_greenhouse, "lever": parse_lever, "ashby": parse_ashby,
           "smartrecruiters": parse_smartrecruiters, "recruitee": parse_recruitee}


def _worth_detail(entry: dict, company: str, cfg: dict) -> bool:
    """Cheap check on list-level data: only request details for jobs that could pass the filters."""
    from .filters import passes
    job = parse_smartrecruiters({"content": [entry]}, company)[0]
    if cfg["search"].get("entry_level"):
        from .entry import eligible_listing
        return eligible_listing(job, cfg)
    # If the list has no posting date, fetch details rather than wrongly skip the job.
    return passes(job, cfg, check_fresh=job.posted_at is not None)


def fetch_board(client: httpx.Client, source: str, token: str, cfg: dict | None = None) -> list[Job]:
    if source not in URLS or not isinstance(token, str) or not BOARD_IDENTIFIER.fullmatch(token):
        raise ValueError("Invalid job board source or identifier")
    if source == "smartrecruiters":
        jobs: list[Job] = []
        offset, limit = 0, 100
        pages, detail_requests = 0, 0
        settings = (cfg or {}).get("search", {})
        max_pages, max_details = settings.get("max_pages_per_board"), settings.get("max_detail_requests_per_board")
        while True:
            if max_pages is not None and pages >= max_pages:
                break
            pages += 1
            r = client.get(URLS[source].format(t=token),
                           params={"limit": limit, "offset": offset, "destination": "PUBLIC"})
            r.raise_for_status()
            payload = r.json()
            entries = payload.get("content", []) or payload.get("postings", [])
            detailed = []
            for entry in entries:
                if cfg is not None and not _worth_detail(entry, token, cfg):
                    continue
                ref = entry.get("ref")
                if isinstance(ref, str) and ref.startswith("https://api.smartrecruiters.com/v1/") and (max_details is None or detail_requests < max_details):
                    detail_requests += 1
                    try:
                        detail_response = client.get(ref, follow_redirects=False)
                        detail_response.raise_for_status()
                        detail = detail_response.json()
                        detailed.append({**entry, **detail})
                    except Exception:
                        detailed.append(entry)
                else:
                    detailed.append(entry)
            batch = PARSERS[source]({"content": detailed}, token)
            jobs.extend(batch)
            total = int(payload.get("totalFound", 0) or 0)
            if not entries or offset + len(entries) >= total:
                break
            offset += limit
        return jobs
    r = client.get(URLS[source].format(t=token))
    r.raise_for_status()
    return PARSERS[source](r.json(), token)


def fetch_all(cfg: dict, errors: list[str] | None = None, *, workers: int = 1) -> list[Job]:
    jobs: list[Job] = []
    boards = [(source, token) for source, tokens in (cfg.get("boards") or {}).items()
              for token in tokens or []]
    if cfg.get("use_discovered_boards") is True:
        try:
            boards.extend(discovered_boards())
        except (sqlite3.Error, OSError) as e:
            if errors is not None:
                errors.append(f"Company directory: {e}")

    seen: set[tuple[str, str]] = set()
    unique_boards = []
    for source, token in boards:
        if isinstance(token, str):
            key = (source, token)
            if key in seen:
                continue
            seen.add(key)
        unique_boards.append((source, token))

    with httpx.Client(timeout=20, headers={"User-Agent": "jobhunter/1.0 (personal job search)"}) as c:
        def fetch_one(board):
            source, token = board
            try:
                return fetch_board(c, source, token, cfg), None
            except Exception as e:  # keep going if one board is down / wrong token
                return [], f"{source}/{token}: {e}"

        def collect(results):
            for batch, error in results:
                jobs.extend(batch)
                if error and errors is not None:
                    errors.append(error)

        if workers > 1:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                collect(pool.map(fetch_one, unique_boards))
        else:
            collect(map(fetch_one, unique_boards))
        from .discovery import discover, listing_status
        from .filters import passes
        from .dedup import unique_jobs
        from .scorer import keyword_score
        from .tracks import classify
        settings = cfg.get("search", {})
        def candidate(job):
            if not settings:
                return False
            if settings.get("requested_track") and (classify(job, cfg) or {}).get("name") != settings["requested_track"]:
                return False
            if settings.get("entry_level"):
                from .entry import eligible_listing, experience_label
                label = experience_label(job, settings.get("max_years_experience", 1))
                return (eligible_listing(job, cfg) and label is not None
                        and (label != "Experience unclear" or settings.get("include_unclear"))
                        and (not settings.get("cv_tracks_only") or classify(job, cfg)))
            return (passes(job, cfg) and keyword_score(job, cfg, classify(job, cfg))["score"]
                    >= settings.get("min_score", 55))

        if settings.get("validate_listing_pages"):
            # Bound extra requests; current feed membership remains evidence for unchecked jobs.
            eligible = sorted((j for j in jobs if candidate(j)),
                              key=lambda j: j.posted_at or datetime.min.replace(tzinfo=timezone.utc),
                              reverse=True)
            for job in eligible[:max(0, int(settings.get("validation_limit", 30)))]:
                status = listing_status(c, job.url)
                if status != "unknown":
                    job.listing_status = status
            jobs = [j for j in jobs if j.listing_status != "closed"]
        if cfg.get("google_discovery", {}).get("enabled") and not any(candidate(j) for j in jobs):
            jobs.extend(discover(c, cfg, errors if errors is not None else []))
    return list(unique_jobs(jobs))
