"""A fast research shortlist from persisted assessments, not a second stock engine.

Dynamics has a neutral midpoint of 50. Its six weighted components are score
delta (25%), technical delta (15%), configured RS delta (20%), SPY-relative
1/5-session returns (15%), price-confirmed volume (10%), and newly gained or
lost assessment/chart signals (15%). Missing comparisons stay neutral rather
than manufacturing yesterday's values. Quality retains 65% by default.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from math import isfinite

from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert

from app.core_config import get_settings
from app.db.models import DailyStockOpportunity, Instrument, PriceBar
from app.db.session import SessionLocal
from app.repositories import stock_assessments, portfolio
from app.services.workspace import get_workspace_state
from app.services.market_calendar import (
    ExpectedMarketSession,
    completed_us_market_session,
    daily_bar_is_final,
    expected_us_market_session,
    previous_us_market_session_date,
    price_is_current,
)


COMPONENT_WEIGHTS = {
    "overall": 0.25, "technical": 0.15, "rs": 0.20,
    "relative": 0.15, "volume": 0.10, "signals": 0.15,
}


def _clamp(value: float) -> float:
    return max(0.0, min(100.0, value))


def _number(value) -> float | None:
    try:
        number = float(value) if value is not None else None
        return number if number is not None and isfinite(number) else None
    except (TypeError, ValueError):
        return None


def _signals(item: dict) -> list[str]:
    checks = item.get("checks") or []
    passed = [str(check["label"]) for check in checks if isinstance(check, dict)
              and check.get("passed") and check.get("category") in {"technical", "trend"}]
    # Assessment v2 also displays RS/MA checks as chart annotations. They
    # must not earn a second bonus for the same change.
    if item.get("signals") is not None:
        labels = [signal["label"] for signal in item["signals"]
                  if signal["category"] == "positive" and signal.get("score_relevant", True)]
    else:
        labels = item.get("positive_signals") or []
    return sorted(set(passed) | {f"Chart: {label}" for label in labels if label not in passed})


def _comparison_dates(day: date) -> tuple[date, date]:
    prior = fifth = previous_us_market_session_date(day)
    for _ in range(4):
        fifth = previous_us_market_session_date(fifth)
    return prior, fifth


def _comparison_closes(bars: list[tuple], day: date, prior: date, fifth: date,
                       completed: ExpectedMarketSession, require_fresh_price: bool) -> dict[date, float]:
    """Only the exact session endpoints count, even when both series have gaps."""
    prices = {}
    for bar_day, value, fetched_at in bars:
        if bar_day not in (day, prior, fifth):
            continue
        close = _number(value)
        if close is None or close <= 0:
            continue
        if bar_day == day:
            if require_fresh_price and not price_is_current(day, fetched_at):
                continue
        elif not daily_bar_is_final(bar_day, fetched_at, completed=completed):
            continue
        prices[bar_day] = close
    return prices


def _relative_returns(stock: dict[date, float], spy: dict[date, float],
                      day: date, prior: date, fifth: date) -> tuple[float | None, float | None, float | None]:
    def relative(start: date) -> float | None:
        if start not in stock or day not in stock or start not in spy or day not in spy:
            return None
        return (stock[day] / stock[start] - spy[day] / spy[start]) * 100

    # A missing benchmark only affects relative performance.
    stock_day = (stock[day] / stock[prior] - 1) * 100 if day in stock and prior in stock else None
    return relative(prior), relative(fifth), stock_day


def calculate_daily_rows(
    items: list[dict], previous: dict[str, dict], bars: dict[str, list[tuple]],
    *, day: date, quality_weight: float = 0.65, min_quality: int = 70,
    min_rs: int = 80, min_fundamental: float = 50, min_trend: float = 50,
    min_price: float = 15, min_dollar_volume_mio: float = 30,
    require_fresh_price: bool = True,
) -> list[dict]:
    """Pure ranking core. Bars are only recent cached (day, close, fetched_at)."""
    if not 0 <= quality_weight <= 1:
        raise ValueError("quality_weight must be between 0 and 1")
    rows = []
    prior, fifth = _comparison_dates(day)
    completed = completed_us_market_session()
    spy = _comparison_closes(bars.get("SPY", []), day, prior, fifth, completed, require_fresh_price)
    for item in items:
        if item.get("as_of") != day.isoformat():
            continue
        ticker = str(item["ticker"])
        old = previous.get(ticker)
        if old and (item.get("calculation") or old.get("calculation")) and (item.get("calculation") or {}).get("configuration_hash") != (old.get("calculation") or {}).get("configuration_hash"):
            old = None  # A weight/rule change is not a market-driven score improvement.
        now_signals = _signals(item)
        score = _number(item.get("overall_score"))
        technical = _number(item.get("technical_score"))
        rs = _number(item.get("rs_rating"))
        close = _number(item.get("last_close"))
        liquidity = _number(item.get("dollar_volume_mio"))
        latest = bars.get(ticker, [])
        current_bar = next((bar for bar in reversed(latest) if bar[0] == day), None)
        prices = _comparison_closes(latest, day, prior, fifth, completed, require_fresh_price)
        fresh = day in prices
        # Respect explicit freshness diagnostics for required inputs. Older
        # snapshots may not carry these diagnostics. 13F is optional.
        quality = item.get("data_quality") or {}
        inputs_current = all(quality.get(key, {}).get("status", "fresh") == "fresh"
                             for key in ("rs", "rs_line", "fundamentals"))
        available = (fresh and inputs_current and (item.get("overall_status") or "available") == "available"
                     and score is not None and technical is not None)
        qualified = (available
                     and score >= min_quality and rs is not None and rs >= min_rs
                     and (_number(item.get("fundamental_score")) or 0) >= min_fundamental
                     and (_number(item.get("moving_average_score")) or 0) >= min_trend
                     and close is not None and close >= min_price
                     and liquidity is not None and liquidity >= min_dollar_volume_mio
                     and item.get("fundamentals_available") is True
                     and item.get("rs_line_available") is True)
        # Ranking, explanations and home history must use the same evidence.
        comparable = bool(available and daily_bar_is_final(day, current_bar[2], completed=completed))
        if not comparable or not old or not old.get("comparison_available", True):
            old = None
        old_score = _number(old.get("overall_score")) if old else None
        old_technical = _number(old.get("technical_score")) if old else None
        old_rs = _number(old.get("rs_rating")) if old else None
        overall_delta = score - old_score if old_score is not None else None
        technical_delta = technical - old_technical if technical is not None and old_technical is not None else None
        rs_delta = rs - old_rs if rs is not None and old_rs is not None else None
        old_signals = old.get("signals_json") if old else None
        new_signals = sorted(set(now_signals) - set(old_signals)) if old_signals is not None else []
        lost_signals = sorted(set(old_signals) - set(now_signals)) if old_signals is not None else []
        details = {}
        dynamics = opportunity = None
        if qualified:
            rel_1d, rel_5d, stock_day = _relative_returns(prices, spy, day, prior, fifth)
            ratio = _number(item.get("volume_ratio_50d"))
            relative_component = 50 + (rel_1d or 0) * 5 + (rel_5d or 0) * 3
            volume_component = 50
            if ratio is not None and ratio > 0 and stock_day:
                volume_component += max(-2, min(3, ratio - 1)) * (20 if stock_day > 0 else -20)
            components = {
                "overall": _clamp(50 + (overall_delta or 0) * 8),
                "technical": _clamp(50 + (technical_delta or 0) * 5),
                "rs": _clamp(50 + (rs_delta or 0) * 6),
                "relative": _clamp(relative_component),
                "volume": _clamp(volume_component),
                "signals": _clamp(50 + 12 * len(new_signals) - 12 * len(lost_signals)),
            }
            dynamics = round(sum(components[key] * weight for key, weight in COMPONENT_WEIGHTS.items()), 1)
            opportunity = round(score * quality_weight + dynamics * (1 - quality_weight), 1)
            changes = []
            if overall_delta and overall_delta > 0:
                changes.append(f"Gesamtscore {overall_delta:+.0f}")
            if technical_delta and technical_delta > 0:
                changes.append(f"Technischer Score {technical_delta:+.1f}")
            if rs_delta and rs_delta > 0:
                changes.append(f"RS {old_rs:.0f} → {rs:.0f}")
            changes.extend(f"Neu: {signal}" for signal in new_signals[:3])
            if rel_5d is not None and rel_5d > 0:
                changes.append(f"5T vs. SPY {rel_5d:+.1f} %")
            reasons = changes[:5]
            factual_reasons = [
                f"RS-Rating {rs:.0f}",
                f"Trend-Score {float(item['moving_average_score']):.0f}",
                f"Fundamental-Score {float(item['fundamental_score']):.0f}",
                f"Gesamtscore {score:.0f}",
            ]
            if ratio is not None and ratio >= 1.2 and stock_day is not None and stock_day > 0:
                factual_reasons.insert(0, f"Volumen {ratio:.1f}× 50T bei positivem Kurstag")
            for reason in factual_reasons:
                if len(reasons) >= 3:
                    break
                reasons.append(reason)
            warnings = []
            earnings = item.get("next_earnings_date")
            if earnings:
                try:
                    days_to_earnings = (date.fromisoformat(earnings) - day).days
                    if 0 <= days_to_earnings <= 7:
                        warnings.append(f"Earnings in {days_to_earnings} Kalendertagen")
                except ValueError:
                    pass
            if item.get("top_warning"):
                warnings.append(str(item["top_warning"]))
            if rs_delta is not None and rs_delta <= -5:
                warnings.append(f"RS-Rating {rs_delta:+.0f} seit dem letzten Snapshot")
            if lost_signals:
                warnings.append(f"Signal verloren: {lost_signals[0]}")
            if not comparable:
                warnings.append("Vorläufiger Kursstand, Tagesvergleich erst nach Börsenschluss")
            elif old_score is None:
                warnings.append("Keine verlässliche Score-Vergleichsbasis vom Vortag")
            details = {
                "name": item.get("name") or ticker, "last_close": close,
                "relative_performance_1d": round(rel_1d, 2) if rel_1d is not None else None,
                "relative_performance_5d": round(rel_5d, 2) if rel_5d is not None else None,
                "volume_ratio": ratio, "dollar_volume_mio": liquidity,
                "positive_changes": changes[:5], "reasons": reasons[:5], "warnings": warnings[:4],
                "components": {key: round(value, 1) for key, value in components.items()},
                "previous_rank": old.get("rank") if old else None,
            }
        details.update({
            "history_version": 3, "name": item.get("name") or ticker,
            "comparison_available": comparable,
            "previous_overall_score": old_score, "previous_rs_rating": old_rs,
            "overall_score_delta": overall_delta, "technical_score_delta": technical_delta,
            "rs_rating_delta": rs_delta,
            "new_signals": new_signals, "lost_signals": lost_signals,
            "candidate_qualified": qualified,
            "previous_candidate_qualified": old.get("candidate_qualified") if old else None,
        })
        details["calculation"] = item.get("calculation", {})
        details["assessment_evidence"] = {"checks": item.get("checks", []),
            "components": (item.get("overall_v2") or {}).get("components", {}),
            "available_weight": (item.get("overall_v2") or {}).get("available_weight")}
        rows.append({
            "as_of": day, "ticker": ticker, "overall_score": int(score or 0),
            "technical_score": technical or 0, "fundamental_score": _number(item.get("fundamental_score")) or 0,
            "moving_average_score": _number(item.get("moving_average_score")) or 0,
            "chart_behavior_score": int(_number(item.get("chart_behavior_score")) or 0),
            "rs_rating": int(rs) if rs is not None else None, "signals_json": now_signals,
            "daily_dynamics_score": dynamics, "daily_opportunity_score": opportunity,
            "rank": None, "details_json": details,
        })
    ranked = sorted((row for row in rows if row["daily_opportunity_score"] is not None),
                    key=lambda row: (-row["daily_opportunity_score"], -row["overall_score"], row["ticker"]))
    for rank, row in enumerate(ranked, 1):
        row["rank"] = rank
    return rows


class AssessmentChanged(RuntimeError):
    """The next scheduled pass can use the more recent assessment revision."""


def refresh_top_daily(writes=None, *, job_id="") -> dict:
    try:
        return _publish_daily(writes, job_id=job_id)
    except AssessmentChanged:
        if writes is not None:
            raise
        # The first transaction has exited. Read all inputs again, exactly once.
        return _publish_daily(job_id=job_id)


def _publish_daily(writes=None, *, job_id="") -> dict:
    """Persist research candidates and all tracked stocks in the same daily history."""
    day = expected_us_market_session().date
    revision = stock_assessments.latest_generated_at()
    settings = get_settings()
    tracked = set(get_workspace_state().watchlist) | {row.ticker for row in portfolio.list_open_positions()}
    source = writes if writes is not None else stock_assessments.daily_inputs(
        day, tracked, max(0, settings.daily_min_quality - 20)
    )
    # Partial screening writes must not erase already assessed tracked stocks.
    by_ticker = {row.ticker: row for row in source}
    missing_tracked = sorted(tracked - set(by_ticker))
    if writes is not None and missing_tracked:
        for row in stock_assessments.list_all_snapshots(missing_tracked):
            by_ticker.setdefault(row.ticker, row)
    items = [row.item_json for row in by_ticker.values() if row.as_of == day
             and (row.ticker in tracked or ((row.item_json.get("overall_status") or "available") == "available"
                  and row.overall_score >= max(0, settings.daily_min_quality - 20)))]
    # Also verify closing prices for retained scores below the cut-off.
    # Otherwise a stock crossing the threshold has no valid prior session.
    candidate_tickers = [item["ticker"] for item in items]
    with SessionLocal() as db:
        prior_day, fifth_day = _comparison_dates(day)
        previous = {}
        if prior_day:
            previous = {row.ticker: {
                "overall_score": row.overall_score, "technical_score": row.technical_score,
                "rs_rating": row.rs_rating, "rank": row.rank, "signals_json": row.signals_json,
                "comparison_available": (row.details_json or {}).get("comparison_available", bool(row.details_json)),
                "candidate_qualified": (row.details_json or {}).get("candidate_qualified"),
                "calculation": (row.details_json or {}).get("calculation"),
            } for row in db.scalars(select(DailyStockOpportunity).where(DailyStockOpportunity.as_of == prior_day))}
        bars: dict[str, list[tuple]] = defaultdict(list)
        if candidate_tickers:
            # Only three session endpoints per retained stock, never full OHLC histories.
            price_rows = db.execute(select(Instrument.ticker, PriceBar.date, PriceBar.close, PriceBar.fetched_at)
                                    .join(PriceBar, PriceBar.instrument_id == Instrument.id)
                                    .where(Instrument.ticker.in_(candidate_tickers + ["SPY"]),
                                           PriceBar.date.in_((day, prior_day, fifth_day)),
                                           PriceBar.close.is_not(None))
                                    .order_by(Instrument.ticker, PriceBar.date, PriceBar.fetched_at)).all()
            by_date: dict[str, dict[date, tuple]] = defaultdict(dict)
            for ticker, bar_day, close, fetched_at in price_rows:
                by_date[ticker][bar_day] = (bar_day, close, fetched_at)
            bars = {ticker: sorted(days.values()) for ticker, days in by_date.items()}
        rows = calculate_daily_rows(
            items, previous, bars, day=day, quality_weight=settings.daily_quality_weight,
            min_quality=settings.daily_min_quality, min_rs=settings.daily_min_rs,
            min_fundamental=settings.daily_min_fundamental, min_trend=settings.daily_min_trend,
            min_price=settings.daily_min_price, min_dollar_volume_mio=settings.daily_min_dollar_volume_mio,
        )
        # Transactional same-day replacement prevents removed/stale tickers from
        # retaining yesterday's rank, while preserving all earlier sessions.
        from sqlalchemy import text
        from app.db.models import StockAssessmentSnapshot
        db.execute(text("SELECT pg_advisory_xact_lock(7748126)"))
        if job_id:
            from app.db.models import Job
            state = db.scalar(select(Job.status).where(Job.job_id == job_id).with_for_update())
            if state != "running":
                raise RuntimeError("Veröffentlichung der Tagesliste abgebrochen.")
        if revision != db.scalar(select(func.max(StockAssessmentSnapshot.generated_at))):
            raise AssessmentChanged("Bewertungen während der Berechnung geändert.")
        if not rows:
            raise RuntimeError("Keine passenden Bewertungen für den laufenden Handelstag.")
        for row in rows:
            row["details_json"]["assessment_revision"] = revision.isoformat() if revision else None
        from app.members.context import writable
        target = writable(DailyStockOpportunity)
        db.execute(delete(target).where(target.c.as_of == day))
        for offset in range(0, len(rows), 500):
            batch = rows[offset:offset + 500]
            db.execute(insert(target).values(batch))
        db.commit()
    return {"as_of": day.isoformat(), "assessed_count": len(rows),
            "qualified_count": sum(row["rank"] is not None for row in rows),
            "previous_as_of": prior_day.isoformat() if prior_day else None}


def closing_inputs_missing(session, day, *, ranked, has_comparison):
    return day == session.date and session.phase == "closed" and not ranked and not has_comparison


def get_top_daily() -> dict:
    """Read only three indexed history rows; never start a background job on GET."""
    session = expected_us_market_session()
    expected = session.date
    from app.services.assessment_version import calculation_identity
    from app.services.stocks import _assessment_score_weights
    identity = calculation_identity(_assessment_score_weights())
    with SessionLocal() as db:
        day = db.scalar(select(func.max(DailyStockOpportunity.as_of)))
        if day is None:
            return {"as_of": None, "generated_at": None, "status": "not_ready", "rows": []}
        rows = db.scalars(select(DailyStockOpportunity)
                          .where(DailyStockOpportunity.as_of == day, DailyStockOpportunity.rank <= 3)
                          .order_by(DailyStockOpportunity.rank)).all()
        record = rows[0] if rows else db.scalar(select(DailyStockOpportunity).where(DailyStockOpportunity.as_of == day).limit(1))
        revision = stock_assessments.latest_generated_at()
        aligned = bool(record and revision and record.details_json.get("assessment_revision") == revision.isoformat())
        # A partial after-close pass can contain no final comparisons at all.
        # Distinguish that state from an evaluated market with zero qualifying stocks.
        if not rows and record and day == expected and session.phase == "closed":
            valid = db.scalar(select(DailyStockOpportunity.ticker).where(
                DailyStockOpportunity.as_of == day,
                DailyStockOpportunity.details_json["comparison_available"].as_boolean().is_(True)
            ).limit(1))
            if closing_inputs_missing(session,day,ranked=False,has_comparison=bool(valid)):
                return {"as_of":day.isoformat(), "generated_at":record.generated_at,
                        "status":"not_ready", "rows":[], "awaiting_closes":True, "revision_aligned":aligned}
        return {"as_of": day.isoformat(), "generated_at": record.generated_at if record else None,
                "status": "current" if aligned and day == expected and all((row.details_json.get("calculation") or {}).get("configuration_hash") == identity["configuration_hash"] for row in (rows or [record])) else "stale", "rows": [
                    {"rank": row.rank, "ticker": row.ticker,
                     "daily_opportunity_score": row.daily_opportunity_score,
                     "quality_score": row.overall_score,
                     "daily_dynamics_score": row.daily_dynamics_score,
                     "overall_score": row.overall_score, "technical_score": row.technical_score,
                     "fundamental_score": row.fundamental_score,
                     "moving_average_score": row.moving_average_score,
                     "chart_behavior_score": row.chart_behavior_score,
                     "rs_rating": row.rs_rating, **row.details_json}
                    for row in rows]}


HOME_CHANGE_THRESHOLD = 5


def _relevant_home_change(row, old) -> dict | None:
    """Compare actual consecutive session rows, including pre-v2 saved history."""
    current = row.details_json or {}
    previous = old.details_json or {} if old else {}
    if old is None or not current.get("comparison_available", bool(current)) or not previous.get("comparison_available", bool(previous)):
        return None
    if (current.get("calculation") or previous.get("calculation")) and (current.get("calculation") or {}).get("configuration_hash") != (previous.get("calculation") or {}).get("configuration_hash"):
        return None
    details = []
    relevant_deltas = []
    for field, label, threshold in (("overall_score", "Score", 75), ("rs_rating", "RS", 80)):
        before, after = getattr(old, field), getattr(row, field)
        if before is not None and after is not None and (abs(after - before) >= HOME_CHANGE_THRESHOLD or (before < threshold) != (after < threshold)):
            details.append(f"{label} {before:g} → {after:g}")
            relevant_deltas.append(after - before)
    gained = sorted(set(row.signals_json or []) - set(old.signals_json or []))
    lost = sorted(set(old.signals_json or []) - set(row.signals_json or []))
    details.extend(f"Neu: {signal}" for signal in gained)
    details.extend(f"Entfallen: {signal}" for signal in lost)
    new_candidate = current.get("candidate_qualified") is True and previous.get("candidate_qualified") is False
    lost_candidate = current.get("candidate_qualified") is False and previous.get("candidate_qualified") is True
    if new_candidate:
        details.insert(0, "Tagesauswahl-Kriterien erstmals erfüllt")
    if lost_candidate:
        details.insert(0, "Tagesauswahl-Kriterien nicht mehr erfüllt")
    if not details:
        return None
    negative = lost_candidate or bool(lost) or any(delta < 0 for delta in relevant_deltas)
    positive = new_candidate or bool(gained) or any(delta > 0 for delta in relevant_deltas)
    return {"ticker": row.ticker, "rank": row.rank, "name": current.get("name") or row.ticker,
            "kind": "signal" if gained or lost or new_candidate or lost_candidate else "score",
            "summary": "Uneinheitliche Veränderungen" if negative and positive else "Stärke verloren" if negative else "Bewertung verbessert",
            "details": details, "tone": "warning" if negative else "good", "new_candidate": new_candidate}


def get_home_changes(*, priority_tickers: list[str], limit: int | None = None) -> dict:
    """Batched persisted comparison; no universe scan or positive-only truncation."""
    clean = sorted({ticker.strip().upper() for ticker in priority_tickers if ticker.strip()})
    with SessionLocal() as db:
        day = db.scalar(select(func.max(DailyStockOpportunity.as_of)).where(DailyStockOpportunity.as_of <= completed_us_market_session().date))
        if day is None:
            return {"as_of": None, "previous_as_of": None, "rows": []}
        previous_day = previous_us_market_session_date(day)
        rows = db.scalars(select(DailyStockOpportunity).where(
            DailyStockOpportunity.as_of == day,
            or_(DailyStockOpportunity.ticker.in_(clean), DailyStockOpportunity.rank <= 3),
        ).order_by(DailyStockOpportunity.ticker)).all()
        old = {row.ticker: row for row in db.scalars(select(DailyStockOpportunity).where(
            DailyStockOpportunity.as_of == previous_day, DailyStockOpportunity.ticker.in_([row.ticker for row in rows]),
        ))} if rows else {}
        changed = [change for row in rows if (change := _relevant_home_change(row, old.get(row.ticker))) is not None]
    return {"as_of": day.isoformat(), "previous_as_of": previous_day.isoformat(),
            "rows": changed if limit is None else changed[:max(1, int(limit))]}
