# Program Report Studio

[![CI](https://github.com/peterszetotszho-code/program-report-studio/actions/workflows/ci.yml/badge.svg)](https://github.com/peterszetotszho-code/program-report-studio/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.170-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![License](https://img.shields.io/badge/License-MIT-green)

A small full-stack tool for a (fictitious) Hong Kong NGO community service centre: import activity attendance records, manage them, compute statistics, let an AI agent draft the service report **using only those facts**, verify every number in the draft, have a person approve it, and export a Word document.

The project mirrors the real reporting work of NGO teams: turning attendance sheets into quarterly or funder reports, under pressure to be accurate and auditable.

![Dashboard](docs/screenshots/dashboard.png)

![Report review](docs/screenshots/report.png)

## The problem this solves

NGO staff often spend hours turning activity attendance records into service reports. An AI can write fluent prose quickly, but it can also silently state a wrong number, and a wrong number in a report submitted to a funder or the Social Welfare Department is a real problem. This project demonstrates a safer way to use AI here:

1. **Numbers are computed by code.** SQL and Python calculate all statistics. The LLM never calculates or edits a number.
2. **The AI only writes prose from supplied facts.** The report agent receives the computed statistics and period records; it cannot read or write the database.
3. **A deterministic check verifies every number in the prose** against the facts snapshot. Any number not in the facts is flagged.
4. **A human must approve.** Drafts can be edited and re-checked; reports with unresolved mismatches cannot be approved; only approved reports can be exported.

## Features

- **CSV / XLSX import** with required-column checks, per-row validation errors (shown with the original spreadsheet row number), and duplicate-file protection (SHA-256).
- **Activity management**: list/filter by date range and category, add, edit, delete.
- **Statistics**: period totals (activities, attendee visits, volunteers, volunteer hours), monthly and category breakdowns, hand-built bar chart.
- **AI report drafting**: four standard zh-HK sections (`服務概況`, `主要服務內容`, `義工參與`, `總結與建議`), DeepSeek when configured, deterministic template fallback (demo mode) when no API key is set.
- **Number check**: scans every paragraph and flags numbers that are not backed by the snapshot (with section/paragraph position).
- **Approval workflow**: draft → edit (versioned) → approve with approver name → export `.docx`; approved reports are immutable.
- **Audit log** for imports, activity changes, report generation, edits, approval and export.
- **Reproducibility**: each report keeps the exact statistics and records snapshot used at generation time; checks after edits re-run against that snapshot, not current data.
- **Tests and CI**: a deterministic pytest suite with an injected fake LLM, plus GitHub Actions running tests and the frontend build.

## Architecture

```mermaid
flowchart LR
    CSV[CSV / XLSX] --> IMP[Importer<br/>validate each row]
    IMP --> DB[(SQLite)]
    DB --> STATS[Stats service<br/>SQL aggregates]
    DB --> SNAP[Facts snapshot<br/>stats + records]
    STATS --> SNAP
    SNAP --> AGENT[Report agent /<br/>demo template]
    AGENT --> DRAFT[Report draft<br/>JSON sections]
    DRAFT --> CHECK[Number check<br/>allow-list vs prose]
    CHECK --> HUMAN{Human review}
    HUMAN -->|edit, re-check| CHECK
    HUMAN -->|approve| DOCX[Word export]
    DRAFT -. reviewed copy .-> DB
    CHECK -. checks .-> DB
```

- **Backend**: FastAPI + SQLite (no ORM; explicit SQL), per-request connections. Serves the built frontend as a single process.
- **Frontend**: React + Vite, plain CSS, no UI or chart libraries.
- **AI**: DeepSeek chat completion via `httpx`; prompt includes only the facts snapshot and strict fact-only rules. Demo mode replaces the LLM with a deterministic template generator.

More detail, including decisions and rejected alternatives, is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). The build contract used for parallel implementation is in [docs/CONTRACT.md](docs/CONTRACT.md).

## Quick start

Prerequisites: Python 3.12+, Node.js 20+ (npm included).

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1        # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt

cd frontend
npm install
npm run build                     # outputs frontend/dist
cd ..

uvicorn backend.app.main:app --reload
```

Open <http://127.0.0.1:8000>.

No API key is required: if `DEEPSEEK_API_KEY` is not set, the app starts in **demo mode** and drafts reports with the deterministic template generator.

For frontend development with hot reload: run the backend as above, then in another terminal `cd frontend && npm run dev` and open <http://localhost:5173> (Vite proxies `/api` and `/sample-data` to port 8000).

### 60-second walkthrough

1. **匯入資料** → upload `sample_data/activities_sample.csv`. Expect 24 rows imported, 0 failed.
   - Upload `sample_data/activities_with_errors.csv` to see per-row validation errors (bad date, non-numeric participants, zero volunteers with positive hours, etc.).
2. **統計圖表** → keep the period 2026-01-01 to 2026-03-31 and review totals, the monthly bar chart and category breakdown.
3. **服務報告** → generate a report for 2026-01-01 to 2026-03-31. The draft passes the number check (green).
4. Edit a paragraph and add a made-up number, e.g. `服務 999 人次`, then save → the number check turns red, lists the mismatch, and **批准** is blocked.
5. Remove the wrong number, save, enter an approver name and approve → **匯出 Word** becomes available.

## Sample data

| File | Purpose |
|---|---|
| `sample_data/activities_sample.csv` | 24 clean activity records across 2026 Q1 — a fictitious centre, 晴光社區服務中心. |
| `sample_data/activities_with_errors.csv` | 6 rows with 5 deliberate validation failures for the import error view. |

Both are served by the backend at `/sample-data/...` and linked from the import page.

## Configuration

| Environment variable | Default | Notes |
|---|---|---|
| `PRS_DB_PATH` | `<repo>/data/program-report-studio.db` | SQLite file; parent directories are created. |
| `PRS_DEMO_MODE` | unset | `1`/`true` forces the deterministic template; `0`/`false` forces API mode; unset = demo when no key. |
| `DEEPSEEK_API_KEY` | — | When present (and not forcing demo), reports are drafted by DeepSeek. |
| `DEEPSEEK_MODEL` | `deepseek-chat` | Model name. |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com` | OpenAI-compatible chat completions endpoint base. |
| `PRS_CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated origins allowed in dev. |

Example (PowerShell): `$env:DEEPSEEK_API_KEY="sk-..."` before starting uvicorn. Never commit `.env` or keys.

## API

All endpoints are under `/api`; errors are `{"detail": "..."}` with Traditional Chinese messages.

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Status and current LLM mode (`demo` / `deepseek` / `custom`). |
| POST | `/imports` | Upload CSV/XLSX (`multipart/form-data`, field `file`); returns counts and row errors. |
| GET | `/imports` | Recent imports, newest first. |
| GET | `/activities?from=&to=&category=` | Filtered activity list. |
| POST | `/activities` | Create activity. |
| PUT | `/activities/{id}` | Update activity. |
| DELETE | `/activities/{id}` | Delete activity. |
| GET | `/stats/summary?from=&to=` | Totals plus monthly and category breakdowns (SQL aggregates). |
| POST | `/reports/generate` | Generate a draft for `{from, to, title?}`; runs number check. |
| GET | `/reports` | List reports, newest first. |
| GET | `/reports/{id}` | Full report (content, checks, snapshot, status). |
| PUT | `/reports/{id}` | Edit a draft (title/content); re-runs number check; bumps version. |
| POST | `/reports/{id}/approve` | Approve with `{approved_by}`; refused while checks fail. |
| GET | `/reports/{id}/export.docx` | Word export; only approved reports. |
| GET | `/audit-log?report_id=&limit=` | Audit trail, newest first. |

## Number checking

For each report the backend builds an allow-list of numbers from the stored snapshot:

- totals and every monthly / category metric;
- each activity's participants, volunteers and volunteer hours;
- year/month/day components of the period and activity dates;
- numeric substrings in activity titles, categories, notes and the report title;
- the counts of months, categories and activities.

Every Arabic number token in every paragraph (`\d+(?:,\d+)*(?:\.\d+)?`) is normalised with `Decimal` and compared against the allow-list. Unknown tokens become mismatches, block approval, and are shown in the UI with section and paragraph position. `%` is ignored; Chinese numerals are not scanned (a documented limitation — see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)).

The check is intentionally strict: a derived figure such as an average is flagged, because it is not a fact in the snapshot. The prompt tells the model not to calculate. The trade-off is a few false positives in exchange for catching any invented number.

## AI usage & verification

This repository was built with AI coding tools as day-to-day collaborators. The design, review and verification approach:

- **A written contract first.** The API, database schema, validation rules, number-check algorithm and approval gate were specified before implementation (`docs/CONTRACT.md`), and AI tools implemented backend, frontend and tests against it in parallel.
- **Verification is automated and deterministic.** `pytest` injects a fake LLM and exercises the full flow, including number-check pass/fail, approval blocking, immutability and the Word export content; CI runs it on every push. The frontend build is part of CI.
- **The model is kept away from the numbers.** AI writes prose only; statistics come from SQL; the number check is deterministic Python; a human approves. This was the key design decision, not an afterthought.
- **I can explain and change every part.** See "Design decisions" in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the why behind each choice (snapshot storage, allow-list check, demo mode, no RAG, no ORM, scope boundaries).

## Testing and CI

```powershell
.venv\Scripts\python.exe -m pytest -q
cd frontend && npm run build
```

- Backend tests live in `tests/` and use FastAPI `TestClient` with a temporary SQLite database and an injected fake LLM — no network, no API key.
- GitHub Actions (`.github/workflows/ci.yml`) runs `pytest -q` and `npm run build` on pushes and pull requests.

## Project structure

```
backend/app/          FastAPI app: config, db, schemas, routes/, services/
frontend/             Vite + React UI (src/pages, src/components, src/api.js, src/styles.css)
tests/                black-box pytest suite
sample_data/          sample CSV files (clean + validation-error demo)
docs/                 CONTRACT.md, ARCHITECTURE.md, screenshots/
.github/workflows/    CI
```

## Design decisions and limitations

Key decisions, rejected alternatives and out-of-scope items are documented in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). In short: no auth or multi-tenancy, no mobile app, no real client data, no RAG (the data is tabular), no ORM (the SQL should be readable), and Chinese-numeral scanning is not implemented yet.

All names, centres and records are fictitious; the sample data is synthetic.

## License

MIT — see [LICENSE](LICENSE).
