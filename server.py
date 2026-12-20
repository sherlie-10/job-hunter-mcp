"""MCP server. Add to Claude Desktop / Claude Code (see README)."""
from __future__ import annotations
from mcp.server.fastmcp import FastMCP
from jobhunter import filters
from jobhunter.config import load_config
from jobhunter.cv import read_cv_text
from jobhunter.drafter import draft_email
from jobhunter.emailfind import extract_apply_email
from jobhunter.fetchers import fetch_all
from jobhunter.pipeline import run_once
from jobhunter.scorer import score_job
from jobhunter.search import search
from jobhunter.store import Store
from jobhunter.tracks import classify, get_tracks, track_by_name

mcp = FastMCP("job-hunter")
CFG = load_config()
STORE = Store(CFG["poll"]["db_path"])
CACHE: dict[str, object] = {}   # uid -> Job from the latest fetch


def _job(uid: str):
    if uid not in CACHE:
        for j in fetch_all(CFG):
            CACHE[j.uid] = j
    return CACHE.get(uid)


@mcp.tool()
def fetch_new_jobs(max_age_minutes: int = 1440, track: str | None = None, limit: int = 25) -> dict:
    """Find fresh jobs from the configured ATS boards, newest first. Each job shows which CV track
    (e.g. ai_engineer, ai_test_engineer, operations) it maps to. Optionally restrict to one track."""
    cfg = {**CFG, "search": {**CFG["search"], "max_age_minutes": max_age_minutes}}
    errors: list[str] = []
    jobs = fetch_all(cfg, errors)
    CACHE.update({j.uid: j for j in jobs})
    hits = [j for j in jobs if filters.passes(j, cfg)]
    out = []
    for j in sorted(hits, key=lambda j: j.posted_at, reverse=True):
        tr = classify(j, cfg)
        if track and tr["name"] != track:
            continue
        out.append({**j.short(), "track": tr["name"], "cv": tr.get("cv_path")})
    return {"count": len(out), "jobs": out[:limit], "board_errors": errors,
            "tracks": [t["name"] for t in get_tracks(cfg)]}


@mcp.tool()
def shortlist_jobs(days: int | None = None, track: str | None = None,
                   include_discovered: bool = False, limit: int = 25,
                   hours: int | None = None, fallback_72h: bool = False,
                   entry_level: bool = False) -> dict:
    """Rank live public postings by local keyword fit. Returns application links and CV tracks."""
    if limit < 1 or (days is not None and days < 1):
        return {"error": "days and limit must be positive"}
    try:
        fetched, matches, errors = search(CFG, track=track, days=days, hours=hours, fallback_72h=fallback_72h,
                                          entry_level=entry_level, cv_tracks_only=True, discovered=include_discovered)
    except ValueError as exc:
        return {"error": str(exc)}
    CACHE.update({job.uid: job for job, _ in matches[:limit]})
    return {"fetched": fetched, "count": len(matches), "jobs": [row for _, row in matches[:limit]],
            "board_errors": errors}


@mcp.tool()
def google_search_links(hours: int = 24) -> dict:
    """Generate manual Google ATS search links (no API key or CV sharing required)."""
    from jobhunter.discovery import google_url
    if hours not in (24, 72):
        return {"error": "hours must be 24 or 72"}
    return {t["name"]: google_url(t.get("titles", [])[:6], CFG["search"].get("locations", []), hours)
            for t in get_tracks(CFG)}


@mcp.tool()
def score_job_fit(job_uid: str) -> dict:
    """Score a job (0-100) against the CV of its track; returns matched skills, gaps, reason, HR email if any."""
    job = _job(job_uid)
    if not job:
        return {"error": "unknown job_uid; run fetch_new_jobs first"}
    tr = classify(job, CFG)
    r = score_job(job, CFG, read_cv_text(tr["cv_path"]) if tr else "", tr)
    r.update(track=tr["name"] if tr else None, hr_email_in_posting=extract_apply_email(job.description))
    return r


@mcp.tool()
def draft_hr_message(job_uid: str, recruiter_name: str | None = None, track: str | None = None) -> dict:
    """Write a short application email to the recruiter / TA specialist. Track is auto-picked from the
    job title; pass track to override (e.g. when the title is ambiguous)."""
    job = _job(job_uid)
    if not job:
        return {"error": "unknown job_uid; run fetch_new_jobs first"}
    tr = track_by_name(CFG, track) if track else (classify(job, CFG) or get_tracks(CFG)[0])
    subject, body = draft_email(job, CFG, tr, read_cv_text(tr.get("cv_path", "")), recruiter_name=recruiter_name)
    return {"to": extract_apply_email(job.description), "subject": subject, "body": body,
            "track": tr["name"], "cv_to_attach": tr.get("cv_path")}


@mcp.tool()
def create_gmail_draft(to: str, subject: str, body: str, track: str | None = None, attach_cv: bool = True) -> dict:
    """Save a Gmail DRAFT with the CV of the chosen track attached (default: first track). Never sends."""
    from jobhunter.gmail import create_draft
    tr = track_by_name(CFG, track)
    cv = tr.get("cv_path") if attach_cv else None
    return {"draft_id": create_draft(CFG, to, subject, body, cv), "cv_attached": cv, "sent": False}


@mcp.tool()
def track_application(job_uid: str, status: str = "applied", notes: str | None = None,
                      follow_up: str | None = None) -> dict:
    """Log progress. status: new|matched|applied|interview|rejected|offer|skipped. follow_up: YYYY-MM-DD."""
    job = _job(job_uid)
    if job and not STORE.seen(job_uid):
        tr = classify(job, CFG)
        STORE.add(job, status=status, track=tr["name"] if tr else None)
    ok = STORE.update(job_uid, status=status, notes=notes, follow_up=follow_up)
    return {"updated": ok, "record": STORE.get(job_uid)}


@mcp.tool()
def list_tracked(status: str | None = None, limit: int = 50) -> list[dict]:
    """List tracked jobs, optionally filtered by status."""
    return STORE.list(status, limit)


@mcp.tool()
def run_pipeline_now(dry_run: bool = True) -> dict:
    """Run one full pass (fetch, filter, score, draft, notify). dry_run=True writes nothing."""
    return run_once(CFG, dry_run=dry_run)


if __name__ == "__main__":
    mcp.run()
