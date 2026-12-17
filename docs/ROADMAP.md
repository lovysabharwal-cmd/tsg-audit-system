# Development roadmap

| Phase | Scope | Status |
|---|---|---|
| **1. Core foundation** | Architecture, 30-table schema + migrations, auth (login, refresh rotation, reset, lockout), RBAC, users/clients/brands/locations APIs, template builder API with versioning, seed data, automated tests | ✅ Backend done |
| **2. Audit execution** | Assignment API, field APIs (package, start + geofence, responses, media upload, validate, submit, idempotent sync), review/approval API ✅ · Flutter auditor app (offline DB, camera, GPS, voice recorder, sync queue) · Admin portal screens | Backend ✅, apps in progress |
| **3. AI intelligence** | Provider adapters (vision, STT en/hi, LLM), photo analysis, transcription + voice findings, AI summary, PDF report generator with TSG + client branding, background job runner | Next |
| **4. Admin management** | Portal: template builder UI, client/location management, assignment management, live map, review & approval UI, report management, analytics module (trends, repeated failures, exports), roles editor | After 3 |
| **5. Testing & deployment** | Release APK (signed), Docker images, cloud deployment, backups, monitoring, security testing (OWASP checks), load test | Final |

Decisions still open with TSG are listed in the README.
