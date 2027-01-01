from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core_config import get_settings
from app.middleware.beta_access import BetaAccessMiddleware
from app.middleware.rate_limit import InMemoryRateLimitMiddleware
from app.middleware.request_context import RequestContextMiddleware


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Construct the exchange schedule before serving concurrent dashboard requests.
    from app.services.market_calendar import completed_us_market_session
    from app.services.home import warm_home_dashboard_cache

    completed_us_market_session()
    # This only reads persisted dashboard snapshots.  It keeps the first visit
    # to the investor home page from paying the database connection warm-up.
    try:
        warm_home_dashboard_cache()
    except Exception:  # noqa: BLE001 - dashboard data must never block API startup
        pass
    yield


def create_app() -> FastAPI:
    from app.repositories.jobs import JobStoreUnavailable
    from fastapi.responses import JSONResponse
    settings = get_settings()
    app = FastAPI(
        title="Boerse Dashboard Web API",
        lifespan=lifespan,
        version="0.1.0",
        description="API-first scaffold for the Streamlit-to-web migration.",
        openapi_url=f"{settings.api_v1_prefix}/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[str(origin) for origin in settings.cors_origins],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    if settings.api_rate_limit_enabled:
        app.add_middleware(
            InMemoryRateLimitMiddleware,
            max_requests=settings.api_rate_limit_requests,
            window_seconds=settings.api_rate_limit_window_seconds,
        )
    app.add_middleware(BetaAccessMiddleware)
    app.add_middleware(
        RequestContextMiddleware,
        access_log_enabled=settings.api_access_log_enabled,
    )
    app.include_router(api_router, prefix=settings.api_v1_prefix)
    @app.exception_handler(JobStoreUnavailable)
    async def unavailable(_request, exc):
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    return app


app = create_app()
