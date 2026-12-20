from datetime import datetime, timedelta, timezone
from demo.app import create_app, samples, shortlist, Feed, CONFIG
from jobhunter.models import Job


class FakeFeed:
    def __init__(self):
        self.calls = 0
    def snapshot(self):
        self.calls += 1
        jobs = samples(datetime.now(timezone.utc))
        jobs[0].url = "https://jobs.lever.co/example/role"
        jobs[0].source = "lever"
        jobs[0].description += " Email private-test@example.com."
        jobs[1].url = "javascript:alert(1)"
        return jobs, 1, datetime.now(timezone.utc), False


def test_public_read_only_dashboard():
    feed = FakeFeed()
    client = create_app(feed).test_client()
    r = client.get("/")
    assert r.status_code == 200
    assert b"Junior AI Engineer" in r.data
    assert b"https://jobs.lever.co/example/role" in r.data
    assert b"private-test@example.com" not in r.data
    assert b"javascript:alert" not in r.data
    assert b"Operations Associate" not in r.data
    assert r.headers["Content-Security-Policy"].startswith("default-src 'none'")
    assert r.headers["Cache-Control"] == "no-store"
    assert client.post("/").status_code == 405
    assert client.get("/healthz").json == {"status": "ok", "mode": "read-only-demo"}
    for route in ["/config.yaml", "/token.json", "/credentials.json", "/data/jobs.db", "/gmail", "/api/draft"]:
        assert client.get(route).status_code == 404
    assert feed.calls == 1


def test_filter_and_sample_are_isolated():
    feed = FakeFeed()
    client = create_app(feed).test_client()
    result = client.get("/?mode=sample&hours=72&track=operations&location=bengaluru")
    assert result.status_code == 200
    assert b"Example Services" in result.data
    assert b"Sample mode" in result.data
    assert b"No application link" in result.data
    assert b"Example Labs" not in result.data
    assert feed.calls == 0
    assert client.get("/?hours=invalid&location=invalid&track=invalid").status_code == 200


def test_unsafe_url_and_html_escaping():
    now = datetime.now(timezone.utc)
    job = Job("lever", "<script>alert(1)</script>", "one", "Junior AI Engineer",
              "https://jobs.lever.co.evil.test/job", "Pune, India", now,
              "Python and 1 year experience")
    rows = shortlist([job], 24, "all", "india", False, now)
    assert rows[0]["url"] is None
    class BadFeed:
        def snapshot(self):
            return [job], 0, now, False
    r = create_app(BadFeed()).test_client().get("/")
    assert b"<script>alert(1)</script>" not in r.data
    assert b"&lt;script&gt;" in r.data


def test_public_config_never_uses_private_features():
    assert CONFIG["gmail"]["create_drafts"] is False
    assert CONFIG["llm"]["use_for_scoring"] is False
    assert CONFIG["google_discovery"]["enabled"] is False
    assert "poll" not in CONFIG and "profile" not in CONFIG
    assert all("cv_path" not in track for track in CONFIG["tracks"])


def test_feed_errors_are_sanitized_and_no_secret_exposed():
    def fail(*args, **kwargs):
        raise RuntimeError("example secret")
    feed = Feed(fail)
    feed.refresh()
    jobs, errors, checked, running = feed.snapshot(refresh=False)
    assert not jobs and errors > 0 and checked and not running

