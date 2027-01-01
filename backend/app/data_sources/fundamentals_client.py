from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from app.data_sources.edgar_index import ticker_map
from typing import Any

import pandas as pd
import requests

from app.data_sources.fmp_client import (
    FMP_BALANCE_SHEET_URL,
    FMP_INCOME_STATEMENT_URL,
    compact_fmp_response_body,
)
from app.data_sources.provider_guard import guarded_fmp_get
from app.data_sources.provider_usage import current_provider_usage, record_provider_event
from app.data_sources.sec_companyfacts_cache import bulk_status, load_companyfacts
from app.data_sources.sec_request import SecRequestError, sec_get
from app.data_sources.source_priority import SOURCE_PRIORITY


QuarterlyRaw = dict[str, pd.Series | float | str]

SEC_FORMS = {"10-Q", "10-Q/A", "10-K", "10-K/A", "20-F", "20-F/A",
             "40-F", "40-F/A", "6-K", "6-K/A"}
SEC_CONCEPTS = {
    "DilutedEPS": {
        "us-gaap": ("EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted",
                    "IncomeLossFromContinuingOperationsPerDilutedShare"),
        "ifrs-full": ("DilutedEarningsLossPerShare", "DilutedEarningsLossPerShareFromContinuingOperations"),
    },
    "TotalRevenue": {
        "us-gaap": ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
                    "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet"),
        "ifrs-full": ("Revenue", "RevenueFromContractsWithCustomers"),
    },
    "NetIncome": {
        "us-gaap": ("NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"),
        "ifrs-full": ("ProfitLoss", "ProfitLossAttributableToOwnersOfParent"),
    },
    "StockholdersEquity": {
        "us-gaap": ("StockholdersEquity", "StockholdersEquityAttributableToParent", "Equity"),
        "ifrs-full": ("EquityAttributableToOwnersOfParent", "Equity"),
    },
}

# The 2026 Exxon redomiciliation is documented in the 2026-Q2 10-Q, Note 1.
# Do not infer successor relationships from similar names or ticker reuse.
SEC_SUCCESSORS = {
    "XOM": {"primary_cik": "0002115436", "predecessor_ciks": ["0000034088"],
            "evidence": "https://investor.exxonmobil.com/sec-filings/all-sec-filings/content/0000034088-26-000093/xom-20260630.htm"},
}


@dataclass(frozen=True)
class GrowthPoint:
    label: str
    growth_pct: float | None
    flag: str | None
    current: float | None
    previous: float | None


@dataclass(frozen=True)
class FundamentalEnrichment:
    source: str = ""
    fiscal_period: str = ""
    quarterly_eps_growth_pct: float | None = None
    annual_eps_growth_pct: float | None = None
    quarterly_revenue_growth_pct: float | None = None
    annual_revenue_growth_pct: float | None = None
    quarterly_eps_accelerating: bool | None = None
    quarterly_revenue_accelerating: bool | None = None
    trailing_eps: float | None = None
    roe_pct: float | None = None
    profit_margin_pct: float | None = None
    eps_quarter_history: list[dict[str, Any]] = field(default_factory=list)
    annual_eps_history: list[dict[str, Any]] = field(default_factory=list)
    revenue_quarter_history: list[dict[str, Any]] = field(default_factory=list)
    annual_revenue_history: list[dict[str, Any]] = field(default_factory=list)
    roe_history: list[dict[str, Any]] = field(default_factory=list)
    beta: float | None = None
    next_earnings_date: date | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


def _complement_calendar_revenue(raw, sources, currency):
    """Add only the missing prior-year Q1 from four matching Yahoo filings.

    Revenue is additive. Never use this for EPS or for a stub fiscal year.
    Keep the derived point out of the persisted provider observations.
    """
    import math
    from decimal import Decimal
    if not raw or currency in (None, "", "unknown") or any(
        sources.get(key) != "yfinance" for key in ("TotalRevenue", "AnnualTotalRevenue")
    ):
        return raw, None
    q, y = raw.get("TotalRevenue"), raw.get("AnnualTotalRevenue")
    if not isinstance(q, pd.Series) or not isinstance(y, pd.Series) or len(q) < 6 or len(y) < 2:
        return raw, None
    year = q.index.max().year - 1
    ends = list(pd.date_range(f"{year}-03-31", periods=7, freq="QE-DEC"))
    if ends[0] in q.index or sorted(q.index)[-6:] != ends[1:]:
        return raw, None
    if sorted(y.index)[-2:] != [pd.Timestamp(year-1,12,31), ends[3]]:
        return raw, None
    values = [y[ends[3]], *(q[d] for d in ends[1:4])]
    if any(not math.isfinite(float(v)) or float(v) < 0 for v in values):
        return raw, None
    prior = Decimal(str(values[0])) - sum(Decimal(str(v)) for v in values[1:])
    if prior < 0:
        return raw, None
    expanded = q.copy()
    expanded.loc[ends[0]] = float(prior)
    return {**raw, "TotalRevenue": expanded.sort_index(ascending=False)}, {
        "period": str(ends[0].date()), "source": "yfinance", "currency": currency,
        "method": "annual_minus_q2_q3_q4", "value": float(prior),
        "inputs": [float(x) for x in values],
    }


def alpha_additions(raw, extra):
    """Match the actual merge, including its fiscal-date tolerance."""
    merged = merge_quarterly_raw(raw, extra)
    additions = {}
    for key in ("TotalRevenue", "AnnualTotalRevenue", "NetIncome", "AnnualNetIncome"):
        after = (merged or {}).get(key)
        if not isinstance(after, pd.Series):
            continue
        before = (raw or {}).get(key)
        old = set(before.index) if isinstance(before, pd.Series) else set()
        added = sorted(day.date().isoformat() for day in set(after.index) - old)
        if added:
            additions[key] = added
    return merged, additions


