# TSG Smart Audit Management System: Architecture

## 1. System overview

```
 ┌──────────────────────┐        ┌──────────────────────┐
 │ Auditor Android app  │        │  Admin Web Portal    │
 │ Flutter, offline DB  │        │  React + TypeScript  │
 └──────────┬───────────┘        └──────────┬───────────┘
            │  HTTPS / JSON (JWT)           │
            └──────────────┬────────────────┘
                   ┌───────▼────────┐        ┌─────────────────────┐
                   │ FastAPI backend│───────▶│ AI providers         │
                   │ /api/v1        │        │ vision · STT · LLM   │
                   └──┬─────────┬───┘        │ (pluggable adapters) │
                      │         │            └─────────────────────┘
            ┌─────────▼──┐  ┌───▼──────────────────┐
            │ PostgreSQL │  │ Object storage (S3)  │
            │            │  │ photos · audio · PDF │
            └────────────┘  └──────────────────────┘
```

One backend and one database serve both clients. Files go to private object storage and are only
served through permission-checked API endpoints.

## 2. Technology stack and why

| Layer | Choice | Reason |
|---|---|---|
| Mobile | **Flutter 3** (Dart), `drift`/SQLite, `camera`, `geolocator`, `record` | One codebase, native-speed camera and mic, mature offline storage, small APK; iOS later for free. |
| Web portal | **React 18 + TypeScript + Vite**, React Router, TanStack Query, Recharts, Leaflet | Fast SPA, strong typing, simple static deployment (any CDN/S3/nginx). Next.js SSR adds server cost without benefit for an authenticated admin tool. |
| Backend | **Python 3.13 + FastAPI**, SQLAlchemy 2, Alembic, Pydantic 2 | Python is the natural home for AI/vision/audio libraries; FastAPI gives typed, documented REST APIs (OpenAPI at `/docs`). |
| Database | **PostgreSQL 16** | Relational integrity for audits plus JSONB for flexible questionnaire configuration and answers. |
| Storage | **S3-compatible** (AWS S3, Cloudflare R2, MinIO, Azure via gateway); local disk in dev | Cheap, durable, server-side encryption, swappable through one interface. |
| AI | Provider adapters: vision LLM (Claude / GPT-4o / Gemini), speech-to-text (Whisper / Google / Azure, English + Hindi), LLM for summaries | Providers change fast; adapters let TSG switch per capability without code changes elsewhere. |
| PDF | ReportLab | Pure-Python, precise layout, no headless browser on the server. |
| Jobs | In-process background tasks in Phase 3, moving to a Redis/RQ worker for production scale | Keeps Phase 1 simple; the pipeline interface does not change. |
| Deploy | Docker images; any cloud (AWS / GCP / Azure / DigitalOcean) with managed Postgres and S3 | Portable, no vendor lock-in. |

## 3. Modules (backend packages)

```
backend/app
├── core/          config (env only), security (bcrypt, JWT), permission catalogue
├── db/            engine, session, declarative base
├── models/        org (users, roles, clients, locations), templates, audits, analysis
├── schemas/       request/response models
├── api/v1/        auth · admin · templates · audits · field · review · dashboard
└── services/      scoring (deterministic) · geo (geofence) · storage · audit_data · pipeline · ai/ · reports/
```

## 4. Data model (30 tables)

**Identity & access**: `users`, `roles`, `permissions`, `role_permissions`, `user_sessions` (hashed refresh tokens, per device), `password_reset_tokens`, `regions`.

**Client master data**: `clients` (branding, requirements JSON), `brands`, `locations` (store/dealer, GPS, geofence radius override).

**Questionnaires**: `audit_templates` (code + version; published versions are immutable), `template_sections` (weight), `template_questions` (type, config, weight, max score, scoring rules, pass condition, critical flag, negative marks, evidence rules, AI guidance).

