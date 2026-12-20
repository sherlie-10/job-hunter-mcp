"""Public, read-only portfolio demo. Never loads local config, CVs, DBs or secrets."""
from __future__ import annotations

import copy
import threading
import time
from datetime import datetime, timedelta, timezone
from flask import Flask, render_template, request, jsonify, session

from jobhunter.discovery import ats_source, google_url
from jobhunter.fetchers import fetch_all
from jobhunter.models import Job
from jobhunter.emailfind import extract_apply_email
from jobhunter.search import rank_jobs
from jobhunter.entry import eligible_listing, experience_label, experience_evidence
from jobhunter.tracks import classify
from jobhunter.dedup import unique_jobs
from demo.auth import install_auth
from demo.evaluation import evaluate
from demo.company_directory import configured_boards, company_directory

TRACKS = {
    "ai_engineer": ("AI Engineering", ["ai engineer", "genai", "generative ai", "llm engineer", "machine learning engineer", "ml engineer", "ai developer", "ai solutions", "prompt engineer", "nlp engineer", "applied scientist", "data scientist", "AI/ML", "AI ML", "artificial intelligence", "machine learning", "AI software", "AI specialist", "AI consultant", "agentic ai", "LLM developer", "AI research engineer", "computer vision engineer", "MLOps engineer", "deep learning", "AI application", "AI associate", "AI/ ML", "AI & ML", "AI and ML"], ["python", "llm", "rag", "langchain", "sql", "vector database", "api", "machine learning"]),
    "ai_test_engineer": ("QA & AI Evaluation", ["ai qa", "ai test", "ai evaluation", "llm evaluation", "qa engineer", "quality engineer", "test engineer", "sdet", "quality assurance", "test automation"], ["python", "sql", "api testing", "postman", "test automation", "regression testing", "llm evaluation", "test cases"]),
    "operations": ("Operations", ["operations associate", "operations analyst", "operations specialist", "operations executive", "process associate", "process executive", "claims", "business operations", "operations coordinator", "customer operations"], ["excel", "operations", "claims", "reporting", "compliance", "documentation", "process", "quality"]),
}
LOCATIONS = {
    "india": ("India", []),
    "pune": ("Pune / PCMC", ["pune", "pimpri-chinchwad", "pcmc"]),
    "remote": ("Remote India", ["india"]),
    "bengaluru": ("Bengaluru", ["bengaluru", "bangalore"]),
    "hyderabad": ("Hyderabad", ["hyderabad"]),
    "mumbai": ("Mumbai", ["mumbai"]),
    "chennai": ("Chennai", ["chennai"]),
    "delhi": ("Delhi NCR", ["delhi", "gurugram", "gurgaon", "noida"]),
}
# Fixed, public boards only. No caller-supplied URLs or tokens.
BOARDS = configured_boards()
WINDOWS = {24: "Last 24 hours", 72: "Last 3 days (72 hours)", 120: "Last 5 days",
           168: "Last 7 days (1 week)", 336: "Last 14 days (2 weeks)", 720: "Last 30 days"}
CONFIG = {
    "tracks": [{"name": key, "titles": value[1], "skills": value[2]} for key, value in TRACKS.items()],
    "boards": BOARDS,
    "search": {"entry_level": True, "all_india": True, "cv_tracks_only": True,
               "include_unclear": True, "max_years_experience": 2, "max_age_minutes": max(WINDOWS) * 60,
               "validate_listing_pages": True, "validation_limit": 2, "include_unknown_dates": True,
               "max_pages_per_board": 4, "max_detail_requests_per_board": 12},
    "google_discovery": {"enabled": False},
    "gmail": {"create_drafts": False},
    "llm": {"use_for_scoring": False},
}
TTL_SECONDS = 900


