# Job Searcher: Plan & Status

A personal tool that collects **software developer and adjacent roles** in **Berlin** or **remote within Germany**. It reads company job boards directly, not LinkedIn or other job pools, and shows the jobs in a React UI with direct links to apply. It never sends applications.

**Stack:** Django 5.2 + Django REST Framework, SQLite, httpx (backend) · Vite + React + TypeScript (frontend).

**Core idea:** most tech companies host their careers pages on an ATS (applicant tracking system) that has a public JSON or XML feed. The app keeps a **company registry** (company → ATS + board slug) and has **one adapter per ATS**. Adapters fetch every posting. A central filter keeps only relevant roles and locations.

See `README.md` for setup, run and cron instructions.

---

## ✅ Implemented (all original plan items done)

### Backend
- **Filters** (`jobs/filters.py`)
  - Region "countries" such as Ashby's `European Union`, `Europe` and `EMEA` count as allowing Germany.
  - A bare "Remote" is now judged together with the other locations: `Distributed · Seattle, WA` and `Remote · US` are rejected, while `Remote · Hamburg` is accepted. US `City, ST` strings and region codes (AMER, NAMER, APJ, ANZ, …) count as foreign.
  - `title_location_hints()`: remote fragments in titles ("… - EMEA Remote", "| Canada | Remote") feed into the location check. A region-only fragment can only rule Germany out ("Sales Engineer - UK"), never in, because titles like "Manager, DevRel, EMEA" name the team's scope rather than where it is.
  - The role rules were tightened from real data: category/procurement managers, lab/solar/installation engineers, technical marketing, IT support and business developers are excluded; "Developer Advocacy" and "Business Value Engineer" go to solutions; mobile is checked before data ("Android Engineer - AI").
- **Adapters** (`jobs/ats/`): greenhouse, lever (with EU host fallback), ashby (skips unlisted jobs), personio (`.de` then `.com`; an HTML redirect counts as not found), smartrecruiters (paginated), recruitee, workable (v3 POST, follows `nextPage`), jsonld (`@graph`/ItemList, TELECOMMUTE, applicantLocationRequirements). The registry is in `ADAPTERS` / `get_adapter()`.
- **Detection** (`jobs/ats/detect.py`): matches a URL pattern first, then fetches the page (with a browser-like UA) and looks for ATS links or embeds (the most frequent match wins), then falls back to JSON-LD, and otherwise raises a clear `DetectionError`.
- **Scraper** (`jobs/scraper.py`): a ThreadPoolExecutor fetches the boards while all DB writes happen on the calling thread, which avoids SQLite lock contention. It upserts by (company, external_id), keeps `first_seen_at`, closes vanished or now-irrelevant jobs and reopens jobs that come back. Errors are isolated per company, and a failing board leaves its existing jobs untouched. A background run is refused if another is running; a run older than 1 h is treated as abandoned.
- **Commands:** `scrape_jobs [--company] [--force] [-v2]`, `verify_companies [--all] [--deactivate]`, `probe_companies [--name] [--write] [--workers]`.
- **Admin:** companies (inline active toggle, active job counts), jobs (filterable), scrape runs (read-only).
- **API** (`/api/`): `jobs/` (q, role_category multi, seniority multi incl. `none`, location, company, since_days, active=true|false|all, ordering=newest|oldest|posted|title|company; hides inactive companies), `facets/` (each facet counted with all *other* filters applied), `companies/` (list/create-by-URL with an immediate first scrape, PATCH active/name, DELETE), `scrape/` (202, or 409 with the running run), `scrape/latest/` (204 if none).
- **Seed list:** `jobs/seed_candidates.py` (~180 candidates; `ats:slug` pins the ATS to avoid same-named companies) gives **115 verified boards** in `jobs/fixtures/companies.json`. All 115 respond to `verify_companies`.
- **Settings:** SECRET_KEY/DEBUG read from env (with local defaults), ALLOWED_HOSTS set to localhost.

### Frontend (`frontend/`)
- Vite proxy from `/api` to `:8000`.
- **Jobs page:** sidebar filters (search, Berlin/Remote segmented control, role and seniority chips with live counts, company, first-seen window, include-closed). Filters are synced to the URL. The job list shows badges, an Apply button (`target=_blank`), a careers-page link and "new" markers, with pagination.
- **Header:** last-scrape summary (board errors shown in a tooltip) and a **Refresh** button that polls progress and reloads the data when the run finishes.
- **Companies page:** add-by-URL form with detection feedback, a filterable table (active switch, board link, job count, last scraped, last error, remove).
- **Applied tracking:** clicking Apply (left or middle click) sets `Job.applied_at` via `POST /api/jobs/{id}/applied/` (`DELETE` undoes it). The row shows a green "✓ Applied <date>" badge and an "Open again" button, with mark/undo links. The "My applications" filter (`?applied=yes|no`) includes closed postings in the Applied view, and you can sort by applied date. The scraper never touches `applied_at`.
- **Archiving:** "archive" sets `Job.archived_at` via `POST /api/jobs/{id}/archived/` (`DELETE` restores it). Archived jobs are hidden by default; the Archived filter (`?archived=no|all|yes`) shows or isolates them (the archived-only view includes closed postings, and the Applied view includes archived applications). Sortable by archived date; the scraper never touches `archived_at`.
- Light and dark mode. `npm run build` and `npm run lint` are clean.

### Verification done
- `manage.py test jobs`: **53 tests** pass (filters, adapters on recorded samples, detection, scraper upsert/close/isolation, API).
- `verify_companies`: 115/115 boards OK. `scrape_jobs`: about 470 relevant jobs in ~25 s, with no errors. The job sample was spot-checked for role and location quality, and several false positives were fixed (see the filter notes above).
- Headless-browser check of the UI: filters, search, URL sync, Apply links, Refresh progress, add company (good URL and 404 URL) and remove company all work, with no console errors.

---

## 💡 Possible next steps
- **More ATSs:** Teamtailor (Tibber, Ecosia?), Workday, SAP SuccessFactors, join.com and Softgarden would cover many of the ~65 candidates still without a board (Zalando, Scalable, Taxfix, Mambu, Klarna, Revolut, …). Some careers pages (Zalando, Ecosia) are behind bot protection and return 403.
- **Group duplicates:** some companies post the same role once per country (Elastic, Grafana, Mozilla). The UI could group them by (company, title).
- **Personio rate limits:** the probe can hit 429s under high concurrency. Re-probe missing names with `--workers 2`.
- Star individual jobs; notes per application.