def fetch_fundamental_enrichment(
    ticker: str,
    *,
    fmp_api_key: str = "",
    alpha_api_key: str = "",
    sec_user_agent: str = "",
    timeout: int = 15,
    statements_only: bool = False,
    previous_metadata: dict[str, Any] | None = None,
    force_live_sec: bool = False,
    refresh_sec: bool = False,
    allow_fallbacks: bool = True,
) -> FundamentalEnrichment:
    clean = ticker.strip().upper()
    notes: list[str] = []
    raw = _raw_from_previous_metadata(previous_metadata or {})
    sources: dict[str, str] = {}
    previous_sources = ((previous_metadata or {}).get("data_sources") or
                        ((previous_metadata or {}).get("enrichment") or {}).get("data_sources") or {})
    for key in raw or {}:
        domain = ("eps" if "EPS" in key else "revenue" if "Revenue" in key else
                  "net_income" if "NetIncome" in key else "equity" if "Equity" in key else "")
        sources[key] = previous_sources.get(domain) or "local_snapshot"
    fallback: list[str] = []
    reason_code = ""
    instrument_type = ((previous_metadata or {}).get("instrument_type") or
                       ((previous_metadata or {}).get("enrichment") or {}).get("instrument_type") or "unknown")
    from app.domain.stocks.instrument_type import classify_instrument, inapplicable_reason
    if instrument_type == "unknown":
        instrument_type = classify_instrument(ticker=clean)
    if inapplicable_reason(instrument_type):
        for metric in ("avoided_sec_requests", "avoided_yahoo_fallbacks", "avoided_fmp_fallbacks",
                       "instrument_type_skipped"):
            record_provider_event(metric)
        return FundamentalEnrichment(metadata={"ticker": clean, "instrument_type": instrument_type,
                                               "reason_code": inapplicable_reason(instrument_type),
                                               "fallbacks_used": []})
    statement_currency = ((previous_metadata or {}).get("enrichment") or {}).get("statement_currency", "USD")
    has_known_currency = bool(raw) and statement_currency != "unknown"
    older_sec_report = False
    verified_statement_quarter = ""
    needs_verified_fallback = False
    cached_periods = [str(item.get("fiscal_period") or "")
                      for key in ("eps_quarter_history", "revenue_quarter_history")
                      for item in (previous_metadata or {}).get(key) or []]
    if raw and not _needs_fmp_statement_data(raw, instrument_type) and not force_live_sec and not refresh_sec:
        notes.append("Vollständiger lokaler Snapshot")
        record_provider_event("cache_hits")
    elif sec_user_agent:
        sec_raw, sec_note = fetch_quarterly_sec_companyfacts(clean, sec_user_agent,
                                                               timeout=timeout, force_live=force_live_sec)
        notes.append(sec_note)
        if "currency=" in sec_note:
            statement_currency = sec_note.rsplit("currency=", 1)[-1].split()[0]
        if sec_raw:
            older_sec_report = bool(cached_periods and _latest_period_label(sec_raw)
                                    and _latest_period_label(sec_raw) < max(cached_periods))
            needs_verified_fallback = refresh_sec and older_sec_report
            raw = merge_quarterly_raw(sec_raw, raw)
            has_known_currency = has_known_currency or any(isinstance(value, pd.Series) for value in sec_raw.values())
            source = "sec_bulk_cache" if "bulk" in sec_note else "sec_companyfacts_live"
            if not older_sec_report and not any(flag in sec_note for flag in ("rate_limited", "provider_error", "access_denied", "cache_stale")):
                verified_statement_quarter = _matching_quarter_end(sec_raw)
            for key in sec_raw:
                sources[key] = source
            sec_diagnostic = sec_raw.get("_sec_diagnostics") or {}
            sec_forms = ([sec_diagnostic["latest_annual_form"]] if sec_diagnostic.get("latest_annual_form") else
                         sec_diagnostic.get("forms_seen") or [])
            if sec_forms:
                from app.domain.stocks.instrument_type import classify_instrument
                instrument_type = classify_instrument(sec_forms=sec_forms, previous_type=instrument_type)
            if source == "sec_bulk_cache" and not force_live_sec and _needs_fmp_statement_data(raw, instrument_type):
                try:
                    fetched_at = datetime.fromisoformat(str(bulk_status().get("fetched_at", "")))
                except ValueError:
                    fetched_at = None
                if fetched_at is None or (datetime.now(fetched_at.tzinfo) - fetched_at).total_seconds() > 36 * 3600:
                    live_raw, live_note = fetch_quarterly_sec_companyfacts(clean, sec_user_agent,
                                                                           timeout=timeout, force_live=True)
                    notes.append(live_note)
                    if live_raw and "sec_companyfacts_live" in live_note and f"currency={statement_currency}" in live_note:
                        sec_note = live_note
                        verified_statement_quarter = _matching_quarter_end(live_raw)
                        raw = merge_quarterly_raw(live_raw, raw)
                        for key in live_raw:
                            sources[key] = "sec_companyfacts_live"
        if "cache_stale" in sec_note:
            reason_code = "archive_stale"
        elif "live_rate_limited" in sec_note or "predecessor_rate_limited" in sec_note:
            reason_code = "provider_rate_limited"
        elif "live_provider_error" in sec_note:
            reason_code = "provider_error"
        elif not sec_raw and "rate_limited" in sec_note:
            reason_code = "provider_rate_limited"
        elif "access_denied" in sec_note:
            reason_code = "sec_access_denied"
        elif not sec_raw and any(marker in sec_note for marker in ("provider_error", "Timeout", "Verbindung", "Ungueltiges JSON")):
            reason_code = "provider_error"
        elif "unsupported_taxonomy" in sec_note:
            reason_code = "unsupported_taxonomy"
        elif not sec_raw:
            reason_code = "waiting_sec_data"
        if refresh_sec and not sec_raw:
            needs_verified_fallback = True
    elif not sec_user_agent:
        notes.append("SEC_USER_AGENT fehlt")
        reason_code = "waiting_sec_data"
        needs_verified_fallback = refresh_sec
    sec_diagnostics = ((raw or {}).get("_sec_diagnostics") or
                       (previous_metadata or {}).get("statement_diagnostics") or
                       ((previous_metadata or {}).get("enrichment") or {}).get("statement_diagnostics") or {})
    if sec_diagnostics.get("forms_seen"):
        from app.domain.stocks.instrument_type import classify_instrument
        classification_forms = ([sec_diagnostics["latest_annual_form"]] if sec_diagnostics.get("latest_annual_form") else
                                sec_diagnostics["forms_seen"])
        instrument_type = classify_instrument(sec_forms=classification_forms,
                                              previous_type=instrument_type)
    # A missing statement can be filled independently. Never revalidate an
    # old, complete filing just because another provider is available.
    sec_problem = reason_code if reason_code in {"provider_rate_limited","provider_error","sec_access_denied","archive_stale"} else ""
    if sec_problem and raw and not _needs_fmp_statement_data(raw, instrument_type):
        allow_fallbacks = False
    if (_needs_fmp_statement_data(raw, instrument_type) or needs_verified_fallback) and allow_fallbacks:
        record_provider_event("fallback_used")
        fallback.append("yfinance")
        yf_raw, yf_note = fetch_yfinance_statement_history(clean)
        notes.append(yf_note)
        yf_currency = (yf_raw or {}).get("_statement_currency")
        if yf_raw and has_known_currency and yf_currency != statement_currency:
            notes.append(f"Yahoo-Berichtswährung {yf_currency or 'unbekannt'} passt nicht zu {statement_currency}; Werte verworfen")
            yf_raw = None
            reason_code = "waiting_yahoo_data"
        elif yf_raw and yf_currency:
            statement_currency = str(yf_currency)
            has_known_currency = True
        elif yf_raw and not has_known_currency:
            statement_currency = "unknown"
        # A newer fallback must keep its own EPS/share basis; combining older
        # SEC ordinary-share EPS with ADR EPS can corrupt year-on-year growth.
        raw = merge_quarterly_raw(yf_raw, raw) if older_sec_report else merge_quarterly_raw(raw, yf_raw)
        if yf_raw:
            cached_latest = max(cached_periods, default="") if older_sec_report else ""
            if not cached_latest or _latest_period_label(yf_raw) >= cached_latest:
                needs_verified_fallback = False
            if yf_currency and _latest_period_label(yf_raw) >= max(cached_periods, default=""):
                verified_statement_quarter = max(verified_statement_quarter, _matching_quarter_end(yf_raw))
            for key in yf_raw:
                if older_sec_report:
                    sources[key] = "yfinance"
                else:
                    sources.setdefault(key, "yfinance")
        elif any(marker in yf_note.lower() for marker in ("429", "rate limit", "ratelimit")):
            reason_code = "provider_rate_limited"
        elif not reason_code:
            reason_code = "waiting_yahoo_data"

    if (_needs_fmp_statement_data(raw, instrument_type) or needs_verified_fallback) and fmp_api_key and allow_fallbacks:
        record_provider_event("fallback_used")
        fallback.append("fmp")
        fmp_raw, fmp_note = fetch_quarterly_fmp(clean, fmp_api_key, timeout=timeout, minimal=True,
                                                needed_fields=_missing_fmp_fields_for_type(raw, instrument_type))
        notes.append(fmp_note)
        fmp_currency = (fmp_raw or {}).get("_statement_currency")
        if fmp_raw and has_known_currency and fmp_currency != statement_currency:
            notes.append(f"FMP-Berichtswährung {fmp_currency or 'unbekannt'} passt nicht zu {statement_currency}; Werte verworfen")
            fmp_raw = None
            reason_code = "waiting_fmp_fallback"
        elif fmp_raw and fmp_currency:
            statement_currency = str(fmp_currency)
            has_known_currency = True
        elif fmp_raw and not has_known_currency:
            statement_currency = "unknown"
        raw = merge_quarterly_raw(fmp_raw, raw) if older_sec_report else merge_quarterly_raw(raw, fmp_raw)
        if fmp_raw:
            cached_latest = max(cached_periods, default="") if older_sec_report else ""
            if not cached_latest or _latest_period_label(fmp_raw) >= cached_latest:
                needs_verified_fallback = False
            if fmp_currency and _latest_period_label(fmp_raw) >= max(cached_periods, default=""):
                verified_statement_quarter = max(verified_statement_quarter, _matching_quarter_end(fmp_raw))
            for key in fmp_raw:
                if older_sec_report:
                    sources[key] = "fmp"
                else:
                    sources.setdefault(key, "fmp")
        else:
            if any(marker in fmp_note for marker in
                   ("HTTP ", "Timeout", "Verbindung", "Ungueltiges JSON", "Zugriff verweigert")):
                reason_code = "provider_error"
            elif reason_code != "unsupported_taxonomy":
                reason_code = "waiting_fmp_fallback"
        if "HTTP 402" in fmp_note:
            reason_code = "fmp_plan_restricted"
        elif "Rate Limited" in fmp_note:
            reason_code = "provider_rate_limited"

    alpha_periods = {}
    prior_alpha = ((previous_metadata or {}).get("enrichment") or previous_metadata or {}).get("alpha_periods_added") or {}
    prior_mixed = any(prior_alpha.get(k) for k in ("TotalRevenue", "AnnualTotalRevenue"))
    for_check = raw if prior_mixed else _complement_calendar_revenue(raw, sources, statement_currency)[0]
    if alpha_api_key and allow_fallbacks and instrument_type == "operating_company" and (
        not raw or (has_known_currency and statement_currency != "unknown")
    ) and (
        _missing_fmp_fields_for_type(for_check, instrument_type) & {"TotalRevenue", "AnnualTotalRevenue", "NetIncome"}
    ):
        from app.data_sources.alpha_client import fetch_income
        fallback.append("alpha_vantage")
        extra, note = fetch_income(clean, alpha_api_key, timeout=timeout)
        notes.append(note)
        if extra and (not raw or (has_known_currency and extra["_statement_currency"] == statement_currency)):
            statement_currency = extra["_statement_currency"]
            raw, alpha_periods = alpha_additions(raw, extra)
            if alpha_periods:
                record_provider_event("alpha_supplement_count")
            for key in alpha_periods:
                sources.setdefault(key, "alpha_vantage")
        elif extra:
            notes.append("Alpha Vantage: Berichtswährung nicht eindeutig vergleichbar.")
    verified_annual = (instrument_type == "foreign_private_issuer" and not needs_verified_fallback
                       and not _needs_fmp_statement_data(raw, instrument_type) and bool(fallback))
    if sec_problem and not (verified_statement_quarter or verified_annual) and reason_code != "fmp_plan_restricted":
        reason_code = sec_problem
    if needs_verified_fallback:
        reason_code = reason_code or "older_report_data"
    elif not _needs_fmp_statement_data(raw, instrument_type) and not (
        (force_live_sec or not (verified_statement_quarter or verified_annual)) and reason_code in {"provider_rate_limited", "provider_error", "sec_access_denied", "archive_stale"}
    ):
        reason_code = ""
    # Do not infer a Yahoo-only quarter from mixed Alpha/Yahoo inputs.
    for key, days in prior_alpha.items():
        series = (raw or {}).get(key)
        if isinstance(series, pd.Series) and isinstance(days, list):
            retained = set(days) & {d.date().isoformat() for d in series.index}
            if retained:
                alpha_periods[key] = sorted(retained | set(alpha_periods.get(key, [])))
    if {"TotalRevenue", "AnnualTotalRevenue"} & alpha_periods.keys():
        expanded, derived = raw, None
    else:
        expanded, derived = _complement_calendar_revenue(raw, sources, statement_currency)
    enrichment = compute_fundamental_enrichment(clean, expanded, notes=notes)
    if derived:
        enrichment.metadata["raw_series"]["TotalRevenue"].pop(derived["period"], None)
        enrichment.metadata["revenue_derivation"] = derived
        for point in enrichment.revenue_quarter_history:
            if point.get("fiscal_period") == f"{int(derived['period'][:4])+1} Q1":
                point["prior_source"] = derived["method"]
    metadata = {
        **enrichment.metadata,
        "data_sources": {
            "eps": sources.get("DilutedEPS") or sources.get("AnnualDilutedEPS"),
            "revenue": sources.get("TotalRevenue") or sources.get("AnnualTotalRevenue"),
            "net_income": sources.get("NetIncome") or sources.get("AnnualNetIncome"),
            "equity": sources.get("StockholdersEquity") or sources.get("AnnualStockholdersEquity"),
        },
        "fallbacks_used": fallback,
        **({"alpha_periods_added": alpha_periods} if alpha_periods else {}),
        "sec_problem": sec_problem,
        "fmp_requests_used": current_provider_usage().get("fmp_requests", 0),
        "statement_currency": statement_currency,
        "listing_date": enrichment.metadata.get("listing_date") or (previous_metadata or {}).get("listing_date") or
                        ((previous_metadata or {}).get("enrichment") or {}).get("listing_date"),
        "source_priority": list(SOURCE_PRIORITY["statements"]),
        "instrument_type": instrument_type,
        "statement_diagnostics": sec_diagnostics,
        "verified_statement_quarter": verified_statement_quarter,
        "primary_cik": sec_diagnostics.get("primary_cik"),
        "predecessor_ciks": sec_diagnostics.get("predecessor_ciks", []),
        "sec_ciks": sec_diagnostics.get("sec_ciks", []),
        # A failed live check for a newly filed report must remain visible even
        # when the older cached history itself is complete.
        "reason_code": reason_code,
    }
    if "alpha_vantage" in sources.values():
        enrichment = replace(enrichment, source=enrichment.source + "+alpha_vantage")
    return replace(enrichment, metadata=metadata)