**Execution**: `audits` (assignment + execution state), `audit_auditors` (many auditors, one lead), `audit_responses` (auditor's own answers, never altered by AI), `audit_section_notes`, `media` (original files + SHA-256, GPS, capture time, source camera/gallery, EXIF), `location_events` (GPS at start / evidence / submit, geofence result, exceptions), `submissions` (device-generated UUID prevents duplicates; attempt number), `audit_events` (complete status/review history).

**Analysis & output**: `audit_scores` (rule-based only), `ai_jobs`, `transcriptions`, `findings` (source = photo_ai / voice_ai / summary_ai / reviewer; `ai_original` preserves untouched AI text), `audit_summaries`, `reports` (versioned PDFs).

**Platform**: `activity_log` (append-only security trail), `notifications`, `counters` (gap-free readable codes such as `TSG-A-2026-000001`).

## 5. Audit lifecycle

```
assigned ──start──▶ in_progress ──submit──▶ submitted ──▶ under_review ──▶ approved
                        ▲                         │              │        │
                        └──────── returned ◀──────┴──────────────┘        │
                                     ▲            └──▶ rejected           │
                                     └────────────── reopen ◀─────────────┘
(open audits can be cancelled)
```

* The auditor can edit only in `in_progress` and `returned`. Everything else is locked server-side.
* Every transition writes an `audit_events` row with actor, time and comment.

## 6. Offline sync design (mobile)

1. **Download**: `GET /field/audits/{id}/package` returns details, instructions, full questionnaire and anything already synced. Stored in SQLite.
2. **Work offline**: answers, notes, photos, recordings and GPS fixes are written to SQLite and app storage immediately (survives app kill).
3. **Sync queue**: an outbox replays operations when connectivity returns:
   * `POST /start` is idempotent (second call returns `already_started`).
   * `PUT /responses` carries device `answered_at`; the server keeps the newest, so a stale copy never overwrites.
   * `POST /media` carries a device-generated `client_uuid` (and optional SHA-256): retries return the original record and corruption is detected.
   * `POST /submit` carries a device `client_uuid`: a double-tap or retry returns the same submission ID.
4. Submission is allowed only after all evidence is uploaded; the app shows per-item sync status.

## 7. Scoring engine (deterministic)

Implemented in `services/scoring.py`, fully unit-tested. Inputs are only the template rules and auditor responses.

* Per question: Yes/No (configurable yes/no scores), options with scores (multi-select capped), rating (linear or explicit map), numeric (score ranges), text/photo/voice (score for providing it, or pass condition).
* Pass conditions: `equals`, `not_equals`, `in`, `not_in`, `min`, `max`.
* Negative marking on failure, Not Applicable (excluded from max), question weight, section weight.
* Outputs: question, section and overall %, compliance % (passed / evaluated), critical failures, pass/fail against the template threshold (a critical failure fails the audit when configured).
* AI never writes to `audit_scores`.

## 8. AI analysis pipeline (Phase 3)

```
submit ─▶ score (rules) ─▶ queue jobs ─┬─▶ photo analysis (vision LLM + question's ai_guidance) ─▶ findings(photo_ai)
                                       ├─▶ transcription (STT en/hi) ─▶ voice analysis (LLM) ─▶ findings(voice_ai)
                                       └─▶ (when all done) summary (LLM over responses + score + findings) ─▶ audit_summaries
reviewer edits/accepts/dismisses ─▶ approve ─▶ PDF report (versioned)
```

Guardrails: prompts require evidence-grounded output with a confidence value and "insufficient evidence" as an allowed answer; each finding links to its photo/recording and question; AI text is labelled as AI in the portal and the report; edits keep the original.

## 9. Security

* bcrypt password hashing, strength rules, 5-failure lockout (15 min).
* Short-lived JWT access tokens (30 min) + rotating refresh tokens stored hashed per device; `token_version` revokes all sessions on password reset / deactivation.
* Permission-based RBAC (19 permissions, 6 default roles, editable). Client Admins are scoped to their own client and to approved audits; auditors to their assigned audits. Unauthorised records return 404 (no existence leak).
* Files only through authenticated endpoints; S3 server-side encryption; uploads type- and size-checked, images verified, SHA-256 stored.
* GPS captured only during an active audit (start, evidence, submit). No background tracking.
* Activity log for logins, user/role changes, template publishing, submissions and approvals.
* Secrets only via environment; demo data refuses to load outside development.

## 10. API surface (v1)

| Area | Endpoints |
|---|---|
| Auth | `POST /auth/login`, `/auth/refresh`, `/auth/logout`, `/auth/logout-all`, `/auth/forgot-password`, `/auth/reset-password`, `/auth/change-password`, `GET/PATCH /auth/me` |
| Admin | `/users` (CRUD, filters, `/performance`), `/roles`, `/permissions`, `/regions`, `/clients`, `/clients/{id}/brands`, `/brands/{id}`, `/locations` |
| Templates | `GET/POST /templates`, `GET/PUT/DELETE /templates/{id}`, `/publish`, `/new-version`, `/duplicate` |
| Assignments | `GET/POST /audits`, `/audits/bulk`, `PATCH /audits/{id}`, `/cancel`, `/history`, `/audits/monitor/live` |
| Field app | `/field/dashboard`, `/field/audits`, `/package`, `/start`, `/responses`, `/media` (upload, remarks, delete), `/validate`, `/submit`, `/field/notifications` |
| Review | `/audits/{id}/detail`, `/comment`, `/start-review`, `/approve`, `/reject`, `/return`, `/reopen`, `/rescore`, `/findings`, `/summary` |
| Files | `GET /media/{id}/file` |
| Dashboard | `/dashboard/summary`, `/activity` |

Interactive documentation: `http://localhost:8000/docs` in development.

## 11. Screens

**Auditor app**: Splash · Login · Forgot password · Dashboard (status counters, upcoming deadlines) · Audit list (filters by status) · Audit detail (client, location map, instructions, Start) · Geofence warning · Questionnaire (section list with progress → question pager) · Camera capture with preview & remarks · Voice recorder (record/pause/resume/stop/play/delete) · Section observations · Submission summary & validation · Sync status · Notifications · Profile & logout.

**Admin portal**: Login · Dashboard · Live monitoring map · Audits list · Assignment create/edit · Review queue · Audit review detail (responses, photos, audio + transcript, GPS map, score, AI findings, summary editor, history, actions) · Reports · Template list · Template builder · Clients / brands / locations · Users & auditors · Auditor performance · Roles & permissions · Analytics · Activity log · Profile.
