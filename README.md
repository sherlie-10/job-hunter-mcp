# job-hunter MCP

Finds **fresh entry-level jobs within minutes**, scores them against your CV, detects postings that
ask you to email HR, and saves a **Gmail draft with your CV attached**. You review and press Send.

No LinkedIn login or scraping: jobs come from public ATS feeds (Greenhouse, Lever, Ashby, SmartRecruiters). For LinkedIn
jobs, turn on LinkedIn's own job-alert emails; for recruiter names, paste the profile text into the chat.

Start with the [user guide and demo walkthrough](docs/user-guide.md).

## Setup (10 minutes)
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp -n config.example.yaml config.yaml      # edit: your details, target titles, companies
cp -n .env.example .env                    # optional keys (Anthropic, Telegram)
# put your CV PDF in this folder (name must match profile.cv_path)
python -m jobhunter.poll check          # verifies each company board slug works
python -m jobhunter.poll once --dry-run # see what would match right now, writes nothing
```

### Gmail drafts (one time)
Google Cloud Console -> new project -> enable **Gmail API** -> OAuth consent screen (External, add
yourself as test user) -> Credentials -> **OAuth client ID, Desktop app** -> download as
`credentials.json` here. First draft opens a browser to authorise. Scope is `gmail.compose` only:
it can create drafts but cannot read your inbox.

## Run it

### Local application inbox

From the project folder, start the inbox and open the address printed in Terminal.

```bash
.venv/bin/python -m jobhunter.inbox
```

Choose a search window and select **Find jobs**. Open postings and review the recommended CV.
Use **Save to tracker** to record a match, then use **Tracker** to update its status, notes,
and follow-up date. **Follow-ups** shows scheduled dates, earliest first.
Use **Preview recruiter email** to review and edit a message locally. Verify the recipient
and attachment before approving a save to Gmail Drafts. Send the final email yourself in Gmail.

For a read-only search and due follow-up digest, run:

```bash
.venv/bin/python -m jobhunter.inbox --digest --discovered --days 7
```

The digest prints to Terminal. Close the inbox server with Control-C.

### Search and apply manually

From the project folder, run a shortlist search and open the generated HTML report in your browser.
Use a fresh filename each time. The report shows job links, keyword fit, and the CV to use.

```bash
.venv/bin/python -m jobhunter.search shortlist --discovered --days 7 --html shortlist.html
```

Add `--track ai_engineer`, `--track ai_test_engineer`, or `--track operations` to focus on one CV.
Omit `--discovered` to use your config's board selection. The shortlist uses scoring from your
configured skills locally and skips applications already marked applied, interview, offer or rejected.
It can run while you apply through a posting in the browser. It creates no drafts or notifications.

To record the displayed matches in the existing tracker, add `--save` when generating your shortlist.
Existing application records keep their status and notes. After you apply, copy the job ID from the
report and update it. Quotes keep the ID together in the terminal.

```bash
.venv/bin/python -m jobhunter.search update 'JOB_ID' applied --notes 'Applied via the careers page'
.venv/bin/python -m jobhunter.search tracker --status applied
```

In an MCP client, `shortlist_jobs` returns the same ranked links and CV recommendations. Use
`track_application` to record a job from the results after you apply.

**Automatic alerts every N minutes** (the "within minutes" part):
```bash
python -m jobhunter.poll loop           # interval in config.yaml (poll.interval_minutes)
```
or cron every 10 min: `*/10 * * * * cd /path/job-hunter && .venv/bin/python -m jobhunter.poll once`

Each match arrives on Telegram (if configured) or in the terminal:
`82% | AI Engineer @ acme ... -> Gmail draft ready, review & Send`

**As an MCP server** (ask Claude: "any new AI roles in the last 30 minutes? draft the email for #2"):

Claude Desktop `claude_desktop_config.json`:
```json
{ "mcpServers": { "job-hunter": {
    "command": "/full/path/.venv/bin/python", "args": ["/full/path/server.py"] } } }