def _matching_quarter_end(raw: QuarterlyRaw) -> str:
    ends = []
    for key in ("DilutedEPS", "TotalRevenue"):
        series = raw.get(key)
        if not isinstance(series, pd.Series) or series.dropna().empty:
            return ""
        ends.append(pd.Timestamp(series.dropna().index.max()).date())
    return ends[0].isoformat() if ends[0] == ends[1] else ""


def fetch_quarterly_fmp(
    ticker: str,
    api_key: str,
    *,
    timeout: int = 15,
    minimal: bool = False,
    needed_fields: set[str] | None = None,
) -> tuple[QuarterlyRaw | None, str]:
    if not api_key:
        return None, "FMP: kein API-Key"

    attempts = [
        (
            "FMP stable quartalsweise",
            FMP_INCOME_STATEMENT_URL,
            {"symbol": ticker.upper(), "period": "quarter", "limit": 40, "apikey": api_key},
            _raw_from_fmp_income_statement,
        ),
        (
            "FMP stable jaehrlich",
            FMP_INCOME_STATEMENT_URL,
            {"symbol": ticker.upper(), "period": "annual", "limit": 8, "apikey": api_key},
            _raw_from_fmp_annual_income_statement,
        ),
        (
            "FMP stable Bilanz jaehrlich",
            FMP_BALANCE_SHEET_URL,
            {"symbol": ticker.upper(), "period": "annual", "limit": 8, "apikey": api_key},
            _raw_from_fmp_annual_balance_sheet,
        ),
    ]
    errors: list[str] = []
    raw: QuarterlyRaw = {}
    for label, url, params, parser in attempts:
        if needed_fields is not None:
            relevant = ({"AnnualStockholdersEquity"} if "Bilanz" in label else
                        {"AnnualDilutedEPS", "AnnualTotalRevenue", "AnnualNetIncome"} if "jaehrlich" in label else
                        {"DilutedEPS", "TotalRevenue", "NetIncome"})
            if not relevant & needed_fields:
                continue
        try:
            response = guarded_fmp_get(url, params=params, timeout=timeout)
        except requests.exceptions.Timeout:
            errors.append(f"{label}: Timeout")
            continue
        except requests.exceptions.ConnectionError:
            errors.append(f"{label}: Verbindung fehlgeschlagen")
            continue

        if response.status_code == 429:
            body = compact_fmp_response_body(response)
            errors.append(f"{label}: Rate Limited" + (f" ({body})" if body else ""))
            break
        if response.status_code == 402:
            errors.append(f"{label}: HTTP 402 (Tarifbeschränkung)")
            continue
        if response.status_code in {401, 403}:
            body = compact_fmp_response_body(response)
            errors.append(f"{label}: Zugriff verweigert" + (f" ({body})" if body else ""))
            continue
        if response.status_code != 200:
            body = compact_fmp_response_body(response)
            errors.append(f"{label}: HTTP {response.status_code}" + (f" ({body})" if body else ""))
            continue

        try:
            payload = response.json()
        except ValueError:
            errors.append(f"{label}: Ungueltiges JSON")
            continue
        if isinstance(payload, dict) and payload.get("Error Message"):
            errors.append(f"{label}: {str(payload['Error Message'])[:120]}")
            continue
        rows = _payload_rows(payload)
        if not rows:
            errors.append(f"{label}: Leere Antwort")
            continue

        parsed = parser(rows)
        existing_currency = raw.get("_statement_currency")
        incoming_currency = parsed.get("_statement_currency")
        if existing_currency and incoming_currency != existing_currency:
            errors.append(f"{label}: abweichende Berichtswährung")
            continue
        raw = merge_quarterly_raw(raw, parsed) or raw
        if not any(isinstance(value, pd.Series) and not value.empty for value in parsed.values()):
            errors.append(f"{label}: Keine verwertbaren Daten")

    if raw and any(isinstance(value, pd.Series) and not value.empty for value in raw.values()):
        return raw, " | ".join(["FMP stable", *[e for e in errors if "HTTP 402" in e or "Rate Limited" in e]])

    return None, " | ".join(errors) if errors else "FMP: keine Quartalsdaten"


def fetch_quarterly_sec_companyfacts(
    ticker: str,
    user_agent: str,
    *,
    timeout: int = 15,
    force_live: bool = False,
) -> tuple[QuarterlyRaw | None, str]:
    clean = ticker.upper().strip()
    if not clean:
        return None, "SEC: kein Ticker"
    if not user_agent.strip():
        return None, "SEC: kein User-Agent"

    try:
        mapped_cik = _sec_cik_map(user_agent.strip(), timeout).get(clean, "")
        if not mapped_cik and clean not in SEC_SUCCESSORS:
            mapped_cik = ticker_map(lambda: _fetch_directory(user_agent.strip(), timeout), clean).get(clean, "")
        relation = SEC_SUCCESSORS.get(clean)
        cik = relation["primary_cik"] if relation else mapped_cik
        if not cik:
            return None, "SEC: Ticker nicht im CIK-Universum"
        try:
            facts_payload, source = load_companyfacts(cik, user_agent, timeout=timeout, force_live=force_live)
        except requests.HTTPError as exc:
            if not relation or getattr(exc.response, "status_code", None) != 404:
                raise
            facts_payload, source = {}, "successor_companyfacts_pending"
    except requests.exceptions.Timeout:
        return None, "SEC: Timeout"
    except requests.exceptions.ConnectionError as exc:
        return None, f"SEC: Verbindung {str(exc)[:60]}"
    except ValueError:
        return None, "SEC: Ungueltiges JSON"
    except SecRequestError as exc:
        return None, f"SEC {exc.reason_code}: {exc}"
    except (RuntimeError, requests.RequestException) as exc:
        return None, f"SEC provider_error: {exc}"

    fact_data = (facts_payload or {}).get("facts") or {}
    currency = _sec_statement_currency(fact_data)
    if currency is None:
        return None, "SEC unsupported_taxonomy: widersprüchliche Währungseinheiten"
    raw = _raw_from_sec_facts(fact_data, currency=currency)
    diagnostics = _sec_fact_diagnostics(fact_data, raw, currency=currency)
    predecessor_ciks: list[str] = []
    predecessor_errors: list[str] = []
    for previous_cik in (relation or {}).get("predecessor_ciks", []):
        try:
            previous_payload, _ = load_companyfacts(previous_cik, user_agent, timeout=timeout,
                                                    force_live=False)
            previous_facts = (previous_payload or {}).get("facts") or {}
            if _sec_statement_currency(previous_facts) != currency:
                predecessor_errors.append(f"{previous_cik}: currency mismatch")
                continue
            previous_raw = _raw_from_sec_facts(previous_facts, currency=currency)
            if previous_raw:
                raw = merge_quarterly_raw(raw, previous_raw) or raw
                predecessor_ciks.append(previous_cik)
                previous_diagnostics = _sec_fact_diagnostics(previous_facts, previous_raw, currency=currency)
                diagnostics["forms_seen"] = sorted(set(diagnostics["forms_seen"]) | set(previous_diagnostics["forms_seen"]))
                for field_name, concept_names in previous_diagnostics["relevant_xbrl_concepts"].items():
                    diagnostics["relevant_xbrl_concepts"][field_name] = sorted(set(
                        diagnostics["relevant_xbrl_concepts"].get(field_name, [])) | set(concept_names))
                for key in ("eps_concept", "revenue_concept", "net_income_concept", "equity_concept"):
                    diagnostics[key] = diagnostics.get(key) or previous_diagnostics.get(key)
                if (previous_diagnostics.get("latest_annual_filed") or "") > (diagnostics.get("latest_annual_filed") or ""):
                    diagnostics["latest_annual_form"] = previous_diagnostics["latest_annual_form"]
                    diagnostics["latest_annual_filed"] = previous_diagnostics["latest_annual_filed"]
            else:
                predecessor_errors.append(f"{previous_cik}: no standardized facts")
        except (SecRequestError, requests.RequestException, ValueError, RuntimeError) as exc:
            predecessor_errors.append(f"{previous_cik}: {type(exc).__name__}")
    diagnostics["quarterly_periods_found"] = {key: len(raw.get(key, [])) for key in ("DilutedEPS", "TotalRevenue")}
    diagnostics["annual_periods_found"] = {key: len(raw.get(key, [])) for key in ("AnnualDilutedEPS", "AnnualTotalRevenue")}
    diagnostics.update({"primary_cik": cik, "predecessor_ciks": predecessor_ciks,
                        "sec_ciks": [cik, *predecessor_ciks],
                        "candidate_predecessor_ciks": (relation or {}).get("predecessor_ciks", []),
                        "predecessor_errors": predecessor_errors,
                        "relationship_evidence": (relation or {}).get("evidence")})
    raw["_sec_diagnostics"] = diagnostics
    if not any(isinstance(value, pd.Series) and not value.empty for value in raw.values()):
        return raw, "SEC unsupported_taxonomy: keine sicher zuordenbaren standardisierten Fakten"
    suffix = " predecessor_rate_limited" if any("SecRequestError" in error for error in predecessor_errors) else ""
    return raw, f"SEC {source} currency={currency}{suffix}"