def test_extended_windows_and_google_link():
    from urllib.parse import parse_qs, urlsplit
    from jobhunter.discovery import google_url
    now = datetime.now(timezone.utc)
    jobs = [Job("lever", "Example", str(days), f"Junior AI Engineer {days}", 
                f"https://jobs.lever.co/example/{days}", "Pune, India",
                now - timedelta(days=days, minutes=1), "Python, 1 year experience.")
            for days in (2, 4, 6, 10, 15)]
    class OlderFeed:
        def snapshot(self):
            return jobs, 0, now, False
    client = create_app(OlderFeed()).test_client()
    for hours, count in ((24, 0), (72, 1), (120, 2), (168, 3), (336, 4), (720, 5)):
        result = client.get(f"/?hours={hours}&track=ai_engineer")
        assert result.status_code == 200
        assert f'value="{hours}" selected'.encode() in result.data
        assert len(shortlist(jobs, hours, "ai_engineer", "india", False, now)) == count
        assert result.data.count(b'<article class="job">') == count
        expected = "qdr:d" if hours == 24 else f"qdr:d{hours // 24}"
        assert parse_qs(urlsplit(google_url(["AI Engineer"], ["India"], hours)).query)["tbs"] == [expected]
    assert b"10 days ago" in result.data
    assert b"Junior AI Engineer 15" not in client.get("/?hours=336&track=ai_engineer").data
    assert b"Junior AI Engineer 15" in result.data
    assert CONFIG["search"]["max_age_minutes"] == 720 * 60


def test_workspace_is_client_only_and_public_demo_unchanged():
    feed = FakeFeed()
    client = create_app(feed).test_client()
    result = client.get("/workspace?hours=336&track=ai_engineer&unclear=1")
    assert result.status_code == 200
    for section in (b'id="profile"', b'id="tracker"', b'id="followups"', b'id="companies"', b'id="draft"'):
        assert section in result.data
    assert b"workspace.js" in result.data and b"data-job=" in result.data
    assert b"private-test@example.com" in result.data  # public posting text in workspace only
    assert "script-src 'self'" in result.headers["Content-Security-Policy"]
    assert "connect-src" not in result.headers["Content-Security-Policy"]  # default-src none
    assert client.post("/workspace", json={"cv":"secret"}).status_code == 405
    public = client.get("/?hours=336&track=ai_engineer")
    assert b"private-test@example.com" not in public.data
    assert b"data-job=" not in public.data and b"workspace.js" not in public.data
    assert b"My workspace" in public.data
    assert b'/workspace?' in result.data


def test_optional_undated_listings_are_not_misrepresented_as_fresh():
    now = datetime.now(timezone.utc)
    jobs = [
        Job("greenhouse", "Example", "1", "Applied Scientist", "https://job-boards.greenhouse.io/example/jobs/1", "Pune, India", now, "Python, 1 year experience", timestamp_kind="updated"),
        Job("lever", "Example", "2", "AI/ML Engineer", "https://jobs.lever.co/example/2", "Pune, India", None, "Python, 1 year experience"),
        Job("ashby", "Example", "3", "Machine Learning Engineer", "https://jobs.ashbyhq.com/example/3", "Pune, India", now-timedelta(days=25), "Python, 1 year experience"),
    ]
    assert not shortlist(jobs, 336, "ai_engineer", "india", True, now)
    rows = shortlist(jobs, 336, "ai_engineer", "india", True, now, include_undated=True)
    assert len(rows)==2 and all(x["freshness"]=="unknown" and x["posted"]=="Publication date unverified" for x in rows)
    rows = shortlist(jobs, 720, "ai_engineer", "india", True, now, include_undated=True)
    assert len(rows)==3 and rows[0]["freshness"]!="unknown"

def test_batched_feed_publishes_candidates_and_counts():
    now = datetime.now(timezone.utc)
    calls=[]
    def fetch(cfg, errors, workers):
        size=sum(map(len,cfg["boards"].values()))
        calls.append(size)
        return [Job("lever","Example",str(len(calls)),"AI Engineer","https://jobs.lever.co/example/"+str(len(calls)),"Pune, India",now,"Python, 1 year experience"),
                Job("lever","Example","x"+str(len(calls)),"AI Engineer","","London, UK",now,"Python, 1 year experience")]
    feed=Feed(fetch)
    feed.refresh()
    jobs, errors, checked, running=feed.snapshot(refresh=False)
    scanned,fetched=feed.progress()
    assert len(calls)>1 and max(calls)<=16
    assert scanned==sum(calls) and fetched==2*len(calls)
    assert len(jobs)==len(calls) and not errors and checked and not running
