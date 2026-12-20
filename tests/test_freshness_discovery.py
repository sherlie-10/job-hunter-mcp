from datetime import datetime, timedelta, timezone
import json

import httpx

from jobhunter import discovery, filters, fetchers, search
from jobhunter.dedup import unique_jobs
from jobhunter.models import Job
from jobhunter.store import Store

NOW = datetime(2026, 12, 20, 7, tzinfo=timezone.utc)
URL = "https://acme.wd1.myworkdayjobs.com/careers/job/123"


def job(age, **kwargs):
    return Job("lever", "acme", str(age), "Junior AI Engineer",
               f"https://jobs.lever.co/acme/{age}", "Pune", NOW - timedelta(hours=age),
               "Python, 0–2 years experience", **kwargs)


def config():
    return {"search": {"locations": ["pune"], "min_score": 40, "max_years_experience": 2,
                       "max_age_minutes": 1440},
            "tracks": [{"name": "ai", "titles": ["ai engineer"], "skills": ["python"]}]}


def posting(**overrides):
    data = {"@type": "JobPosting", "title": "Junior AI Engineer",
            "hiringOrganization": {"name": "Acme"}, "datePosted": NOW.isoformat(),
            "validThrough": (NOW + timedelta(days=1)).isoformat(),
            "jobLocation": {"address": {"addressLocality": "Pune", "addressCountry": "IN"}},
            "description": "<p>Python; 0–2 years experience</p>"}
    data.update(overrides)
    return '<script type="application/ld+json">' + json.dumps({"@graph": [data]}) + '</script>'


def test_freshness_boundaries_and_unknown():
    for hours, label in [(24, "within_24h"), (25, "within_72h"), (72, "within_72h"), (73, "older")]:
        assert filters.freshness_label(job(hours), NOW) == label
    assert not filters.is_fresh(job(1, timestamp_kind="updated"), 1440, NOW)
    assert not filters.is_fresh(job(-1), 1440, NOW)
    assert not filters.is_fresh(job(1, timestamp_kind="unknown"), 1440, NOW)


def test_greenhouse_updated_is_not_published():
    result = fetchers.parse_greenhouse({"jobs": [{"id": 1, "updated_at": NOW.isoformat()}]}, "a")[0]
    assert result.timestamp_kind == "updated"
    assert not filters.is_fresh(result, 1440, NOW)


def test_fresh_first_and_two_years():
    cfg = config()
    cfg["search"].update(entry_level=True, max_age_minutes=4320)
    first, older, senior = job(1), job(48), job(2)
    senior.description = "3 to 5 years experience"
    assert [j.uid for j, _ in search.rank_jobs([older, senior, first], cfg, now=NOW)] == [first.uid, older.uid]
    first.description = "2 years experience"
    assert search.rank_jobs([first], cfg, now=NOW)[0][1]["experience"] == "Stated minimum: 2 years"


def test_optional_widening(tmp_path, monkeypatch):
    cfg = config()
    cfg["poll"] = {"db_path": str(tmp_path / "jobs.db")}
    windows = []
    older = job(48)
    older.posted_at = datetime.now(timezone.utc) - timedelta(hours=48)
    def fetch(cfg, errors, *, workers):
        windows.append(cfg["search"]["max_age_minutes"])
        return [older]
    monkeypatch.setattr(search, "fetch_all", fetch)
    _, matches, _ = search.search(cfg, hours=24, fallback_72h=True)
    assert windows == [1440, 4320]
    assert matches[0][1]["freshness"] == "within_72h"


def test_cross_source_and_persistent_alias():
    j = job(1)
    duplicate = Job("google_lever", "Acme", "different", j.title, j.url + "?utm_source=google")
    assert list(unique_jobs([j, duplicate, j])) == [j]
    duplicate.posted_at = NOW
    j.timestamp_kind = "updated"
    assert list(unique_jobs([j, duplicate])) == [duplicate]
    store = Store(":memory:")
    store.add(j, status="applied")
    assert store.seen_alias(duplicate)
    assert not store.seen_alias(job(2))
    store.db.close()


