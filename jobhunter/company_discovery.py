import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import httpx
from .config import resolve

SOURCE_URL = "https://getchayan.com/career-pages-of-companies-in-india/"
DB_PATH = resolve("data/companies.db")

BOARD_HOSTS = {
    "Recruitee": set(),  # company-specific subdomain
    "Greenhouse": {"boards.greenhouse.io", "job-boards.greenhouse.io"},
    "Lever": {"jobs.lever.co"},
    "Ashby": {"jobs.ashbyhq.com"},
    "SmartRecruiters": {"jobs.smartrecruiters.com", "careers.smartrecruiters.com"},
}
SUPPORTED_ATS = BOARD_HOSTS.keys()
BOARD_IDENTIFIER = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]*")


def identify_board(url, ats):
    if not isinstance(url, str) or any(c.isspace() for c in url):
        return None
    try:
        parsed = urlparse(url)
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None
    host = parsed.netloc.lower()
    parts = [p for p in parsed.path.split("/") if p]

    if ats == "Recruitee":
        token, separator, suffix = host.partition(".")
        return token if separator and suffix == "recruitee.com" and not parts and BOARD_IDENTIFIER.fullmatch(token) else None
    if ats in SUPPORTED_ATS:
        token = parsed.path.removeprefix("/").removesuffix("/")
        if host in BOARD_HOSTS[ats] and BOARD_IDENTIFIER.fullmatch(token):
            return token
        return None
    if ats == "Workday":
        tenant = host.split(".")[0]
        return f"{tenant}/{parts[0]}" if parts else tenant
    if ats == "Oracle":
        return parts[-1] if parts else None
    if ats == "Darwinbox":
        return host.split(".")[0]
    if ats == "Workable":
        return parts[0] if parts else None
    return None


def init_database(db_path=DB_PATH):
    with sqlite3.connect(db_path) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS companies (
                company TEXT PRIMARY KEY,
                india_cities TEXT,
                tech_roles INTEGER,
                ats TEXT,
                career_url TEXT NOT NULL,
                board_identifier TEXT,
                support_status TEXT,
                source_url TEXT,
                verified_at TEXT
            )
        """)


def fetch_companies():
    from bs4 import BeautifulSoup

    response = httpx.get(
        SOURCE_URL,
        timeout=30,
        follow_redirects=True,
        headers={"User-Agent": "JobHunterCompanyDiscovery/1.0"}
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    table = soup.find("table")

    if table is None:
        raise ValueError("Company directory table was not found")

    companies = []

    for row in table.find_all("tr")[1:]:
        cells = row.find_all("td")
        if len(cells) < 4:
            continue

        company = cells[0].get_text(" ", strip=True)
        cities = cells[1].get_text(" ", strip=True)
        roles_text = cells[2].get_text(" ", strip=True)
        ats = cells[3].get_text(" ", strip=True)

        link = cells[0].find("a", href=True)
        if not company or not link:
            continue

        career_url = link["href"].strip()
        try:
            parsed = urlparse(career_url)
        except ValueError:
            continue

        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            continue

        try:
            tech_roles = int(roles_text)
        except ValueError:
            tech_roles = None

        identifier = identify_board(career_url, ats)
        support = (
            ("supported" if identifier else "invalid-board") if ats in SUPPORTED_ATS
            else "site-specific" if ats in ("Own site", "Eightfold")
            else "unsupported"
        )

        companies.append({
            "company": company,
            "india_cities": cities,
            "tech_roles": tech_roles,
            "ats": ats,
            "career_url": career_url,
            "board_identifier": identifier,
            "support_status": support,
            "source_url": SOURCE_URL,
            "verified_at": datetime.now(timezone.utc).isoformat()
        })

    return companies


def save_companies(companies, db_path=DB_PATH):
    init_database(db_path)

    with sqlite3.connect(db_path) as conn:
        conn.executemany("""
            INSERT INTO companies (
                company, india_cities, tech_roles, ats, career_url,
                board_identifier, support_status, source_url, verified_at
            )
            VALUES (
                :company, :india_cities, :tech_roles, :ats, :career_url,
                :board_identifier, :support_status, :source_url, :verified_at
            )
            ON CONFLICT(company) DO UPDATE SET
                india_cities=excluded.india_cities,
                tech_roles=excluded.tech_roles,
                ats=excluded.ats,
                career_url=excluded.career_url,
                board_identifier=excluded.board_identifier,
                support_status=excluded.support_status,
                source_url=excluded.source_url,
                verified_at=excluded.verified_at
        """, companies)


def refresh_directory():
    companies = fetch_companies()
    save_companies(companies, DB_PATH)
    return len(companies)


def discovered_boards(db_path=None):
    """Revalidate stored career URLs before yielding board keys for the API fetchers."""
    uri = Path(DB_PATH if db_path is None else db_path).resolve().as_uri()
    with closing(sqlite3.connect(f"{uri}?mode=ro", uri=True)) as conn:
        rows = conn.execute("SELECT ats, career_url FROM companies ORDER BY company").fetchall()
    for ats, career_url in rows:
        if ats in SUPPORTED_ATS:
            token = identify_board(career_url, ats)
            if token:
                yield ats.lower(), token


def search_companies(query="", ats=None, city=None, limit=50):
    sql = "SELECT * FROM companies WHERE 1=1"
    params = []

    if query:
        sql += " AND company LIKE ?"
        params.append(f"%{query}%")

    if ats:
        sql += " AND ats = ?"
        params.append(ats)

    if city:
        sql += " AND india_cities LIKE ?"
        params.append(f"%{city}%")

    sql += " ORDER BY company LIMIT ?"
    params.append(limit)

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(row) for row in conn.execute(sql, params).fetchall()]
