from datetime import UTC, datetime, timedelta
from redis import Redis, RedisError
from app.core_config import get_settings
from app.data_sources.provider_guard import fmp_scope
from app.data_sources.sec_submissions_cache import bulk_status
from app.repositories.settings import _read_json_setting, SettingsRepositoryUnavailable
from app.services.settings import get_runtime_config_value


def source_status():
    now = datetime.now(UTC)
    try:
        scan = _read_json_setting("report_filing_indexes") or {}
    except SettingsRepositoryUnavailable:
        scan = {}
    secret = get_runtime_config_value("FMP_API_KEY")
    result = dict(submissions=bulk_status().get("fetched_at"),
                  scan={k: scan.get(k) for k in ("ok","checked_at","mapped","universe","latest","expected","ambiguous")},
                  fmp_configured=bool(secret), alpha_configured=bool(get_runtime_config_value("ALPHA_VANTAGE_API_KEY")),
                  pauses={}, budgets={"alpha":25, "fmp":250})
    keys = {"SEC": "provider-backoff:sec", "Alpha Vantage": "provider-backoff:alpha"}
    for scope in ("index","archive","filings","companyfacts","directory"):
        keys["SEC " + scope] = "provider-backoff:sec:" + scope
    if secret:
        keys["FMP"] = fmp_scope(secret)
        for endpoint in ("income-statement","balance-sheet-statement","earnings-calendar"):
            keys["FMP " + endpoint] = keys["FMP"] + ":" + endpoint
    try:
        with Redis.from_url(get_settings().redis_url, socket_timeout=.4, socket_connect_timeout=.4) as client:
            pipe = client.pipeline(transaction=False)
            for key in keys.values():
                pipe.ttl(key)
            for name, ttl in zip(keys, pipe.execute()):
                if ttl >= 0:
                    result["pauses"][name] = (now + timedelta(seconds=ttl)).isoformat()
    except RedisError:
        result["unavailable"] = True
    return result
