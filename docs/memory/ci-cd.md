# CI/CD — GitHub Actions

## Main Orchestrator: `daily-scrape-analyze-deploy.yml`

Triggered manually (`workflow_dispatch`) or on a schedule: `0 18 * * *` UTC. GitHub delays
scheduled runs heavily — in practice they start around 22:30–24:00 UTC.

```yaml
jobs:
  scrape:    uses: ./.github/workflows/scrape.yml
  process:   uses: ./.github/workflows/process.yml   # needs: scrape
  deploy:    uses: ./.github/workflows/reusable-build-deploy.yml
             # needs: process, only if process.outputs.data_changed == 'true'
```

## Scrape Job (`scrape.yml`)

- Runs `python analyzer/run_scraping.py`
- Uploads artifact: `scraped-data` (contents of `data/scraped/`)
- Needs: `GEMINI_API_KEY` secret

## Process Job (`process.yml`)

- Installs: `pandoc`, `libreoffice` (for non-PDF document conversion)
- Checks out repo with `submodules: true`
- Sets up Python env via `.github/actions/analyzer-setup`
- Downloads `scraped-data` artifact from scrape job
- Runs `python -u analyzer/run_processing.py`
- Env vars: `GEMINI_API_KEY`, `GIS_PROXY_URL`, `GIS_PROXY_AUTH`
- Archives data: copies `*_documents.json` → `*_documents_old.json` for next run's diff
- Commits changes to `data/` submodule, pushes to submodule remote
- Updates main repo submodule pointer, commits and pushes
- Outputs: `data_changed` (bool), `new_commit_sha`

## Deploy Job (`reusable-build-deploy.yml`)

- Only runs if `process.outputs.data_changed == 'true'`
- Builds Astro site: `npm run build` in `website/`
- Deploys to GitHub Pages via `actions/deploy-pages`
- Deployed URL: `https://lesoochranarske-zoskupenie-vlk.github.io/vlk_uradne_tabule/`

## Other Workflows

| File | Purpose |
|---|---|
| `ci.yml` | General code quality checks |
| `website-only.yml` | Manual website rebuild without scraping/processing |

## Reusable Actions (`/.github/actions/`)

**`analyzer-setup/`** — Sets up Python environment:
- Creates venv
- Installs `analyzer/requirements.txt`
- Caches pip downloads

**`download-workflow-artifact/`** — Downloads artifacts from a specific workflow run,
used by `process.yml` to get scraped data from a remote `scrape.yml` run.

## Secrets Required

All are **repository secrets** (Settings → Secrets and variables → Actions), not environment
secrets — only the Pages deploy job runs in an environment (`github-pages`), so jobs could not
see environment secrets.

| Secret | Used by |
|---|---|
| `GH_PAT` | All workflows — `actions/checkout` of the repo + `data` submodule; `process.yml` also pushes to both repos with it |
| `GEMINI_API_KEY` | scrape.yml, process.yml — Gemini LLM and OCR |
| `GIS_PROXY_URL` | process.yml — Slovak cadastral OGC proxy |
| `GIS_PROXY_AUTH` | process.yml — Auth token for GIS proxy |
| `GOOGLE_GEOCODING_API_KEY` | process.yml — geocoding fallback (`gis_geocoding.py`) |
| `PUBLIC_CONVEX_URL` | reusable-build-deploy.yml — Convex backend URL baked into the website build |

`GH_PAT` must be a fine-grained token owned by the `Lesoochranarske-zoskupenie-VLK` org with
**Contents: Read and write** on both `vlk_uradne_tabule` and `vlk_uradne_tabule_data`. When it
expires or is invalid, checkout fails with `could not read Username for 'https://github.com'`
(even though the repos are public). It has an expiry date — renew it before then.

## Debugging a Run

- Read job logs: `gh api repos/Lesoochranarske-zoskupenie-VLK/vlk_uradne_tabule/actions/runs/<run_id>/jobs`
  to get job ids, then `gh api .../actions/jobs/<job_id>/logs`. (Older `gh` versions lack
  `gh auth token` and `gh run view --log` may print nothing; the raw API works.)
- In the process job log, `Nájdených N nových dokumentov na spracovanie starých max 7 dní`
  says how many documents were picked up.
- **A green run does not mean documents were processed.** Per-document failures (LLM errors,
  download errors) are caught and logged; the job still succeeds. Grep the process log for
  `Chyba počas LLM analýzy`, `Error extracting text from PDF` and HTTP status codes. Example:
  in Dec 2026 every document failed with Gemini `402 Payment Required` (prepaid credits
  depleted) while the run showed green and the site got no new documents.
- `deploy` only runs when `process` reports `data_changed`; to rebuild the site alone, trigger
  `website-only.yml` (`gh workflow run website-only.yml -R Lesoochranarske-zoskupenie-VLK/vlk_uradne_tabule`).
