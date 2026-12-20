from datetime import datetime, timedelta, timezone
import yaml
from jobhunter import filters
from jobhunter.drafter import template_email
from jobhunter.emailfind import extract_apply_email
from jobhunter.fetchers import parse_ashby, parse_greenhouse, parse_lever, parse_smartrecruiters, html_to_text
from jobhunter.gmail import build_message
from jobhunter.models import Job
from jobhunter.pipeline import process_jobs
from jobhunter.scorer import keyword_score
from jobhunter.tracks import classify
from jobhunter.store import Store
from pathlib import Path

NOW = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)
CFG = yaml.safe_load(open(Path(__file__).parent.parent / "config.example.yaml"))
CFG["gmail"]["create_drafts"] = False


def job(title="AI Engineer", mins_ago=20, loc="Pune, India", desc="Python LLM RAG evaluation. 1 year of experience."):
    return Job("greenhouse", "acme", title.replace(" ", "-") + str(mins_ago), title, "https://x/y", loc,
               NOW - timedelta(minutes=mins_ago), desc)


def test_fresh_and_stale():
    assert filters.passes(job(mins_ago=20), CFG, NOW)
    assert not filters.passes(job(mins_ago=1441), CFG, NOW)


def test_senior_and_experience_rejected():
    assert not filters.passes(job("Senior AI Engineer"), CFG, NOW)
    assert not filters.passes(job(desc="Requires 5+ years of experience in ML"), CFG, NOW)
    assert filters.passes(job(desc="0-2 years experience"), CFG, NOW)


def test_location():
    assert not filters.passes(job(loc="Berlin, Germany"), CFG, NOW)
    assert filters.passes(job(loc="Remote - India"), CFG, NOW)


def test_email_detection():
    t = "To apply, please send your resume to careers@acme.io. Questions: privacy@acme.io"
    assert extract_apply_email(t) == "careers@acme.io"
    assert extract_apply_email("Contact noreply@acme.io about nothing") is None
    assert extract_apply_email("Apply at https://acme.io/jobs") is None


def test_scoring_prefers_match():
    j = job()
    good = keyword_score(j, CFG, classify(j, CFG))["score"]
    bad = keyword_score(job("Plumber", desc="pipes"), CFG)["score"]
    assert good > 55 > bad


def test_parsers():
    gh = parse_greenhouse({"jobs": [{"id": 1, "title": "T", "absolute_url": "u", "location": {"name": "Pune"},
                                     "updated_at": "2026-12-02T09:50:00Z", "content": "&lt;p&gt;Hi&lt;/p&gt;"}]}, "acme")
    assert gh[0].description == "Hi" and gh[0].posted_at.minute == 50
    lv = parse_lever([{"id": "a", "text": "T", "hostedUrl": "u", "createdAt": 1764669600000,
                       "categories": {"location": "Pune"}, "descriptionPlain": "d"}], "acme")
    assert lv[0].posted_at.tzinfo is not None
    ab = parse_ashby({"jobs": [{"id": "z", "title": "T", "jobUrl": "u", "publishedAt": "2026-12-02T09:55:00.000+00:00",
                                "location": "Remote", "descriptionPlain": "d"}]}, "acme")
    assert ab[0].posted_at.minute == 55
    assert html_to_text("<ul><li>a</li><li>b</li></ul>") == "a\n b"


def test_gmail_message_has_cv(tmp_path):
    cv = tmp_path / "cv.pdf"
    cv.write_bytes(b"%PDF-1.4 test")
    m = build_message("hr@acme.io", "Subj", "Body", cv)
    assert any(p.get_filename() == "cv.pdf" for p in m.iter_attachments())


def test_template_email():
    s, b = template_email(job(), CFG, classify(job(), CFG), ["python", "rag"], "Priya")
    assert "Priya" in b and "AI Engineer" in s and CFG["profile"]["name"] in b


def test_pipeline_dedupes_and_ignores_old(capsys):
    store = Store(":memory:")
    jobs = [job(mins_ago=10), job("Backend Engineer", mins_ago=500, desc="python")]
    r1 = process_jobs(jobs, CFG, store, NOW)
    r2 = process_jobs(jobs, CFG, store, NOW)
    assert len(r1) == 1 and r2 == []
    assert store.list("matched")[0]["score"] >= 55
    assert store.update(r1[0]["uid"], status="applied", notes="sent")