```
Claude Code: `claude mcp add job-hunter -- /full/path/.venv/bin/python /full/path/server.py`

Tools: `shortlist_jobs`, `fetch_new_jobs`, `score_job_fit`, `draft_hr_message`, `create_gmail_draft`,
`track_application`, `list_tracked`, `run_pipeline_now`.

## How "within minutes" works
- Boards are polled every `interval_minutes`; only jobs posted in the last `max_age_minutes` pass.
- First run marks existing jobs as seen so you are not flooded with old postings.
- Greenhouse sometimes exposes only `updated_at` (not the original post time), so a recently edited
  old job can look fresh. Lever and Ashby give real publish times.
- Scoring uses Claude when `ANTHROPIC_API_KEY` is set, otherwise keyword overlap with `profile.skills`.

## Optional company directory
The example configuration starts with a small set of boards. To populate the private local
directory from its upstream source, run:

```bash
mkdir -p data
.venv/bin/python -c 'from jobhunter.company_discovery import refresh_directory; print(refresh_directory())'
```

## Supported job-board sources
- Greenhouse, Lever and Ashby: public board feeds.
- SmartRecruiters: public company postings endpoint. Add the company identifier from
  `https://careers.smartrecruiters.com/<identifier>` under `boards.smartrecruiters`.
- Workday, SAP SuccessFactors and Oracle Recruiting are not yet generic plug-and-play
  sources in this version: their public career-site implementations differ by tenant/site.
  They require site-specific adapters and should not be added as guessed slugs.

## Three CVs (tracks)
`config.yaml` has a `tracks:` list, one per CV: **ai_engineer**, **ai_test_engineer**, **operations**.
A job is mapped to a track by its title (longest matching keyword wins, e.g. "AI Test Engineer" -> test
track, "Operations Associate" -> operations). That track's CV is what gets scored, attached to the Gmail
draft, and named in the alert. Put all 3 PDFs in the project folder and match the `cv_path` names exactly.
A title that matches no track is ignored, so add keywords to a track's `titles` to widen it.

## Tuning
All in `config.yaml`: track `titles` and `skills`, `exclude_title_words`, `max_years_experience`, `locations`,
`min_score`, and the company `boards` list (add every company you care about; the slug is in their
careers URL, e.g. `jobs.lever.co/<slug>`).

Set `use_discovered_boards: true` at the top level of your config to add boards from
`data/companies.db`. This is off by default. The fetcher reads the directory in read-only mode,
checks each career URL against the supported ATS board hosts, and skips duplicate board keys.
Enabling it adds up to several hundred boards to each fetch.

## Safety choices (deliberate)
- Drafts only, never auto-send. A wrong or generic email to a recruiter costs more than 30 seconds of review.
- No LinkedIn credentials stored anywhere. No Google password; OAuth with the narrowest scope.
- ATS web forms are not auto-submitted (CAPTCHAs, custom questions); open the link, forms prefill quickly.

## Tests
`python -m pytest -q` runs offline tests for company discovery, board fetching, filters, scoring,
email detection, Gmail attachments and deduplication.

### Entry-level search in the application inbox

Open the local inbox at http://127.0.0.1:8765/ and choose **Find jobs**. The inbox
starts with a 30-day window and searches across roles in Indian locations. It
includes public postings with a stated minimum of up to one year or an
entry-level signal such as a graduate title, and excludes obvious campus-only
recruitment. Check the full posting for eligibility, hiring location and
experience requirements. You can limit matches to your CV tracks or separately
include postings whose experience requirements are unclear.

**Companies A–Z** shows all directory records and a selected group of product
companies. It includes direct career links for companies with unsupported
posting feeds. Directory membership by itself does not establish current hiring.
**Add company career board URLs** searches additional supported board homepages
for that run without writing to your settings or the directory.

## Freshness-first upgrade

The example configuration now defaults to **24 hours** (1440 minutes). Existing
local configs are not overwritten. Set `search.max_age_minutes: 1440` (or
4320 for 72 hours). Greenhouse's `updated_at` is not proof of publication;
updated-only or missing dates are excluded from strict time filters. Date-only
publication values are interpreted at midnight UTC; treat them as day-level
estimates. Results have a freshness label, timestamp kind and listing status.

```bash
python -m jobhunter.search shortlist --hours 24 --fallback-72h --entry-level
python -m jobhunter.search shortlist --hours 72 --track ai_test_engineer
python -m jobhunter.poll once --dry-run
```

