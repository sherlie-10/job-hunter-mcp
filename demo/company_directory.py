"""Curated public company portals; only configured boards are polled."""
import json
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from jobhunter.discovery import google_query

CATALOG = json.loads(Path(__file__).with_name("company_catalog.json").read_text(encoding="utf-8"))
PREFIXES = {"greenhouse": "https://job-boards.greenhouse.io/",
            "lever": "https://jobs.lever.co/", "ashby": "https://jobs.ashbyhq.com/",
            "smartrecruiters": "https://jobs.smartrecruiters.com/"}

def configured_boards():
    boards = {key: [] for key in PREFIXES}
    for _, _, source, token in CATALOG["auto"]:
        boards[source].append(token)
    return boards

def company_directory(titles, locations, hours):
    entries = []
    for name, category, source, token in CATALOG["auto"]:
        entries.append({"name": name, "category": category, "url": PREFIXES[source] + token,
                        "source": source, "coverage": "auto"})
    for name, category, url in CATALOG["manual"]:
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            continue
        entries.append({"name": name, "category": category, "url": url,
                        "source": "Career portal", "coverage": "manual"})
    qdr = "qdr:d" if hours == 24 else f"qdr:d{hours // 24}"
    base_query = google_query(titles, locations)
    for company in entries:
        company["letter"] = company["name"][0].upper()
        company["google"] = "https://www.google.com/search?" + urlencode({
            "q": base_query + ' "' + company["name"].replace('"', '') + '"', "tbs": qdr})
    return sorted(entries, key=lambda row: row["name"].casefold())
