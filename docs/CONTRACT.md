# Program Report Studio — Build Contract

Single source of truth for parallel build agents. Do not deviate from API shapes or behaviour below. If something is ambiguous, choose the simplest option consistent with this document and note it in your final report.

## Product

A small full-stack app for a **fictitious** Hong Kong NGO community service centre ("晴光社區服務中心"). Staff import activity records (CSV/XLSX), manage records, view statistics, generate a service report with an AI agent, review/fix/edit it, approve it, and export a `.docx`. Numbers are always computed by Python/SQL; the LLM only writes prose. A deterministic template generator ("demo mode") works without any API key.

UI language: Traditional Chinese (zh-HK). Report text: Traditional Chinese. Repo docs/README: English.

## Repo layout

```
program-report-studio/
  backend/app/
    __init__.py        # exports create_app()
    main.py            # app = create_app()
    config.py          # settings from env
    db.py              # sqlite helpers + schema
    schemas.py         # pydantic models (if used)
    routes/            # health, imports, activities, stats, reports
    services/          # importer, stats, number_check, report_agent, exporter, audit
  frontend/            # Vite + React (JSX) app, build output frontend/dist
  tests/               # black-box pytest via TestClient
  sample_data/         # activities_sample.csv, activities_with_errors.csv
  requirements.txt
  requirements-dev.txt
  .github/workflows/ci.yml
  README.md
  docs/ARCHITECTURE.md
  docs/CONTRACT.md
```

## Backend entry points & config

- `backend/app/__init__.py` MUST export:
  `create_app(db_path: str | Path | None = None, llm_client: Any | None = None, demo_mode: bool | None = None) -> FastAPI`
- `backend/app/main.py` MUST define `app = create_app()`.
- `llm_client`: any object with `complete(messages: list[dict]) -> str` (used by tests). When provided, it is used unless `demo_mode=True`.
- Env vars:
  - `PRS_DB_PATH` — default `<repo>/data/program-report-studio.db` (create parent dirs).
  - `PRS_DEMO_MODE` — `1/true` forces demo, `0/false` forces API mode; unset = demo if no `DEEPSEEK_API_KEY`.
  - `DEEPSEEK_API_KEY`, `DEEPSEEK_MODEL` (default `deepseek-chat`), `DEEPSEEK_BASE_URL` (default `https://api.deepseek.com`).
  - `PRS_CORS_ORIGINS` — default `http://localhost:5173,http://127.0.0.1:5173`.
- If API mode is active but there is no client and no key, `POST /api/reports/generate` returns 503 `{"detail": "未設定 DEEPSEEK_API_KEY"}`.
- SQLite: a fresh connection per request (no ORM required). Create schema on `create_app`.
- Serve `frontend/dist` if it exists: mount `/assets` static, SPA fallback for non-`/api`, non-`/sample-data` GET paths returning `index.html`. Mount `/sample-data` -> repo `sample_data/` directory if it exists. Never shadow `/api`.
- CORS enabled for `PRS_CORS_ORIGINS`.

## Database schema

```sql
imports(id INTEGER PRIMARY KEY AUTOINCREMENT, filename TEXT, file_hash TEXT UNIQUE,
        total_rows INTEGER, imported_rows INTEGER, failed_rows INTEGER, created_at TEXT);
import_errors(id INTEGER PRIMARY KEY AUTOINCREMENT, import_id INTEGER, row_number INTEGER,
              column TEXT, message TEXT);
activities(id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT, title TEXT, category TEXT,
           participants INTEGER, volunteers INTEGER, volunteer_hours REAL, notes TEXT,
           import_id INTEGER NULL, created_at TEXT);
reports(id INTEGER PRIMARY KEY AUTOINCREMENT, period_start TEXT, period_end TEXT, title TEXT,
        status TEXT, content_json TEXT, checks_json TEXT, data_snapshot TEXT,
        version INTEGER, created_at TEXT, updated_at TEXT,
        approved_by TEXT NULL, approved_at TEXT NULL);
audit_log(id INTEGER PRIMARY KEY AUTOINCREMENT, report_id INTEGER NULL, action TEXT,
          actor TEXT, timestamp TEXT, detail TEXT);
```

