"""Search public job boards and prepare an application shortlist."""
from __future__ import annotations

import argparse
import json
import sqlite3
from contextlib import closing
from datetime import date, datetime, timezone
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from . import entry, filters
from .dedup import unique_jobs, handled_alias
from .company_discovery import BOARD_HOSTS, identify_board
from .config import load_config, resolve
from .fetchers import fetch_all
from .scorer import keyword_score
from .store import Store
from .tracks import classify, get_tracks

APPLICATION_STATUSES = ("shortlisted", "applied", "interview", "offer", "rejected", "skipped")


def extra_board_keys(urls):
    links = [line.strip() for line in urls.splitlines() if line.strip()]
    if len(links) > 20:
        raise ValueError("Add up to 20 extra career board URLs per search.")
    boards = {}
    for line in links:
        for ats in BOARD_HOSTS:
            token = identify_board(line, ats)
            if token:
                boards.setdefault(ats.lower(), []).append(token)
                break
        else:
            raise ValueError("Use full board URLs from Greenhouse, Lever, Ashby, SmartRecruiters or Recruitee.")
    return boards


def rank_jobs(jobs, cfg, *, track=None, now=None):
    now = now or datetime.now(timezone.utc)
    matches = []
    settings = cfg["search"]
    entry_mode = settings.get("entry_level", False)
    for job in unique_jobs(jobs):
        label = None
        if entry_mode:
            if not entry.eligible_listing(job, cfg, now):
                continue
            label = entry.experience_label(job, settings.get("max_years_experience", 1))
            if label is None or (label == "Experience unclear" and not settings.get("include_unclear")):
                continue
        elif not filters.passes(job, cfg, now):
            continue
        cv_track = classify(job, cfg)
        track_name = cv_track["name"] if cv_track else None
        if (not cv_track and not entry_mode) or (track and track_name != track):
            continue
        if entry_mode and settings.get("cv_tracks_only") and not cv_track:
            continue
        score = keyword_score(job, cfg, cv_track)
        if entry_mode or score["score"] >= settings.get("min_score", 55):
            matches.append((job, {
                **job.short(), **score, "track": track_name, "cv": cv_track.get("cv_path") if cv_track else None,
                "experience": label, "freshness": filters.freshness_label(job, now),
            }))
    oldest = datetime.min.replace(tzinfo=timezone.utc)
    return sorted(matches, key=lambda pair: (
        pair[1]["experience"] != "Experience unclear",
        {"within_24h": 3, "within_72h": 2, "older": 1}.get(pair[1]["freshness"], 0),
        pair[1]["score"], pair[0].posted_at or oldest
    ), reverse=True)


def search(cfg, *, track=None, days=None, discovered=None, entry_level=False,
           all_india=False, cv_tracks_only=False, include_unclear=False, extra_urls="",
           hours=None, fallback_72h=False):
    cfg = {**cfg, "search": {**cfg["search"]}}
    if track and track not in {item["name"] for item in get_tracks(cfg)}:
        raise ValueError(f"Unknown track: {track}")
    if hours is not None:
        if hours not in (24, 72) or days is not None:
            raise ValueError("Choose hours=24 or 72, or days, not both.")
        cfg["search"]["max_age_minutes"] = hours * 60
    elif days is not None:
        cfg["search"]["max_age_minutes"] = days * 1440
    elif fallback_72h:
        cfg["search"]["max_age_minutes"] = 1440
    if discovered or (entry_level and discovered is not None):
        cfg["use_discovered_boards"] = discovered
    if entry_level:
        cfg["search"].update(entry_level=True, all_india=all_india,
                             cv_tracks_only=cv_tracks_only, include_unclear=include_unclear)
    if extra_urls:
        boards = {source: list(tokens or []) for source, tokens in cfg.get("boards", {}).items()}
        for source, tokens in extra_board_keys(extra_urls).items():
            boards.setdefault(source, []).extend(tokens)
        cfg["boards"] = boards
    if track:
        cfg["search"]["requested_track"] = track
    errors = []
    jobs = fetch_all(cfg, errors, workers=6 if cfg.get("use_discovered_boards") is True else 1)
    matches = rank_jobs(jobs, cfg, track=track)
    db = resolve(cfg["poll"]["db_path"]).resolve()
    if db.is_file():
        uri = f"{db.as_uri()}?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as connection:
            handled = list(connection.execute(
                "SELECT uid, url FROM jobs WHERE status IN ('applied', 'interview', 'offer', 'rejected')"
            ))
        matches = [pair for pair in matches if not handled_alias(pair[0], handled)]
    if not matches and fallback_72h and cfg["search"]["max_age_minutes"] == 1440:
        count, widened, later_errors = search(
            cfg, track=track, hours=72, discovered=discovered, entry_level=entry_level,
            all_india=all_india, cv_tracks_only=cv_tracks_only, include_unclear=include_unclear)
        return count, widened, list(dict.fromkeys(errors + later_errors))
    return len(jobs), matches, errors


def save_matches(store, matches):
    return sum(store.add(job, score=row["score"], track=row["track"], status="shortlisted")
               for job, row in matches)


