# Job Hunter MCP user guide

Job Hunter is a local application inbox for entry-level job searches. It reads public job boards, ranks openings by configured skills, and keeps application notes and follow-up dates in SQLite.

## Run a demo

From the repository folder, create a virtual environment, install the dependencies, and start the inbox.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m jobhunter.inbox
```

1. Open the local address printed in the terminal.
2. Clear **Include directory boards** to try the configured sample boards without downloading the optional directory.
3. Select **Find jobs**. Expand the date window or allow listings with unclear experience if the initial filters return few results.
4. Open a posting or select **Save to tracker**. In **Tracker**, try adding a note and follow-up date to your local record.

The example settings work without Gmail credentials. For personal use, copy `config.example.yaml` to `config.yaml` and add your own skills and CV paths. Apply through the original posting and update the tracker after submitting. Keep your personal config, CVs, credentials, and application database out of Git.

## How the workflow works

- **Search.** The inbox fetches public Greenhouse, Lever, Ashby, and SmartRecruiters feeds. The optional company directory also links to careers sites outside those feeds.
- **Rank.** Title, location, and experience signals narrow the result set. Keyword overlap helps rank jobs and suggest a CV track. Check the original posting for full eligibility.
- **Track.** SQLite stores the application status, notes, and follow-up date. Recruiter email previews are optional, and saving a Gmail draft requires a configured account and user approval in the inbox.

## Engineering walkthrough

A repeated click during a slow search used to open an error page. The inbox now launches one background search, redirects to the results page, and refreshes that page while the search runs. Repeated requests reuse the in-progress search. The existing results remain visible while the new search runs.

Board coverage is a separate design constraint. Supported feeds can be searched automatically. The directory provides direct careers links for other employers, including Workday-based sites.

Run the offline suite with `python -m pytest -q`. It includes tests for board validation, entry-level filters, tracker behavior, duplicate search requests, and recruiter draft approval.

See the [README](../README.md) for configuration, the company directory, and MCP tools.
