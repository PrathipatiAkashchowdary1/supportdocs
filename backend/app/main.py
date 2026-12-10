from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import APP_VERSION, get_settings
from app.core.errors import register_error_handlers
from app.middleware.security import SecurityHeadersMiddleware
from app.routers import (
    audit_logs,
    auth,
    companies,
    consultancies,
    dashboard,
    employee_export,
    employee_import,
    employees,
    inquiries,
    letters,
    notifications,
    onboarding,
    payments,
    public,
    report_presets,
    reports,
    requests,
    system,
    templates,
    users,
)
from app.routers import settings as settings_router


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="HR Letter Management System", version=APP_VERSION, docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"],
        expose_headers=["Content-Disposition", "X-Preview-Unresolved", "X-Export-Rows", "X-Export-Truncated"],
    )
    register_error_handlers(app)
    routers = (
        auth, users, consultancies, employee_export, employee_import, employees, companies, templates, requests, letters, notifications,
        onboarding, settings_router, system, dashboard, audit_logs, report_presets, reports, public, inquiries, payments,
    )
    for r in routers:
        app.include_router(r.router)

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
