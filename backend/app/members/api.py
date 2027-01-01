"""Private dashboard API for authenticated members. No setup or machine controls."""

from contextlib import asynccontextmanager
import asyncio
import os
import re

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool
import requests

from app.api.v1 import (
    beta,
    chart_analysis,
    desk,
    home,
    industry_groups,
    insights,
    jobs,
    market,
    portfolio,
    sell,
    settings,
    stocks,
    trade_journal,
    workspace,
)
from app.beta_policy import beta_api_allowed
from . import auth, tasks, gateway, push
from .context import cookie, current, enabled

if not enabled:
    raise RuntimeError("Member mode required")


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(tasks.periodic())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(
    docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan, redirect_slashes=False
)
app.include_router(auth.router)
app.include_router(push.router)
for module in (
    chart_analysis,
    desk,
    home,
    industry_groups,
    insights,
    jobs,
    market,
    portfolio,
    sell,
    settings,
    stocks,
    trade_journal,
    workspace,
    beta,
):
    prefix = module.__name__.split(".")[-1].replace("_", "-")
    app.include_router(module.router, prefix="/api/v1/" + prefix)


@app.exception_handler(RequestValidationError)
async def validation(request, exc):
    if request.url.path.startswith("/api/v1/account/"):
        return JSONResponse({"detail": "Bitte die Eingaben prüfen."}, 422)
    return await request_validation_exception_handler(request, exc)


def market_request(path, method, capability, body):
    # Only the existing public, projected beta endpoints. No session or arbitrary URL.
    headers = {
        "x-beta-proxy-key": os.environ["BETA_PROXY_SECRET"],
        "x-beta-capability": capability,
        "Content-Type": "application/json",
    }
    try:
        upstream = requests.request(
            method,
            "http://backend:8000/api/v1/" + path,
            headers=headers,
            data=body,
            timeout=30,
            allow_redirects=False,
        )
        if "application/json" in upstream.headers.get("Content-Type", ""):
            return Response(upstream.content, upstream.status_code, media_type="application/json")
    except requests.RequestException:
        pass
    return JSONResponse({"detail": "Marktdaten sind vorübergehend nicht verfügbar."}, 503)


@app.middleware("http")
async def authorize(request: Request, call_next):
    path = request.scope["path"].removeprefix("/api/v1/")
    if request.method == "POST" and path == "account/login":
        return await call_next(request)
    member = await run_in_threadpool(auth.identify, request.cookies.get(cookie))
    context = request.headers.get("x-member-context")
    if (
        not member
        or (context and context != member["id"])
        or (request.method != "GET" and not context)
    ):
        return JSONResponse({"detail": "Bitte erneut anmelden."}, 401)
    member["is_admin"] = gateway.owner(member["id"])
    request.state.member = member
    if path == "admin" or path.startswith("admin/"):
        if not member["is_admin"]:
            return gateway.denied()
        return await run_in_threadpool(
            gateway.relay, path.removeprefix("admin/"), request.method, request.url.query,
            await request.body(), request.headers.get("content-type", "application/json"),
            request.cookies[cookie], member["id"], True,
        )
    if path == "settings" and request.method == "PATCH":
        try:
            values = await request.json()
        except ValueError:
            return JSONResponse({"detail": "Ungültige Eingabe."}, 422)
        if isinstance(values, dict) and {"data_jobs_enabled", "rs_rating_source"} & values.keys():
            return gateway.denied()
    if (
        path.startswith(("beta/stocks/", "beta/stock-refresh/"))
        or re.fullmatch(r"stocks/[^/]+/news", path)
    ) and beta_api_allowed(request.method, path):
        return await run_in_threadpool(
            market_request,
            path,
            request.method,
            request.headers.get("x-beta-capability", ""),
            await request.body(),
        )
    if (
        path in {"operations", "health", "readiness", "freshness"}
        or path.startswith("setup/")
        or path.startswith("settings/")
        and path
        not in {
            "settings/data-quality-summary",
            "settings/data-diagnostics",
            "settings/runtime-config",
            "settings/runtime-config/test",
        }
        or path.startswith("beta/")
        and path != "beta/sell/preview"
        or path.startswith("jobs/report-work")
        or path == "jobs/quality"
        or request.method != "GET"
        and path in {"market/universe/mappings", "stocks/institutional/13f/mappings"}
    ):
        return JSONResponse(
            {"detail": "Die zentralen Marktdaten werden vom Betreiber verwaltet."}, 403
        )
    # The owner's original workspace keeps its existing portfolio, notes and stops.
    # All other accounts use their own PostgreSQL role and schema.
    if member["is_admin"] and not path.startswith("account/"):
        return await run_in_threadpool(
            gateway.relay, path, request.method, request.url.query, await request.body(),
            request.headers.get("content-type", "application/json"), request.cookies[cookie], member["id"],
        )
    token = current.set(member["id"])
    try:
        response = await call_next(request)
        if response.status_code >= 500:
            return JSONResponse(
                {"detail": "Dienst vorübergehend nicht verfügbar."}, response.status_code
            )
        return response
    finally:
        current.reset(token)
