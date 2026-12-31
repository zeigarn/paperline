"""Creates the FastAPI application."""

from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.responses import FileResponse
from fastapi.routing import APIRoute
from fastapi.staticfiles import StaticFiles

from paperline import __version__
from paperline.api.errors import Problem, install_error_handlers
from paperline.api.middleware import RequestMiddleware
from paperline.api.routes import (
    admin,
    approvals,
    auth,
    destinations,
    documents,
    health,
    metrics,
    runs,
    system,
    users,
    workflows,
)
from paperline.logs import configure_logging
from paperline.persistence.database import SessionFactory, make_engine, make_session_factory
from paperline.settings import Settings, get_settings

# The Swagger interface as files of our own, so that nobody loads a script from another server.
SWAGGER = Path(__file__).parent / "swagger"


def _operation_id(route: APIRoute) -> str:
    return route.name


def create_app(settings: Settings, session_factory: SessionFactory) -> FastAPI:
    app = FastAPI(
        title="Paperline API",
        version=__version__,
        description="Durable document workflows: AI proposes, rules check, a person decides.",
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/openapi.json",
        generate_unique_id_function=_operation_id,
        responses={"default": {"model": Problem, "description": "Any error"}},
    )
    app.state.settings = settings
    app.state.session_factory = session_factory
    app.add_middleware(
        RequestMiddleware,
        allowed_origins=settings.allowed_origins,
        max_upload_bytes=settings.max_upload_bytes,
    )
    install_error_handlers(app)

    api = APIRouter(prefix="/api/v1")
    for module in (
        health, auth, users, workflows, documents, runs, approvals, destinations, admin, metrics,
        system,
    ):  # fmt: skip
        api.include_router(module.router)
    app.include_router(api)
    app.mount("/api/docs/files", StaticFiles(directory=SWAGGER))
    app.add_route("/api/docs", lambda _: FileResponse(SWAGGER / "index.html"))
    return app


def create_default_app() -> FastAPI:
    """Entry point for uvicorn: `uvicorn --factory paperline.api.app:create_default_app`."""
    settings = get_settings()
    configure_logging(settings.log_level)
    engine = make_engine(settings.database_url.get_secret_value())
    return create_app(settings, make_session_factory(engine))
