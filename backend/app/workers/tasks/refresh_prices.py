from __future__ import annotations

from app.services.portfolio_curve_prices import refresh_portfolio_curve_prices

from datetime import UTC, datetime, timedelta
from typing import Literal

from app.domain.market.constants import MARKET_CORE_PRICE_TICKERS, MARKET_INDEX_FALLBACK_TICKERS, MARKET_TREND_BENCHMARK, SECTOR_ETF_TICKERS
from app.domain.market.volatility import VOLATILITY_TICKERS
from app.repositories import jobs as job_repository
from app.repositories.prices import list_inconsistent_yahoo_symbols, list_suspect_price_bases, save_instrument_metadata
from app.repositories.universes import ResolvedUniverseSymbolRow, list_universe_tickers
from app.services.market_calendar import completed_us_market_session, expected_us_market_session
from app.services.prices import PriceRange, PriceRefreshSymbol, _wake_price_dependents, refresh_price_cache_for_symbols
from app.services.universes import resolve_universe_price_symbols
from app.workers.celery_app import celery_app
from app.workers.data_jobs import paused_data_job
from app.workers.tasks.common import JobCancelled, raise_if_cancelled


PriceRefreshPreset = Literal["all", "market_core", "volatility", "sector"]
DEFAULT_PRICE_REFRESH_TICKERS = list(
    dict.fromkeys([*MARKET_CORE_PRICE_TICKERS, *VOLATILITY_TICKERS, *SECTOR_ETF_TICKERS])
)
PRICE_REFRESH_PRESETS: dict[PriceRefreshPreset, list[str]] = {
    "all": DEFAULT_PRICE_REFRESH_TICKERS,
    "market_core": MARKET_CORE_PRICE_TICKERS,
    "volatility": VOLATILITY_TICKERS,
    "sector": SECTOR_ETF_TICKERS,
}


