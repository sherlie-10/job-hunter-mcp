"""Local application inbox. Run with python -m jobhunter.inbox."""
from __future__ import annotations

import argparse
import logging
import secrets
import sqlite3
from contextlib import closing
from datetime import date
from email.errors import HeaderParseError
from email.headerregistry import Address
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock, Thread
from urllib.parse import parse_qs, urlencode, urlsplit
from zoneinfo import ZoneInfo
from datetime import datetime

from .company_discovery import DB_PATH, SUPPORTED_ATS, identify_board
from .config import load_config, resolve
from .drafter import template_email
from .emailfind import extract_apply_email
from .gmail import create_draft
from .models import Job
from .search import APPLICATION_STATUSES, _application_link, extra_board_keys, search
from .store import Store
from .tracks import get_tracks

ACTIVE_FOLLOWUPS = (
    "WHERE follow_up IS NOT NULL AND follow_up <> '' "
    "AND status NOT IN ('rejected', 'offer', 'skipped')"
)


def digest(cfg, days, discovered, today):
    fetched, matches, errors = search(cfg, days=days, discovered=discovered)
    print(f"Job Hunter digest for {today.isoformat()}")
    print(f"\n{len(matches)} ranked matches from {fetched:,} postings")
    for _, row in matches[:15]:
        print(f"- {row['title']} | {row['company']} | {row['score']}/100 | {row['track']}")
        print(f"  {row['url']}")
    print("\nDue follow-ups")
    path = resolve(cfg["poll"]["db_path"]).resolve()
    due = []
    if path.is_file():
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as db:
            due = db.execute(
                f"SELECT title, company, follow_up FROM jobs {ACTIVE_FOLLOWUPS} "
                "AND follow_up <= ? ORDER BY follow_up, title", (today.isoformat(),)
            ).fetchall()
    for title, company, follow_up in due:
        print(f"- {follow_up} | {title} | {company}")
    if not due:
        print("None due.")
    if errors:
        print(f"\n{len(errors)} boards could not be fetched.")


def esc(value):
    return escape(str(value if value is not None else ""), quote=True)


