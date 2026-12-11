import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect

from app.api.routes import (attachments, auth, clients, communications, invoices, leads, notifications, onboarding,
                            opportunities, payments, portal, proposals, reports, search, services, settings as settings_r,
                            tasks, tickets, users)
from app.core.config import settings
from app.core.errors import register_error_handlers
from app.database.session import SessionLocal, engine
from app.middleware.security import SecurityHeadersMiddleware
from app.services.auth_service import sync_roles_permissions
from app.services.scheduling import start_scheduler, stop_scheduler

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("sales360")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.validate_for_runtime()
    if not inspect(engine).has_table("roles"):
        logger.error("Database schema missing. Run `alembic upgrade head` (and `python -m scripts.seed`) first.")
    else:
        db = SessionLocal()
        try:
            sync_roles_permissions(db)
        finally:
            db.close()
        if settings.ENABLE_SCHEDULER:
            start_scheduler(SessionLocal, settings.SCHEDULER_INTERVAL_MINUTES)
    yield
    stop_scheduler()


app = FastAPI(
    title="HARG03 CRM API",
    version="1.0.0",
    description="REST API for HARG03 CRM. Authenticate with `POST /api/auth/login`, then click **Authorize** "
                "and paste the `access_token`.",
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)
register_error_handlers(app)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
                   allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
                   expose_headers=["Content-Disposition"])

api = APIRouter(prefix="/api")
for r in (auth, users, leads, tasks, opportunities, proposals, communications, clients, onboarding, services, tickets,
          invoices, payments, reports, notifications, settings_r, portal, search, attachments):
    api.include_router(r.router)
app.include_router(api)


@app.get("/api/health", tags=["System"])
def health():
    return {"status": "ok", "app": settings.APP_NAME, "environment": settings.ENVIRONMENT}
