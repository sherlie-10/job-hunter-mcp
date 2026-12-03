from datetime import date

import pytest

from jobhunter import inbox
from jobhunter.models import Job
from jobhunter.store import Store


def test_inbox_preview_requires_approval_and_preserves_tracked_status(tmp_path, monkeypatch):
    cv = tmp_path / "cv.pdf"
    cv.write_bytes(b"sample")
    cfg = {"poll": {"db_path": str(tmp_path / "jobs.db")}, "profile": {"name": "Candidate"},
           "tracks": [{"name": "ai", "cv_path": str(cv), "skills": ["Python"]}]}
    ui = inbox.Inbox(cfg)
    job = Job("lever", "Company", "x", "<Engineer>", "https://example.org/job")
    ui.matches[job.uid] = job, {**job.short(), "track": "ai", "score": 70}
    store = Store(ui.db_path)
    calls = []
    monkeypatch.setattr(inbox, "create_draft", lambda *args: calls.append(args) or "draft-id")
    try:
        preview = ui.draft_preview(store, job.uid)
        assert "&lt;Engineer&gt;" in preview and "cv.pdf" in preview and not calls
        assert not store.seen(job.uid)
        fields = {"uid": job.uid, "recipient": "hr@example.org", "subject": "Hello", "body": "Message"}
        with pytest.raises(ValueError, match="approve"):
            ui.save_draft(store, fields)
        assert not calls
        ui.save(store, job.uid)
        store.update(job.uid, status="applied", follow_up="2026-12-03")
        assert "2026-12-03" in ui.tracked(store, followups=True)
        ui.save_draft(store, {**fields, "approved": "yes"})
        ui.save_draft(store, {**fields, "approved": "yes"})
        assert len(calls) == 1
        assert store.get(job.uid)["status"] == "applied"
        assert store.get(job.uid)["draft_id"] == "draft-id"
        monkeypatch.setattr(inbox, "search", lambda *args, **kwargs: (0, [], []))
        before = (tmp_path / "jobs.db").read_bytes()
        inbox.digest(cfg, 7, True, date(2026, 12, 3))
        assert (tmp_path / "jobs.db").read_bytes() == before
    finally:
        store.db.close()


def test_find_jobs_reuses_running_search_and_displays_results(tmp_path, monkeypatch):
    from threading import Event, Thread

    cfg = {"poll": {"db_path": str(tmp_path / "jobs.db")}, "tracks": [{"name": "ai"}]}
    ui = inbox.Inbox(cfg)
    job = Job("lever", "Company", "x", "AI Engineer", "https://example.org/job")
    started, finish = Event(), Event()
    threads = []

    def launch(**kwargs):
        worker = Thread(**kwargs)
        threads.append(worker)
        return worker

    def search(*args, **kwargs):
        started.set()
        assert finish.wait(3)
        return 1, [(job, {**job.short(), "track": "ai", "score": 70})], []

    monkeypatch.setattr(inbox, "Thread", launch)
    monkeypatch.setattr(inbox, "search", search)
    ui.refresh(7, True)
    try:
        assert started.wait(3)
        assert "Searching job boards" in ui.home()
        assert 'content="3;url=/"' in ui.home()
        ui.refresh(7, True)
        assert len(threads) == 1
    finally:
        finish.set()
        threads[0].join(3)
    assert "1 matches from 1 postings" in ui.home()
    assert "AI Engineer" in ui.home()
    assert 'http-equiv="refresh"' not in ui.home()


def test_company_directory_lists_supported_and_manual_career_pages(tmp_path, monkeypatch):
    import sqlite3

    path = tmp_path / "companies.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE companies (company, ats, career_url)")
        db.executemany("INSERT INTO companies VALUES (?, ?, ?)", [
            ("Google", "Own site", "https://www.google.com/about/careers/applications/"),
            ("Stripe", "Greenhouse", "https://boards.greenhouse.io/stripe"),
            ("Zenith", "Lever", "https://jobs.lever.co/zenith"),
        ])
    monkeypatch.setattr(inbox, "DB_PATH", path)
    full = inbox.company_directory({})
    assert "3 shown from 3 companies" in full
    assert full.index(">Google<") < full.index(">Stripe<") < full.index(">Zenith<")
    assert "Included in directory search" in full and "Open careers page" in full
    narrowed = inbox.company_directory({"view": ["product"], "letter": ["S"]})
    assert ">Stripe<" in narrowed and ">Google<" not in narrowed and ">Zenith<" not in narrowed