def _sec_fact_diagnostics(facts: dict[str, Any], raw: QuarterlyRaw, *, currency: str) -> dict:
    forms: set[str] = set()
    annual_forms: dict[str, str] = {}
    units_seen: set[str] = set()
    concepts_seen: dict[str, list[str]] = {}
    used: dict[str, str] = {}
    for field_name, by_taxonomy in SEC_CONCEPTS.items():
        relevant: list[str] = []
        for taxonomy, concepts in by_taxonomy.items():
            namespace = facts.get(taxonomy) or {}
            for concept, payload in namespace.items():
                if field_name == "TotalRevenue" and "revenue" not in concept.lower():
                    continue
                if field_name == "DilutedEPS" and not any(word in concept.lower() for word in ("earningspershare", "pershare")):
                    continue
                if field_name not in {"TotalRevenue", "DilutedEPS"} and concept not in concepts:
                    continue
                units = payload.get("units") or {}
                units_seen.update(units)
                for rows in units.values():
                    forms.update(str(item.get("form")) for item in rows if item.get("form") in SEC_FORMS)
                    for item in rows:
                        form_name = str(item.get("form") or "").removesuffix("/A")
                        if form_name in {"10-K", "20-F", "40-F"} and item.get("filed"):
                            annual_forms[form_name] = max(annual_forms.get(form_name, ""), str(item["filed"]))
                relevant.append(f"{taxonomy}:{concept}")
                if concept in concepts:
                    unit = [f"{currency}/shares"] if field_name == "DilutedEPS" else [currency]
                    if field_name == "StockholdersEquity":
                        valid = _extract_sec_point_series(namespace, concepts=[concept], unit_keys=unit)
                    else:
                        valid = _extract_sec_quarterly_series(namespace, concepts=[concept], unit_keys=unit,
                                                              duration_min=60, duration_max=120)
                        if valid is None:
                            valid = _extract_sec_duration_series(namespace, concepts=[concept], unit_keys=unit,
                                                                 duration_min=330, duration_max=380)
                    if valid is not None:
                        latest = str(pd.Timestamp(valid.index.max()).date())
                        if latest > used.get(f"{field_name}_latest", ""):
                            used[field_name] = f"{taxonomy}:{concept}"
                            used[f"{field_name}_latest"] = latest
        concepts_seen[field_name] = sorted(set(relevant))
    def latest_ends(keys: tuple[str, ...]) -> dict[str, str]:
        return {key: str(pd.Timestamp(raw[key].index.max()).date()) for key in keys
                if isinstance(raw.get(key), pd.Series) and not raw[key].empty}

    return {"relevant_xbrl_concepts": concepts_seen, "eps_concept": used.get("DilutedEPS"),
            "revenue_concept": used.get("TotalRevenue"), "net_income_concept": used.get("NetIncome"),
            "equity_concept": used.get("StockholdersEquity"),
            "unit": currency if any(isinstance(value, pd.Series) and not value.empty for value in raw.values()) else None,
            "units_seen": sorted(units_seen),
            "quarterly_periods_found": {key: len(raw.get(key, [])) for key in ("DilutedEPS", "TotalRevenue")},
            "annual_periods_found": {key: len(raw.get(key, [])) for key in ("AnnualDilutedEPS", "AnnualTotalRevenue")},
            "quarterly_latest_end": latest_ends(("DilutedEPS", "TotalRevenue")),
            "annual_latest_end": latest_ends(("AnnualDilutedEPS", "AnnualTotalRevenue")),
            "forms_seen": sorted(forms),
            "latest_annual_form": max(annual_forms, key=annual_forms.get) if annual_forms else None,
            "latest_annual_filed": max(annual_forms.values()) if annual_forms else None}


def _sec_statement_currency(facts_by_taxonomy: dict[str, Any]) -> str | None:
    sets: list[set[str]] = []
    for key, by_taxonomy in SEC_CONCEPTS.items():
        currencies = set()
        for taxonomy, concepts in by_taxonomy.items():
            facts = facts_by_taxonomy.get(taxonomy) or {}
            for concept in concepts:
                for unit in ((facts.get(concept) or {}).get("units") or {}):
                    base = unit.removesuffix("/shares") if key == "DilutedEPS" else unit
                    if base.isalpha() and len(base) == 3 and (unit.endswith("/shares") == (key == "DilutedEPS")):
                        currencies.add(base)
        if currencies:
            sets.append(currencies)
    if not sets:
        return "USD"
    common = set.intersection(*sets)
    if "USD" in common:
        return "USD"
    return next(iter(common)) if len(common) == 1 else None


def _raw_from_sec_facts(facts_by_taxonomy: dict[str, Any], *, currency: str = "USD") -> QuarterlyRaw:
    raw: QuarterlyRaw = {}
    for key, by_taxonomy in SEC_CONCEPTS.items():
        for taxonomy in ("us-gaap", "ifrs-full"):
            facts = facts_by_taxonomy.get(taxonomy) or {}
            concepts = list(by_taxonomy[taxonomy])
            unit = [f"{currency}/shares"] if key == "DilutedEPS" else [currency]
            if key == "StockholdersEquity":
                points = _extract_sec_point_series(facts, concepts=concepts, unit_keys=unit)
                if points is not None:
                    raw[key] = _merge_series_prefer_primary(raw.get(key), points)
                    raw["AnnualStockholdersEquity"] = _merge_series_prefer_primary(
                        raw.get("AnnualStockholdersEquity"), points)
            else:
                quarter = _extract_sec_quarterly_series(facts, concepts=concepts, unit_keys=unit,
                                                        duration_min=60, duration_max=120)
                annual = _extract_sec_duration_series(facts, concepts=concepts, unit_keys=unit,
                                                      duration_min=330, duration_max=380)
                if quarter is not None:
                    raw[key] = _merge_series_prefer_primary(raw.get(key), quarter)
                if annual is not None:
                    annual_key = {"DilutedEPS": "AnnualDilutedEPS", "TotalRevenue": "AnnualTotalRevenue",
                                  "NetIncome": "AnnualNetIncome"}[key]
                    raw[annual_key] = _merge_series_prefer_primary(raw.get(annual_key), annual)
    return raw


def fetch_yfinance_statement_history(ticker: str) -> tuple[QuarterlyRaw | None, str]:
    clean = ticker.upper().strip()
    if not clean:
        return None, "yfinance Statements: kein Ticker"
    try:
        import yfinance as yf

        yf_ticker = yf.Ticker(clean)
        raw = _raw_from_yfinance_statements(
            quarterly_income_stmt=_safe_yfinance_frame(yf_ticker, "quarterly_income_stmt", "quarterly_financials"),
            annual_income_stmt=_safe_yfinance_frame(yf_ticker, "income_stmt", "financials"),
            annual_balance_sheet=_safe_yfinance_frame(yf_ticker, "balance_sheet"),
        )
        if raw:
            try:
                record_provider_event("yahoo_requests")
                info = yf_ticker.get_info()
                currency = str((info or {}).get("financialCurrency") or "").upper()
                if len(currency) == 3 and currency.isalpha():
                    raw["_statement_currency"] = currency
                first_trade = (info or {}).get("firstTradeDateEpochUtc")
                if isinstance(first_trade, (int, float)) and first_trade > 0:
                    raw["_listing_date"] = datetime.fromtimestamp(first_trade, UTC).date().isoformat()
            except Exception:
                pass
    except Exception as exc:
        return None, f"yfinance Statements: {type(exc).__name__}: {str(exc)[:80]}"
    if not raw:
        return None, "yfinance Statements: keine Historie"
    return raw, "yfinance statements"