@celery_app.task(bind=True, name="refresh_prices")
def refresh_prices(self, job_id: str | None = None, payload: dict | None = None) -> dict:
    if skipped := paused_data_job(job_id, payload or {}):
        return skipped
    payload = payload or {}
    job = job_repository.get_job(job_id) if job_id else None
    if job is None:
        job = job_repository.create_job("refresh_prices", payload, requested_by=str(payload.get("source") or "scheduler"))

    preset = _normalize_preset(payload.get("preset") or payload.get("universe") or "all")
    explicit_tickers = payload.get("tickers")
    limit = _normalize_limit(payload.get("limit_universe") or payload.get("limit") or 50)
    if payload.get("repair_price_basis") is True:
        return _repair_price_bases(job.job_id, limit=min(limit, 100))
    repair_inconsistent = payload.get("repair_inconsistent_yahoo") is True
    if repair_inconsistent:
        try:
            candidates = list_inconsistent_yahoo_symbols(
                through=expected_us_market_session().date, limit=min(limit, 100),
            )
        except Exception as exc:
            job_repository.mark_failed(job.job_id, error_message=f"Kursprüfung konnte nicht gestartet werden: {exc}")
            raise
        symbols = [
            ResolvedUniverseSymbolRow(ticker, yahoo, "repair", "ohlc_validation")
            for ticker, yahoo in candidates
        ]
        if not symbols:
            result = {"ok": True, "skipped": True, "ticker_count": 0}
            job_repository.mark_done(job.job_id, result=result, message="Keine widersprüchlichen Yahoo-Tageskerzen zur Nachprüfung gefunden.")
            return result
    else:
        symbols = resolve_universe_price_symbols(
            explicit_tickers=explicit_tickers,
            universe_key=payload.get("universe"),
            fallback=PRICE_REFRESH_PRESETS[preset],
            limit=limit,
        )
    if not repair_inconsistent and _should_include_market_helpers(payload, preset=preset, explicit_tickers=explicit_tickers):
        symbols = _merge_market_helper_symbols(symbols)
    tickers = [symbol.source_ticker for symbol in symbols]
    range_key = _normalize_range(payload.get("range") or "1y")
    incremental = _normalize_bool(payload.get("incremental"), default=False)
    provider_timeout_seconds = _normalize_seconds(
        payload.get("price_provider_timeout_seconds") or payload.get("provider_timeout_seconds"),
        default=15,
        min_value=3,
        max_value=120,
    )
    batch_size = _normalize_batch_size(payload.get("price_batch_size") or payload.get("batch_size") or 50)
    overlap_days = _normalize_overlap_days(payload.get("price_overlap_days") or payload.get("overlap_days") or 1)
    fail_fast = bool(payload.get("fail_fast") or False)
    result: dict = {
        "ok": False,
        "job_type": "refresh_prices",
        "range": range_key,
        "incremental": incremental,
        "preset": preset,
        "tickers": tickers,
        "ticker_count": len(tickers),
        "resolved_symbols": [
            {
                "source_ticker": symbol.source_ticker,
                "yahoo_symbol": symbol.yahoo_symbol,
                "status": symbol.status,
                "source": symbol.source,
            }
            for symbol in symbols
        ],
        "success_count": 0,
        "failure_count": 0,
        "failed_tickers": [],
        "records_seen": 0,
        "records_written": 0,
        "provider_timeout_seconds": provider_timeout_seconds,
        "batch_size": batch_size,
        "overlap_days": overlap_days,
        "batch_count": 0,
        "items": [],
    }

    job_repository.mark_running(job.job_id, step="Price-Cache-Refresh startet")
    try:
        if not repair_inconsistent and _should_include_market_helpers(payload, preset=preset, explicit_tickers=explicit_tickers):
            result["portfolio_curve_prices"] = refresh_portfolio_curve_prices()
        total = max(1, len(symbols))
        for offset in range(0, len(symbols), batch_size):
            raise_if_cancelled(job.job_id)
            batch = symbols[offset : offset + batch_size]
            batch_end = offset + len(batch)
            progress = min(90, 10 + int(batch_end / total * 80))
            job_repository.update_progress(
                job.job_id,
                progress=progress,
                step=f"Price Batch {offset + 1}-{batch_end}/{total}",
                message=f"{len(batch)} Yahoo-Symbol(e) werden gesammelt geladen.",
                result=result,
            )
            try:
                batch_items = refresh_price_cache_for_symbols(
                    [
                        PriceRefreshSymbol(ticker=symbol.source_ticker, yahoo_symbol=symbol.yahoo_symbol)
                        for symbol in batch
                    ],
                    range_key=range_key,
                    incremental=incremental,
                    timeout=provider_timeout_seconds,
                    batch_size=batch_size,
                    overlap_days=overlap_days,
                )
            except Exception as exc:
                batch_items = [
                    {
                        "ticker": symbol.source_ticker,
                        "yahoo_symbol": symbol.yahoo_symbol,
                        "ok": False,
                        "records_seen": 0,
                        "records_written": 0,
                        "error_message": f"{type(exc).__name__}: {exc}",
                        "source": "yfinance",
                    }
                    for symbol in batch
                ]
            result["batch_count"] += 1
            for item in batch_items:
                if item.get("ok") is False:
                    result["failure_count"] += 1
                    result["failed_tickers"].append(str(item.get("ticker") or ""))
                    result["items"].append(item)
                    if fail_fast:
                        raise RuntimeError(str(item.get("error_message") or "Price batch failed"))
                    continue

                item["ok"] = True
                result["items"].append(item)
                result["success_count"] += 1
                result["records_seen"] += int(item.get("records_seen") or 0)
                result["records_written"] += int(item.get("records_written") or 0)
                result["cache_only_count"] = int(result.get("cache_only_count", 0)) + int(bool(item.get("cache_only")))

            if any(item.get("provider_rate_limited") for item in batch_items):
                result["provider_rate_limited"] = True
                result["skipped_count"] = len(symbols) - offset - len(batch_items)
                break


            if result["failure_count"] and fail_fast:
                raise RuntimeError("Price-Cache-Batch fehlgeschlagen.")

        result["ok"] = result["failure_count"] == 0 and result["success_count"] > 0
        result["partial"] = result["success_count"] > 0 and result["failure_count"] > 0
        if not result.get("portfolio_curve_prices", {}).get("ok", True):
            result["partial"] = True
        if result["success_count"] == 0:
            job_repository.mark_failed(
                job.job_id,
                error_message=(
                    "Yahoo begrenzt den Kursabruf. Gespeicherte Kurse bleiben verfügbar."
                    if result.get("provider_rate_limited") else "Kein Ticker konnte aktualisiert werden."
                ),
                result=result,
            )
            return result

        message = "Price-Cache aktualisiert."
        if result["partial"]:
            message = (f"Price-Cache teilweise aktualisiert; {result['failure_count']} Ticker fehlgeschlagen."
                if result["failure_count"] else "Marktkurse aktualisiert; Depotkurse oder Quellenarchiv unvollständig. Details prüfen.")
        if result.get("provider_rate_limited"):
            message = f"Yahoo begrenzt den Kursabruf. {result['skipped_count']} weitere Symbole wurden zurückgestellt."
        cache_only = result.get("cache_only_count", 0)
        if cache_only:
            message += f" Für {cache_only} Symbole wurden vorhandene Kurse angezeigt."
        job_repository.mark_done(job.job_id, result=result, message=message)
        return result
    except JobCancelled:
        job_repository.mark_cancelled(job.job_id)
        return {**result, "cancelled": True}
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        job_repository.mark_failed(job.job_id, error_message=error, result=result)
        raise


