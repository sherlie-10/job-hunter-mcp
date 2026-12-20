from urllib.parse import urlsplit, parse_qs
from demo.company_directory import company_directory, configured_boards
from demo.app import create_app, BOARDS

def test_catalog_covers_sectors_and_uses_safe_links():
    rows = company_directory(["AI Engineer"], ["Pune"], 168)
    assert len(rows) == 672
    assert len({x["name"].casefold() for x in rows}) == len(rows)
    assert rows == sorted(rows, key=lambda x: x["name"].casefold())
    assert len({x["category"] for x in rows}) == 8
    assert sum(x["coverage"] == "auto" for x in rows) == 317
    assert {"Infosys", "Deloitte", "Barclays", "Nagarro", "Genpact", "Sarvam AI"} <= {x["name"] for x in rows}
    for row in rows:
        assert urlsplit(row["url"]).scheme == "https"
        assert urlsplit(row["url"]).hostname
        google = parse_qs(urlsplit(row["google"]).query)
        assert '"Pune"' in google["q"][0] and '"AI Engineer"' in google["q"][0]
        assert row["name"] in google["q"][0]
        assert google["tbs"] == ["qdr:d7"]
    assert BOARDS == configured_boards()
    assert sum(map(len, BOARDS.values())) == 320
    assert any(x["name"] == "100ms" and x["cities"] == "Bengaluru" and x["coverage"] == "auto" for x in rows)
    assert "Nagarro1" in BOARDS["smartrecruiters"]

def test_workspace_directory_filters_and_public_isolation():
    client = create_app(auth_settings={}).test_client()
    r = client.get("/workspace?mode=sample&hours=168&track=ai_engineer&location=pune")
    assert r.status_code == 200
    for x in (b"Infosys", b"Deloitte", b"Nagarro", b"company-category", b"company-coverage", b"data-letter=", b"672 companies"):
        assert x in r.data
    assert "Manual ·".encode() in r.data and b"Automatic ATS" in r.data
    assert b"672 companies" not in client.get("/?mode=sample").data
