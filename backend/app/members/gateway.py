"""Authenticated routing. No browser-controlled role, destination or upstream headers."""
import json
import os
import re
from urllib.parse import parse_qs, quote

import requests
from fastapi.responses import JSONResponse, Response

from .context import cookie

PERSONAL_TASKS = frozenset({
    "position_atr_monitor", "pushover_test", "backfill_trade_journal_contexts",
    "archive_portfolio_prices", "scan_chart_patterns", "refresh_stock_assessments",
})
PERSONAL_KEYS = frozenset({"PUSHOVER_APP_TOKEN", "PUSHOVER_USER_KEY", "PUSHOVER_DRY_RUN"})
ADMIN_PATH = re.compile(
    r"(?:accounts|setup/status|health|readiness|freshness|operations|settings"
    r"(?:/(?:data-diagnostics|data-quality-summary|runtime-config(?:/test)?|database-target|runtime-services/restart))?"
    r"|jobs(?:/(?:report-work/missing\.csv|[a-zA-Z0-9_-]+(?:/cancel)?))?"
    r"|market/universe(?:/mappings)?|stocks/institutional/13f/mappings)"
)


def owner(uid):
    pinned = os.environ.get("DASHBOARD_OWNER_ID", "")
    return bool(re.fullmatch("[a-f0-9]{32}", pinned)) and pinned == uid


def denied():
    return JSONResponse({"detail": "Hierfür ist die zentrale Verwaltung erforderlich."}, 403)


def _personal_request(path, method, data):
    if path == "settings" and method == "PATCH":
        return not set(data).intersection({"data_jobs_enabled", "rs_rating_source"})
    if path == "settings/runtime-config" and method == "PATCH":
        return (set(data.get("values", {})) | set(data.get("clear_keys", []))) <= PERSONAL_KEYS
    if path == "settings/runtime-config/test":
        return data.get("key") in PERSONAL_KEYS
    if path == "jobs" and method == "POST":
        return data.get("type") in PERSONAL_TASKS
    return True


def relay(path, method, search, body, content_type, token, uid, central=False):
    if not owner(uid) or any(c in path for c in ("%", "?", "#", "\\", "\x00")) or any(
        p in {"", ".", ".."} for p in path.split("/")
    ):
        return denied()
    if central and not ADMIN_PATH.fullmatch(path):
        return denied()
    management = central and path == "accounts"
    headers = {"Content-Type": content_type, "Accept": "*/*"}
    if management:
        url = "http://member-admin:8000/accounts"
        headers.update({"Cookie": f"{cookie}={token}", "x-member-context": uid})
    else:
        url = "http://backend:8000/api/v1/" + quote(path, safe="/=^.-_")
    try:
        if not central and method != "GET" and (path.startswith("settings") or path == "jobs"):
            data = json.loads(body or b"{}")
            if not isinstance(data, dict) or not _personal_request(path, method, data):
                return denied()
        if central and path == "settings/runtime-config" and method == "PATCH":
            data = json.loads(body)
            if not isinstance(data, dict) or (set(data.get("values", {})) | set(data.get("clear_keys", []))) & PERSONAL_KEYS:
                return denied()
        if central and path == "settings" and method == "PATCH":
            data = json.loads(body)
            if not isinstance(data, dict) or set(data) - {"data_jobs_enabled", "rs_rating_source"}:
                return denied()
        if path == "jobs" and method == "GET" and not central:
            # Apply the scope in SQL before limiting recent rows.
            search = {"personal": "true", "limit": parse_qs(search).get("limit", ["50"])[-1]}
        if path == "jobs" and method == "POST":
            data = json.loads(body)
            if not isinstance(data, dict):
                return denied()
            data["requested_by"] = "admin" if central else "api"
            body = json.dumps(data).encode()
        result = requests.request(method, url, params=search, headers=headers, data=body,
                                  timeout=(4, 55), allow_redirects=False)
        if result.status_code >= 500 or 300 <= result.status_code < 400:
            raise requests.RequestException()
        if result.ok and path == "settings/runtime-config":
            data = result.json()
            def included(key):
                return (key in PERSONAL_KEYS) != central
            data["items"] = [i for i in data["items"] if included(i["key"])]
            for collection in ("editable_keys", "bootstrap_keys"):
                data[collection] = [k for k in data.get(collection, []) if included(k)]
            if not central:
                data["note"] = "Persönliche Benachrichtigungen. Anbieter verwaltest du zentral."
            return JSONResponse(data, headers={"Cache-Control": "no-store"})
        if result.ok and path == "jobs" and method == "GET" and not central:
            jobs = [j for j in result.json()["jobs"] if j["job_type"] in PERSONAL_TASKS]
            return JSONResponse({"jobs": jobs}, headers={"Cache-Control": "no-store"})
        output = {"Cache-Control": "no-store"}
        for k in ("content-type", "content-disposition", "retry-after"):
            if k in result.headers:
                output[k] = result.headers[k]
        return Response(result.content, result.status_code, headers=output)
    except (TypeError, ValueError):
        return JSONResponse({"detail": "Bitte die Eingaben prüfen."}, 422)
    except requests.RequestException:
        return JSONResponse({"detail": "Dienst vorübergehend nicht verfügbar."}, 503)
