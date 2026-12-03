from datetime import datetime, timedelta, timezone

from jobhunter import pipeline, search
from jobhunter.models import Job
from jobhunter.store import Store


def test_shortlist_ranks_filters_and_preserves_application_status():
    now = datetime(2026, 12, 3, tzinfo=timezone.utc)
    cfg = {
        "search": {"locations": ["pune"], "max_age_minutes": 60, "min_score": 55},
        "tracks": [{"name": "ai", "titles": ["ai engineer"], "skills": ["python", "sql", "rag"],
                    "cv_path": "AI.pdf"}],
    }

    def job(uid, title, description, minutes=15, location="Pune", url="https://example.com/job"):
        return Job("lever", "acme", uid, title, url, location, now - timedelta(minutes=minutes), description)

    stronger = job("1", "AI Engineer <script>", "Python SQL RAG")
    weaker = job("2", "AI Engineer", "Python SQL", url="javascript:alert(1)")
    matches = search.rank_jobs([
        weaker, stronger, stronger, job("3", "AI Engineer", "Python SQL", minutes=61),
        job("4", "AI Engineer", "Python SQL", location="London"),
        job("5", "AI Engineer", "Python"), job("6", "Recruiter", "Python SQL RAG"),
    ], cfg, now=now)

    assert [row["uid"] for _, row in matches] == [stronger.uid, weaker.uid]
    assert matches[0][1]["cv"] == "AI.pdf"
    store = Store(":memory:")
    try:
        assert search.save_matches(store, matches) == 2
        assert store.update(stronger.uid, status="applied", notes="Submitted online")
        assert search.save_matches(store, matches) == 0
        assert store.get(stronger.uid)["status"] == "applied"
        assert store.get(stronger.uid)["notes"] == "Submitted online"
    finally:
        store.db.close()

    report = search.render_report([row for _, row in matches], fetched=6, total=2, errors=["<unsafe>"])
    assert "<script>" not in report
    assert "javascript:" not in report
    assert "&lt;unsafe&gt;" in report


def test_pipeline_dry_run_does_not_notify(monkeypatch):
    now = datetime(2026, 12, 3, tzinfo=timezone.utc)
    cfg = {"search": {"min_score": 40}, "tracks": [{"name": "ai", "titles": ["ai engineer"]}]}
    job = Job("lever", "acme", "id", "AI Engineer", "https://example.com", posted_at=now)
    notifications = []
    monkeypatch.setattr(pipeline, "notify", notifications.append)
    store = Store(":memory:")
    try:
        assert len(pipeline.process_jobs([job], cfg, store, now=now, dry_run=True)) == 1
        assert not store.seen(job.uid)
        assert notifications == []
    finally:
        store.db.close()


def test_search_reads_tracker_and_hides_applied_jobs(tmp_path, monkeypatch):
    db = str(tmp_path / "jobs.db")
    posted = datetime.now(timezone.utc)
    applied = Job("lever", "acme", "1", "AI Engineer", "https://example.com/1", posted_at=posted)
    fresh = Job("lever", "acme", "2", "AI Engineer", "https://example.com/2", posted_at=posted)
    store = Store(db)
    try:
        store.add(applied, status="applied")
    finally:
        store.db.close()
    original = (tmp_path / "jobs.db").read_bytes()
    cfg = {"poll": {"db_path": db}, "search": {"min_score": 40},
           "tracks": [{"name": "ai", "titles": ["ai engineer"]}]}

    def fetch(cfg, errors, *, workers):
        assert cfg["use_discovered_boards"] is True
        assert workers == 6
        return [applied, fresh]

    monkeypatch.setattr(search, "fetch_all", fetch)
    fetched, matches, errors = search.search(cfg, discovered=True)
    assert fetched == 2 and not errors
    assert [job.uid for job, _ in matches] == [fresh.uid]
    assert (tmp_path / "jobs.db").read_bytes() == original


def test_entry_mode_across_domains_and_indian_locations():
    now = datetime(2026, 12, 3, tzinfo=timezone.utc)
    cfg = {"search": {"entry_level": True, "all_india": True, "min_score": 90},
           "tracks": [{"name": "ai", "titles": ["ai engineer"], "skills": ["python"]}]}

    def job(uid, title, description, city="Kolkata"):
        return Job("lever", "acme", uid, title, "https://example.com/job", city, now, description)

    jobs = [
        job("1", "Finance Analyst", "Experience: 0–1 years."),
        job("2", "Graduate Associate", ""),
        job("3", "Junior AI Engineer", "Requires 2 years of experience."),
        job("4", "Graduate Analyst", "Campus-only recruitment."),
        job("5", "Graduate Associate", "", "Indiana"),
        job("6", "Finance Analyst", ""),
        job("7", "AI Engineer", "Work experience: 1 to 2 years."),
    ]
    rows = {item.job_id: row for item, row in search.rank_jobs(jobs, cfg, now=now)}
    assert set(rows) == {"1", "2", "7"}
    assert rows["1"]["track"] is None
    assert rows["7"]["track"] == "ai"
    assert rows["7"]["experience"] == "Stated minimum: 1 year"
    cfg["search"]["include_unclear"] = True
    matches = search.rank_jobs(jobs, cfg, now=now)
    assert matches[-1][0].job_id == "6"
    assert matches[-1][1]["experience"] == "Experience unclear"


def test_extra_company_board_urls_validation():
    import pytest

    assert search.extra_board_keys("https://jobs.lever.co/acme\nhttps://jobs.ashbyhq.com/product") == {
        "lever": ["acme"], "ashby": ["product"]
    }
    with pytest.raises(ValueError, match="full board URLs"):
        search.extra_board_keys("https://jobs.lever.co.example.com/acme")