def _sec_cik_map(user_agent: str, timeout: int) -> dict[str, str]:
    return ticker_map(lambda: _fetch_directory(user_agent, timeout))


def _fetch_directory(user_agent: str, timeout: int) -> dict[str, str]:
    response = sec_get("https://www.sec.gov/files/company_tickers.json", user_agent=user_agent, timeout=timeout)
    if response.status_code != 200:
        raise RuntimeError(f"SEC CIK HTTP {response.status_code}")
    payload = response.json()
    rows = payload.values() if isinstance(payload, dict) else payload if isinstance(payload, list) else []
    out: dict[str, str] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        ticker = str(row.get("ticker") or "").upper().strip()
        if not ticker:
            continue
        try:
            out[ticker] = str(int(row.get("cik_str"))).zfill(10)
        except (TypeError, ValueError):
            continue
    return out


def merge_quarterly_raw(primary: QuarterlyRaw | None, secondary: QuarterlyRaw | None) -> QuarterlyRaw | None:
    if primary is None:
        return secondary
    if secondary is None:
        return primary
    merged: QuarterlyRaw = dict(primary)
    for key, secondary_value in secondary.items():
        primary_value = merged.get(key)
        if not isinstance(primary_value, pd.Series) or not isinstance(secondary_value, pd.Series):
            merged.setdefault(key, secondary_value)
            continue
        try:
            # Provider period ends may differ by a few days. Preserve the
            # primary source rather than adding a duplicate fiscal period.
            primary_dates = pd.to_datetime(primary_value.index, errors="coerce")
            keep = [
                all(abs((date - primary_date).days) > 10 for primary_date in primary_dates if not pd.isna(primary_date))
                for date in pd.to_datetime(secondary_value.index, errors="coerce")
            ]
            merged[key] = pd.concat([primary_value, secondary_value[keep]]).sort_index(ascending=False)
        except Exception:
            merged[key] = primary_value
    return merged


def _raw_from_previous_metadata(metadata: dict[str, Any]) -> QuarterlyRaw | None:
    serialized = (metadata.get("enrichment") or {}).get("raw_series") or metadata.get("raw_series") or {}
    result: QuarterlyRaw = {}
    for key, rows in serialized.items():
        if not isinstance(rows, dict):
            continue
        values = {}
        for period, number in rows.items():
            stamp = pd.to_datetime(period, errors="coerce")
            value = _float_or_none(number)
            if not pd.isna(stamp) and value is not None:
                values[stamp] = value
        if values:
            result[key] = pd.Series(values).sort_index(ascending=False)
    return result or None


def compute_fundamental_enrichment(
    ticker: str,
    raw: QuarterlyRaw | None,
    *,
    notes: list[str] | None = None,
) -> FundamentalEnrichment:
    notes = notes or []
    if not raw:
        return FundamentalEnrichment(metadata={"notes": notes, "ticker": ticker.upper()})

    eps_growth = quarterly_yoy_growth(raw, "eps")
    annual_eps_growth = annual_yoy_growth(raw, "eps")
    revenue_growth = quarterly_yoy_growth(raw, "revenue")
    annual_revenue_growth = annual_yoy_growth(raw, "revenue")
    roe_history = annual_roe_history(raw)
    fiscal_period = _latest_period_label(raw)
    source_parts = []
    if any("FMP" in note for note in notes):
        source_parts.append("fmp")
    if any("SEC" in note for note in notes):
        source_parts.append("sec")
    source = "+".join(source_parts) or "fundamental-enrichment"
    return FundamentalEnrichment(
        source=source,
        fiscal_period=fiscal_period,
        quarterly_eps_growth_pct=_latest_numeric_growth(eps_growth),
        annual_eps_growth_pct=_latest_numeric_growth(annual_eps_growth),
        quarterly_revenue_growth_pct=_latest_numeric_growth(revenue_growth),
        annual_revenue_growth_pct=_latest_numeric_growth(annual_revenue_growth),
        quarterly_eps_accelerating=_is_accelerating(eps_growth),
        quarterly_revenue_accelerating=_is_accelerating(revenue_growth),
        trailing_eps=_trailing_sum(raw.get("DilutedEPS"), periods=4),
        roe_pct=_roe_pct(raw),
        profit_margin_pct=_profit_margin_pct(raw),
        eps_quarter_history=[_growth_point_payload(point, prefix="eps") for point in eps_growth[:3]],
        annual_eps_history=[_annual_growth_point_payload(point, prefix="eps") for point in annual_eps_growth[:3]],
        revenue_quarter_history=[_growth_point_payload(point, prefix="revenue") for point in revenue_growth[:3]],
        annual_revenue_history=[
            _annual_growth_point_payload(point, prefix="revenue") for point in annual_revenue_growth[:3]
        ],
        roe_history=[_roe_point_payload(point) for point in roe_history[:5]],
        metadata={
            "ticker": ticker.upper(),
            "report_ends": {
                key: str(pd.Timestamp(value.index.max()).date())
                for key, value in raw.items() if key in {"DilutedEPS", "TotalRevenue", "AnnualDilutedEPS", "AnnualTotalRevenue"}
                and isinstance(value, pd.Series) and not value.empty
            },
            "notes": notes,
            # Stable schema for persisted snapshots:
            # eps_quarter_history/revenue_quarter_history are ordered latest-first and each item contains
            # fiscal_period, current quarter value, same-quarter-prior-year value and computed YoY growth.
            # annual_*_history is ordered latest full fiscal year first and contains annual sums.
            # roe_history is ordered latest full fiscal year first and contains annual ROE percentages.
            "eps_quarter_history": [_growth_point_payload(point, prefix="eps") for point in eps_growth[:3]],
            "annual_eps_history": [_annual_growth_point_payload(point, prefix="eps") for point in annual_eps_growth[:3]],
            "revenue_quarter_history": [_growth_point_payload(point, prefix="revenue") for point in revenue_growth[:3]],
            "annual_revenue_history": [
                _annual_growth_point_payload(point, prefix="revenue") for point in annual_revenue_growth[:3]
            ],
            "roe_history": [_roe_point_payload(point) for point in roe_history[:5]],
            "eps_growth": [_growth_point_payload(point, prefix="eps") for point in eps_growth],
            "annual_eps_growth": [_annual_growth_point_payload(point, prefix="eps") for point in annual_eps_growth],
            "revenue_growth": [_growth_point_payload(point, prefix="revenue") for point in revenue_growth],
            "annual_revenue_growth": [
                _annual_growth_point_payload(point, prefix="revenue") for point in annual_revenue_growth
            ],
            "annual_roe": [_roe_point_payload(point) for point in roe_history],
            "series_lengths": {
                key: int(len(value)) for key, value in raw.items() if isinstance(value, pd.Series)
            },
            "listing_date": raw.get("_listing_date"),
            "raw_series": {
                key: {str(pd.Timestamp(index).date()): float(number) for index, number in value.items()}
                for key, value in raw.items() if isinstance(value, pd.Series)
                and key in {"DilutedEPS", "TotalRevenue", "NetIncome", "StockholdersEquity",
                            "AnnualDilutedEPS", "AnnualTotalRevenue", "AnnualNetIncome", "AnnualStockholdersEquity"}
            },
        },
    )


def quarterly_yoy_growth(raw: QuarterlyRaw, field: str) -> list[GrowthPoint]:
    key = {"eps": "DilutedEPS", "revenue": "TotalRevenue"}.get(field)
    series = raw.get(key or "")
    growth_series = raw.get({"eps": "QuarterlyDilutedEPSGrowthPct", "revenue": "QuarterlyRevenueGrowthPct"}.get(field, ""))
    growth_points = _growth_points_from_growth_series(growth_series, annual=False)
    if not isinstance(series, pd.Series):
        return growth_points[:3]
    periods = _distinct_quarter_periods(series)
    if len(periods) < 2:
        return growth_points[:3]

    # Fiscal quarter ends can move across calendar-quarter boundaries (for
    # example March 31 versus April 1). Compare dates about one fiscal year
    # apart, and collapse duplicate SEC/Yahoo dates for the same period.
    points: list[GrowthPoint] = []
    for current_end, current in periods[:3]:
        candidates = [
            (abs((current_end - previous_end).days - 364), previous)
            for previous_end, previous in periods
            if 330 <= (current_end - previous_end).days <= 400
        ]
        previous = min(candidates, default=(0, None))[1]
        label = f"{int(current_end.year)} Q{int(current_end.quarter)}"
        points.append(_growth_point(label, current, previous))
    return _prefer_growth_history(points, growth_points)


def _distinct_quarter_periods(series: Any) -> list[tuple[pd.Timestamp, float]]:
    if not isinstance(series, pd.Series):
        return []
    values = pd.to_numeric(series, errors="coerce").dropna().sort_index(ascending=False)
    periods: list[tuple[pd.Timestamp, float]] = []
    for index, value in values.items():
        stamp = pd.to_datetime(index, errors="coerce")
        if pd.isna(stamp):
            continue
        if periods and (periods[-1][0] - stamp).days < 45:
            continue
        periods.append((stamp, float(value)))
    return periods


