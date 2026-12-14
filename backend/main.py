from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import Settings
from .database import create_database_engine
from .auth.routes import router as auth_router
from .auth.security import LoginAttempts
from .api.catalog import router as catalog_router
from .api.inventory import router as inventory_router
from .api.orders import router as order_router
from .api.disruptions import router as disruption_router
from .api.procurement import router as procurement_router
from .api.negotiations import router as negotiation_router
from .api.documents import router as documents_router
from .api.reporting import router as reporting_router
from .api.automation import router as automation_router


logger = logging.getLogger(__name__)


def create_app(settings: Settings) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        logging.basicConfig(
            level=settings.log_level,
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
        )
        logger.info("Starting %s", settings.app_name)
        try:
            yield
        finally:
            app.state.engine.dispose()

    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    app.state.engine = create_database_engine()
    app.state.settings = settings
    app.state.last_jobs = {}
    app.state.login_attempts = LoginAttempts()
    app.add_middleware(
        CORSMiddleware, allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_credentials=True,
    )
    app.include_router(auth_router)
    app.include_router(catalog_router)
    app.include_router(inventory_router)
    app.include_router(order_router)
    app.include_router(disruption_router)
    app.include_router(procurement_router)
    app.include_router(negotiation_router)
    app.include_router(documents_router)
    app.include_router(reporting_router)
    app.include_router(automation_router)

    @app.middleware("http")
    async def prevent_private_caching(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/v1/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
        if request.url.path.startswith("/api/v1/documents"):
            return JSONResponse(status_code=422, content={"detail": "Check the document, scope and size limits."})
        if not request.url.path.startswith("/api/v1/auth/"):
            return await request_validation_exception_handler(request, error)
        # FastAPI's default validation details can echo submitted passwords.
        return JSONResponse(status_code=422, content={"detail": "Check the submitted fields and try again."})

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, error: Exception) -> JSONResponse:
        logger.error(
            "Unhandled error while handling %s %s",
            request.method,
            request.url.path,
            exc_info=error,
        )
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    @app.get("/", summary="Get API information")
    async def root() -> dict[str, str]:
        return {"name": settings.app_name, "docs": "/docs"}

    @app.get("/api/v1/health", summary="Check API liveness")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app(Settings.from_environment())
