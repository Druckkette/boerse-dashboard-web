from __future__ import annotations

from dataclasses import asdict, fields, replace
from datetime import date

from app.core_config import get_settings
from app.data_sources.fundamentals_client import FundamentalEnrichment, fetch_fundamental_enrichment
from app.data_sources.provider_usage import capture_provider_usage
from app.data_sources.yfinance_client import FetchedFundamentals, fetch_fundamentals
from app.repositories import earnings as earnings_repository
from app.repositories.earnings import EarningsEventWrite
from app.repositories.fundamentals import (FundamentalSnapshotWrite, get_latest_fundamentals,
                                          upsert_fundamentals)
from app.services.settings import get_runtime_config_value
from app.domain.stocks.instrument_type import classify_instrument, inapplicable_reason
from app.data_sources.provider_usage import record_provider_event
from app.repositories import fundamentals as fundamentals_repository


def refresh_fundamentals_for_ticker(ticker: str, *, include_holders: bool = True) -> dict:
    clean = ticker.strip().upper()
    if not clean:
        raise ValueError("ticker must not be empty")

    previous = get_latest_fundamentals(clean)
    profile = fundamentals_repository.get_instrument_profile(clean)
    profile_metadata = profile.get("metadata") or {}
    kind = classify_instrument(ticker=clean, name=profile.get("name", ""), asset_class=profile.get("asset_class", ""),
                               etf=str((profile_metadata.get("nasdaq_listing") or {}).get("etf", "")),
                               nextshares=str((profile_metadata.get("nasdaq_listing") or {}).get("nextshares", "")),
                               sec_sic=profile_metadata.get("sec_sic") or "",
                               sec_forms=profile_metadata.get("sec_forms"),
                               previous_type=profile_metadata.get("instrument_type", ""))
    if inapplicable_reason(kind):
        if profile and kind != profile_metadata.get("instrument_type"):
            fundamentals_repository.save_instrument_classification(clean, kind, source="instrument_profile")
        for metric in ("avoided_sec_requests", "avoided_yahoo_fallbacks", "avoided_fmp_fallbacks",
                       "instrument_type_skipped"):
            record_provider_event(metric)
        return {"ticker": clean, "ok": True, "records_seen": 0, "records_written": 0,
                "instrument_type": kind, "reason_code": inapplicable_reason(kind),
                "provider_usage": {}}
    settings = get_settings()
    with capture_provider_usage() as usage:
        enrichment = fetch_fundamental_enrichment(
            clean,
            fmp_api_key=get_runtime_config_value("FMP_API_KEY") or settings.fmp_api_key,
            alpha_api_key=get_runtime_config_value("ALPHA_VANTAGE_API_KEY"),
            sec_user_agent=get_runtime_config_value("SEC_USER_AGENT") or settings.sec_user_agent,
            previous_metadata={**(previous.metadata_json if previous else {}), "instrument_type": kind},
            refresh_sec=True,
        )
        found_kind = enrichment.metadata.get("instrument_type") or kind
        diagnostics = enrichment.metadata.get("statement_diagnostics") or {}
        forms = ([diagnostics["latest_annual_form"]] if diagnostics.get("latest_annual_form") else
                 diagnostics.get("forms_seen") or [])
        if found_kind != "unknown" and profile and (found_kind != profile_metadata.get("instrument_type") or forms != profile_metadata.get("sec_forms", [])):
            fundamentals_repository.save_instrument_classification(clean, found_kind, source="sec_companyfacts",
                                                                    sec_forms=forms or None)
        try:
            calendar_event = earnings_repository.next_earnings_event(clean, include_fmp=False)
        except earnings_repository.EarningsRepositoryUnavailable:
            calendar_event = None
        calendar_date = calendar_event[0] if calendar_event else None
        from app.services.report_refresh import cached_price_beta
        local_beta = cached_price_beta(clean)
        needs_yahoo = local_beta is None or calendar_date is None
        if needs_yahoo:
            fetched = fetch_fundamentals(clean, include_holders=False, include_calendar=calendar_date is None)
        else:
            empty = {field.name: None for field in fields(FetchedFundamentals)}
            empty.update(ticker=clean, as_of=date.today(), source="", fiscal_period="")
            fetched = FetchedFundamentals(**empty)
        if calendar_date is None and fetched.next_earnings_date is not None:
            try:
                earnings_repository.upsert_earnings_events([
                    EarningsEventWrite(ticker=clean, event_date=fetched.next_earnings_date, source="yfinance")
                ])
            except earnings_repository.EarningsRepositoryUnavailable:
                pass
        if calendar_date is None and fetched.next_earnings_date is None:
            try:
                fallback_event = earnings_repository.next_earnings_event(clean)
            except earnings_repository.EarningsRepositoryUnavailable:
                fallback_event = None
            if fallback_event and fallback_event[1] == "fmp":
                calendar_date = fallback_event[0]
                calendar_event = fallback_event
        enrichment = replace(enrichment, beta=local_beta if local_beta is not None else fetched.beta if fetched.beta is not None else enrichment.beta,
                             next_earnings_date=calendar_date or fetched.next_earnings_date or enrichment.next_earnings_date,
                             metadata={**enrichment.metadata,
                                       "beta_source": "local_price_cache" if local_beta is not None else "yfinance" if fetched.beta is not None else None,
                                       "earnings_date_source": calendar_event[1] if calendar_date is not None and calendar_event else "yfinance" if fetched.next_earnings_date is not None else None})
        write = merge_snapshot_write(previous, _to_write(fetched, enrichment))
        row = upsert_fundamentals(write)
    available_fields = [
        key
        for key, value in _result_fields(fetched, enrichment).items()
        if value is not None and value != "" and value != []
    ]
    return {
        "ticker": row.ticker,
        "ok": True,
        "source": row.source,
        "as_of": row.as_of.isoformat(),
        "records_seen": 1,
        "records_written": 1,
        "available_fields": available_fields,
        "enrichment_source": enrichment.source,
        "enrichment_notes": enrichment.metadata.get("notes", []),
        "provider_usage": dict(usage),
        **_result_fields(fetched, enrichment),
    }