def annual_yoy_growth(raw: QuarterlyRaw, field: str) -> list[GrowthPoint]:
    annual_key = {"eps": "AnnualDilutedEPS", "revenue": "AnnualTotalRevenue"}.get(field)
    annual_series = raw.get(annual_key or "")
    direct_growth_series = raw.get({"eps": "AnnualDilutedEPSGrowthPct", "revenue": "AnnualRevenueGrowthPct"}.get(field, ""))
    direct_growth_points = _growth_points_from_growth_series(direct_growth_series, annual=True)
    annual_points: list[GrowthPoint] = []
    if isinstance(annual_series, pd.Series):
        annual_points = _annual_yoy_from_series(annual_series)
    annual_points = _prefer_growth_history(annual_points, direct_growth_points)
    if field == "eps":
        return annual_points[:3]  # Annual EPS uses its own weighted average share count.

    # Calendar buckets are not fiscal years for non-December filers.
    # Never displace a reported amount with a sum of quarters.
    from app.domain.stocks.statement_quality import continuous, series as dated
    reported = dated(raw, "AnnualTotalRevenue")
    anchors = reported or dated(raw, "AnnualDilutedEPS") or dated(raw, "AnnualNetIncome")
    if anchors and max(anchors).month != 12:
        return annual_points[:3]
    by_year = {d.year: v for d, v in sorted(reported.items()) if d.month == 12}
    quarterly = dated(raw, "TotalRevenue")
    derived = {}
    for year in {d.year for d in quarterly}:
        if year in by_year:
            continue
        days = sorted((d for d in quarterly if d.year == year), reverse=True)
        if (continuous(days) and [d.month for d in days] == [12, 9, 6, 3]
                and all(d.day >= 20 for d in days)):
            derived[year] = round(sum(quarterly[d] for d in days), 4)
    if not derived:
        return annual_points[:3]
    combined = {**derived, **by_year}
    points = [_growth_point(str(year), combined[year], combined.get(year - 1))
              for year in sorted(combined, reverse=True)[:3]]
    if reported and points and points[0].label == annual_points[0].label:
        return points
    return _prefer_growth_history(annual_points, points)


def annual_roe_history(raw: QuarterlyRaw) -> list[GrowthPoint]:
    from app.domain.stocks.statement_quality import annual_rows
    return [GrowthPoint(row["fiscal_year"], row["roe_pct"], row["flag"], row["net_income"],
                        row["shareholders_equity"]) for row in annual_rows(raw)]


def _annual_yoy_from_series(series: pd.Series) -> list[GrowthPoint]:
    values = pd.to_numeric(series, errors="coerce").dropna().sort_index(ascending=False)
    periods: list[tuple[pd.Timestamp, float]] = []
    for index, value in values.items():
        stamp = pd.to_datetime(index, errors="coerce")
        if pd.isna(stamp):
            continue
        if periods and (periods[-1][0] - stamp).days < 180:
            continue
        periods.append((stamp, float(value)))
    points: list[GrowthPoint] = []
    for end, current in periods[:3]:
        candidates = [
            (abs((end - prior_end).days - 364), prior)
            for prior_end, prior in periods
            if 330 <= (end - prior_end).days <= 400
        ]
        previous = min(candidates, default=(0, None))[1]
        fiscal_year = int(end.year) - (end.month <= 2)
        points.append(_growth_point(str(fiscal_year), current, previous))
    return points


def _growth_points_from_growth_series(value: Any, *, annual: bool) -> list[GrowthPoint]:
    if not isinstance(value, pd.Series):
        return []
    series = pd.to_numeric(value, errors="coerce").dropna().sort_index(ascending=False)
    points: list[GrowthPoint] = []
    for index, growth in series.items():
        ts = pd.to_datetime(index, errors="coerce")
        if pd.isna(ts):
            label = str(index)
        elif annual:
            label = str(int(ts.year) - (ts.month <= 2))
        else:
            label = f"{int(ts.year)} Q{int(ts.quarter)}"
        points.append(GrowthPoint(label, _normalize_growth_pct(float(growth)), None, None, None))
    return points[:3]


def _prefer_growth_history(primary: list[GrowthPoint], fallback: list[GrowthPoint]) -> list[GrowthPoint]:
    if not primary:
        return fallback[:3]
    if not fallback:
        return primary[:3]
    # Never replace a newly reported annual/quarterly period with more complete
    # but older growth data derived from a different source or calendar buckets.
    if fallback[0].label < primary[0].label:
        return primary[:3]
    if fallback[0].label > primary[0].label:
        return fallback[:3]
    primary_quality = _growth_history_quality(primary)
    fallback_quality = _growth_history_quality(fallback)
    if fallback_quality > primary_quality:
        return fallback[:3]
    return primary[:3]


def _growth_history_quality(points: list[GrowthPoint]) -> tuple[int, int, int]:
    latest_three = points[:3]
    comparable = sum(1 for point in latest_three if point.growth_pct is not None)
    valued = sum(1 for point in latest_three if point.current is not None and point.previous is not None)
    return comparable, valued, len(latest_three)


def _year_value_map(series: pd.Series) -> dict[int, float]:
    values = pd.to_numeric(series, errors="coerce").dropna().sort_index(ascending=False)
    out: dict[int, float] = {}
    for index, value in values.items():
        ts = pd.to_datetime(index, errors="coerce")
        if pd.isna(ts):
            continue
        out.setdefault(int(ts.year), float(value))
    return out


def _annual_total_from_quarterly(value: Any) -> pd.Series | None:
    if not isinstance(value, pd.Series):
        return None
    values = pd.to_numeric(value, errors="coerce").dropna().sort_index(ascending=False)
    buckets: dict[int, dict[int, float]] = {}
    for index, number in values.items():
        ts = pd.to_datetime(index, errors="coerce")
        if pd.isna(ts):
            continue
        buckets.setdefault(int(ts.year), {}).setdefault(int(ts.quarter), float(number))
    annual_totals = {
        pd.Timestamp(year=year, month=12, day=31): round(sum(quarters.values()), 4)
        for year, quarters in buckets.items()
        if len(quarters) >= 4
    }
    if not annual_totals:
        return None
    return pd.Series(annual_totals).sort_index(ascending=False)


def _raw_from_fmp_income_statement(rows: list[dict[str, Any]]) -> QuarterlyRaw:
    eps: dict[pd.Timestamp, float] = {}
    revenue: dict[pd.Timestamp, float] = {}
    net_income: dict[pd.Timestamp, float] = {}
    for row in rows:
        ts = _fmp_statement_timestamp(row)
        if pd.isna(ts):
            continue
        eps_value = _first_float_value(
            row,
            "epsDiluted",
            "epsdiluted",
            "dilutedEPS",
            "dilutedEps",
            "diluted_eps",
            "eps",
        )
        revenue_value = _first_float_value(row, "revenue", "totalRevenue", "total_revenue")
        net_income_value = _first_float_value(row, "netIncome", "netincome", "net_income", "bottomLineNetIncome")
        if eps_value is not None:
            eps[ts] = eps_value
        if revenue_value is not None:
            revenue[ts] = revenue_value
        if net_income_value is not None:
            net_income[ts] = net_income_value
    raw: QuarterlyRaw = {}
    if eps:
        raw["DilutedEPS"] = pd.Series(eps).sort_index(ascending=False)
    if revenue:
        raw["TotalRevenue"] = pd.Series(revenue).sort_index(ascending=False)
    if net_income:
        raw["NetIncome"] = pd.Series(net_income).sort_index(ascending=False)
    currency = _fmp_statement_currency(rows)
    if currency:
        raw["_statement_currency"] = currency
    return raw


def _raw_from_fmp_annual_income_statement(rows: list[dict[str, Any]]) -> QuarterlyRaw:
    eps: dict[pd.Timestamp, float] = {}
    revenue: dict[pd.Timestamp, float] = {}
    net_income: dict[pd.Timestamp, float] = {}
    for row in rows:
        ts = _fmp_statement_timestamp(row)
        if pd.isna(ts):
            continue
        eps_value = _first_float_value(
            row,
            "epsDiluted",
            "epsdiluted",
            "dilutedEPS",
            "dilutedEps",
            "diluted_eps",
            "eps",
        )
        revenue_value = _first_float_value(row, "revenue", "totalRevenue", "total_revenue")
        net_income_value = _first_float_value(row, "netIncome", "netincome", "net_income", "bottomLineNetIncome")
        if eps_value is not None:
            eps[ts] = eps_value
        if revenue_value is not None:
            revenue[ts] = revenue_value
        if net_income_value is not None:
            net_income[ts] = net_income_value
    raw: QuarterlyRaw = {}
    if eps:
        raw["AnnualDilutedEPS"] = pd.Series(eps).sort_index(ascending=False)
    if revenue:
        raw["AnnualTotalRevenue"] = pd.Series(revenue).sort_index(ascending=False)
    if net_income:
        raw["AnnualNetIncome"] = pd.Series(net_income).sort_index(ascending=False)
    currency = _fmp_statement_currency(rows)
    if currency:
        raw["_statement_currency"] = currency
    return raw


