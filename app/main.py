import json
import logging
import re
from datetime import UTC, datetime
from pathlib import Path as FilePath
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import uuid4

import asyncpg
import httpx2
from fastapi import Depends, FastAPI, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.database import create_engine, create_session_factory
from app.analysis.controller import router as analysis_router
from app.analysis.services import AnalysisNotFoundError
from app.analysis.statistics import NoUsableObservationsError
from app.auth.controller import COOKIE, router as auth_router
from app.auth.service import AuthUnavailable, AuthVerifier, Sessions
from app.http_requests import RequestService
from app.models import ErrorResponse, ProbeQualityResponse, ProbeSetOption
from app.repositories import ProbeQualityRepository
from app.services import ProbeNotFoundError, ProbeQualityService


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(
                timespec="milliseconds"
            ),
            "level": record.levelname,
            "message": record.getMessage(),
        }
        for key in (
            "request_id",
            "error_type",
            "error_message",
            "operation",
            "method",
            "destination_host",
            "destination_port",
            "destination_path",
            "status_code",
            "elapsed_ms",
            "request_body",
            "response_body",
        ):
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        return json.dumps(payload)


def configure_logging(settings: Settings) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=settings.log_level, handlers=[handler], force=True)


def safe_error_message(exc: Exception) -> str:
    return re.sub(r"://[^@/\s]+@", "://***@", str(exc))


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    settings.validate_database_separation()
    configure_logging(settings)
    engine = create_engine(settings, read_only=True)
    session_factory = create_session_factory(engine)
    results_engine = None
    results_session_factory = None
    if settings.onkobank_kmplot_db_url is not None:
        results_settings = settings.model_copy(
            update={"database_url": settings.onkobank_kmplot_db_url}
        )
        results_engine = create_engine(results_settings)
        results_session_factory = create_session_factory(results_engine)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.engine = engine
        app.state.session_factory = session_factory
        app.state.source_session_factory = session_factory
        app.state.results_session_factory = results_session_factory
        try:
            async with httpx2.AsyncClient(timeout=5.0, trust_env=False) as auth_client:
                auth_key = settings.onkobank_internal_auth_key.get_secret_value()
                app.state.auth_verifier = None
                app.state.auth_sessions = None
                app.state.auth_secure_cookie = settings.environment != "development"
                if auth_key and results_session_factory is not None:
                    app.state.auth_sessions = Sessions(results_session_factory)
                    app.state.auth_verifier = AuthVerifier(
                        RequestService(auth_client),
                        str(settings.onkobank_auth_base_url),
                        auth_key,
                        settings.onkobank_auth_application_id,
                    )
                yield
        finally:
            await engine.dispose()
            if results_engine is not None:
                await results_engine.dispose()

    app = FastAPI(
        title="KMplot Analysis API",
        version="1.0.0",
        description="Survival analysis and probe-quality services for KMplot.",
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID", str(uuid4()))
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    @app.middleware("http")
    async def load_auth_session(request: Request, call_next):
        request.state.profile = None
        request.state.auth_unavailable = False
        token = request.cookies.get(COOKIE)
        sessions = getattr(request.app.state, "auth_sessions", None)
        if (
            token
            and sessions is not None
            and not request.url.path.startswith(("/static/", "/api/", "/health/"))
        ):
            try:
                request.state.profile = await sessions.load(token)
            except AuthUnavailable:
                request.state.auth_unavailable = True
        response = await call_next(request)
        if request.state.profile is not None:
            response.headers["Cache-Control"] = "no-store"
        return response

    def error(request: Request, status: int, code: str, message: str) -> JSONResponse:
        return JSONResponse(
            status_code=status,
            content=ErrorResponse(
                code=code,
                message=message,
                request_id=getattr(request.state, "request_id", "unknown"),
            ).model_dump(by_alias=True),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, _: RequestValidationError):
        return error(request, 422, "validation_error", "Request validation failed.")

    @app.exception_handler(ProbeNotFoundError)
    async def not_found_exception_handler(request: Request, _: ProbeNotFoundError):
        return error(request, 404, "probe_not_found", "No exact probe ID or gene symbol was found.")

    @app.exception_handler(AnalysisNotFoundError)
    async def analysis_not_found_handler(request: Request, _: AnalysisNotFoundError):
        return error(request, 404, "analysis_not_found", "The analysis was not found.")

    @app.exception_handler(NoUsableObservationsError)
    async def unusable_observations_handler(request: Request, exc: NoUsableObservationsError):
        return error(request, 422, "no_usable_observations", str(exc))

    @app.exception_handler(SQLAlchemyError)
    @app.exception_handler(asyncpg.PostgresError)
    @app.exception_handler(OSError)
    async def database_exception_handler(
        request: Request, exc: SQLAlchemyError | asyncpg.PostgresError | OSError
    ):
        logging.getLogger("kmplot.database").warning(
            "database_unavailable",
            extra={
                "request_id": getattr(request.state, "request_id", "unknown"),
                "error_type": type(exc).__name__,
                "error_message": safe_error_message(exc),
            },
        )
        return error(request, 503, "database_unavailable", "The database is unavailable.")

    async def get_session() -> AsyncSession:
        async with session_factory() as session:
            yield session

    async def get_service(
        session: Annotated[AsyncSession, Depends(get_session)],
    ) -> ProbeQualityService:
        return ProbeQualityService(ProbeQualityRepository(session))

    @app.get("/health/live")
    async def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready", responses={503: {"model": ErrorResponse}})
    async def ready(session: Annotated[AsyncSession, Depends(get_session)]) -> dict[str, str]:
        await session.execute(text("SELECT 1"))
        if results_session_factory is not None:
            async with results_session_factory() as results_session:
                await results_session.execute(text("SELECT 1"))
        return {"status": "ok"}

    @app.get(
        "/api/v1/probequality/{term}",
        response_model=ProbeQualityResponse,
        responses={
            404: {"model": ErrorResponse},
            422: {"model": ErrorResponse},
            503: {"model": ErrorResponse},
        },
    )
    async def probe_quality(
        term: Annotated[str, Path(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.-]+$")],
        probe_set_option: Annotated[ProbeSetOption, Query()],
        service: Annotated[ProbeQualityService, Depends(get_service)],
    ) -> ProbeQualityResponse:
        return await service.get_quality(term, probe_set_option)

    app.include_router(auth_router)
    app.include_router(analysis_router)
    app.mount("/static", StaticFiles(directory=FilePath(__file__).parent / "static"), name="static")

    return app


app = create_app()