def merge_snapshot_write(previous, write: FundamentalSnapshotWrite) -> FundamentalSnapshotWrite:
    from app.domain.stocks.statement_quality import align
    values = asdict(write)
    if previous is None:
        return FundamentalSnapshotWrite(**align(values))
    for field in fields(FundamentalSnapshotWrite):
        key = field.name
        if key == "metadata_json":
            continue
        if values[key] is None or values[key] == "":
            values[key] = getattr(previous, key)
    # SEC annual filers may return older quarters than Yahoo already supplied.
    # Keep summaries tied to the newest report, even while adding older history.
    older_quarter = bool(previous.fiscal_period and write.fiscal_period
                         and write.fiscal_period < previous.fiscal_period)
    if older_quarter:
        for key in ("fiscal_period", "quarterly_eps_growth_pct", "quarterly_revenue_growth_pct",
                    "quarterly_eps_accelerating", "quarterly_revenue_accelerating",
                    "trailing_eps", "profit_margin_pct"):
            values[key] = getattr(previous, key)
    for history, metrics in (
        ("annual_eps_history", ("annual_eps_growth_pct",)),
        ("annual_revenue_history", ("annual_revenue_growth_pct",)),
        ("roe_history", ("roe_pct",)),
    ):
        old = (previous.metadata_json or {}).get(history) or []
        new = (write.metadata_json or {}).get(history) or []
        if old and new and str(new[0].get("fiscal_year", "")) < str(old[0].get("fiscal_year", "")):
            for key in metrics:
                values[key] = getattr(previous, key)
    fresh_metadata = values["metadata_json"] or {}
    enrichment = fresh_metadata.get("enrichment") or {}
    if (older_quarter or not enrichment.get("verified_statement_quarter")) and enrichment.get("reason_code") in {
        "provider_error", "provider_rate_limited", "older_report_data", "sec_access_denied", "fmp_plan_restricted", "archive_stale",
    }:
        # The same rule applies to manual refreshes and the report worker.
        values["as_of"] = previous.as_of
    metadata = {**(previous.metadata_json or {}), **fresh_metadata}
    metadata["data_sources"] = {
        **((previous.metadata_json or {}).get("data_sources") or {}),
        **{key: value for key, value in (metadata.get("data_sources") or {}).items() if value},
    }
    for key in ("eps_quarter_history", "annual_eps_history", "revenue_quarter_history",
                "annual_revenue_history", "roe_history"):
        old = (previous.metadata_json or {}).get(key) or []
        new = metadata.get(key) or []
        if key in {"eps_quarter_history", "revenue_quarter_history"}:
            old, discarded = _discard_unmatched_sec_placeholders(old, new, key, fresh_metadata)
            if discarded:
                metadata["history_merge_diagnostics"] = {
                    **(metadata.get("history_merge_diagnostics") or {}),
                    key: {"discarded_unmatched_periods": discarded, "basis": "sec_raw_series"},
                }
        rows = {}
        for item in [*old, *new]:
            label = item.get("fiscal_period") or item.get("fiscal_year")
            if label:
                rows[label] = {**rows.get(label, {}), **{k: v for k, v in item.items() if v is not None}}
                for name, value in item.items():
                    if "growth" in name or name == "flag":
                        rows[label][name] = value
        metadata[key] = [rows[label] for label in sorted(rows, reverse=True)]
    values["metadata_json"] = metadata
    return FundamentalSnapshotWrite(**align(values))


