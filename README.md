# Job Searcher

A personal tool that collects **software developer and adjacent roles** in **Berlin** or **remote within Germany**
straight from company job boards (not LinkedIn or other aggregators) and shows them in a small React UI with direct
links to apply. It never applies on your behalf.

Most tech companies host their careers page on an applicant tracking system (ATS) with a public feed. The app keeps a
registry of companies (company → ATS + board slug), fetches every posting through one adapter per ATS, and keeps only
relevant roles and locations.

Supported boards: Greenhouse, Lever, Ashby, Personio, SmartRecruiters, Recruitee, Workable, plus any careers page that
publishes schema.org `JobPosting` JSON-LD.

## Quick start

Requirements: Python 3.12+, Node 20+, make.

```bash
make            # installs deps, migrates, loads ~115 companies, first scrape, then starts both frontend and backend servers
```

Open http://localhost:5173 (API on http://localhost:8000/api/). Ctrl-C stops both servers. Later runs skip
everything that is already done, so `make` is also the everyday "start it" command.

Other targets (`make help`): `setup`, `dev` (start servers only), `backend`, `frontend`, `scrape`, `verify`, `test`,
`build`, `clean`.

<details><summary>Manual setup without make</summary>

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python manage.py migrate
.venv/bin/python manage.py loaddata companies
.venv/bin/python manage.py scrape_jobs
.venv/bin/python manage.py runserver          # terminal 1
cd ../frontend && npm install && npm run dev   # terminal 2
```

</details>

Clicking **Apply** opens the posting in a new tab and marks the job as applied: it gets a green "✓ Applied" badge, the
button turns into "Open again", and the **My applications** filter lists everything you applied to (including postings
that have since closed). Use "mark as applied" / "undo applied" to fix it by hand.

Click **archive** on a job you looked at that isn't a fit: it fades out and disappears from the list on the next reload
(click **unarchive** to bring it back). The **Archived** filter shows them again (Show) or lists only them.

Open http://localhost:5173. The **Refresh** button in the header starts a scrape in the background and shows progress.
On the **Companies** tab you can add a company by pasting its careers URL (the ATS is detected automatically), and
switch boards on or off. The Django admin is at http://localhost:8000/admin/ (create a user with
`manage.py createsuperuser`).

## Management commands

| Command                                   | What it does                                                                                                                        |
| ----------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| `scrape_jobs [--company NAME] [-v 2]`     | Scrape all active boards (or one) and sync jobs. Jobs no longer listed are marked closed.                                           |
| `verify_companies [--all] [--deactivate]` | Hit every board and report posting counts and errors; optionally deactivate dead boards.                                            |
| `probe_companies [--name NAME] [--write]` | Try slug guesses for the candidates in `jobs/seed_candidates.py` across all ATSs; `--write` updates `jobs/fixtures/companies.json`. |

## Scheduled scraping (cron)

```cron
0 */6 * * * cd /home/philippe/code/job-searcher/backend && .venv/bin/python manage.py scrape_jobs >> /tmp/job-searcher.log 2>&1
```

## Tests

```bash
make test     # backend tests + frontend type-check, build and lint
```

Adapter tests parse real recorded responses in `backend/jobs/tests/samples/`; no test hits the network.

## How relevance is decided (`backend/jobs/filters.py`)

- **Role:** the title must name an engineering role (engineer, developer, Entwickler, architect, SRE, QA, …) and must
  not match the exclude list (recruiters, product managers, designers, sales, hardware engineering, …). The first
  matching category wins: management, security, solutions/DevRel, DevOps/platform, mobile, data/ML, QA, full-stack,
  frontend, backend, general software.
- **Location:** Berlin anywhere in the locations, or remote work where Germany is allowed (Germany, DACH, EU, Europe,
  EMEA, CET, a German city, "Global"), using structured country/remote fields when the ATS provides them. A bare
  "Remote" is rejected when the other locations, countries or title only name other places
  (e.g. "Remote · Seattle, WA", "Senior Engineer | Canada | Remote").

## Layout

```
backend/
  config/                 Django settings and URLs
  jobs/
    ats/                  one adapter per ATS, detect.py (URL → ATS + slug), jsonld.py fallback
    filters.py            role and location classification
    scraper.py            threaded fetch + upsert/close logic, background runs
    api.py, urls.py       REST API (/api/jobs, /api/facets, /api/companies, /api/scrape)
    management/commands/  scrape_jobs, verify_companies, probe_companies
    fixtures/companies.json
frontend/src/             React UI (JobsPage, CompaniesPage, ScrapeStatus)
```