def _raw_from_fmp_annual_balance_sheet(rows: list[dict[str, Any]]) -> QuarterlyRaw:
    equity: dict[pd.Timestamp, float] = {}
    for row in rows:
        ts = _fmp_statement_timestamp(row)
        if pd.isna(ts):
            continue
        value = _first_float_value(
            row,
            "totalStockholdersEquity",
            "totalEquity",
            "totalEquityGrossMinorityInterest",
            "stockholdersEquity",
            "shareholdersEquity",
        )
        if value is None:
            assets = _first_float_value(row, "totalAssets", "assets")
            liabilities = _first_float_value(row, "totalLiabilities", "liabilities")
            if assets is not None and liabilities is not None:
                value = assets - liabilities
        if value is not None:
            equity[ts] = value
    if not equity:
        return {}
    raw: QuarterlyRaw = {"AnnualStockholdersEquity": pd.Series(equity).sort_index(ascending=False)}
    currency = _fmp_statement_currency(rows)
    if currency:
        raw["_statement_currency"] = currency
    return raw


def _fmp_statement_currency(rows: list[dict[str, Any]]) -> str:
    for row in rows:
        value = str(row.get("reportedCurrency") or row.get("reportingCurrency") or "").upper()
        if len(value) == 3 and value.isalpha():
            return value
    return ""


def _raw_from_yfinance_statements(
    *,
    quarterly_income_stmt: pd.DataFrame | None,
    annual_income_stmt: pd.DataFrame | None,
    annual_balance_sheet: pd.DataFrame | None,
) -> QuarterlyRaw:
    raw: QuarterlyRaw = {}
    quarterly_eps = _series_from_yfinance_statement(
        quarterly_income_stmt,
        "Diluted EPS",
        "DilutedEPS",
        "Basic EPS",
    )
    quarterly_revenue = _series_from_yfinance_statement(
        quarterly_income_stmt,
        "Total Revenue",
        "TotalRevenue",
        "Revenue",
    )
    quarterly_net_income = _series_from_yfinance_statement(
        quarterly_income_stmt,
        "Net Income",
        "NetIncome",
        "Net Income Common Stockholders",
    )
    annual_eps = _series_from_yfinance_statement(
        annual_income_stmt,
        "Diluted EPS",
        "DilutedEPS",
        "Basic EPS",
    )
    annual_revenue = _series_from_yfinance_statement(
        annual_income_stmt,
        "Total Revenue",
        "TotalRevenue",
        "Revenue",
    )
    annual_net_income = _series_from_yfinance_statement(
        annual_income_stmt,
        "Net Income",
        "NetIncome",
        "Net Income Common Stockholders",
    )
    annual_equity = _series_from_yfinance_statement(
        annual_balance_sheet,
        "Stockholders Equity",
        "StockholdersEquity",
        "Total Equity Gross Minority Interest",
        "Common Stock Equity",
    )
    if quarterly_eps is not None:
        raw["DilutedEPS"] = quarterly_eps
    if quarterly_revenue is not None:
        raw["TotalRevenue"] = quarterly_revenue
    if quarterly_net_income is not None:
        raw["NetIncome"] = quarterly_net_income
    if annual_eps is not None:
        raw["AnnualDilutedEPS"] = annual_eps
    if annual_revenue is not None:
        raw["AnnualTotalRevenue"] = annual_revenue
    if annual_net_income is not None:
        raw["AnnualNetIncome"] = annual_net_income
    if annual_equity is not None:
        raw["AnnualStockholdersEquity"] = annual_equity
    return raw


def _series_from_yfinance_statement(frame: pd.DataFrame | None, *row_names: str) -> pd.Series | None:
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        return None
    by_normalized = {_normalize_statement_row_name(index): index for index in frame.index}
    selected = None
    for name in row_names:
        selected = by_normalized.get(_normalize_statement_row_name(name))
        if selected is not None:
            break
    if selected is None:
        return None
    try:
        series = pd.to_numeric(frame.loc[selected], errors="coerce").dropna()
    except Exception:
        return None
    if series.empty:
        return None
    series.index = pd.to_datetime(series.index, errors="coerce")
    series = series[~pd.isna(series.index)]
    if series.empty:
        return None
    return series.sort_index(ascending=False)


def _normalize_statement_row_name(value: Any) -> str:
    return "".join(char for char in str(value or "").lower() if char.isalnum())


def _fmp_statement_timestamp(row: dict[str, Any]) -> pd.Timestamp:
    raw_date = (
        row.get("date")
        or row.get("fiscalDateEnding")
        or row.get("fiscal_date_ending")
        or row.get("period")
    )
    parsed = pd.to_datetime(raw_date, errors="coerce")
    if not pd.isna(parsed):
        return parsed
    year = row.get("calendarYear") or row.get("year") or row.get("fiscalYear")
    period = str(row.get("period") or "").strip().upper()
    quarter_month_by_period = {"Q1": 3, "Q2": 6, "Q3": 9, "Q4": 12}
    if period in quarter_month_by_period:
        try:
            month = quarter_month_by_period[period]
            return pd.Timestamp(year=int(year), month=month, day=1) + pd.offsets.MonthEnd(0)
        except (TypeError, ValueError):
            return pd.NaT
    try:
        return pd.Timestamp(year=int(year), month=12, day=31)
    except (TypeError, ValueError):
        return pd.NaT


def _extract_sec_duration_series(
    facts: dict[str, Any],
    *,
    concepts: list[str],
    unit_keys: list[str],
    duration_min: int | None = None,
    duration_max: int | None = None,
) -> pd.Series | None:
    by_end: dict[pd.Timestamp, tuple[pd.Timestamp, float]] = {}
    for concept in concepts:
        concept_by_end: dict[pd.Timestamp, tuple[pd.Timestamp, float]] = {}
        units = ((facts.get(concept) or {}).get("units") or {})
        for unit_key in unit_keys:
            for item in units.get(unit_key) or []:
                if str(item.get("form") or "") not in SEC_FORMS:
                    continue
                if str(item.get("fp") or "") not in {"Q1", "Q2", "Q3", "Q4", "FY"}:
                    continue
                end = pd.to_datetime(item.get("end"), errors="coerce")
                value = _float_or_none(item.get("val"))
                if pd.isna(end) or value is None:
                    continue
                if duration_min is not None or duration_max is not None:
                    start = pd.to_datetime(item.get("start"), errors="coerce")
                    if pd.isna(start):
                        continue
                    days = int((end - start).days)
                    if duration_min is not None and days < duration_min:
                        continue
                    if duration_max is not None and days > duration_max:
                        continue
                filed = pd.to_datetime(item.get("filed"), errors="coerce")
                filed = filed if not pd.isna(filed) else pd.Timestamp.min
                previous = concept_by_end.get(end)
                if previous is None or filed > previous[0]:
                    concept_by_end[end] = (filed, value)
        for end, value in concept_by_end.items():
            by_end.setdefault(end, value)
    return _series_from_by_end(by_end)


def _extract_sec_quarterly_series(
    facts: dict[str, Any],
    *,
    concepts: list[str],
    unit_keys: list[str],
    duration_min: int | None = None,
    duration_max: int | None = None,
) -> pd.Series | None:
    direct = _extract_sec_duration_series(
        facts,
        concepts=concepts,
        unit_keys=unit_keys,
        duration_min=duration_min,
        duration_max=duration_max,
    )
    derived_q4 = _extract_sec_derived_q4_series(facts, concepts=concepts, unit_keys=unit_keys)
    return _merge_series_prefer_primary(direct, derived_q4)


def _extract_sec_derived_q4_series(
    facts: dict[str, Any],
    *,
    concepts: list[str],
    unit_keys: list[str],
) -> pd.Series | None:
    # Per-share denominators can differ across reporting periods. Only
    # additive flows can be reconstructed by subtracting the first nine months.
    if any("/" in unit for unit in unit_keys) or any("pershare" in c.lower() for c in concepts):
        return None
    by_end: dict[pd.Timestamp, tuple[pd.Timestamp, float]] = {}
    for concept in concepts:
        units = ((facts.get(concept) or {}).get("units") or {})
        for unit_key in unit_keys:
            items = [_sec_duration_item(item) for item in units.get(unit_key) or []]
            valid_items = [item for item in items if item is not None]
            annual_items = [
                item
                for item in valid_items
                if item["form"] in {"10-K", "10-K/A", "20-F", "20-F/A", "40-F", "40-F/A"}
                and item["fp"] == "FY" and 330 <= item["days"] <= 380
            ]
            ytd_q3_items = [
                item
                for item in valid_items
                if item["form"] in {"10-Q", "10-Q/A", "6-K", "6-K/A"}
                and item["fp"] == "Q3" and 240 <= item["days"] <= 290
            ]
            for annual in annual_items:
                candidates = [
                    item
                    for item in ytd_q3_items
                    if item["start"] == annual["start"] and 70 <= (annual["end"] - item["end"]).days <= 120
                ]
                if not candidates:
                    continue
                ytd_q3 = max(candidates, key=lambda item: (item["end"], item["filed"]))
                derived_value = round(float(annual["value"] - ytd_q3["value"]), 6)
                previous = by_end.get(annual["end"])
                if previous is None or annual["filed"] > previous[0]:
                    by_end[annual["end"]] = (annual["filed"], derived_value)
    return _series_from_by_end(by_end)


def _sec_duration_item(item: dict[str, Any]) -> dict[str, Any] | None:
    form = str(item.get("form") or "")
    fp = str(item.get("fp") or "")
    if form not in SEC_FORMS:
        return None
    end = pd.to_datetime(item.get("end"), errors="coerce")
    start = pd.to_datetime(item.get("start"), errors="coerce")
    value = _float_or_none(item.get("val"))
    if pd.isna(end) or pd.isna(start) or value is None:
        return None
    filed = pd.to_datetime(item.get("filed"), errors="coerce")
    filed = filed if not pd.isna(filed) else pd.Timestamp.min
    return {
        "form": form,
        "fp": fp,
        "start": start,
        "end": end,
        "filed": filed,
        "value": value,
        "days": int((end - start).days),
    }


