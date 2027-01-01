from __future__ import annotations

from datetime import date, timedelta

from app.data_sources.earnings_client import (
    fetch_fmp_earnings_calendar,
    fetch_nasdaq_earnings_calendar,
    fetch_yfinance_earnings_calendar,
)
from app.repositories import earnings as earnings_repository
from app.repositories.earnings import EarningsEventWrite


def refresh_earnings_calendar(
    *,
    api_key: str,
    start_date: date | None = None,
    end_date: date | None = None,
    progress=None,
) -> dict:
    today = date.today()
    effective_start = start_date or today - timedelta(days=5)
    effective_end = end_date or today + timedelta(days=120)
    entries = []
    failures = []
    unqueried = []
    source = "nasdaq"
    fallback_reason = ""
    fallback_end = min(effective_end, today + timedelta(days=35))
    try:
        entries = fetch_nasdaq_earnings_calendar(
            start_date=effective_start,
            end_date=fallback_end,progress=progress,failures_out=failures,unqueried_out=unqueried,timeout=10,
        )
    except RuntimeError as exc:
        fallback_reason = str(exc)
    effective_end = fallback_end
    if not entries:
        source = "yfinance"
        try:
            from app.repositories import portfolio as portfolio_repository
            from app.services.workspace import get_workspace_state
            workspace = get_workspace_state()
            tickers = [row.ticker for row in portfolio_repository.list_open_positions()]
            tickers.extend(workspace.watchlist)
            tickers.extend(workspace.recent_tickers)
            entries = fetch_yfinance_earnings_calendar(start_date=effective_start,
                                                       end_date=effective_end, tickers=tickers,progress=progress)
        except Exception as exc:
            fallback_reason = f"{fallback_reason}; Yahoo: {type(exc).__name__}"
    if not entries and api_key.strip():
        source = "fmp"
        try:
            entries = fetch_fmp_earnings_calendar(api_key=api_key, start_date=effective_start,
                                                  end_date=effective_end)
        except RuntimeError as exc:
            fallback_reason = f"{fallback_reason}; {exc}"
    if not entries:
        raise RuntimeError(
            "Earnings-Kalender enthält für das angefragte Fenster keine Termine."
            + (f" {fallback_reason}" if fallback_reason else "")
        )
    writes = [
        EarningsEventWrite(
            ticker=item.ticker,
            event_date=item.event_date,
            fiscal_date_ending=item.fiscal_date_ending,
            time=item.time,
            eps_estimated=item.eps_estimated,
            eps_actual=item.eps_actual,
            revenue_estimated=item.revenue_estimated,
            revenue_actual=item.revenue_actual,
            source=item.source,
            raw_json=item.raw,
        )
        for item in entries
    ]
    if progress:
        progress(92,"Verifizierte Termine speichern")
    written = earnings_repository.replace_earnings_window(
        writes,
        start_date=effective_start,
        end_date=effective_end,
        replace_sources=(source,),
        observed_only=True,
    )
    # Yahoo only returns the next event per symbol. A failed historical
    # calendar day therefore still needs a date-based provider.
    supplemental = 0
    historic = [date.fromisoformat(d) for d in failures + unqueried if d < today.isoformat()]
    if historic and api_key.strip() and source != "fmp":
        try:
            extra = fetch_fmp_earnings_calendar(api_key=api_key, start_date=min(historic),
                                                end_date=max(historic), timeout=10)
            recovered = {(item.ticker, item.event_date): item for item in extra
                         if item.event_date in historic and item.source == "fmp"}
            if recovered:
                supplemental = earnings_repository.upsert_earnings_events([
                    EarningsEventWrite(ticker=item.ticker, event_date=item.event_date,
                        fiscal_date_ending=item.fiscal_date_ending, time=item.time,
                        eps_estimated=item.eps_estimated, eps_actual=item.eps_actual,
                        revenue_estimated=item.revenue_estimated, revenue_actual=item.revenue_actual,
                        source=item.source, raw_json=item.raw)
                    for item in recovered.values()
                ])
        except RuntimeError as exc:
            fallback_reason += f" Ergänzende historische Termine nicht verfügbar ({type(exc).__name__})."
    result = {
        "ok": True,
        "job_type": "refresh_earnings_calendar",
        "source": source,
        "from": effective_start.isoformat(),
        "to": effective_end.isoformat(),
        "partial": bool(failures or unqueried or source=="yfinance"),
        "unqueried_dates": unqueried,
        "historical_fmp_records": supplemental,
        "failed_dates":failures,
        "records_seen": len(entries) + supplemental,
        "records_written": written + supplemental,
    }
    if fallback_reason:
        result["fallback_reason"] = fallback_reason
    return result


def earnings_priority_tickers(*, today: date | None = None) -> list[str]:
    current = today or date.today()
    try:
        return earnings_repository.priority_tickers_for_fundamentals(
            start_date=current - timedelta(days=3),
            end_date=current + timedelta(days=1),
            limit=2000,
        )
    except earnings_repository.EarningsRepositoryUnavailable:
        return []
