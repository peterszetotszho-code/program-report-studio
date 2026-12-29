# Architecture & Design Decisions

## What this is

NGO Report Assistant (NGO 服務報告助手) is a small full-stack system that turns activity records into a human-reviewed service report. It was built as a portfolio project modelled on the day-to-day reporting work of a Hong Kong NGO community service centre:

1. Import activity attendance records (CSV/XLSX), with per-row validation errors.
2. Manage the records.
3. View SQL-computed statistics (period totals, monthly and category breakdowns).
4. Have an AI agent draft the narrative report **using only the supplied facts**.
5. Check every number in the draft against the computed statistics.
6. Let a human edit and approve it, then export a `.docx`.

The fictitious centre used in sample data is 晴光社區服務中心. All data is synthetic.

## High-level flow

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

## Data model

| Table | Purpose |
|---|---|
| `imports` | One row per uploaded file: filename, SHA-256 hash, row counts, timestamp. The unique hash makes re-uploading the same file a 409 instead of a silent duplicate. |
| `import_errors` | Row-level validation errors, tied to an import. Row numbers are spreadsheet row numbers (header = 1). |
| `activities` | The normalised activity records. `date` is ISO `YYYY-MM-DD`. `import_id` links back to the source file. |
| `reports` | Report metadata, `content_json` (editable prose + cited record ids), `checks_json`, `data_snapshot` (facts used at generation time), version and approval fields. |
| `audit_log` | Append-only record of imports, activity changes, report generation/edits/approval/export. |

SQLite was chosen because the app is single-tenant, read-heavy and tiny; a file database keeps setup to one command and makes the demo trivially portable. Connections are opened per request; schema is created by `create_app`.

## Report generation pipeline

1. **Facts**: the service computes period statistics with SQL (`SUM`, `COUNT`, `GROUP BY`) and loads the matching activity records. Together with the period dates they form the `data_snapshot`.
2. **Prompt**: the LLM receives only that snapshot. It is instructed to write four sections in Traditional Chinese (`服務概況`, `主要服務內容`, `義工參與`, `總結與建議`), use only supplied facts, never calculate or invent numbers, and return JSON.
3. **Parse & validate**: the content is parsed tolerantly (code fences stripped) and validated structurally. Anything that does not match the section/paragraph shape is rejected with a 502 rather than stored half-broken.
4. **Number check**: every Arabic number token in the prose is compared against an allow-list derived from the snapshot (see below).
5. **Persist**: the report is stored as `draft`, with the checks and the snapshot. An audit entry is written.

On `PUT`, the draft's content is updated and the check is **re-run against the stored snapshot**, not against current database state. This is deliberate: editing an activity next month must not silently change the facts behind an old report. On approval, the stored checks are the gate; export is only possible after approval.

## The AI agent: read-only by construction

The "agent" is intentionally narrow. It receives pre-computed facts in its prompt and produces JSON prose; it has no database access, no write tools, and no ability to change statistics. This is a deliberate choice for a reporting workflow where trust matters more than autonomy:

- Numbers can never be changed by the model because the model never computes the numbers that reach the user.
- Citations (`cited_record_ids`) tie the prose back to the records it was shown.
- Without any API key the app falls back to a deterministic template generator that produces the same four-section structure. Tests use a fake LLM object, so no network or key is ever required by CI.

Prompt design notes: explicit facts-only constraint; explicit no-calculation rule; required headings; JSON-only output; low temperature. Traces are not stored — only the resulting content and the facts snapshot. In a production system I would add prompt/version metadata to `reports` and evaluate the number-check on a labelled set.

## Number check

This is the part that makes the workflow trustworthy, and the part with the most interesting trade-offs.

```
allowed = {
  totals values, each by_month/by_category metric,
  each activity's participants/volunteers/volunteer_hours,
  year/month/day components of the period and each activity date,
  numeric substrings in activity title/notes/category and the report title,
  counts of months, categories and activities in the period
}
for each paragraph:
  for each token matching \d+(?:,\d+)*(?:\.\d+)?:
    if normalise(token) not in allowed:
      flag it
```

- Normalisation uses `Decimal` so `12`, `12.0` and `12.00` agree; thousands separators are removed; `%` is ignored.
- Date components are allowed so "2026年1月1日至3月31日" passes.
- The check is strict: a token like `999` or `上升 3%` (when 3 is not a fact) is flagged. This aims for **zero false negatives at the cost of some false positives** — a human can reword a flagged sentence, but a reviewer cannot spot a wrong number hidden in fluent prose. Averages or other derived figures are intentionally not allowed; the prompt tells the model not to calculate them.
- Known limitations: Chinese numerals (e.g. 三十) are not scanned; numbers written as words in English are not scanned. These are acceptable for the zh-HK scope and would be the next hardening step.

## Trade-offs and rejected alternatives

| Decision | Why |
|---|---|
| LLM writes prose only; SQL computes all statistics | Removes the highest-risk failure mode (confidently wrong arithmetic). Also lets us use a cheap model. |
| Store the facts snapshot with each report | Reproducibility: checks and citations still make sense after records change; this also makes the audit trail meaningful. |
| Number check allow-list instead of asking the LLM to self-verify | Verification must be deterministic and testable. |
| Deterministic demo mode | The project can be evaluated immediately without keys/network; tests never call the network. |
| Block approval on failed checks, block export until approved | The product promise is "numbers verified and a human signed off". |
| Per-row import errors, not abort-on-first-error | Real attendance files usually contain a few broken rows; staff need to see all of them at once. Row numbers refer to the original spreadsheet. |
| SQLite + FastAPI + React/Vite | Minimal moving parts, easy to run locally and deploy as a single process with the built frontend. |
| No ORM | The schema is five tables and the statistics are hand-written SQL; adding SQLAlchemy would hide the SQL I want a reviewer to see. |
| No RAG / vector database | The input is structured tabular records; SQL is the right retrieval mechanism. RAG would add complexity without improving factuality. |
| No auth | The demo is single-staff, local. Auth/RBAC would be the first production addition (the `audit_log` and `approved_by` fields are the extension points). |
| No mobile / no case management | Out of scope by design: keep the project about one workflow and make the boundary explainable. |

## Out of scope

Authentication and roles, multi-tenancy, sending emails, OCR, PDF export, scheduled reporting, and any real client data. The sample dataset and centre are fictitious.

## Testing strategy

- **Black-box API tests** via FastAPI `TestClient` with an injected fake LLM: import validation, statistics, report flow, number check, approval gate, docx content, audit log.
- **Deterministic** — no network, no real API key, temporary SQLite file per test.
- **CI** runs `pytest` and `npm run build` on every push.

## Future work

1. Prompt/version metadata, and an evaluation set for the report generator.
2. Chinese-numeral scanning and structured number claims in the JSON rather than free-text scanning.
3. Authentication/RBAC, and an approval queue with reviewer roles.
4. Export to PDF/Excel (statistics tables) in addition to Word.
5. A "report template" abstraction so centres can supply their own section headings.
