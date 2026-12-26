"""ReviewX AI FastAPI application entrypoint."""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from sqlalchemy import text

from app.api.routes import benchmark, dashboard, history, multi_agent, repository, review
from app.core.config import get_settings
from app.core.rate_limit import client_ip, rate_limiter
from app.database.connection import SessionLocal, init_db

_boot_settings = get_settings()
logging.basicConfig(
    level=getattr(logging, _boot_settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    try:
        from app.benchmarking.dataset_manager import ensure_sample_dataset_registered
        from app.database.connection import SessionLocal

        db = SessionLocal()
        try:
            ensure_sample_dataset_registered(db, get_settings())
        finally:
            db.close()
    except Exception as exc:
        logger.warning("Sample dataset auto-registration deferred: %s", exc)
    logger.info("ReviewX AI database initialized.")
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=f"{settings.app_name} API",
        description="Python code review platform with static analysis, Gemini structured review, repository intelligence, multi-agent verification, and reproducible benchmarking.",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    prefix = settings.api_v1_prefix
    # Register history router before review router so /reviews/history & /reviews/compare
    # take precedence over /reviews/{review_id}.
    app.include_router(dashboard.router, prefix=prefix)
    app.include_router(history.router, prefix=prefix)
    app.include_router(review.router, prefix=prefix)
    app.include_router(repository.router, prefix=prefix)
    app.include_router(multi_agent.router, prefix=prefix)
    app.include_router(benchmark.router, prefix=prefix)

    @app.middleware("http")
    async def rate_limit_middleware(request: Request, call_next):
        path = request.url.path
        if path not in (f"{prefix}/health", f"{prefix}/ready", "/"):
            ip = client_ip(request)
            if not rate_limiter.allow(f"api:{ip}", settings.rate_limit_per_minute):
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content={"detail": "API rate limit exceeded. Please retry shortly."},
                    headers={"Retry-After": "60"},
                )
        return await call_next(request)

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        return response

    @app.exception_handler(Exception)
    async def global_exception_handler(_request: Request, exc: Exception):
        logger.exception("Unhandled server exception: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An unexpected internal server error occurred."},
        )

    @app.get(f"{prefix}/ready")
    def readiness_check():
        """Database connectivity readiness check (never leaks credentials or stack traces)."""
        try:
            db = SessionLocal()
            try:
                db.execute(text("SELECT 1"))
            finally:
                db.close()
            return {"status": "ready", "database": "connected", "environment": settings.app_env}
        except Exception as exc:
            logger.error("Readiness DB check failed: %s", type(exc).__name__)
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"status": "not_ready", "database": "unavailable"},
            )

    @app.get("/")
    def root():
        return {"name": settings.app_name, "status": "running", "docs": "/docs"}

    return app


app = create_app()
