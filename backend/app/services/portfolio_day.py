"""One session's P&L in the snapshot currency, including cash in the denominator."""
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from math import isfinite

from app.domain.portfolio.cash import cash_flow_sign
from app.domain.portfolio.trade_republic import NON_SHARE_TYPES, normalize_transaction_type
from app.repositories import portfolio, prices
from app.schemas import PortfolioDay, PortfolioPosition
from app.services.fx import yahoo_quote_currency
from app.services.market_calendar import (
    daily_bar_is_final, expected_ticker_market_session, previous_ticker_market_session_date,
)
from app.services.money import conversion, money_sum, rounded_money


def _quote(bars, day):
    # Same precedence as list_open_positions. An import or entry is never a close.
    candidates = [b for b in bars if b.date == day and b.source != "portfolio_import" and b.close is not None]
    bar = max(candidates, key=lambda b: (b.fetched_at or datetime.min.replace(tzinfo=UTC), b.id), default=None)
    if bar is None or not isfinite(bar.close) or bar.close <= 0:
        return None
    return bar


def portfolio_day(positions: list[PortfolioPosition], total: float, currency: str, now: datetime,
                  external_types: set[str]) -> PortfolioDay | None:
    try:
        bookings, flows = portfolio.day_bookings(now.date() - timedelta(days=14))
        held = defaultdict(list)
        for position in positions:
            held[position.ticker].append(position)
        sessions = {t: expected_ticker_market_session(t, now) for t in held}
        # Old sales on another exchange must not advance the comparison date.
        for b in bookings:
            if b.ticker and b.transaction_type == "sell" and b.ticker not in sessions:
                session = expected_ticker_market_session(b.ticker, now)
                if b.date >= session.date:
                    sessions[b.ticker] = session
        if not sessions:
            return None
        day = max(s.date for s in sessions.values())
        bookings = [b for b in bookings if b.date >= day]
        symbols = set(held) | {b.ticker for b in bookings if b.ticker and b.transaction_type in {"buy", "sell"}}
        if not symbols:
            return None
        bars = prices.list_price_bars_for_tickers(symbols, start_date=day - timedelta(days=14))
    except (portfolio.PortfolioRepositoryUnavailable, prices.PriceRepositoryUnavailable):
        return None

    @lru_cache(maxsize=None)
    def rate(unit):
        fx = conversion(unit, currency)
        return fx.rate if fx else None

    missing, carried, dates, times = set(), [], set(), []
    income, external = [], []
    trades = defaultdict(list)
    for b in bookings:
        kind = normalize_transaction_type(b.transaction_type)
        fx = rate(b.currency)
        if not fx or b.net_amount is None:
            missing.add(b.ticker or "Cash")
        elif kind in external_types:
            external.append(b.net_amount * fx)
        elif kind in {"buy", "sell"} and b.ticker and b.date == day and b.shares > 0:
            sign = 1 if kind == "buy" else -1
            net = -abs(b.net_amount) if kind == "buy" else b.net_amount
            trades[b.ticker].append((sign * b.shares, net * fx))
        elif kind not in NON_SHARE_TYPES:
            # E.g. a transfer, split or a trade after the latest session.
            missing.add(b.ticker or "Buchung")
        else:
            (external if b.date > day else income).append(b.net_amount * fx)
    for flow in flows:
        if flow.date < day:
            continue
        fx = rate(flow.currency)
        if not fx:
            missing.add("Cash")
            continue
        target = external if flow.date > day or flow.flow_type in {"deposit", "withdrawal", "other"} else income
        target.append(cash_flow_sign(flow.flow_type) * flow.amount * fx)

    contributions = {}
    provisional = False
    for ticker in sorted(symbols):
        lots = held[ticker]
        session = sessions.get(ticker) or expected_ticker_market_session(ticker, now)
        reference = previous_ticker_market_session_date(ticker, day)
        series = bars.get(ticker, [])
        # Reverse today's buys and sells to recover the quantity held overnight.
        old_shares = money_sum(p.shares for p in lots) - money_sum(q for q, _ in trades[ticker])
        trade_cash = money_sum(c for _, c in trades[ticker])
        if not trades[ticker]:
            for p in lots:
                if p.buy_date == day.isoformat() and p.entry_price > 0 and rate(p.currency):
                    # A manual opening without a corresponding cash booking.
                    cost = p.shares * p.entry_price * rate(p.currency)
                    old_shares -= p.shares
                    trade_cash -= cost
                    external.append(cost)
                elif p.buy_date and p.buy_date >= day.isoformat():
                    missing.add(ticker)
        if old_shares < -1e-8 or any(p.shares <= 0 or p.base_market_value is None
                                    or p.quote_as_of != session.date.isoformat() for p in lots):
            missing.add(ticker)
            continue
        current = money_sum(p.base_market_value for p in lots)
        if lots:
            latest = _quote(series, session.date)
            if (not latest or not latest.fetched_at or not session.open_at or not session.close_at
                    or not session.open_at <= latest.fetched_at <= now):
                missing.add(ticker)
                continue
            if session.date == day:
                times.append(latest.fetched_at)
                provisional |= latest.fetched_at < session.close_at
            else:
                carried.append(ticker)
        prior = 0.0
        if old_shares > 1e-8:
            dates.add(reference.isoformat())
            bar = _quote(series, reference)
            if (not bar or (bar.fetched_at and bar.fetched_at > now)
                    or not daily_bar_is_final(reference, bar.fetched_at, ticker=ticker, now=now)):
                missing.add(ticker)
                continue
            unit = portfolio._quote_unit(bar.source, bar.quote_currency, "") or yahoo_quote_currency(ticker)
            fx = rate(unit)
            if not fx:
                missing.add(ticker)
                continue
            # Reuse the exact rate implicit in the displayed valuation when
            # both quotes use the same units (including minor currency units).
            if lots and (portfolio._quote_unit(latest.source, latest.quote_currency, "")
                         or yahoo_quote_currency(ticker)) == unit:
                fx = current / (money_sum(p.shares for p in lots) * latest.close)
            prior = old_shares * bar.close * fx
        if ticker not in missing:
            contributions[ticker] = current + trade_cash - prior

    if income:
        contributions["Barbuchungen"] = money_sum(income)
    result = PortfolioDay(date=day.isoformat(), previous_dates=sorted(dates),
                          fetched_at=min(times).isoformat() if times else None, provisional=provisional,
                          contributions={k: rounded_money(v) for k, v in contributions.items()},
                          missing=sorted(missing), carried=carried)
    if not missing:
        change = money_sum(contributions.values())
        baseline = total - change - money_sum(external)
        result.previous_value = rounded_money(baseline)
        result.flows = rounded_money(money_sum(external))
        result.amount = rounded_money(change)
        result.percent = round(change / baseline * 100, 2) if baseline > 0.005 else None
    return result