def _discard_unmatched_sec_placeholders(old: list, new: list, key: str, fresh: dict) -> tuple[list, list[str]]:
    """Remove stale gap markers only when a newer complete SEC series disproves them."""
    metric = "eps" if key == "eps_quarter_history" else "revenue"
    raw_key = "DilutedEPS" if metric == "eps" else "TotalRevenue"
    source = (fresh.get("data_sources") or {}).get(metric)
    raw = ((fresh.get("enrichment") or {}).get("raw_series") or {}).get(raw_key) or {}
    if (source not in {"sec_bulk_cache", "sec_companyfacts_live"} or not isinstance(raw, dict) or
            not old or len(new) < 3 or fundamentals_repository._usable_history_count(new) < 3):
        return old, []
    labels = [item.get("fiscal_period") for item in new[:3]]
    if not all(isinstance(label, str) for label in labels) or len(set(labels)) < 3:
        return old, []
    old_latest = old[0].get("fiscal_period") if isinstance(old[0], dict) else None
    if old_latest and labels[0] < old_latest:
        return old, []
    verified_periods: set[str] = set()
    for end in raw:
        try:
            stamp = date.fromisoformat(str(end))
        except ValueError:
            continue
        verified_periods.add(f"{stamp.year} Q{(stamp.month - 1) // 3 + 1}")
    if not verified_periods:
        return old, []
    keep = []
    discarded = []
    for item in old:
        label = item.get("fiscal_period") if isinstance(item, dict) else None
        if (label and labels[2] <= label <= labels[0] and label not in verified_periods and
                item.get("flag") == "missing_prior"):
            discarded.append(label)
        else:
            keep.append(item)
    return keep, discarded


