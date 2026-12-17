import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import admin, audits, auth, dashboard, evidence, field, insights, review, templates
from app.core.config import get_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
settings = get_settings()

app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    description="Central API shared by the TSG Auditor Android app and the Admin Web Portal.",
    docs_url="/docs" if settings.is_dev else None,
    redoc_url=None,
)
app.add_middleware(CORSMiddleware, allow_origins=settings.CORS_ORIGINS, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def security_headers(request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    if not settings.is_dev:
        resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return resp


API = "/api/v1"
for r in (auth.router, admin.router, templates.router, audits.router, review.router, field.router,
          field.media_router, dashboard.router, evidence.router, insights.router):
    app.include_router(r, prefix=API)


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok"}