class Feed:
    """Single background refresh; requests never fetch arbitrary URLs."""
    def __init__(self, fetcher=fetch_all):
        self.fetcher = fetcher
        self.lock = threading.Lock()
        self.jobs = []
        self.errors = 0
        self.checked = None
        self.last_attempt = None
        self.running = False
        self.scanned = 0
        self.fetched_count = 0

    def progress(self):
        with self.lock:
            return self.scanned, self.fetched_count

    def snapshot(self, refresh=True):
        with self.lock:
            if refresh and not self.running and (self.last_attempt is None or time.monotonic() - self.last_attempt >= TTL_SECONDS):
                self.running = True
                self.last_attempt = time.monotonic()
                threading.Thread(target=self.refresh, daemon=True).start()
            return list(self.jobs), self.errors, self.checked, self.running

    def refresh(self):
        # Fetch in finite chunks; continually publish partial results instead of waiting for
        # hundreds of boards. Retain only India/early-career candidates for memory safety.
        # Round-robin sources so first results include Lever/Ashby/SmartRecruiters, not just Greenhouse.
        groups = [list((source, token) for token in tokens) for source, tokens in BOARDS.items()]
        pairs = [group[i] for i in range(max(map(len, groups), default=0)) for group in groups if i < len(group)]
        collected, errors, fetched = [], 0, 0
        with self.lock:
            self.scanned = 0
        try:
            for start in range(0, len(pairs), 16):
                chunk = pairs[start:start+16]
                cfg = copy.deepcopy(CONFIG)
                cfg["boards"] = {}
                for source, token in chunk:
                    cfg["boards"].setdefault(source, []).append(token)
                failures = []
                try:
                    batch = self.fetcher(cfg, failures, workers=6)
                except Exception:
                    batch, failures = [], ["failed"] * len(chunk)
                fetched += len(batch)
                errors += len(failures)
                now = datetime.now(timezone.utc)
                for job in batch:
                    if (eligible_listing(job, CONFIG, now) and classify(job, CONFIG)
                            and experience_label(job, 2) is not None):
                        job.description = job.description[:16000]
                        collected.append(job)
                collected = list(unique_jobs(collected))
                with self.lock:
                    self.jobs = list(collected)
                    self.errors = errors
                    self.scanned = start + len(chunk)
                    self.fetched_count = fetched
                    self.checked = now
        finally:
            with self.lock:
                self.running = False
                self.checked = datetime.now(timezone.utc)


def samples(now):
    # Fully invented, isolated demonstration records; never link to an application.
    return [
        Job("sample", "Example Labs", "1", "Junior AI Engineer", "", "Pune, India",
            now - timedelta(hours=4), "Python, LLM, RAG, SQL. 0–2 years experience.", listing_status="sample"),
        Job("sample", "Example Quality", "2", "Associate QA Engineer", "", "Remote India",
            now - timedelta(hours=12), "Python, SQL, API testing, Postman, test cases. 1 year experience.", listing_status="sample"),
        Job("sample", "Example Services", "3", "Operations Associate", "", "Bengaluru, India",
            now - timedelta(hours=36), "Excel, operations, reporting, documentation. Freshers welcome.", listing_status="sample"),
    ]


def shortlist(jobs, hours, track, location, include_unclear, now, workspace=False, include_undated=False):
    cfg = copy.deepcopy(CONFIG)
    cfg["search"].update(max_age_minutes=hours * 60, include_unclear=include_unclear, include_unknown_dates=include_undated)
    if location != "india":
        cfg["search"].update(all_india=False, locations=LOCATIONS[location][1])
    if location == "remote":
        jobs = [j for j in jobs if "remote" in j.location.lower()]
    ranked = rank_jobs(jobs, cfg, track=None if track == "all" else track, now=now)
    ranked.sort(key=lambda pair: pair[1]["freshness"] == "unknown")
    # Only fields safe to show to the public. No descriptions, emails, CV paths, or DB records.
    rows = []
    for job, row in ranked[:250]:
        rows.append({"title": job.title, "company": job.company, "location": job.location,
                     "track": TRACKS[row["track"]][0], "score": row["score"], "matched": row["matched"],
                     "experience": row["experience"], "freshness": row["freshness"],
                     "age_days": max(0, (now - job.posted_at).days) if job.posted_at else None,
                     "posted": job.posted_at.strftime("%d %b %Y, %H:%M UTC") if row["freshness"] != "unknown" else "Publication date unverified",
                     "source": job.source, "status": job.listing_status,
                     "url": job.url if ats_source(job.url) else None})
        if workspace:
            rows[-1].update(uid=job.uid, track_id=row["track"],
                            description=job.description[:16000],
                            experience_evidence=experience_evidence(job),
                            recruiter=extract_apply_email(job.description) if job.source != "sample" else None)
    return rows