- `reports.status` is `draft` or `approved`.
- Timestamps: UTC ISO-8601 with `Z` (e.g. `2026-12-29T06:00:00Z`).
- `date` is ISO `YYYY-MM-DD`; `period_start <= period_end`.
- `audit_log.detail` is a JSON string (small dict). Audit actions: `import.created`, `activity.created`, `activity.updated`, `activity.deleted`, `report.generated`, `report.edited`, `report.approved`, `report.exported`.
- SQL aggregates must be done in SQL (`SUM`, `COUNT`, `GROUP BY`), not by looping in Python for stats endpoints.

## API contract (`/api` prefix)

All errors use FastAPI shape `{"detail": "..."}` (details are zh-HK strings except pydantic 422s).

### Health
- `GET /api/health` -> `{"status": "ok", "demo_mode": bool, "llm": "demo" | "deepseek" | "custom"}`

### Imports
- `POST /api/imports` — multipart form field `file` (.csv or .xlsx, <= 5 MB).
  - Required exact headers after trimming whitespace: `日期, 活動名稱, 類別, 參加人數, 義工人數, 義工時數, 備註`.
  - File-level failures: unsupported extension / >5MB -> 422 `{"detail": ...}`; missing required headers -> 422 `{"detail": "缺少必要欄位: ..."}` (list missing headers); zero data rows -> 422 `{"detail": "檔案沒有資料列"}`.
  - Duplicate file (same SHA-256 already imported) -> 409 `{"detail": "此檔案已匯入過"}`.
  - Per-row validation never aborts the import; valid rows are inserted, invalid rows are recorded in `import_errors`.
    - `row_number` = spreadsheet row number, header is row 1, first data row is 2.
    - `日期`: required, real ISO date `YYYY-MM-DD`. XLSX may supply a `datetime`/`date` cell (accepted).
    - `活動名稱`, `類別`: required non-empty.
    - `參加人數`, `義工人數`: required non-negative integer (reject 1.5, -1, text, empty).
    - `義工時數`: required non-negative number (decimals allowed, empty rejected).
    - Cross-field rule: `義工人數 == 0 and 義工時數 > 0` -> error on column `義工時數`, message `義工人數為 0 但義工時數大於 0`.
    - `備註`: optional (blank -> `""`). CSV decoding: utf-8-sig first, fall back gbk/cp1252; strip cells.
  - Response 200:
    ```json
    {"import_id": 1, "filename": "x.csv", "total_rows": 10, "imported_rows": 8,
     "failed_rows": 2, "errors": [{"row_number": 3, "column": "日期", "message": "..."}]}
    ```
  - Audit `import.created`, actor `staff`, detail includes counts.
- `GET /api/imports` -> newest first: `[{"id", "filename", "total_rows", "imported_rows", "failed_rows", "created_at"}]`.

### Activities
- `GET /api/activities?from=YYYY-MM-DD&to=YYYY-MM-DD&category=...` -> list ordered by `date DESC, id DESC`; `from`/`to` inclusive; optional filters; invalid date -> 422.
- `POST /api/activities` body `{"date","title","category","participants","volunteers","volunteer_hours","notes"}` (notes optional) -> 201 activity object `{id, date, title, category, participants, volunteers, volunteer_hours, notes, import_id, created_at}`. Validate same field rules; `volunteers==0 and volunteer_hours>0` -> 422.
- `PUT /api/activities/{id}` same body -> 200 updated; 404 if missing.
- `DELETE /api/activities/{id}` -> 204; 404 if missing.

