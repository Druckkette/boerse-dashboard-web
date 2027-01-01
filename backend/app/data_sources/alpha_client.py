"""Optional, currency-checked income statements. Never infer EPS/share basis."""
from datetime import date
import math
import hashlib
import json
import pandas as pd
import requests
from redis import Redis, RedisError
from app.core_config import get_settings
from app.data_sources.provider_usage import reserve_call, record_provider_event


def parse_income(ticker, data):
    if not isinstance(data, dict) or data.get("symbol") != ticker:
        return None
    values, currencies = {}, set()
    for period, prefix in [("quarterlyReports", ""), ("annualReports", "Annual")]:
        for row in data.get(period) or []:
            if not isinstance(row, dict):
                return None
            day = date.fromisoformat(row["fiscalDateEnding"])
            if day > date.today():
                return None
            currencies.add(row.get("reportedCurrency"))
            for key, name in (("totalRevenue", "TotalRevenue"), ("netIncome", "NetIncome")):
                if row.get(key) in (None, "None", ""):
                    continue
                value = float(row[key])
                series = values.setdefault(prefix + name, {})
                if not math.isfinite(value) or series.setdefault(pd.Timestamp(day), value) != value:
                    return None
    if not values or len(currencies) != 1:
        return None
    currency = currencies.pop()
    if not isinstance(currency, str) or len(currency) != 3 or not currency.isupper():
        return None
    return {"_statement_currency": currency, **{
        k: pd.Series(v).sort_index(ascending=False) for k,v in values.items()}}


def response_issue(status, data):
    notices = " ".join(str(data.get(k) or "") for k in ("Note", "Information", "Error Message")).strip().lower() if isinstance(data, dict) else ""
    if status >= 500 or status in (408, 425):
        return "temporary"
    if status == 429:
        return "limit"
    if status in (401, 403) or any(t in notices for t in ("invalid api key", "apikey is invalid", "premium endpoint", "premium membership", "invalid key", "invalid apikey", "api key is invalid", "premium api", "premium subscription")):
        return "access"
    if any(t in notices for t in ("rate limit", "call frequency", "requests per day", "requests per minute")):
        return "limit"
    if any(t in notices for t in ("too many requests", "daily limit", "request limit", "standard api call", "api call volume")):
        return "limit"
    if status != 200 or not isinstance(data, dict):
        return "temporary"
    if "invalid api call" in notices or "unknown symbol" in notices or "invalid symbol" in notices:
        return "invalid"
    if notices:
        return "notice"
    return None


def fetch_income(ticker, secret, *, timeout):
    try:
        with Redis.from_url(get_settings().redis_url, socket_timeout=.4, socket_connect_timeout=.4) as client:
            scope = hashlib.sha256(secret.encode()).hexdigest()[:20]
            key = f"alpha:income:v2:{scope}:{ticker}"
            cached = client.get(key)
            if cached:
                if cached == b"empty":
                    return None, "Alpha Vantage: keine nutzbaren Daten für dieses Symbol (Zwischenspeicher)."
                return parse_income(ticker, json.loads(cached)), "Alpha Vantage: geprüfte Erfolgsrechnung aus dem Zwischenspeicher."
            if client.ttl("provider-backoff:alpha") >= 0 or client.ttl("alpha:access:" + scope) >= 0:
                return None, "Alpha Vantage: Anbieterpause oder Zugriff prüfen."
            # Share the slot across workers. An exception releases it by expiry.
            if not client.set(key + ":inflight", "1", nx=True, ex=max(15, int(timeout or 0) + 2)):
                return None, "Alpha Vantage: nächstes Abruffenster abwarten."
            if not reserve_call(client, "alpha", 25):
                return None, "Alpha Vantage: Abrufpause oder Tagesbudget ausgeschöpft."
            record_provider_event("alpha_measured")
            with requests.get("https://www.alphavantage.co/query", params={
                "function": "INCOME_STATEMENT", "symbol": ticker, "apikey": secret
            }, timeout=timeout, allow_redirects=False) as response:
                data = response.json() if response.status_code == 200 else {}
                issue = response_issue(response.status_code, data)
                if issue == "limit":
                    client.set("provider-backoff:alpha", "1", ex=86400)
                    record_provider_event("alpha_429_count")
                    return None, "Alpha Vantage: Kontingent oder Zugriff prüfen."
                if issue == "access":
                    client.set("alpha:access:" + scope, "1", ex=3600)
                    record_provider_event("alpha_access_count")
                    return None, "Alpha Vantage: Schlüssel oder Tarif prüfen."
                if issue == "temporary":
                    return None, f"Alpha Vantage: vorübergehender HTTP-Fehler {response.status_code}."
                if issue == "notice":
                    record_provider_event("alpha_invalid_count")
                    return None, "Alpha Vantage: nicht klassifizierter Anbieterhinweis."
                if issue:
                    client.set(key, "empty", ex=7 * 86400)
                    record_provider_event("alpha_invalid_count")
                    return None, "Alpha Vantage: Antwort für dieses Symbol nicht verwertbar."
                raw = parse_income(ticker, data)
                if raw:
                    # Only persist the validated financial fields, never messages or credentials.
                    keys = ("fiscalDateEnding", "reportedCurrency", "totalRevenue", "netIncome")
                    safe = {p: [{k: row.get(k) for k in keys} for row in data.get(p) or []]
                            for p in ("annualReports", "quarterlyReports")}
                    normalized = json.dumps({"symbol": ticker, **safe})
                    client.set(key, normalized, ex=6 * 3600)
                    # Retain the last validated report and its evidence for the next comparisons.
                    client.set(key + ":archive", normalized, ex=365 * 86400)
                    record_provider_event("alpha_valid_count")
                    return raw, "Alpha Vantage: Erfolgsrechnung"
                if not data or (data.get("symbol") == ticker and not any(data.get(p) for p in ("annualReports", "quarterlyReports"))):
                    client.set(key, "empty", ex=86400)
                record_provider_event("alpha_invalid_count")
                return None, "Alpha Vantage: Symbol, Perioden oder Währung nicht verifizierbar."
    except (requests.RequestException, RedisError, ValueError, TypeError, KeyError, OverflowError):
        return None, "Alpha Vantage: Abruf oder Validierung fehlgeschlagen."
