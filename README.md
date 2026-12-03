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