### Stats
- `GET /api/stats/summary?from=&to=` (both optional; invalid date -> 422) ->
  ```json
  {"period": {"from": null, "to": null},
   "totals": {"activities": 0, "attendee_visits": 0, "volunteers": 0, "volunteer_hours": 0},
   "by_month": [{"month": "2026-01", "activities": 0, "attendee_visits": 0, "volunteer_hours": 0}],
   "by_category": [{"category": "長者服務", "activities": 0, "attendee_visits": 0, "volunteer_hours": 0}]}
  ```
  - `attendee_visits` = SUM(participants); `volunteers` = SUM(volunteers); `volunteer_hours` = SUM(volunteer_hours) rounded to 2 decimals in output.
  - `by_month` sorted by month asc; `by_category` sorted by category asc (Python sort of SQL rows is fine only for ordering; aggregates stay in SQL).
  - SQLite returns `SUM(...)` for empty set as null — coalesce to 0.

### Reports
Report object shape (used by detail/generate/update/approve):
```json
{
  "id": 1, "period_start": "2026-01-01", "period_end": "2026-03-31",
  "title": "2026 年第一季服務報告", "status": "draft",
  "content": {"sections": [{"heading": "服務概況", "paragraphs": ["..."]}],
              "cited_record_ids": [1, 2]},
  "checks": {"passed": true, "mismatches": [{"section_index": 0, "paragraph_index": 1,
              "number": "999", "message": "數字 999 不在統計資料中"}]},
  "version": 1, "created_at": "...", "updated_at": "...",
  "approved_by": null, "approved_at": null,
  "data_snapshot": {"period": {"from": "...", "to": "..."},
                    "stats": {"totals": {...}, "by_month": [...], "by_category": [...]},
                    "activities": [{...}], "generated_at": "..."}
}
```
- `POST /api/reports/generate` body `{"from": "YYYY-MM-DD", "to": "YYYY-MM-DD", "title": optional, "actor": optional (default "staff")}`.
  - Invalid dates / from > to -> 422 (or 400; pick one and be consistent).
  - Period has no activities -> 422 `{"detail": "此期間沒有活動記錄"}`.
  - Default title: `f"{from} 至 {to} 服務報告"`.
  - Snapshot = period stats + activity records in period (ordered date, id) at generation time.
  - Call LLM (or demo template). LLM interface: `llm.complete(messages)` returns a string. Messages: system + user prompt. Prompt MUST instruct: zh-HK prose, use only facts provided, never invent or calculate numbers, numbers must appear verbatim from facts, output JSON only with `sections` and `cited_record_ids`, use four headings `服務概況`, `主要服務內容`, `義工參與`, `總結與建議`.
  - Tolerantly parse JSON (strip ```json fences, slice first `{` to last `}`). Validate: `sections` non-empty list; each section has non-empty `heading` and non-empty list of non-empty strings `paragraphs`; `cited_record_ids` list of ints (default `[]`). Invalid -> 502 `{"detail": "AI 回傳格式無效，請重試"}`.
  - Run number check (see below), persist, audit `report.generated`, return report object.
- `GET /api/reports` -> newest first, same fields as report object (data_snapshot may be omitted from list; include `checks`).
- `GET /api/reports/{id}` -> full report object; 404 if missing.
- `PUT /api/reports/{id}` body `{"title": optional, "content": optional, "actor": optional}` (at least one field; content has same shape as above). Only drafts editable: approved -> 409 `{"detail": "已批准的報告不可修改"}`. Recompute checks against stored snapshot, `version += 1`, `updated_at` now, audit `report.edited`. Return report object.
- `POST /api/reports/{id}/approve` body `{"approved_by": "..."}` (non-empty, 422 if blank). Approved already -> 409. If `checks.passed` is false -> 409 `{"detail": "報告仍有數字與統計不符，請先修正"}`. Set `status=approved`, `approved_by`, `approved_at`, audit `report.approved`. Return report object.
- `GET /api/reports/{id}/export.docx` -> `.docx` bytes; only approved reports: draft -> 409 `{"detail": "請先批准報告再匯出"}`. Headers: `Content-Type: application/vnd.openxmlformats-officedocument.wordprocessingml.document`, `Content-Disposition: attachment; filename="report-{id}.docx"`. Document: title, period line, a statistics table (`活動數目`, `服務人次`, `義工人次`, `義工時數` with values), then each section heading + paragraphs. Audit `report.exported`. 404 if missing.

### Audit
- `GET /api/audit-log?report_id=&limit=` -> newest first, limit default 50, max 200: `[{"id", "report_id", "action", "actor", "timestamp", "detail"}]` (`detail` parsed dict or null).

## Number check (critical logic)

- Allowed numbers are derived **only** from the report's stored `data_snapshot`:
  - all numeric values in stats: `totals` values, and each `by_month` / `by_category` row's `activities`, `attendee_visits`, `volunteer_hours`;
  - each activity's numeric fields: `participants`, `volunteers`, `volunteer_hours`;
  - date components (year, month, day) of `period.from`, `period.to`, and every activity `date`;
  - numbers appearing inside activity text fields `title`, `notes`, `category`, and the report title (if any);
  - counts: `len(by_month)`, `len(by_category)`, `len(activities)`.
- Scan every paragraph of `content.sections[].paragraphs` for Arabic number tokens: `\d+(?:,\d+)*(?:\.\d+)?` (percent sign ignored, i.e. `12%` checks `12`).
- Normalise numbers with `Decimal` (strip commas, strip trailing zeros) and compare as canonical strings; e.g. `12`, `12.0`, `12.00` are equal.
- Each token not in the allowed set becomes a mismatch `{"section_index", "paragraph_index", "number": token_as_written, "message": "數字 {token} 不在統計資料中"}`.
- `checks = {"passed": len(mismatches) == 0, "mismatches": mismatches}`.
- Run at generate time and on every PUT; store in `checks_json`. Approval + export depend on the stored checks.
- Date components allow `2026年1月1日至3月31日`; a token like `2026` appearing in text is allowed because 2026 is a year component. `3月` month is allowed. Do not allow arbitrary numbers.

## Demo template generator

Deterministic, zh-HK, four headings in order:
1. `服務概況` — totals sentence (activities, attendee visits, volunteers, volunteer hours) and period.
2. `主要服務內容` — one bullet-like paragraph per `by_category`: `{category}：{activities} 項活動，{attendee_visits} 服務人次，義工服務 {volunteer_hours} 小時。`; optionally list a few activity titles.
3. `義工參與` — totals sentence for volunteers and hours (handle 0 gracefully).
4. `總結與建議` — qualitative 2–3 sentences without new numbers (no automatic "growth" claims).
- `cited_record_ids` = all activity ids in the snapshot.
- Every number used must be in the allowed set (so checks pass).
- Format hours without unnecessary `.0` (e.g. `12.5`, `30`).

## LLM client (DeepSeek)

- Use `httpx` (already a dependency) to POST `{DEEPSEEK_BASE_URL}/chat/completions` with `Authorization: Bearer <key>`, body `{"model": ..., "messages": messages, "temperature": 0.2, "max_tokens": 1200}`; timeout ~60s; return `choices[0].message.content`; raise on non-2xx. No streaming, no tools API needed — the "tools" are read-only data embedded in the prompt; do NOT allow the model to write to the DB.
- `.env` is not required; document env vars in README.

## Frontend (frontend/)

- Vite + React (JSX), plain CSS (no UI library, no chart library). `npm run build` must succeed and produce `frontend/dist`.
- Vite dev proxy: `/api` and `/sample-data` -> `http://127.0.0.1:8000`.
- Single-page app with top/side navigation, 4 views: `匯入資料`, `活動記錄`, `統計圖表`, `服務報告`.
- Design: clean professional, light background, teal/green accent, cards, rounded corners, readable Chinese typography; responsive down to tablet width. No emoji in headings. Show product name `Program Report Studio` and subtitle `數字由程式計算・AI 只寫文字・人手指令審批`.
- 匯入資料: file input (accept `.csv,.xlsx`), upload button, loading state, error banner with `detail`, result summary (匯入成功數 / 失敗數), errors table (列號/欄位/訊息), recent imports table; instructions for required columns; link `下載範例 CSV` -> `/sample-data/activities_sample.csv` and `下載錯誤示範 CSV` -> `/sample-data/activities_with_errors.csv`.
- 活動記錄: filters (由日期/至日期/類別), table (日期, 活動名稱, 類別, 參加人數, 義工人數, 義工時數, 備註, 操作), add/edit form (modal or inline panel), delete with `confirm()`, refresh after mutations. Show empty state.
- 統計圖表: period filter (from/to), four stat cards, monthly bar chart built from CSS/SVG (attendee visits per month; show label + value), by-category table, by-month table. Re-fetch stats when filter changes.
- 服務報告: 
  - New report form (from, to, title) + `生成報告` button; shows note `未設定 API key 時使用範本模式` and current LLM mode from `/api/health`.
  - Reports list with status badge (`草稿`/`已批准`), period, title, version; click to open detail.
  - Detail: editable title; each section heading + paragraphs as textareas (draft only); `儲存草稿`; checks panel: green `數字檢查通過` or red list of mismatches with section/paragraph labels; `批准` requires approver name input (disabled unless checks passed); approved shows approver/time; `匯出 Word` button (only enabled when approved; use `<a href="/api/reports/{id}/export.docx">` or fetch blob); audit trail list for this report (fetch `/api/audit-log?report_id=`).
  - After any edit, save first (PUT) before approve; approve button calls API and refreshes detail; show API errors clearly.
- All fetch errors must surface `detail` text to the user; never fail silently.

## Tests (tests/) — black-box, pytest

- Use `fastapi.testclient.TestClient` with `create_app(db_path=tmp_path/"test.db", llm_client=..., demo_mode=...)`. Never require network or a real API key.
- `FakeLLM` object with `complete(messages)` returning a valid JSON payload (four standard headings) and a configurable "wrong number" payload for number-check failure tests.
- Required coverage:
  1. health + demo flag
  2. CSV import success (rows imported, row numbers/errors for bad rows, audit), missing headers 422, empty file 422, unsupported extension 422, duplicate file 409, XLSX import works
  3. row validation rules (bad date, non-integer/negative counts, non-numeric/negative hours, cross-field rule, blank title/category, optional notes)
  4. activities CRUD + filters + 404
  5. stats hand-calculated totals/by_month/by_category + inclusive date boundaries + empty period
  6. demo report generation: 4 sections, checks pass, snapshot, status draft, version 1; empty period 422
  7. fake LLM report: number check passes for valid; wrong number flagged; approve blocked when mismatches; edit to fix -> checks pass -> approve succeeds; approved cannot be edited (409); approve blank name 422; double approve 409
  8. export docx: only approved allowed (draft 409), bytes are a valid docx (`docx.Document(BytesIO(...))`), contains title, a heading, a stats value
  9. audit log records actions and filters by report_id
- Tests must be deterministic and fast.

## README / docs

- README.md: overview, screenshot placeholder (real screenshots added later by lead if available), features, architecture (mermaid), quickstart, env vars, API table, number-check & approval workflow, sample data, tests & CI, "AI usage & verification" section, limitations / out of scope, repo link `https://github.com/peterszetotszho-code/program-report-studio`.
- docs/ARCHITECTURE.md: data flow, schema, decisions & trade-offs (numbers computed in SQL; LLM read-only; deterministic demo mode; stored snapshot for reproducibility; approval gate), number-check algorithm, agent prompt design, what was deliberately excluded, future work.

## Ownership (parallel agents)

- Backend agent: `backend/**` only.
- Frontend agent: `frontend/**` only (including package-lock.json).
- Test agent (later): `tests/**` only.
- Lead: sample_data, requirements, CI, README/docs, integration fixes, final verification.

Do not run `git commit`. Do not touch other agents' directories.