def test_track_classification():
    names = lambda t: (classify(job(t), CFG) or {}).get("name")
    assert names("AI Engineer") == "ai_engineer"
    assert names("Generative AI Engineer, Early Career") == "ai_engineer"
    assert names("AI Test Engineer") == "ai_test_engineer"
    assert names("SDET I") == "ai_test_engineer"
    assert names("Operations Associate") == "operations"
    assert names("Claims Process Associate") == "operations"
    assert names("Plumber") is None
    assert names("Senior Operations Associate") == "operations"   # classified, but filtered out below
    assert not filters.passes(job("Senior Operations Associate", desc="ops"), CFG, NOW)
    assert filters.passes(job("Operations Associate", desc="claims and excel"), CFG, NOW)


def test_each_track_attaches_its_own_cv():
    store = Store(":memory:")
    jobs = [job("AI Engineer"), job("AI Test Engineer", desc="llm evaluation regression testing python"),
            job("Operations Associate", desc="claims insurance process reporting excel sla")]
    res = process_jobs(jobs, CFG, store, NOW, announce=False)
    cvs = {r["track"]: r["cv"] for r in res}
    assert cvs == {track["name"]: track["cv_path"] for track in CFG["tracks"]}
    assert len(set(cvs.values())) == 3
    assert {r["track"] for r in store.list("matched")} == {"ai_engineer", "ai_test_engineer", "operations"}


def test_smartrecruiters_parser():
    parsed = parse_smartrecruiters({"content": [{
        "id": "123", "name": "AI Engineer", "applyUrl": "https://apply.example/job/123",
        "location": {"city": "Pune", "region": "Maharashtra", "country": "India"},
        "releasedDate": "2026-12-02T09:30:00Z",
        "jobAd": {"jobDescription": "<p>Python and LLM evaluation</p>",
                  "qualifications": "<p>1 year experience</p>"}
    }]}, "example")
    assert len(parsed) == 1
    assert parsed[0].source == "smartrecruiters"
    assert parsed[0].title == "AI Engineer"
    assert parsed[0].location == "Pune, Maharashtra, India"
    assert parsed[0].posted_at.minute == 30
    assert "LLM evaluation" in parsed[0].description


def test_smartrecruiters_description_uses_real_newlines():
    parsed = parse_smartrecruiters({"content": [{
        "id": "1",
        "name": "QA Engineer",
        "location": {"city": "Pune", "country": "in"},
        "jobAd": {
            "jobDescription": "Build things",
            "qualifications": "Python skills",
        },
    }]}, "acme")
    desc = parsed[0].description
    assert "Build things" in desc
    assert "Python skills" in desc
    assert "\n" in desc
    assert "\\n" not in desc


class FakeClient:
    """Pretends to be httpx.Client and records every detail request."""

    def __init__(self):
        self.detail_calls = []

    def get(self, url, params=None, *, follow_redirects=False):
        client = self

        class Resp:
            def raise_for_status(self):
                pass

            def json(self):
                if params is not None:
                    fresh = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
                    return {"totalFound": 2, "content": [
                        {"id": "1", "name": "AI Engineer", "releasedDate": fresh,
                         "location": {"city": "Pune", "country": "India"},
                         "ref": "https://api.smartrecruiters.com/v1/companies/acme/postings/1"},
                        {"id": "2", "name": "Senior Backend Engineer", "releasedDate": fresh,
                         "location": {"city": "Pune", "country": "India"},
                         "ref": "https://api.smartrecruiters.com/v1/companies/acme/postings/2"},
                    ]}
                client.detail_calls.append(url)
                return {"jobAd": {"jobDescription": "<p>Python LLM RAG</p>"}}

        return Resp()


def test_smartrecruiters_skips_detail_requests_for_filtered_jobs():
    from jobhunter.fetchers import fetch_board
    client = FakeClient()
    jobs = fetch_board(client, "smartrecruiters", "acme", CFG)
    assert client.detail_calls == ["https://api.smartrecruiters.com/v1/companies/acme/postings/1"]
    assert [j.title for j in jobs] == ["AI Engineer"]
    assert "Python LLM RAG" in jobs[0].description


def test_smartrecruiters_without_cfg_fetches_all_details():
    from jobhunter.fetchers import fetch_board
    client = FakeClient()
    jobs = fetch_board(client, "smartrecruiters", "acme")
    assert len(client.detail_calls) == 2
    assert len(jobs) == 2