def page(title, content, *, refresh=False):
    refresh_tag = '<meta http-equiv="refresh" content="3;url=/">' if refresh else ""
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{refresh_tag}
<title>{esc(title)} | Job Hunter</title><style>
:root {{color-scheme:light; font:16px/1.55 system-ui,sans-serif; background:#edf2f9; color:#132542}}
* {{box-sizing:border-box}}
body {{margin:0}}
main {{max-width:78rem; margin:auto; padding:0 1.5rem 3rem}}
nav {{display:flex; flex-wrap:wrap; gap:.45rem 1rem; align-items:center; margin:0 -1.5rem 2rem; padding:1rem 1.5rem; background:#142844; color:white}}
nav strong {{margin-right:auto; font-size:1.05rem}}
nav a {{color:#edf4ff; text-decoration:none; font-weight:600}}
nav a:hover {{text-decoration:underline}}
a {{color:#1458aa}}
a:focus-visible,button:focus-visible,input:focus-visible,textarea:focus-visible,select:focus-visible,summary:focus-visible {{outline:3px solid #bd651b; outline-offset:3px}}
.grid {{display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,22rem),1fr)); gap:1rem}}
article, aside {{background:#fff; border:1px solid #cad6e6; border-radius:.85rem; padding:1.2rem; overflow-wrap:anywhere}}
article {{display:flex; flex-direction:column; align-items:flex-start}}
article p {{margin:.25rem 0 .6rem}}
article form {{margin-top:auto}}
h1,h2 {{line-height:1.2}} h1 {{font-size:clamp(1.8rem,4vw,2.7rem); margin:.25rem 0 .65rem}} h2 {{font-size:1.12rem; margin:0 0 .45rem}}
fieldset {{border:0; padding:0; margin:0; display:flex; flex-wrap:wrap; gap:.4rem 1.15rem; align-items:center}}
label {{display:block; margin:.45rem 0}}
button,input,select,textarea {{font:inherit; max-width:100%}}
input:not([type=checkbox]),select,textarea {{border:1px solid #9eafc9; background:white; border-radius:.3rem; padding:.35rem .5rem}}
textarea {{width:100%}}
button,.primary {{display:inline-block; background:#174987; color:#fff; border:0; border-radius:.4rem; padding:.5rem .85rem; cursor:pointer; text-decoration:none; font-weight:650}}
button:hover {{background:#102e57}}
article form button {{background:#e8f0fb;color:#134277}}
article form button:hover {{background:#d5e5f9}}
.meta {{color:#415575}} .status {{padding:.85rem 1rem; background:#dceafc; border-radius:.5rem}}
.experience {{font-size:.88rem; padding:.18rem .5rem; background:#e3f3e9; color:#165339; border-radius:.25rem}}
.results-head {{margin:1.4rem 0 .8rem}}
details {{margin:.75rem 0}}
.directory {{width:100%; border-collapse:collapse; background:white}}
.directory th,.directory td {{text-align:left; padding:.65rem; border-bottom:1px solid #d8e2ec; overflow-wrap:anywhere}}
.alphabet {{display:flex; flex-wrap:wrap; gap:.3rem .7rem; margin:1rem 0}}
@media(max-width:38rem) {{main {{padding-inline:.85rem}} nav {{margin-inline:-.85rem; padding-inline:.85rem}} .directory th,.directory td {{padding:.45rem}}}}

</style><main><nav aria-label="Inbox"><strong>Job Hunter</strong><a href="/">Find jobs</a><a href="/companies">Companies A–Z</a>
<a href="/tracked">Tracker</a><a href="/followups">Follow-ups</a></nav>
<h1>{esc(title)}</h1>{content}</main></html>"""


PRODUCT_COMPANIES = frozenset({
    "adobe", "airbnb", "amazon", "apple", "atlassian", "databricks", "freshworks", "google",
    "intuit", "linkedin", "microsoft", "nvidia", "openai", "oracle", "razorpay", "sap",
    "salesforce", "servicenow", "stripe", "swiggy", "uber",
})


def company_directory(query):
    view = query.get("view", ["all"])[0]
    letter = query.get("letter", [""])[0].upper()
    name = query.get("q", [""])[0].strip()
    try:
        with closing(sqlite3.connect(f"{DB_PATH.as_uri()}?mode=ro", uri=True)) as connection:
            companies = connection.execute(
                "SELECT company, ats, career_url FROM companies ORDER BY company COLLATE NOCASE"
            ).fetchall()
    except sqlite3.Error:
        return page("Companies A–Z", "<p>The local company directory is unavailable.</p>")
    rows = []
    for company, ats, url in companies:
        if name.casefold() not in company.casefold() or (letter and not company.upper().startswith(letter)):
            continue
        if view == "product" and company.casefold() not in PRODUCT_COMPANIES:
            continue
        automatic = ats in SUPPORTED_ATS and identify_board(url, ats)
        link = _application_link(url, label="Careers page")
        rows.append(f"<tr><th scope='row'>{esc(company)}</th><td>{link}</td>"
                    f"<td>{'Included in directory search' if automatic else 'Open careers page'}</td></tr>")
    alphabet = "".join(
        f'<a href="/companies?{esc(urlencode({"view": view, "letter": initial, "q": name}))}">{initial or "All"}</a>'
        for initial in ("", *"ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    )
    all_selected = " selected" if view != "product" else ""
    product_selected = " selected" if view == "product" else ""
    filters_form = (
        '<aside><form method="get" action="/companies"><fieldset>'
        f'<label>Company name <input name="q" value="{esc(name)}"></label>'
        f'<label>Company group <select name="view"><option value="all"{all_selected}>All domains</option>'
        f'<option value="product"{product_selected}>Selected product companies</option></select></label>'
        '<button>Filter companies</button></fieldset></form></aside>'
    )
    table = ('<table class="directory"><thead><tr><th>Company</th><th>Careers</th><th>Search coverage</th>'
             '</tr></thead><tbody>' + "".join(rows) + '</tbody></table>') if rows else "<p>No companies found.</p>"
    return page("Companies A–Z", '<p class="meta">Browse the career pages of companies in the India directory. '
                'Directory entries do not indicate a current vacancy.</p>' + filters_form
                + f'<div class="alphabet" aria-label="Filter by first letter">{alphabet}</div>'
                + f'<p>{len(rows):,} shown from {len(companies):,} companies</p>' + table)


class Inbox:
    def __init__(self, cfg):
        self.cfg = cfg
        self.db_path = cfg["poll"]["db_path"]
        self.tracks = {track["name"]: track for track in get_tracks(cfg)}
        self.token = secrets.token_urlsafe(32)
        self.matches = {}
        self.summary = ""
        self.company_count = 0
        self.errors = []
        self.search_running = False
        self.search_error = ""
        self.search_options = dict(days=30, discovered=True, all_india=True, cv_tracks_only=False,
                                   include_unclear=False, extra_urls="")
        self.search_lock = Lock()
        self.draft_lock = Lock()

    def refresh(self, days, discovered, **options):
        with self.search_lock:
            if self.search_running:
                return
            self.search_running = True
            self.search_error = ""
            self.search_options.update(days=days, discovered=discovered, **options)
            Thread(target=self._run_search, args=(self.search_options.copy(),), daemon=True).start()

    def _run_search(self, options):
        try:
            fetched, matches, errors = search(self.cfg, entry_level=True, **options)
            with self.search_lock:
                self.matches = {job.uid: (job, row) for job, row in matches}
                self.summary = f"{len(matches)} matches from {fetched:,} postings"
                self.company_count = len({(job.source, job.company.casefold()) for job, _ in matches})
                self.errors = errors
        except Exception:
            logging.exception("Job search failed")
            with self.search_lock:
                self.search_error = "The search could not finish. Please try again."
        finally:
            with self.search_lock:
                self.search_running = False

    def form(self, action, fields, label):
        return (f'<form method="post" action="/{action}">'
                f'<input type="hidden" name="token" value="{self.token}">'
                f'{fields}<button>{label}</button></form>')

    def card(self, row, tracked=False):
        uid = esc(row["uid"])
        key = f'<input type="hidden" name="uid" value="{uid}">'
        track = self.tracks.get(row.get("track"), {})
        cv = resolve(track["cv_path"]).name if track.get("cv_path") else "No CV selected"
        fit = f" · {row['score']}/100" if row.get("score") is not None else ""
        text = (f'<article><h2>{esc(row["title"])}</h2><p>{esc(row["company"])} · {esc(row["location"])}</p>'
                f'<p class="meta">{esc(cv)}{fit}</p><p>{_application_link(row["url"])}</p>')
        if row.get("experience"):
            text += f'<p class="experience">{esc(row["experience"])}</p>'
            shown_date = (row.get("posted_at") or "")[:10]
            text += f'<p class="meta">{esc(shown_date or "Posting date unavailable")}</p>'
        if row.get("matched"):
            text += f'<p>Matched skills: {esc(", ".join(row["matched"]))}</p>'
        if tracked:
            current = row.get("status") or "new"
            statuses = dict.fromkeys((current, *APPLICATION_STATUSES))
            options = "".join(f'<option{" selected" if status == current else ""}>{esc(status)}</option>'
                              for status in statuses)
            fields = (f'{key}<label>Status <select name="status">{options}</select></label>'
                      f'<label>Follow-up <input type="date" name="follow_up" value="{esc(row.get("follow_up"))}"></label>'
                      f'<label>Notes<textarea name="notes" rows="2" maxlength="4000">{esc(row.get("notes"))}</textarea></label>')
            text += self.form("update", fields, "Update application")
        else:
            text += self.form("shortlist", key, "Save to tracker")
        if track.get("cv_path"):
            query = esc(urlencode({"uid": row["uid"]}))
            text += f'<p><a href="/draft?{query}">Preview recruiter email</a></p>'
        return text + "</article>"

    def draft_preview(self, store, uid):
        job, row, recipient = self.draft_context(store, uid)
        track = self.tracks.get(row.get("track"), {})
        if not track.get("cv_path"):
            raise ValueError("This job has no CV track.")
        subject, body = template_email(job, self.cfg, track, row.get("matched"))
        text = (f'<p>{esc(job.title)} · {esc(job.company)}</p>'
                f'<p>Attachment: {esc(resolve(track["cv_path"]).name)}</p>')
        if row.get("draft_id"):
            return page("Recruiter email", text + "<p>A Gmail draft is already recorded for this job.</p>")
        fields = (f'<input type="hidden" name="uid" value="{esc(uid)}">'
                  f'<label>Verified recipient <input name="recipient" type="email" required value="{esc(recipient)}"></label>'
                  f'<label>Subject <input name="subject" required maxlength="500" value="{esc(subject)}"></label>'
                  f'<label>Message<textarea name="body" required rows="14">{esc(body)}</textarea></label>'
                  '<label><input type="checkbox" name="approved" value="yes" required> I reviewed the recipient, message and CV.</label>')
        return page("Recruiter email", text + self.form("gmail", fields, "Save approved draft to Gmail"))

    def draft_context(self, store, uid):
        stored = store.get(uid)
        match = self.matches.get(uid)
        if match:
            job, ranked = match
            row = dict(ranked, **({"draft_id": stored["draft_id"]} if stored else {}))
            return job, row, extract_apply_email(job.description) or (stored or {}).get("hr_email")
        if stored:
            job = Job("", stored["company"], "", stored["title"], stored["url"], stored["location"])
            return job, stored, stored.get("hr_email")
        raise ValueError("Job not found. Refresh the matches or open a saved job.")

    def save(self, store, uid):
        match = self.matches.get(uid)
        if match:
            job, row = match
            store.add(job, track=row["track"], score=row["score"], status="shortlisted",
                      hr_email=extract_apply_email(job.description))
        if not store.seen(uid):
            raise ValueError("Job not found.")

    def save_draft(self, store, fields):
        if fields.get("approved") != "yes":
            raise ValueError("Review and approve the message first.")
        to = fields.get("recipient", "").strip()
        subject = fields.get("subject", "").strip()
        body = fields.get("body", "").strip()
        if not subject or not body or any(c in subject for c in "\r\n"):
            raise ValueError("Enter a subject and message.")
        try:
            address = Address(addr_spec=to)
            if not address.domain or not address.username:
                raise ValueError
        except (ValueError, HeaderParseError):
            raise ValueError("Enter one valid recruiter email address.") from None
        uid = fields.get("uid", "")
        with self.draft_lock:
            _, row, _ = self.draft_context(store, uid)
            if row.get("draft_id"):
                return "A Gmail draft is already recorded for this job."
            cv = self.tracks.get(row.get("track"), {}).get("cv_path")
            if not cv or not resolve(cv).is_file():
                raise ValueError("The selected CV file is missing.")
            self.save(store, uid)
            try:
                draft_id = create_draft(self.cfg, to, subject, body, cv)
            except Exception as exc:
                raise ValueError("Gmail did not confirm the save. Check Gmail Drafts before retrying.") from exc
            store.update(uid, draft_id=draft_id)
            return "Draft saved. Review it in Gmail Drafts."

    def home(self, notice=""):
        with self.search_lock:
            running, summary, search_error = self.search_running, self.summary, self.search_error
            matches, board_errors = list(self.matches.values())[:100], self.errors
            options = self.search_options.copy()
            company_count = self.company_count
            match_count = len(self.matches)
        has_results = bool(summary)
        checks = (
            ("discovered", "Include directory boards"),
            ("all_india", "Expand to Indian cities beyond my saved locations"),
            ("cv_tracks_only", "Match my CV tracks only"),
            ("include_unclear", "Include listings with unclear experience"),
        )
        controls = "".join(
            f'<label><input type="checkbox" name="{key}" value="yes"'
            f'{" checked" if options[key] else ""}> {label}</label>' for key, label in checks
        )
        fields = (f'<fieldset><label>Search window, days '
                  f'<input type="number" name="days" value="{options["days"]}" min="1" max="90" required>'
                  f'</label>{controls}</fieldset>'
                  '<details><summary>Add company career board URLs</summary>'
                  '<label>One board URL per line from Greenhouse, Lever, Ashby or SmartRecruiters'
                  f'<textarea name="extra_urls" rows="3" maxlength="8000">{esc(options["extra_urls"])}</textarea>'
                  '</label></details>')
        if running:
            status = "Searching job boards. Results will appear here automatically."
            form = ""
        else:
            status = search_error or notice
            form = f'<aside>{self.form("search", fields, "Find jobs")}</aside>'
        banner = f'<p class="status" role="status">{esc(status)}</p>' if status else ""
        details = "".join(f"<li>{esc(error)}</li>" for error in board_errors)
        errors = f"<details><summary>{len(board_errors)} board errors</summary><ul>{details}</ul></details>" if details else ""
        cards = "".join(self.card(row) for _, row in matches)
        if summary and (running or search_error):
            summary = f"Previous search: {summary}"
        if not summary and not running and not search_error:
            summary = "Run a search to see ranked matches."
        results = cards
        if not cards and has_results and not running:
            results = ("<p>No matches from the boards that responded.</p>" if board_errors
                       else "<p>No jobs matched your filters.</p>")
        if has_results:
            summary += f" across {company_count:,} matching boards"
            if match_count > len(matches):
                summary += f". Showing the top {len(matches):,}."
        intro = ('<p class="meta">Find publicly listed roles with zero to one year of minimum experience '
                 'or an entry-level signal. Check eligibility on the original posting.</p>')
        return page("Entry-level jobs", intro + banner + form + f'<p class="results-head">{esc(summary)}</p>'
                    + errors + f'<section class="grid">{results}</section>', refresh=running)

    def tracked(self, store, followups=False, notice=""):
        if followups:
            rows = [dict(row) for row in store.db.execute(
                f"SELECT * FROM jobs {ACTIVE_FOLLOWUPS} ORDER BY follow_up, title"
            )]
        else:
            rows = store.list(limit=-1)
        cards = "".join(self.card(row, tracked=True) for row in rows)
        return page("Follow-ups" if followups else "Application tracker",
                    (f'<p class="status">{esc(notice)}</p>' if notice else "") +
                    f'<section class="grid">{cards or "<p>No applications to display.</p>"}</section>')


def make_handler(inbox):
    class Handler(BaseHTTPRequestHandler):
        def redirect_home(self):
            self.send_response(303)
            self.send_header("Location", "/")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def send_page(self, rendered, status=200):
            data = rendered.encode()
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(data)

        def allowed_host(self):
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def do_GET(self):
            if not self.allowed_host():
                self.send_error(403)
                return
            target = urlsplit(self.path)
            if target.path == "/":
                self.send_page(inbox.home())
                return
            if target.path == "/companies":
                self.send_page(company_directory(parse_qs(target.query)))
                return
            if target.path == "/search":
                self.redirect_home()
                return
            if target.path not in ("/tracked", "/followups", "/draft"):
                self.send_error(404)
                return
            store = Store(inbox.db_path)
            with closing(store.db):
                try:
                    if target.path == "/draft":
                        uid = parse_qs(target.query).get("uid", [""])[0]
                        rendered = inbox.draft_preview(store, uid)
                    else:
                        rendered = inbox.tracked(store, target.path == "/followups")
                    self.send_page(rendered)
                except ValueError as exc:
                    self.send_page(page("Unable to continue", f"<p>{esc(exc)}</p>"), 400)

        def do_POST(self):
            origin = f"http://127.0.0.1:{self.server.server_port}"
            if not self.allowed_host() or self.headers.get("Origin", origin) != origin:
                self.send_error(403)
                return
            size = self.headers.get("Content-Length", "")
            if not size.isascii() or not size.isdigit() or len(size) > 5 or int(size) > 32000:
                self.send_error(400)
                return
            try:
                fields = {name: values[0] for name, values in parse_qs(
                    self.rfile.read(int(size)).decode(), keep_blank_values=True, max_num_fields=16
                ).items()}
            except (UnicodeError, ValueError):
                self.send_error(400)
                return
            supplied = fields.get("token", "")
            if not supplied.isascii() or not secrets.compare_digest(supplied, inbox.token):
                self.send_error(403)
                return
            try:
                if self.path == "/search":
                    days = int(fields.get("days", "0"))
                    if not 1 <= days <= 90:
                        raise ValueError("Choose a search window of 1 to 90 days.")
                    urls = fields.get("extra_urls", "")
                    extra_board_keys(urls)
                    inbox.refresh(days, fields.get("discovered") == "yes", extra_urls=urls,
                                  all_india=fields.get("all_india") == "yes",
                                  cv_tracks_only=fields.get("cv_tracks_only") == "yes",
                                  include_unclear=fields.get("include_unclear") == "yes")
                    self.redirect_home()
                    return
                else:
                    store = Store(inbox.db_path)
                    with closing(store.db):
                        uid = fields.get("uid", "")
                        if self.path == "/shortlist":
                            inbox.save(store, uid)
                            rendered = inbox.tracked(store, notice="Job saved.")
                        elif self.path == "/update":
                            status = fields.get("status")
                            existing = store.get(uid)
                            if not existing or (status not in APPLICATION_STATUSES and status != existing["status"]):
                                raise ValueError("Choose a valid job and status.")
                            follow_up = fields.get("follow_up", "")
                            if follow_up:
                                follow_up = date.fromisoformat(follow_up).isoformat()
                            store.update(uid, status=status, follow_up=follow_up, notes=fields.get("notes", "")[:4000])
                            rendered = inbox.tracked(store, notice="Application updated.")
                        elif self.path == "/gmail":
                            notice = inbox.save_draft(store, fields)
                            rendered = inbox.tracked(store, notice=notice)
                        else:
                            self.send_error(404)
                            return
                self.send_page(rendered)
            except ValueError as exc:
                self.send_page(page("Unable to continue", f"<p>{esc(exc)}</p>"), 400)

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--config")
    parser.add_argument("--digest", action="store_true", help="print a read-only search and follow-up digest")
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--discovered", action="store_true", help="include directory boards in the digest")
    args = parser.parse_args()
    cfg = load_config(args.config)
    if args.digest:
        if not 1 <= args.days <= 30:
            parser.error("choose a digest search window of 1 to 30 days")
        digest(cfg, args.days, args.discovered, datetime.now(ZoneInfo("Asia/Kolkata")).date())
        return
    with ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(Inbox(cfg))) as server:
        print(f"Open http://127.0.0.1:{server.server_port} in your browser.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