def create_app(feed=None, auth_settings=None, oauth_client=None):
    app = Flask(__name__)
    cache = feed if feed is not None else Feed()
    install_auth(app, auth_settings, oauth_client)

    @app.after_request
    def headers(response):
        response.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'" + ("; script-src 'self'" if request.path == "/workspace" else "")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/healthz")
    def health():
        return jsonify(status="ok", mode="read-only-demo")

    @app.get("/engineering")
    def engineering():
        return render_template("engineering.html", results=evaluate(),
                               board_count=sum(len(v) for v in BOARDS.values()),
                               source_count=len(BOARDS), windows=WINDOWS)

    @app.get("/api/status")
    def api_status():
        jobs, errors, checked, loading = cache.snapshot(refresh=False) if isinstance(cache, Feed) else cache.snapshot()
        scanned, fetched_count = cache.progress() if isinstance(cache, Feed) else (0, len(jobs))
        return jsonify(scanned_boards=scanned, fetched_candidates=len(jobs), configured_boards=sum(len(v) for v in BOARDS.values()), sources=len(BOARDS),
                       fetched=fetched_count, fetch_errors=errors, refreshing=loading,
                       checked_at=checked.isoformat() if checked else None)

    @app.get("/")
    @app.get("/workspace")
    def home():
        workspace = request.path == "/workspace"
        route = "/workspace" if workspace else "/"
        hours = request.args.get("hours", default=24, type=int)
        if hours not in WINDOWS:
            hours = 24
        track = request.args.get("track", "all")
        if track not in TRACKS:
            track = "all"
        loc = request.args.get("location", "india")
        if loc not in LOCATIONS:
            loc = "india"
        include = request.args.get("unclear") == "1"
        include_undated = request.args.get("undated", "1" if workspace else "0") == "1"
        sample = request.args.get("mode") == "sample"
        now = datetime.now(timezone.utc)
        if sample:
            jobs, errors, checked, loading = samples(now), 0, None, False
        else:
            jobs, errors, checked, loading = cache.snapshot()
        scanned, fetched_count = cache.progress() if isinstance(cache, Feed) and not sample else (0, len(jobs))
        results = shortlist(jobs, hours, track, loc, include, now, workspace=workspace, include_undated=include_undated)
        selected_titles = TRACKS[track][1][:6] if track != "all" else ["AI Engineer", "QA Engineer", "Operations Associate"]
        search_locs = LOCATIONS[loc][1] or ["India"]
        if loc == "remote":
            search_locs = ["remote India"]
        link = google_url(selected_titles, search_locs, hours)
        return render_template("index.html", rows=results, fetched=fetched_count, errors=errors, scanned=scanned,
                               include_undated=include_undated, fresh_count=sum(r["freshness"]!="unknown" for r in results),
                               checked=checked, loading=loading, hours=hours, track=track,
                               loc=loc, include=include, sample=sample, tracks=TRACKS,
                               locations=LOCATIONS, board_count=sum(len(v) for v in BOARDS.values()),
                               google_link=link, windows=WINDOWS, workspace=workspace, route=route,
                               companies=company_directory(selected_titles, search_locs, hours) if workspace else [], auth_mode=app.config["WORKSPACE_AUTH"],
                               logout_csrf=session.get("logout_csrf", ""),
                               wider_hours=next((value for value in WINDOWS if value > hours), None))
    return app


app = create_app()
