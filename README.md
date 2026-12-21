# Job Hunter MCP

**Fresh job discovery, explainable CV matching, and human-in-the-loop application tracking.**

[![CI](https://github.com/sherlie-10/job-hunter-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/sherlie-10/job-hunter-mcp/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB)
![MCP](https://img.shields.io/badge/Protocol-MCP-555555)
![Flask](https://img.shields.io/badge/Web-Flask-000000)
![Deployment](https://img.shields.io/badge/Render-Free%20tier-46E3B7)

[**Try the live dashboard**](https://job-hunter-mcp.onrender.com/) · [**Explore the engineering showcase**](https://job-hunter-mcp.onrender.com/engineering) · [User guide](docs/user-guide.md)

## Overview

Job Hunter MCP is a Python-based job discovery and application management system designed to help early-career candidates find relevant openings directly from employer career pages.

Instead of relying solely on crowded job boards, it integrates public Applicant Tracking System (ATS) feeds, filters jobs by freshness and eligibility, ranks opportunities against candidate skills, and supports a controlled recruiter-email and application-tracking workflow.

The project includes a deployed Flask portfolio dashboard, an access-controlled personal browser workspace, and a separate local Model Context Protocol (MCP) server. Applications are always submitted manually by the candidate; the application never sends emails.

### Project highlights

| Metric | Latest verified release |
| --- | --- |
| Employer directory | 672 distinct employer entries |
| Configured public ATS board IDs | 320 across four hosted providers |
| Search windows | 24 hours, 3, 5, 7, 14 and 30 days |
| Previous verified automated tests | 82 passed (74 Python + 8 JavaScript); additional workspace regressions added below |
| Deployment | Render free tier |
| Continuous integration | [Passing GitHub Actions run](https://github.com/sherlie-10/job-hunter-mcp/actions/runs/50631104385) |

Directory and board counts are configuration/snapshot counts, not a count of live vacancies or proof every board responds.

## Features

| Capability | Implementation |
| --- | --- |
| ATS discovery | Greenhouse, Lever, Ashby and SmartRecruiters on the hosted demo; Recruitee additionally supported locally |
| Freshness filtering | Distinguishes actual publication timestamps from edits and unknown dates |
| Expanded discovery | Employer career directory and Google ATS search links; optional structured search-provider ingestion locally |
| Early-career eligibility | Extracts required experience ranges, months, junior signals and preferred requirements |
| CV matching | Skills, project skills, degree and relevant professional experience in the owner workspace; optional LLM scoring locally |
| Explainability | CV-listed vs project-only evidence, explicit required vs preferred skills, experience and qualification evidence, application-readiness guidance |
| Deduplication | Canonical posting URLs, source IDs and tracker-aware filtering |
| Listing validation | Board membership, bounded best-effort link validation and explicit closure detection |
| Application tracker | Status, notes, follow-up reminders and private backup export |
| Recruiter assistance | Editable application emails and referral messages based on saved profile evidence; local Gmail API draft creation with CV attachment, or browser compose preview |
| Engineering evaluation | Deterministic regression examples, automated tests, feed health endpoint and CI |

## System architecture

```mermaid
flowchart TD
    A["Public ATS feeds"] --> B["Provider adapters and normalization"]
    B --> C["Freshness, location, entry-level filters"]
    C --> D["Deduplication and listing validation"]
    D --> E["Track classification and ranking"]
    E --> F["Flask public dashboard"]
    E --> G["Owner workspace — authenticated"]
    E --> H["Local MCP server / CLI / inbox"]
    G --> I["Browser-local CV profiles, personal matching, tracker"]
    H --> J["Private CV files, scoring, SQLite tracker"]
    H --> K["Optional local Gmail draft API"]
    L["Employer directory / Google ATS links"] --> F
    L --> G
    M["Optional local structured discovery fallback"] --> C
    I --> N["Human reviews and applies manually"]
    J --> N
    K --> N
```

The hosted dashboard and local MCP share job-fetching and ranking utilities but have deliberately separate data boundaries. Personal CV files, local tracker databases, Gmail credentials and optional LLM keys are not deployed to the public service.

### Technology stack

- **Python 3.12 / MCP SDK** — tool server, job pipeline and CLI.
- **HTTPX, Requests, BeautifulSoup** — public provider APIs and structured posting parsing.
- **Flask, Jinja, JavaScript, CSS** — SSR dashboard and browser-local workflows.
- **SQLite** — local tracking and deduplication.
- **PyPDF, Gmail API / OAuth** — optional local CV reading and draft creation.
- **Anthropic API** — optional local AI-assisted scoring/drafting, disabled by default.
- **Pytest, Node test runner, GitHub Actions** — regression testing.
- **Gunicorn, Render** — free hosted deployment.

## How matching works

1. **Normalize:** Convert ATS responses into consistent job records with a title, company, location, publication evidence and link.
2. **Filter:** Apply the selected time window, role category, location and early-career criteria.
3. **Validate:** Suppress canonical-link duplicates and exclude explicitly closed listings when detected.
4. **Extract evidence:** Identify numeric experience minimums/ranges, months, no-experience and junior signals. Keep missing or ambiguous requirements for review.
5. **Rank:** Compare recognized posting skills with the selected CV profile and project skill tags. Separate explicit required skills, preferred skills and ambiguous mentions; rank by experience evidence, application-readiness guidance, explicit requirement coverage and overall coverage. The owner can also select the original ranking.
6. **Review:** Distinguish CV-listed and project-only evidence, highlight required skill gaps, compare education and professional experience separately, and prepare an editable application or referral message. No profile data leaves the browser during matching.

For the hosted personal workspace, the skill-coverage score is:

```
recognized posting skills covered by profile or project skills
------------------------------------------------------------ × 100
              recognized skills mentioned in posting
```

If no recognized skills or saved skill evidence are available, the score is unavailable. Explicit required skill coverage uses the same formula restricted to skills in clearly required wording or sections. Preferred skills and ambiguous mentions do not trigger required-skill gaps. Mixed or conflicting wording is deliberately left unclassified. The readiness guidance highlights experience gaps, missing required skill evidence or uncertain eligibility; it never confirms eligibility or rejects an application. Experience and qualification comparisons are separate from these percentages. A missing experience requirement is a potential match, not confirmed eligibility. The hosted matcher is **rule-based**, not a trained ML model or hiring-probability predictor.

The three supported CV tracks are AI Engineering, QA & AI Evaluation, and Operations. The existing local pipeline supports optional LLM scoring using private configuration; enabling it can share CV/job content with that provider and may incur charges.

## Live demo

The [public dashboard](https://job-hunter-mcp.onrender.com/) offers live ATS results and an explicitly fictional sample mode, with no owner data or automatic application actions. The [engineering page](https://job-hunter-mcp.onrender.com/engineering) shows ten deterministic synthetic evaluation cases; these are regression checks, not an estimate of real-world matching accuracy.

The owner workspace supports:

- CV profile labels, verified skills, project skill tags, qualification and relevant professional experience in months.
- Personal matching, saved jobs, follow-ups, notes and application tracking.
- Searchable employer directory spanning product companies, IT services, advisory, startups, banking/GCC, industrial and business services.
- Editable recruiter email and referral-message drafts using CV-listed and project-only evidence, copy-to-clipboard, Gmail compose handoff, and local `.eml` draft export. Referral drafts include the original HTTPS posting link but do not invent job IDs, recipients, skills or attachments.
- Browser-local data export/import.

Personal data lives in browser localStorage, not in a hosted database. It does not sync between devices, is not encrypted at rest by this app, and can be lost when browser storage is cleared. Use a trusted device and keep an appropriate private backup. Sign-out does not erase browser-local data. The hosted workspace cannot access local CV files directly or create Gmail API drafts.

## Getting started locally

Requires Python 3.12 recommended. Run from the repository root:

```bash
git clone https://github.com/sherlie-10/job-hunter-mcp.git
cd job-hunter-mcp
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp -n config.example.yaml config.yaml
cp -n .env.example .env
python -m jobhunter.poll check
python -m jobhunter.poll once --dry-run
```

On Windows, activate the virtual environment using the equivalent PowerShell command. Edit the private `config.yaml` for your roles, skills, locations and CV paths. Keep personal PDFs and credentials out of Git. The example settings work without Gmail credentials or paid APIs.

### Local inbox and shortlist

```bash
python -m jobhunter.inbox
python -m jobhunter.inbox --digest --discovered --days 7
python -m jobhunter.search shortlist --hours 24 --fallback-72h --entry-level
python -m jobhunter.search shortlist --discovered --days 7 --track ai_engineer --html shortlist.html
```

Open the local inbox address printed in the terminal (normally http://127.0.0.1:8765/). Use Find jobs, Save to tracker, and Follow-ups. Review recruiter recipients, CVs and drafts before use.

Omit `--discovered` to search the configured boards only. Add `--save` to the shortlist command to preserve matches without overwriting existing application status and notes.

```bash
python -m jobhunter.search update 'JOB_ID' applied --notes 'Applied via careers page'
python -m jobhunter.search tracker --status applied
```

Optional local polling:

```bash
python -m jobhunter.poll loop
```

The polling interval is configurable in `config.yaml`; first-run seen-state avoids flooding alerts. Telegram notifications and draft creation are optional. Polling never submits applications or sends email.

### MCP integration

Configure a local MCP client (for example Claude Desktop):

```json
{
  "mcpServers": {
    "job-hunter": {
      "command": "/full/path/job-hunter-mcp/.venv/bin/python",
      "args": ["/full/path/job-hunter-mcp/server.py"]
    }
  }
}
```

Or Claude Code:

```bash
claude mcp add job-hunter -- /full/path/job-hunter-mcp/.venv/bin/python /full/path/job-hunter-mcp/server.py
```

| Tool | Purpose |
| --- | --- |
| `fetch_new_jobs` | Fetch recent matching listings |
| `shortlist_jobs` | Rank jobs and recommend a CV track |
| `google_search_links` | Generate manual ATS discovery searches |
| `score_job_fit` | Evaluate fit against the local profile/CV |
| `draft_hr_message` | Prepare recruiter message text |
| `create_gmail_draft` | Save a local-authorized Gmail draft, optionally with CV |
| `track_application` | Record status, notes and follow-up |
| `list_tracked` | Inspect the tracker |
| `run_pipeline_now` | Execute a polling pass; dry-run by default |

Example: ask your MCP client to run `shortlist_jobs(hours=24, fallback_72h=True, entry_level=True)` or `shortlist_jobs(hours=72)`. Widening to 72 hours is optional and occurs when no 24-hour matches remain after tracker filtering.

### Gmail drafts (optional, local only)

Enable Gmail API in a Google Cloud project, configure OAuth consent and a Desktop OAuth client, and save the downloaded credentials as private `credentials.json`. First draft creation opens authorization in your browser. The application requests the `gmail.compose` scope (which authorizes compose operations including sending); **the implementation only creates drafts**, not send operations. It does not request full inbox read access. Verify every draft and attachment yourself, and send manually in Gmail.

### CV tracks and search coverage

Configure `tracks`, `titles`, `skills`, `cv_path`, excluded title words, locations, `max_years_experience`, `min_score`, and board identifiers in `config.yaml`. Each role is mapped to the configured track using the best title keyword match. Local keyword ranking and optional LLM scoring have distinct behavior.

To populate the optional local employer directory:

```bash
mkdir -p data
python -c 'from jobhunter.company_discovery import refresh_directory; print(refresh_directory())'
```

Set `use_discovered_boards: true` to read supported board identifiers from the directory (off by default). The local fetcher supports Greenhouse, Lever, Ashby, SmartRecruiters and Recruitee. Workday, iCIMS, Taleo, SAP SuccessFactors and similar sites may be discovered through Google links but are not all native feed adapters.

Optional automated Google discovery uses `SERPER_API_KEY` and `google_discovery.enabled: true` in local settings. It may incur provider charges and is disabled in the hosted demo. Only title/location queries go to that search service, not CV data. It validates an HTTPS ATS-host allowlist and parses eligible single-job JSON-LD records. Dynamic or blocked sites may be unavailable.

## Run and deploy the web dashboard

```bash
pip install -r requirements-demo.txt
gunicorn --workers 1 --threads 4 --bind 0.0.0.0:8000 demo.app:app
```

Open http://localhost:8000. Sample mode is fictional and has no application links. Live search refreshes in background batches of 16 boards and displays partial results and fetch errors. Cache lifetime is 15 minutes; reload after the initial refresh.

The root [render.yaml](render.yaml) defines a free Render Python web service with Gunicorn and a health check at `/healthz`. The live `/api/status` endpoint reports aggregate feed health. Free instances may sleep, cold-start and restart; the feed cache is disposable.

### Owner access and security

The deployed owner workspace is access-code protected. To configure an independent deployment, set these in the Render environment, **never in Git**:

- `WORKSPACE_ACCESS_PASSWORD`: random access code, at least 20 characters.
- `WORKSPACE_SESSION_KEY`: random signing key, at least 32 characters.

Alternatively configure Google OIDC with `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `WORKSPACE_OWNER_EMAIL` and `WORKSPACE_SESSION_KEY`. Use the exact callback URL for your deployment; the current implementation uses `https://job-hunter-mcp.onrender.com/auth/callback` (adjust the configured public origin in `demo/auth.py` for another hostname). Google login is optional and requires OAuth setup and an end-to-end authorization test before activation. The requested scope is openid/email, not Gmail.

Partial auth configurations lock the workspace; a completely unconfigured environment runs in device-only mode and is **not owner-authenticated**. Configure owner auth before making it publicly available. Secure HTTP-only SameSite session cookies, CSRF checks and bounded failed attempts protect the configured owner login. Do not deploy CVs, SQLite databases, private configs, Gmail tokens or paid API keys to the public service.

## Testing and reliability

```bash
pip install -r requirements.txt -r requirements-demo.txt
python -m pytest -q
python -m compileall -q jobhunter demo server.py
node --test tests/test_workspace.js
```

[GitHub Actions](.github/workflows/ci.yml) runs the Python suite, compilation checks and JavaScript tests on pushes and pull requests. The previous verified release passed 82 automated tests covering ATS adapters, search filters, freshness, duplicates, tracking, draft behavior, access control, experience evidence and personal skill matching. The expanded workspace suite adds six regression checks for requirement context, ambiguous wording, readiness, evidence-backed outreach and ranking. Run `node --test tests/test_workspace.js` for the 14-case workspace suite.

## Design decisions and limitations

- **Employer coverage:** 672 employer records do not mean 672 automatically searchable feeds. The hosted dashboard configures 320 board identifiers across four providers and links remaining employers to manual career portals. Some feeds fail, change, or return incomplete data. SmartRecruiters page/detail fetches are bounded for free-hosting reliability.
- **Freshness:** Greenhouse update timestamps and missing dates are not proof of posting. Optional unverified-date results are labeled separately in the owner workspace; strict searches exclude them. Google's index time is not the posting date.
- **Listing status:** ATS membership is evidence at fetch time, not proof a vacancy is genuinely hiring. Best-effort validation handles explicit closures and 404/410; redirects, blocks and timeouts remain uncertain. Different URLs can still represent the same requisition.
- **Matching:** Deterministic keyword and experience extraction can miss synonyms, complex requirements and degree equivalencies. Required/preferred classification depends on explicit wording, formatting, and section headings; a flattened or ambiguous posting may be classified as unclear. CV-listed skills are self-reported, not verified professional experience; project-only skills are labeled separately. Always review the original job description. The score is not a hiring probability.
- **Scale:** The free service retains a bounded early-career India candidate set, publishes progressive results, and displays up to 250 ranked rows per search. It does not continuously crawl every employer or every job board.
- **Human control:** There are no automatic job applications or email sends. Review postings, recipient addresses and CV content manually.

Employer catalog source: curated career sites and the public factual career-portal snapshot from [Chayan](https://getchayan.com/career-pages-of-companies-in-india/) (retrieved 20 December 2026; source reports last updated 23 November 2026). Imported city metadata represents directory information, not confirmed job locations; unclassified categories are not guessed.

---

**Portfolio focus:** real API integrations, explainable matching, defensive handling of imperfect external data, evaluation, CI/CD and privacy-conscious human-in-the-loop workflows.