def _merge_series_prefer_primary(primary: pd.Series | None, secondary: pd.Series | None) -> pd.Series | None:
    if primary is None:
        return secondary
    if secondary is None:
        return primary
    missing_secondary = secondary[~secondary.index.isin(primary.index)]
    if missing_secondary.empty:
        return primary.sort_index(ascending=False)
    return pd.concat([primary, missing_secondary]).sort_index(ascending=False)


def _extract_sec_point_series(
    facts: dict[str, Any],
    *,
    concepts: list[str],
    unit_keys: list[str],
) -> pd.Series | None:
    by_end: dict[pd.Timestamp, tuple[pd.Timestamp, float]] = {}
    for concept in concepts:
        units = ((facts.get(concept) or {}).get("units") or {})
        for unit_key in unit_keys:
            for item in units.get(unit_key) or []:
                if str(item.get("form") or "") not in SEC_FORMS:
                    continue
                end = pd.to_datetime(item.get("end"), errors="coerce")
                value = _float_or_none(item.get("val"))
                if pd.isna(end) or value is None:
                    continue
                filed = pd.to_datetime(item.get("filed"), errors="coerce")
                filed = filed if not pd.isna(filed) else pd.Timestamp.min
                previous = by_end.get(end)
                if previous is None or filed > previous[0]:
                    by_end[end] = (filed, value)
        if by_end:
            break
    return _series_from_by_end(by_end)


def _series_from_by_end(values: dict[pd.Timestamp, tuple[pd.Timestamp, float]]) -> pd.Series | None:
    if not values:
        return None
    return pd.Series({end: value for end, (_, value) in values.items()}).sort_index(ascending=False)


def _growth_point(label: str, current: float, previous: float | None) -> GrowthPoint:
    if previous is None:
        return GrowthPoint(label, None, "missing_prior", current, None)
    if previous < 0 < current:
        return GrowthPoint(label, None, "turnaround", current, previous)
    if previous < 0 and current <= 0:
        return GrowthPoint(label, None, "still_neg", current, previous)
    if previous > 0 > current:
        return GrowthPoint(label, None, "turned_neg", current, previous)
    if previous == 0:
        return GrowthPoint(label, None, "prev_zero", current, previous)
    return GrowthPoint(label, round((current / previous - 1) * 100, 1), None, current, previous)


def _growth_point_payload(point: GrowthPoint, *, prefix: str) -> dict[str, Any]:
    return {
        "fiscal_period": point.label,
        f"{prefix}_current_quarter": point.current,
        f"{prefix}_same_quarter_last_year": point.previous,
        f"{prefix}_growth_yoy_pct": point.growth_pct,
        "growth_pct": point.growth_pct,
        "flag": point.flag,
    }


def _annual_growth_point_payload(point: GrowthPoint, *, prefix: str) -> dict[str, Any]:
    return {
        "fiscal_year": point.label,
        f"{prefix}_current_year": point.current,
        f"{prefix}_previous_year": point.previous,
        f"{prefix}_growth_yoy_pct": point.growth_pct,
        "growth_pct": point.growth_pct,
        "flag": point.flag,
    }


def _roe_point_payload(point: GrowthPoint) -> dict[str, Any]:
    return {
        "fiscal_year": point.label,
        "roe_pct": point.growth_pct,
        "net_income": point.current,
        "shareholders_equity": point.previous,
        "flag": point.flag,
    }


def _latest_numeric_growth(points: list[GrowthPoint]) -> float | None:
    # A turnaround or unavailable latest comparison cannot be replaced by an
    # older year's percentage without mislabeling the current period.
    return points[0].growth_pct if points else None


def _is_accelerating(points: list[GrowthPoint]) -> bool | None:
    latest_three = points[:3]
    if (
        len(latest_three) < 3
        or any(point.growth_pct is None or point.flag is not None for point in latest_three)
    ):
        return None
    rates = [float(point.growth_pct) for point in latest_three if point.growth_pct is not None]
    return all(rates[index] > rates[index + 1] for index in range(len(rates) - 1))


def _trailing_sum(value: Any, *, periods: int) -> float | None:
    dated = _distinct_quarter_periods(value)
    if len(dated) < periods:
        return None
    latest = dated[:periods]
    if any(
        not 60 <= (newer[0] - older[0]).days <= 120 for newer, older in zip(latest, latest[1:])
    ):
        return None
    return round(sum(number for _, number in latest), 2)


def _roe_pct(raw: QuarterlyRaw) -> float | None:
    from app.domain.stocks.statement_quality import ratios
    return ratios(raw)[0]


def _profit_margin_pct(raw: QuarterlyRaw) -> float | None:
    from app.domain.stocks.statement_quality import ratios
    return ratios(raw)[1]


def _latest_period_label(raw: QuarterlyRaw) -> str:
    for key in ["DilutedEPS", "TotalRevenue", "NetIncome"]:
        value = raw.get(key)
        if isinstance(value, pd.Series) and not value.empty:
            ts = pd.to_datetime(value.sort_index(ascending=False).index[0], errors="coerce")
            if not pd.isna(ts):
                return f"{int(ts.year)} Q{int(ts.quarter)}"
    return ""


def _needs_yfinance_statement_history(raw: QuarterlyRaw | None) -> bool:
    if not raw:
        return True
    return (
        _usable_growth_count(quarterly_yoy_growth(raw, "eps")) < 3
        or _usable_growth_count(quarterly_yoy_growth(raw, "revenue")) < 3
        or _usable_growth_count(annual_yoy_growth(raw, "eps")) < 3
        or _usable_growth_count(annual_yoy_growth(raw, "revenue")) < 3
    )


def _needs_fmp_statement_data(raw: QuarterlyRaw | None, instrument_type: str = "unknown") -> bool:
    return bool(_missing_fmp_fields_for_type(raw, instrument_type))


def _missing_fmp_fields_for_type(raw: QuarterlyRaw | None, instrument_type: str) -> set[str]:
    missing = _missing_fmp_fields(raw)
    # A long annual history can be complete but obsolete (notably foreign SEC filers).
    # It must not suppress a newer Yahoo/FMP fallback indefinitely.
    for key in ("AnnualDilutedEPS", "AnnualTotalRevenue"):
        series = (raw or {}).get(key)
        if isinstance(series, pd.Series) and not series.empty:
            latest = pd.to_datetime(series.index, errors="coerce").max()
            if not pd.isna(latest) and (date.today() - latest.date()).days > 550:
                missing.add(key)
    if instrument_type == "foreign_private_issuer":
        return missing & {"AnnualDilutedEPS", "AnnualTotalRevenue"}
    return missing


def _missing_fmp_fields(raw: QuarterlyRaw | None) -> set[str]:
    raw = raw or {}
    missing = set()
    for metric, quarterly_key, annual_key in (("eps", "DilutedEPS", "AnnualDilutedEPS"),
                                              ("revenue", "TotalRevenue", "AnnualTotalRevenue")):
        if _usable_growth_count(quarterly_yoy_growth(raw, metric)) < 3:
            missing.add(quarterly_key)
        if _usable_growth_count(annual_yoy_growth(raw, metric)) < 3:
            missing.add(annual_key)
    if _trailing_sum(raw.get("NetIncome"), periods=4) is None:
        missing.add("NetIncome")
    if not isinstance(raw.get("StockholdersEquity"), pd.Series) and not isinstance(raw.get("AnnualStockholdersEquity"), pd.Series):
        missing.add("AnnualStockholdersEquity")
    return missing


def _usable_growth_count(points: list[GrowthPoint]) -> int:
    return sum(
        1
        for point in points[:3]
        if point.growth_pct is not None or (point.current is not None and point.previous is not None)
    )


def _payload_rows(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    if isinstance(payload, dict):
        for key in ("data", "results", "incomeStatement", "incomeStatements"):
            rows = payload.get(key)
            if isinstance(rows, list):
                return [row for row in rows if isinstance(row, dict)]
        if payload:
            return [payload]
    return []


def _safe_yfinance_frame(ticker: Any, *attributes: str) -> pd.DataFrame | None:
    for attribute in attributes:
        try:
            record_provider_event("yahoo_requests")
            value = getattr(ticker, attribute)
        except Exception:
            continue
        if callable(value):
            try:
                value = value()
            except Exception:
                continue
        if isinstance(value, pd.DataFrame) and not value.empty:
            return value
    return None


def _first_float_value(row: dict[str, Any], *keys: str) -> float | None:
    for key in keys:
        value = _float_or_none(row.get(key))
        if value is not None:
            return value
    return None


def _ratio_to_pct(value: Any) -> float | None:
    number = _float_or_none(value)
    if number is None:
        return None
    if abs(number) <= 5:
        number *= 100
    return round(number, 1)


def _normalize_growth_pct(value: float) -> float:
    number = float(value)
    if abs(number) <= 5:
        number *= 100
    return round(number, 1)


def _float_or_none(value: Any) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if pd.isna(number):
        return None
    return number


def _parse_date(value: Any) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    text = str(value).strip()[:10]
    for fmt in ("%Y-%m-%d", "%Y%m%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _compact_metadata(value: dict[str, Any]) -> dict[str, Any]:
    allowed = {
        "symbol",
        "companyName",
        "currency",
        "exchangeShortName",
        "industry",
        "sector",
        "beta",
    }
    return {key: value.get(key) for key in allowed if value.get(key) not in (None, "")}