def test_ats_allowlist_and_posting_validation():
    assert discovery.ats_source(URL) == "workday"
    assert discovery.ats_source("https://myworkdayjobs.com.evil.test/job") is None
    assert discovery.ats_source("https://evil.test@myworkdayjobs.com/job") is None
    assert discovery.parse_posting(posting(), URL, NOW).company == "Acme"
    expired = posting(validThrough=(NOW - timedelta(days=1)).isoformat())
    assert discovery.parse_posting(expired, URL, NOW) is None
    assert discovery.parse_posting("this job is no longer available" + posting(), URL, NOW) is None
    assert discovery.parse_posting("<html>All jobs</html>", URL, NOW) is None
    assert discovery.parse_posting(posting(), URL, NOW).description.startswith("Python")


def test_validation_http_status():
    for status, expectation in [(404, "closed"), (410, "closed"), (403, "unknown"),
                                (302, "unknown"), (200, "page_reachable")]:
        with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(status))) as client:
            assert discovery.listing_status(client, URL) == expectation


def test_google_fallback_mocked(monkeypatch):
    monkeypatch.setenv("SERPER_API_KEY", "test-key")
    cfg = config()
    cfg.update(google_discovery={"enabled": True})
    requests = []
    def handle(request):
        requests.append(request)
        if request.url.host == "google.serper.dev":
            assert request.method == "POST"
            assert json.loads(request.content)["tbs"] == "qdr:d"
            return httpx.Response(200, json={"organic": [{"link": URL}, {"link": URL},
                                                         {"link": "https://evil.test"}]})
        assert request.method == "GET" and str(request.url) == URL
        assert "x-api-key" not in request.headers
        return httpx.Response(200, text=posting())
    errors = []
    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        jobs = discovery.discover(client, cfg, errors)
    assert len(jobs) == 1 and not errors and len(requests) == 2
    assert jobs[0].source == "google_workday"
    assert "qdr%3Ad3" in discovery.google_url(["AI Engineer"], ["Pune"], 72)


def test_recruitee_direct():
    data = {"offers": [
        {"id": 5, "slug": "junior-role", "title": "Junior AI Engineer",
         "city": "Pune", "published_at": NOW.isoformat(), "description": "<p>Python</p>"},
        {"id": 6, "slug": "closed", "status": "closed"},
    ]}
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, json=data))) as client:
        jobs = fetchers.fetch_board(client, "recruitee", "acme")
    assert len(jobs) == 1 and jobs[0].source == "recruitee"
    assert jobs[0].posted_at == NOW


def test_fetch_all_fallback_only_when_no_matching_direct(monkeypatch):
    from jobhunter import discovery
    direct = job(1)
    direct.posted_at = datetime.now(timezone.utc)
    cfg = config()
    cfg.update(boards={"lever": ["acme"]}, google_discovery={"enabled": True})
    calls = []
    monkeypatch.setattr(discovery, "discover", lambda c, cfg, errors: calls.append(True) or [])
    monkeypatch.setattr(fetchers, "fetch_board", lambda *args: [direct])
    assert fetchers.fetch_all(cfg) == [direct]
    assert not calls
    direct.description = "5+ years of experience"
    fetchers.fetch_all(cfg)
    assert calls == [True]


def test_mock_draft_still_works_and_dry_run_never_drafts(monkeypatch):
    from jobhunter import pipeline, gmail
    cfg = config()
    cfg["gmail"] = {"create_drafts": True}
    cfg["profile"] = {"name": "Example", "email": "example@example.com"}
    cfg["tracks"][0]["cv_path"] = "example.pdf"
    j = job(1)
    j.description += ". To apply, send your resume to careers@acme.io."
    calls = []
    monkeypatch.setattr(gmail, "create_draft", lambda *args: calls.append(args) or "mock-draft")
    monkeypatch.setattr(pipeline, "draft_email", lambda *args: ("Subject", "Body"))
    store = Store(":memory:")
    assert pipeline.process_jobs([j], cfg, store, NOW, dry_run=True)[0]["draft_id"] is None
    assert not calls and not store.seen(j.uid)
    assert pipeline.process_jobs([j], cfg, store, NOW, announce=False)[0]["draft_id"] == "mock-draft"
    assert calls[0][-1] == "example.pdf"
    assert pipeline.process_jobs([j], cfg, store, NOW, announce=False) == []
    assert len(calls) == 1
    store.db.close()