def _to_write(fetched: FetchedFundamentals, enrichment: FundamentalEnrichment) -> FundamentalSnapshotWrite:
    result_fields = _result_fields(fetched, enrichment)
    return FundamentalSnapshotWrite(
        ticker=fetched.ticker,
        as_of=fetched.as_of,
        source=_combined_source(fetched.source, enrichment.source),
        fiscal_period=result_fields["fiscal_period"] or "",
        quarterly_eps_growth_pct=result_fields["quarterly_eps_growth_pct"],
        annual_eps_growth_pct=result_fields["annual_eps_growth_pct"],
        quarterly_revenue_growth_pct=result_fields["quarterly_revenue_growth_pct"],
        annual_revenue_growth_pct=result_fields["annual_revenue_growth_pct"],
        roe_pct=result_fields["roe_pct"],
        profit_margin_pct=result_fields["profit_margin_pct"],
        trailing_eps=result_fields["trailing_eps"],
        quarterly_eps_accelerating=result_fields["quarterly_eps_accelerating"],
        quarterly_revenue_accelerating=result_fields["quarterly_revenue_accelerating"],
        institutional_holders=None,
        institutional_ownership_pct=None,
        next_earnings_date=enrichment.next_earnings_date or fetched.next_earnings_date,
        beta=enrichment.beta if enrichment.beta is not None else fetched.beta,
        metadata_json={
            "provider": enrichment.source or fetched.source,
            "instrument_type": enrichment.metadata.get("instrument_type", "unknown"),
            "listing_date": enrichment.metadata.get("listing_date"),
            "statement_diagnostics": enrichment.metadata.get("statement_diagnostics", {}),
            "primary_cik": enrichment.metadata.get("primary_cik"),
            "predecessor_ciks": enrichment.metadata.get("predecessor_ciks", []),
            "sec_ciks": enrichment.metadata.get("sec_ciks", []),
            "refresh_mode": "worker",
            "enrichment": enrichment.metadata,
            "data_sources": {
                **enrichment.metadata.get("data_sources", {}),
                "beta": enrichment.metadata.get("beta_source"),
                "earnings_date": enrichment.metadata.get("earnings_date_source"),
            },
            "eps_quarter_history": result_fields["eps_quarter_history"],
            "annual_eps_history": result_fields["annual_eps_history"],
            "revenue_quarter_history": result_fields["revenue_quarter_history"],
            "annual_revenue_history": result_fields["annual_revenue_history"],
            "roe_history": result_fields["roe_history"],
        },
    )


def _result_fields(fetched: FetchedFundamentals, enrichment: FundamentalEnrichment) -> dict:
    return {
        "fiscal_period": enrichment.fiscal_period or fetched.fiscal_period,
        "quarterly_eps_growth_pct": enrichment.quarterly_eps_growth_pct
        if enrichment.quarterly_eps_growth_pct is not None
        else fetched.quarterly_eps_growth_pct,
        "annual_eps_growth_pct": enrichment.annual_eps_growth_pct
        if enrichment.annual_eps_growth_pct is not None
        else fetched.annual_eps_growth_pct,
        "quarterly_revenue_growth_pct": enrichment.quarterly_revenue_growth_pct
        if enrichment.quarterly_revenue_growth_pct is not None
        else fetched.quarterly_revenue_growth_pct,
        "annual_revenue_growth_pct": enrichment.annual_revenue_growth_pct
        if enrichment.annual_revenue_growth_pct is not None
        else fetched.annual_revenue_growth_pct,
        "roe_pct": enrichment.roe_pct if enrichment.roe_pct is not None else fetched.roe_pct,
        "profit_margin_pct": enrichment.profit_margin_pct
        if enrichment.profit_margin_pct is not None
        else fetched.profit_margin_pct,
        "trailing_eps": enrichment.trailing_eps if enrichment.trailing_eps is not None else fetched.trailing_eps,
        "quarterly_eps_accelerating": enrichment.quarterly_eps_accelerating,
        "eps_quarter_history": enrichment.eps_quarter_history,
        "annual_eps_history": enrichment.annual_eps_history,
        "quarterly_revenue_accelerating": enrichment.quarterly_revenue_accelerating,
        "revenue_quarter_history": enrichment.revenue_quarter_history,
        "annual_revenue_history": enrichment.annual_revenue_history,
        "roe_history": enrichment.roe_history,
        "institutional_holders": None,
        "institutional_ownership_pct": None,
        "next_earnings_date": (
            enrichment.next_earnings_date.isoformat()
            if enrichment.next_earnings_date
            else fetched.next_earnings_date.isoformat()
            if fetched.next_earnings_date
            else None
        ),
        "beta": enrichment.beta if enrichment.beta is not None else fetched.beta,
    }


def _combined_source(base: str, enrichment_source: str) -> str:
    parts = [part for part in [base, enrichment_source] if part]
    return "+".join(dict.fromkeys(parts)) or base or "worker"
