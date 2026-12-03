import sqlite3

import httpx
import pytest

from jobhunter import company_discovery as discovery
from jobhunter import fetchers


@pytest.mark.parametrize(("ats", "url", "expected"), [
    ("Greenhouse", "https://job-boards.greenhouse.io/acme/?x=1", "acme"),
    ("Greenhouse", "https://boards.greenhouse.io/acme", "acme"),
    ("Lever", "https://jobs.lever.co/acme_1", "acme_1"),
    ("Ashby", "https://jobs.ashbyhq.com/acme-inc", "acme-inc"),
    ("SmartRecruiters", "https://careers.smartrecruiters.com/AcmeInc", "AcmeInc"),
    ("Lever", "https://jobs.lever.co.evil.example/acme", None),
    ("Lever", "https://jobs.lever.co@evil.example/acme", None),
    ("Lever", "https://jobs.lever.co:443/acme", None),
    ("Lever", "https://jobs.lever.co//acme", None),
    ("Lever", "https://jobs.lever.co/acme/posting-id", None),
    ("Lever", "https://jobs.lever.co/%2e%2e", None),
    ("Lever", "https://jobs.lever.co/", None),
    ("Lever", "https://jobs.lever.co/ac\tme", None),
    ("Lever", "https://[bad/acme", None),
    ("Lever", "ftp://jobs.lever.co/acme", None),
    ("Ashby", "https://jobs.lever.co/acme", None),
    ("Workday", "https://acme.wd1.myworkdayjobs.com/Careers", "acme/Careers"),
])
def test_identify_board(ats, url, expected):
    assert discovery.identify_board(url, ats) == expected


def test_refresh_search_and_upsert(tmp_path, monkeypatch):
    db = tmp_path / "companies.db"
    html = """
    <table>
      <tr><th>Company</th><th>Cities</th><th>Roles</th><th>ATS</th></tr>
      <tr><td><a href="https://jobs.lever.co/acme">Acme</a></td>
          <td>Pune, Mumbai</td><td>8</td><td>Lever</td></tr>
      <tr><td><a href="https://example.com/careers">Bad Board</a></td>
          <td>Pune</td><td>—</td><td>Lever</td></tr>
      <tr><td><a href="https://example.com/jobs">Custom</a></td>
          <td>Mumbai</td><td>2</td><td>Own site</td></tr>
      <tr><td><a href="/jobs">Relative link</a></td>
          <td>Pune</td><td>4</td><td>Lever</td></tr>
      <tr><td>Incomplete</td></tr>
    </table>
    """

    def response(url, **kwargs):
        return httpx.Response(200, text=html, request=httpx.Request("GET", url))

    monkeypatch.setattr(discovery.httpx, "get", response)
    monkeypatch.setattr(discovery, "DB_PATH", db)
    companies = discovery.fetch_companies()
    assert [(row["company"], row["support_status"]) for row in companies] == [
        ("Acme", "supported"), ("Bad Board", "invalid-board"), ("Custom", "site-specific")
    ]
    assert companies[0]["tech_roles"] == 8
    assert companies[1]["board_identifier"] is None
    assert companies[1]["tech_roles"] is None

    assert discovery.refresh_directory() == 3
    discovery.save_companies([{**companies[0], "tech_roles": 10}], db)
    assert len(discovery.search_companies()) == 3
    rows = discovery.search_companies(query="cm", ats="Lever", city="Mumbai", limit=1)
    assert [(row["company"], row["tech_roles"]) for row in rows] == [("Acme", 10)]
    assert list(discovery.discovered_boards()) == [("lever", "acme")]


def test_fetch_all_uses_valid_discovered_boards_only_when_enabled(tmp_path, monkeypatch):
    db = tmp_path / "companies.db"
    monkeypatch.setattr(discovery, "DB_PATH", db)
    discovery.init_database(db)
    with sqlite3.connect(db) as conn:
        conn.executemany(
            "INSERT INTO companies (company, ats, career_url, board_identifier, support_status)"
            " VALUES (?, ?, ?, ?, 'supported')",
            [
                ("Acme", "Lever", "https://jobs.lever.co/acme", "acme"),
                ("Other", "Lever", "https://jobs.lever.co/other", "stale"),
                ("Bad", "Lever", "https://example.com/bad", "bad"),
                ("Unsupported", "Workday", "https://example.com/careers", "careers"),
            ],
        )

    requests = []

    def handle(request):
        requests.append(str(request.url))
        payload = [{"id": "job1", "text": "Engineer", "hostedUrl": "https://example.com/job"}]
        return httpx.Response(200, json=payload)

    client_type = httpx.Client
    monkeypatch.setattr(fetchers.httpx, "Client", lambda **kwargs:
                        client_type(transport=httpx.MockTransport(handle), **kwargs))
    cfg = {"boards": {"lever": ["acme"]}}
    assert [job.company for job in fetchers.fetch_all(cfg)] == ["acme"]
    assert requests == ["https://api.lever.co/v0/postings/acme?mode=json"]

    requests.clear()
    cfg["use_discovered_boards"] = True
    assert [job.company for job in fetchers.fetch_all(cfg)] == ["acme", "other"]
    assert requests == [
        "https://api.lever.co/v0/postings/acme?mode=json",
        "https://api.lever.co/v0/postings/other?mode=json",
    ]


def test_missing_directory_keeps_configured_boards(tmp_path, monkeypatch):
    db = tmp_path / "missing.db"
    monkeypatch.setattr(discovery, "DB_PATH", db)
    calls = []

    def fetch_board(client, source, token, cfg):
        calls.append((source, token))
        return []

    monkeypatch.setattr(fetchers, "fetch_board", fetch_board)
    errors = []
    fetchers.fetch_all({"boards": {"ashby": ["acme"]}, "use_discovered_boards": True}, errors)
    assert calls == [("ashby", "acme")]
    assert len(errors) == 1 and errors[0].startswith("Company directory:")
    assert not db.exists()


def test_smartrecruiters_ignores_offsite_detail_reference():
    requests = []

    def handle(request):
        requests.append(request.url.host)
        return httpx.Response(200, json={
            "content": [{"id": "1", "name": "Engineer", "ref": "https://example.com/detail"}],
            "totalFound": 1,
        })

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        jobs = fetchers.fetch_board(client, "smartrecruiters", "Acme")
    assert [job.title for job in jobs] == ["Engineer"]
    assert requests == ["api.smartrecruiters.com"]