def _repair_price_bases(job_id: str, *, limit: int) -> dict:
    from app.services.chart_price_repair import repair_chart_history
    from app.services.relative_strength import DEFAULT_RS_LOOKBACK_DAYS, refresh_relative_strength_ratings

    job_repository.mark_running(job_id, step="Kursbasis nach Splits prüfen")
    result: dict = {"ok": False, "checked_count": 0, "repaired_count": 0, "items": []}
    try:
        through = completed_us_market_session().date
        candidates = list_suspect_price_bases(through=through, limit=limit)
        changed = []
        for ticker, symbol in candidates:
            raise_if_cancelled(job_id)
            job_repository.update_progress(
                job_id, progress=5 + 75 * result["checked_count"] // len(candidates),
                step="Kursbasis prüfen", message=f"{ticker}: vollständige Kurshistorie prüfen.", result=result,
            )
            repair = repair_chart_history(ticker, symbol, start_date=through - timedelta(days=DEFAULT_RS_LOOKBACK_DAYS), end_date=through)
            result["items"].append(repair)
            result["checked_count"] += 1
            if repair["reason_code"] == "rate_limited":
                result["provider_rate_limited"] = True
                break
            save_instrument_metadata(ticker, {"price_basis_checked_at": datetime.now(UTC).isoformat()})
            if repair["records_written"]:
                changed.append({"ticker": ticker, "price_revision_changed": True})
        _wake_price_dependents(changed)
        result["repaired_count"] = len(changed)
        if changed:
            raise_if_cancelled(job_id)
            job_repository.update_progress(job_id, progress=85, step="Eigenes RS-Rating neu berechnen")
            result["relative_strength"] = refresh_relative_strength_ratings(tickers=list_universe_tickers(limit=None))
        result["partial"] = result["checked_count"] != result["repaired_count"]
        result["ok"] = not result.get("provider_rate_limited") and result.get("relative_strength", {}).get("ok", True)
        job_repository.mark_done(job_id, result=result, message=(
            f"{result['checked_count']} Kursreihen geprüft, {len(changed)} vollständig neu gespeichert."
        ))
        return result
    except JobCancelled:
        job_repository.mark_cancelled(job_id)
        return {**result, "cancelled": True}
    except Exception as exc:
        job_repository.mark_failed(job_id, error_message=f"{type(exc).__name__}: {exc}", result=result)
        raise


def _normalize_tickers(value: object) -> list[str]:
    if isinstance(value, str):
        raw = value.replace(";", ",").split(",")
    elif isinstance(value, list):
        raw = [str(item) for item in value]
    else:
        raw = []
    tickers = [item.strip().upper() for item in raw if item and item.strip()]
    return list(dict.fromkeys(tickers))[:50]


def _normalize_range(value: object) -> PriceRange:
    clean = str(value).strip()
    if clean in {"1m", "3m", "6m", "1y", "2y", "5y"}:
        return clean  # type: ignore[return-value]
    return "1y"


def _normalize_preset(value: object) -> PriceRefreshPreset:
    clean = str(value).strip().lower()
    if clean in PRICE_REFRESH_PRESETS:
        return clean  # type: ignore[return-value]
    return "all"


def _normalize_limit(value: object) -> int:
    try:
        return max(1, min(10_000, int(value)))
    except (TypeError, ValueError):
        return 50


def _normalize_bool(value: object, *, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _normalize_seconds(value: object, *, default: int, min_value: int, max_value: int) -> int:
    try:
        return max(min_value, min(max_value, int(value)))
    except (TypeError, ValueError):
        return default


def _normalize_batch_size(value: object) -> int:
    try:
        return max(1, min(250, int(value)))
    except (TypeError, ValueError):
        return 50


def _normalize_overlap_days(value: object) -> int:
    try:
        return max(0, min(30, int(value)))
    except (TypeError, ValueError):
        return 1


def _should_include_market_helpers(payload: dict, *, preset: PriceRefreshPreset, explicit_tickers: object) -> bool:
    if payload.get("include_market_helpers") is False:
        return False
    if payload.get("include_market_helpers"):
        return True
    return not explicit_tickers and preset in {"all", "market_core"}


def _merge_market_helper_symbols(symbols: list) -> list:
    by_ticker = {str(symbol.source_ticker).upper(): symbol for symbol in symbols if str(symbol.source_ticker).strip()}
    helper_tickers = [
        *MARKET_CORE_PRICE_TICKERS,
        "EURUSD=X", "GBPUSD=X", "CHFUSD=X", "CADUSD=X", "JPYUSD=X",
        MARKET_TREND_BENCHMARK,
        *MARKET_INDEX_FALLBACK_TICKERS.get(MARKET_TREND_BENCHMARK, []),
    ]
    for ticker in helper_tickers:
        clean = ticker.strip().upper()
        if clean and clean not in by_ticker:
            by_ticker[clean] = _SimplePriceSymbol(source_ticker=clean, yahoo_symbol=clean)
    return list(by_ticker.values())


class _SimplePriceSymbol:
    def __init__(self, *, source_ticker: str, yahoo_symbol: str) -> None:
        self.source_ticker = source_ticker
        self.yahoo_symbol = yahoo_symbol
        self.status = "market_helper"
        self.source = "preset"
