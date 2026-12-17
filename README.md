# TSG Smart Audit Management System

Audit management for **Total Solutions Group**: an offline-first Android app for field auditors, a web
portal for TSG management, and one FastAPI backend with PostgreSQL and private file storage.

```
backend/        FastAPI API, database models, migrations, scoring engine, tests
admin-portal/   React + TypeScript admin web portal
mobile/tsg_auditor/  Flutter Android app for auditors
docs/           ARCHITECTURE.md (design, data model, APIs, screens) · ROADMAP.md
```

Read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the design and [docs/ROADMAP.md](docs/ROADMAP.md) for phase status.

## What works today (Phases 1–2)

* **Auth & roles**: login by email, mobile or auditor ID; refresh-token rotation; forgot/reset password; lockout; logout everywhere; 6 roles with 19 editable permissions.
* **Admin portal**: dashboard with charts, live monitoring map, audit list with filters, assignment creation, review screen (answers, photos, audio, GPS events, rule-based score, findings, history) with approve / return / reject / reopen, templates, clients & brands, stores & dealers, users & auditor performance, activity log.
* **Auditor app**: dashboard counters and deadlines, audit detail with map and directions, start with geofence check and exception reason, questionnaire for all 11 question types, camera capture with preview and remarks (camera-only enforced where configured), voice recorder (record, pause, resume, stop, play, re-record; English/Hindi tag), section observations, offline validation, submission summary, background sync with visible status.
* **Backend**: idempotent sync endpoints (duplicate uploads and double submissions are harmless), evidence stored unaltered with SHA-256, GPS only during active audits, deterministic scoring, full audit history.

AI analysis, PDF reports, the visual template builder and advanced analytics are Phases 3–4.

## 1. Backend

Requirements: Python 3.12+, PostgreSQL 14+.

```bash
cd backend
python -m venv ../.venv && source ../.venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env              # then set SECRET_KEY and DATABASE_URL
python -c "import secrets; print(secrets.token_urlsafe(64))"   # paste as SECRET_KEY
createdb tsg_audit                # or use docker compose up db
alembic upgrade head
python -m app.seed --demo         # roles + demo clients, stores, templates, users, audits
uvicorn app.main:app --reload --port 8000
```

API docs: http://localhost:8000/docs · Health: http://localhost:8000/health

Tests (uses a separate database `tsg_audit_test`): `createdb tsg_audit_test && pytest`

Optional: `python scripts/demo_walkthrough.py` drives a full field audit through the API, leaving one audit
submitted for review and one in progress with a location exception.

## 2. Admin portal

Requirements: Node 20+.

```bash
cd admin-portal
npm install
npm run dev            # http://localhost:5173 (proxies /api to localhost:8000)
npm run build          # static files in dist/
```

For production set `VITE_API_BASE_URL=https://api.your-domain` before `npm run build`, and add the portal's
origin to the backend's `CORS_ORIGINS`.

## 3. Auditor Android app

Requirements: Flutter 3.35+ and the Android SDK (Android Studio installs it).

```bash
cd mobile/tsg_auditor
flutter pub get
flutter test
# Emulator talking to a backend on your computer:
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000
# Physical phone: use your computer's LAN IP over HTTPS, or a deployed API.
```

### Build the APK

```bash
flutter build apk --release --dart-define=API_BASE_URL=https://api.your-domain
# output: build/app/outputs/flutter-apk/app-release.apk
```

For a signed release, create a keystore once and an untracked `android/key.properties`:

```bash
keytool -genkey -v -keystore ~/tsg-release.jks -keyalg RSA -keysize 2048 -validity 10000 -alias tsg
# android/key.properties
storeFile=/home/you/tsg-release.jks
storePassword=...
keyAlias=tsg
keyPassword=...
```

The release build allows plain HTTP only to `10.0.2.2`/`localhost`; everything else must be HTTPS.

## Demo accounts (development only)

All use password `Demo@1234` (override with `DEMO_PASSWORD` when seeding). The seed refuses to load demo data outside development.

| Role | Login |
|---|---|
| Super Admin | superadmin@tsg.demo |
| Admin | admin@tsg.demo |
| Audit Manager | manager@tsg.demo |
| Reviewer | reviewer@tsg.demo |
| Client Admin (FreshMart) | client@freshmart.demo |
| Auditor | auditor1@tsg.demo / 9000000011 / AUD-0001 (also auditor2, auditor3) |

Demo data: clients FreshMart Retail (5 stores in Mumbai, Pune, Bengaluru, Delhi) and Zoom Motors (2 dealers),
templates "Retail Store Standards Audit" (18 questions, camera-only, critical fire-safety check) and
"Automobile Dealership Audit", and 7 assigned audits including one overdue.

## 4. Deployment (summary; full runbook in Phase 5)

* **API**: `docker build backend` (runs migrations on start). Put it behind HTTPS (load balancer or nginx).
* **Database**: managed PostgreSQL with automated daily backups and point-in-time recovery.
* **Files**: `STORAGE_BACKEND=s3` with a private bucket (AWS S3, Cloudflare R2, or MinIO), server-side encryption on.
* **Portal**: upload `admin-portal/dist/` to any static host/CDN; route all paths to `index.html`.
* `docker compose up` runs Postgres + API locally.

## Security notes

* Secrets only from environment variables (`.env` is git-ignored). Rotate `SECRET_KEY` to invalidate all tokens.
* Passwords: bcrypt (cost 12). Access tokens 30 min; refresh tokens hashed and rotated per device.
* Evidence files are never public; the API checks permissions on every download.