In MCP use `shortlist_jobs(hours=24, fallback_72h=True, entry_level=True)`
or `shortlist_jobs(hours=72)`. Widening is optional and occurs only when no
24-hour matches remain after tracker filtering. Entry mode uses the configured
maximum required years, labels uncertain experience, and excludes campus-only
and senior roles. CV scoring, CV selection, Gmail draft-only creation and
manual application tracking are unchanged. Shortlists use keyword scoring;
the pipeline and explicit fit tool retain existing optional LLM CV scoring.

**Direct boards:** Greenhouse, Lever, Ashby, SmartRecruiters and Recruitee.
For Recruitee add company slugs under `boards.recruitee`; the public offers
endpoint is used, and a missing publication timestamp stays unknown.

**Google fallback:** call `google_search_links(hours=24)` or `hours=72`
for manual Google searches without credentials. For automated discovery,
configure a Serper account and set `SERPER_API_KEY` in your local `.env`,
then set `google_discovery.enabled: true`. Requests may incur provider
charges. Only title/location queries go to the search provider; no CV is sent.
If direct boards supply no candidates meeting the configured filters, Google
results are checked against an HTTPS ATS host allowlist (19 domains including
Workday, iCIMS, Taleo, SuccessFactors, Workable and others). Only single
JobPosting JSON-LD records with company/title and non-expired validity are
ingested. Google's indexing date is not treated as the posting date.
Some dynamically rendered or blocked ATS pages cannot be parsed. These are
discovery integrations, **not** native API connectors for every ATS.

**Validation and duplicates:** direct API membership is evidence the listing
was on the board at fetch time. `search.validate_listing_pages: true` checks
up to `validation_limit` eligible results via GET, rejects explicit closure
or HTTP 404/410, and treats redirects/403/timeouts as uncertain, not closed.
Google candidates require structured posting data. This cannot establish that
a company is actively hiring or guarantee applicant counts. Cross-source
duplicates with the same canonical link are suppressed, including common
tracking parameters; applied/interview/offer/rejected records are hidden by
UID or canonical link. Different URLs for the same requisition may still
escape deduplication. No application is submitted and no email is sent.

## Public portfolio demo (free hosting)

The public dashboard is intentionally separate from the local MCP app. It imports
the existing ATS fetchers and ranking logic, but uses hard-coded, example skill
profiles and a bounded set of public company boards. It never calls the private
configuration loader, SQLite tracker, CV reader, Gmail or LLM APIs. It does not
accept CVs, secret inputs or arbitrary URLs.

Run locally:

```bash
pip install -r requirements-demo.txt
gunicorn --workers 1 --threads 4 --bind 0.0.0.0:8000 demo.app:app
```

Open http://localhost:8000. The live feed begins refreshing on the first page
request and caches results in memory for 15 minutes; reload after the initial
refresh. The 24-hour, 3-day, 5-day, 7-day and 14-day filters use actual publication timestamps, not update
dates. Partial board errors are displayed. Sample mode is explicitly fictional
and never provides application links. The example keyword score is not a
personal CV score or a probability of hiring.

Deploy with the root `render.yaml` Blueprint or a Render Python web service:
free instance, build `pip install -r requirements-demo.txt`, start
`gunicorn --workers 1 --threads 4 --bind 0.0.0.0:$PORT demo.app:app`, health
check `/healthz`. No credentials or environment secrets are needed. Free-tier
instances may sleep and restart, and the memory cache is intentionally disposable.
Do not configure Gmail, private config files, CVs or paid API keys on the
public service. Google ATS search links can be opened manually for free.

CI runs the original local MCP test suite and dashboard tests on push and PR.

### Personal browser workspace

Open `/workspace` from the public dashboard. Personal skills, profile labels,
application status, notes, follow-up dates and editable drafts stay in localStorage
on the current browser. No account, server-side personal storage, or private API
keys are required. Do not use on a shared device; localStorage is not encrypted,
and clearing browser data deletes it. Export a private JSON backup to preserve it.
CV text pasted for skill extraction is used locally and not saved. Personal scores
are keyword coverage, not LLM scores or hiring probabilities. The company directory
shows configured public boards. Eight candidate listings per feed refresh receive
best-effort page validation; others retain ATS-feed status.

