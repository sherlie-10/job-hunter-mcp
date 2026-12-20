"""Public employer directory, merged with a dated external directory snapshot."""
import json
import re
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from jobhunter.discovery import google_query
from jobhunter.company_discovery import identify_board

CATALOG = json.loads(Path(__file__).with_name("company_catalog.json").read_text(encoding="utf-8"))
SNAPSHOT = json.loads(Path(__file__).with_name("company_directory_snapshot.json").read_text(encoding="utf-8"))
PREFIXES = {"greenhouse": "https://job-boards.greenhouse.io/",
            "lever": "https://jobs.lever.co/", "ashby": "https://jobs.ashbyhq.com/",
            "smartrecruiters": "https://jobs.smartrecruiters.com/"}

def identity(name):
    key = re.sub(r"[^a-z0-9]", "", name.casefold())
    return {"lttechnologyservices": "ltts"}.get(key, key)

def imported_board(row):
    source = row["ats"].lower()
    token = identify_board(row["url"], row["ats"]) if source in PREFIXES else None
    return (source, token) if token else None

def configured_boards():
    boards = {key: [] for key in PREFIXES}
    for _, _, source, token in CATALOG["auto"]:
        boards[source].append(token)
    for row in SNAPSHOT["entries"]:
        found = imported_board(row)
        if found:
            source, token = found
            if token.casefold() not in {x.casefold() for x in boards[source]}:
                boards[source].append(token)
    return boards

def company_directory(titles, locations, hours):
    entries = {}
    for name, category, source, token in CATALOG["auto"]:
        entries[identity(name)] = {"name": name, "category": category, "url": PREFIXES[source] + token,
                                   "source": source, "coverage": "auto", "cities": "", "origin": "Curated"}
    for name, category, url in CATALOG["manual"]:
        parsed = urlsplit(url)
        if parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password:
            entries.setdefault(identity(name), {"name": name, "category": category, "url": url,
                                                "source": "Career portal", "coverage": "manual", "cities": "", "origin": "Curated"})
    for row in SNAPSHOT["entries"]:
        parsed = urlsplit(row["url"])
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            continue
        key = identity(row["name"])
        found = imported_board(row)
        existing = entries.get(key)
        if existing:
            existing["cities"] = row["cities"]
            if found and existing["coverage"] != "auto":
                existing.update(coverage="auto",source=found[0])
        else:
            entries[key] = {"name": row["name"], "category": "Other / unclassified employers",
                            "url": row["url"], "source": found[0] if found else row["ats"],
                            "coverage": "auto" if found else "manual", "cities": row["cities"],
                            "origin": "Directory snapshot"}
    qdr = "qdr:d" if hours == 24 else f"qdr:d{hours // 24}"
    base_query = google_query(titles, locations)
    for company in entries.values():
        company["letter"] = company["name"][0].upper()
        company["google"] = "https://www.google.com/search?" + urlencode({
            "q": base_query + ' "' + company["name"].replace('"', '') + '"', "tbs": qdr})
    return sorted(entries.values(), key=lambda row: row["name"].casefold())