def _application_link(url, *, label="Open posting"):
    try:
        parsed = urlsplit(url)
        if parsed.scheme in {"https", "http"} and parsed.hostname and not parsed.username:
            return f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">{escape(label)}</a>'
    except ValueError:
        pass
    return "Application link unavailable"


def render_report(rows, *, fetched, total, errors):
    cards = []
    for row in rows:
        cv = Path(row["cv"]).name if row.get("cv") else "No CV configured"
        match = ", ".join(row["matched"]) or "None detected"
        gaps = ", ".join(row["gaps"]) or "None detected"
        cards.append(f"""<article>
  <h2>{escape(row['title'])}</h2>
  <p>{escape(row['company'])} · {escape(row['location'])}</p>
  <p><strong>{row['score']}/100</strong> · {escape(row['track'] or "Unclassified")}
  · {escape((row['posted_at'] or "Unknown")[:10])}</p>
  <p>CV: {escape(cv)}<br>Matched skills: {escape(match)}<br>Skills to review: {escape(gaps)}</p>
  <p>{_application_link(row['url'])}</p>
  <small>Job ID <code>{escape(row['uid'])}</code></small>
</article>""")
    jobs = "\n".join(cards) or "<p>No jobs matched these filters.</p>"
    details = ""
    if errors:
        items = "".join(f"<li>{escape(error)}</li>" for error in errors)
        details = f"<details><summary>{len(errors)} board errors</summary><ul>{items}</ul></details>"
    return f"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Job Hunter Shortlist</title>
<style>
body {{font: 1rem/1.55 system-ui, sans-serif; color: #182526; background: #f3f6f5; margin: 0}}
main {{max-width: 70rem; margin: auto; padding: 2rem 1rem}}
section {{display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 24rem), 1fr)); gap: 1rem}}
article {{background: white; padding: 1.25rem; border: 1px solid #cddad6; border-radius: .75rem; overflow-wrap: anywhere}}
h2 {{font-size: 1.25rem; margin-top: 0}}
a {{display: inline-block; background: #125749; color: white; padding: .4rem .75rem; border-radius: .3rem}}
details {{margin-bottom: 1rem; overflow-wrap: anywhere}}
</style>
<main>
<h1>Job Hunter Shortlist</h1>
<p>{total} matches from {fetched} postings. Showing {len(rows)} ranked by configured keyword fit.</p>
{details}
<section aria-label="Shortlisted jobs">
{jobs}
</section>
</main>
</html>
"""


def _positive_int(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("enter a positive integer")
    return number


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config")
    modes = parser.add_subparsers(dest="mode", required=True)
    shortlist = modes.add_parser("shortlist", help="rank public postings for manual application")
    shortlist.add_argument("--discovered", action="store_true", help="include directory boards")
    window = shortlist.add_mutually_exclusive_group()
    window.add_argument("--days", type=_positive_int)
    window.add_argument("--hours", type=int, choices=[24, 72])
    shortlist.add_argument("--fallback-72h", action="store_true")
    shortlist.add_argument("--entry-level", action="store_true")
    shortlist.add_argument("--track")
    shortlist.add_argument("--limit", type=_positive_int, default=40)
    shortlist.add_argument("--html", type=Path, help="write a browser-ready shortlist")
    shortlist.add_argument("--save", action="store_true", help="save displayed matches to the tracker")
    tracker = modes.add_parser("tracker", help="show application records")
    tracker.add_argument("--status")
    tracker.add_argument("--limit", type=_positive_int, default=50)
    update = modes.add_parser("update", help="update a saved job after you take action")
    update.add_argument("uid")
    update.add_argument("status", choices=APPLICATION_STATUSES)
    update.add_argument("--notes")
    update.add_argument("--follow-up", type=date.fromisoformat, metavar="YYYY-MM-DD")

    args = parser.parse_args()
    cfg = load_config(args.config)
    if args.mode == "shortlist":
        output = args.html
        if output and (output.suffix.lower() != ".html" or output.exists()):
            parser.error("choose a new .html file for the report")
        try:
            fetched, matches, errors = search(cfg, track=args.track, days=args.days, hours=args.hours, fallback_72h=args.fallback_72h,
                                              entry_level=args.entry_level, cv_tracks_only=True,
                                              discovered=True if args.discovered else None)
        except ValueError as exc:
            parser.error(str(exc))
        visible = matches[:args.limit]
        rows = [row for _, row in visible]
        if output:
            try:
                with output.open("x", encoding="utf-8") as report:
                    report.write(render_report(rows, fetched=fetched, total=len(matches), errors=errors))
            except OSError as exc:
                parser.error(str(exc))
        created = 0
        if args.save and visible:
            store = Store(cfg["poll"]["db_path"])
            with closing(store.db):
                created = save_matches(store, visible)
        print(json.dumps({"fetched": fetched, "count": len(matches), "saved": created,
                          "jobs": rows, "board_errors": errors}, indent=2))
        return

    store = Store(cfg["poll"]["db_path"])
    with closing(store.db):
        if args.mode == "tracker":
            result = store.list(args.status, args.limit)
        else:
            follow_up = args.follow_up.isoformat() if args.follow_up else None
            if not store.update(args.uid, status=args.status, notes=args.notes, follow_up=follow_up):
                parser.error("unknown job ID. Save the shortlist before updating applications.")
            result = store.get(args.uid)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