The workspace provides manual job collection, duplicate detection, tracking,
follow-ups and a recruiter email preview. Opening Gmail only pre-fills a compose
window after confirmation: attach the CV and review yourself. Alternatively export
a local .eml draft with a selected attachment. No email is sent, and no application
is submitted. Direct Gmail API drafts with attachments, expanded local company
directory, LLM scoring and automated polling remain in the existing local MCP
app; this free hosted workspace cannot access local files or OAuth credentials.

### Portfolio engineering walkthrough and owner access

The deployed `/engineering` page documents the actual architecture and executes
ten deterministic synthetic regression examples against the eligibility and
deduplication functions. These are not production accuracy estimates. The
read-only `/api/status` route reports aggregate feed health without personal data.

For private owner access, configure `WORKSPACE_ACCESS_PASSWORD` (random 20+ character
access code) and `WORKSPACE_SESSION_KEY` (random 32+ character signing key) in the
Render service's Environment page, never in Git. Incomplete configuration locks
the workspace. Unconfigured local development remains device-only. The public
demo and engineering page remain accessible without authentication.
The owner login uses secure, HTTP-only SameSite cookies, CSRF checks, and bounded
failed attempts. Browser-stored data remains unencrypted and device-specific;
sign-out gates the server page but does not erase localStorage.

Alternatively, configure Google OIDC using `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`,
`WORKSPACE_OWNER_EMAIL`, and `WORKSPACE_SESSION_KEY`. Create a Web OAuth client
with the exact redirect URI `https://job-hunter-mcp.onrender.com/auth/callback`.
Only the configured verified email is accepted; the app requests openid/email
scope and does not store Google access tokens or request Gmail permissions.
Partial Google configuration fails closed. The OAuth integration requires Google
Cloud setup and an end-to-end authorization test before enabling on production.

### Expanded employer directory

The browser workspace has a curated 99-company directory spanning IT services,
Big Four/advisory, product software, startups, banking/GCC, industrial and
business services. The owner can combine name, alphabet, sector and coverage
filters. 24 configured ATS boards are polled; the remaining 75 entries link to
public company career portals and a Google ATS search using the chosen role,
location and time range. A listed employer does not mean it has active vacancies.
Manual portals are not scraped in the hosted demo. Seven additional
SmartRecruiters board endpoints were checked for API connectivity before adding;
current job availability and parsing remain best-effort.

### Larger India employer catalog and search coverage

The hosted workspace merges the curated catalog with the public factual career
portal snapshot from [Chayan](https://getchayan.com/career-pages-of-companies-in-india/)
(retrieved 20 December 2026, source reports last updated 23 November 2026).
It contains 672 distinct employer entries after name/known-alias merging, and
320 configured board identifiers across four compatible ATS providers.
Imported categories remain unclassified rather than being guessed. Imported
city metadata is directory information, not current vacancy location evidence.

The automatic feed checks the allowlisted board identifiers in batches of 16 and
publishes partial results as batches complete. It retains plausible early-career
India roles instead of caching all global descriptions. SmartRecruiters page
and detail requests have a per-board bound for free-hosting reliability; other
portals remain manual. Connectivity, completeness and vacancies are best-effort.

The 30-day filter remains based on known publication dates. In the owner
workspace, optional listed roles with unverified publication dates appear with an
explicit label; they are not counted as confirmed fresh. The public demo defaults
to strict dates. Expanded AI/ML adjacent title matching is deterministic and
entry-level requirements still apply.

### Evidence-based personal matching

The private workspace profile stores relevant professional experience in months,
completed qualification and verified project skill tags in browser-local storage.
The server extracts numeric experience ranges/months, explicit no-experience
requirements and early-career signals, preserving ambiguous requirements for
review. Preferred requirements are identified separately on a best-effort basis.
The personal browser score is the percentage of recognized skill mentions from
the posting covered by profile or project skill tags, not a hiring probability.
Education and experience comparisons are separate; a degree mention or numeric
minimum does not guarantee eligibility. Missing evidence never becomes a
positive eligibility claim. Results can be ordered by personal fit or original
search ranking. No private CV or profile data goes to the hosted server.
