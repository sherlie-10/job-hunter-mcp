"""One polling pass: fetch -> filter -> pick CV track -> score -> detect HR email -> draft -> notify."""
from __future__ import annotations
from datetime import datetime
from . import filters
from .dedup import unique_jobs
from .cv import read_cv_text
from .drafter import draft_email
from .emailfind import extract_apply_email
from .fetchers import fetch_all
from .models import Job
from .notify import notify
from .scorer import score_job
from .store import Store
from .tracks import classify


def process_jobs(jobs: list[Job], cfg: dict, store: Store, now: datetime | None = None,
                 dry_run: bool = False, announce: bool = True) -> list[dict]:
    search = cfg["search"]
    cv_cache: dict[str, str] = {}
    results = []
    for job in unique_jobs(jobs):
        if store.seen_alias(job):
            continue
        fresh_ok = filters.passes(job, cfg, now)
        track = classify(job, cfg) if fresh_ok else None
        if not dry_run:
            # mark everything seen so old postings never trigger later
            store.add(job, status="new" if fresh_ok else "skipped", track=track["name"] if track else None)
        if not fresh_ok or not track:
            continue
        if track["name"] not in cv_cache:
            cv_cache[track["name"]] = read_cv_text(track.get("cv_path", ""))
        cv_text = cv_cache[track["name"]]
        s = score_job(job, cfg, cv_text, track)
        hr = extract_apply_email(job.description)
        item = {**job.short(), "track": track["name"], "cv": track.get("cv_path"), "score": s["score"],
                "matched": s.get("matched", []), "gaps": s.get("gaps", []), "reason": s.get("reason", ""),
                "hr_email": hr, "draft_id": None, "freshness": filters.freshness_label(job, now)}
        if s["score"] < search.get("min_score", 55):
            if not dry_run:
                store.update(job.uid, status="low_fit", score=s["score"])
            continue
        if hr and cfg.get("gmail", {}).get("create_drafts") and not dry_run and job.listing_status != "closed":
            try:
                from .gmail import create_draft
                subject, body = draft_email(job, cfg, track, cv_text, s.get("matched"))
                item["draft_id"] = create_draft(cfg, hr, subject, body, track.get("cv_path"))
            except Exception as e:
                item["draft_error"] = str(e)
        if not dry_run:
            store.update(job.uid, status="matched", score=s["score"], hr_email=hr, draft_id=item["draft_id"])
        results.append(item)
        if announce and not dry_run:
            action = (f"Gmail draft ready ({track['name']} CV attached), review & Send" if item["draft_id"]
                      else f"email {hr} with your {track['name']} CV (draft failed/disabled)" if hr
                      else f"apply via the link with your {track['name']} CV")
            notify(f"{s['score']}% | {job.title} @ {job.company}\n{job.location}\n{job.url}\n-> {action}")
    return results


def run_once(cfg: dict, dry_run: bool = False) -> dict:
    store = Store(":memory:" if dry_run else cfg["poll"]["db_path"])
    errors: list[str] = []
    jobs = fetch_all(cfg, errors)
    matches = process_jobs(jobs, cfg, store, dry_run=dry_run)
    return {"fetched": len(jobs), "matches": matches, "errors": errors}
