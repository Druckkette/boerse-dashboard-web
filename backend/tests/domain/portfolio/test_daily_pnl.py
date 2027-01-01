from datetime import UTC, date, datetime
from types import SimpleNamespace

import pytest

from app.repositories.portfolio import _market_quote_date
from app.schemas import PortfolioPosition
from app.services import portfolio


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    class Clock(datetime):
        current = datetime(2026, 10, 7, 8, tzinfo=UTC)

        @classmethod
        def now(cls, tz=None):
            return cls.current

    monkeypatch.setattr(portfolio, 'datetime', Clock)
    return Clock


def row():
    return SimpleNamespace(ticker='AAPL', current_price=110., shares=10., current_price_source='price_cache')


def bar(day, close, fetched=None):
    return SimpleNamespace(date=date.fromisoformat(day), close=close, fetched_at=fetched)


def position(**kwargs):
    return PortfolioPosition(ticker='AAPL', name='Apple', shares=10, entry_price=80, current_price=110,
                             market_value=1100, pnl_pct=37.5, weight_pct=100, status='ok', currency='USD', **kwargs)


@pytest.mark.parametrize('scale', [1, 10])
def test_daily_change_keeps_display_currency_and_quote_units_consistent(scale):
    result = portfolio._position_daily_change(row(), [bar('2026-10-05', 100 * scale), bar('2026-10-06', 110 * scale)])
    assert result['daily_pnl_abs'] == pytest.approx(100)
    assert result['daily_pnl_pct'] == pytest.approx(10)
    assert result['previous_close'] == pytest.approx(100)
    assert result['previous_close_date'] == '2026-10-05'
    assert result['price_as_of'] == '2026-10-06'


@pytest.mark.parametrize('points', [[], [bar('2026-10-06', 110)], [bar('2026-10-02', 100), bar('2026-10-06', 110)],
                                    [bar('2026-10-02', 100), bar('2026-10-05', 110)],
                                    [bar('2026-10-05', 0), bar('2026-10-06', 110)],
                                    [bar('2026-10-05', float('nan')), bar('2026-10-06', 110)],
                                    [bar('2026-10-05', 100, datetime(2026, 10, 5, 15, tzinfo=UTC)), bar('2026-10-06', 110)]])
def test_missing_stale_invalid_or_unfinished_reference_is_not_zero(points):
    assert portfolio._position_daily_change(row(), points) == {}


def test_import_entry_price_is_not_a_market_quote():
    item = row()
    item.current_price_source = 'position_entry'
    assert portfolio._position_daily_change(item, [bar('2026-10-05', 100), bar('2026-10-06', 110)]) == {}


@pytest.mark.parametrize(('day', 'status'), [('2026-10-08', 'stale'), ('2026-10-09', 'current')])
def test_market_quote_freshness_uses_last_completed_session_on_weekend(fixed_clock, day, status):
    fixed_clock.current = datetime(2026, 10, 10, 8, tzinfo=UTC)
    item = row()
    item.current_price_date = _market_quote_date(110, 'yahoo', day)
    assert portfolio._position_quote_status(item) == {'quote_as_of': day, 'quote_status': status}


@pytest.mark.parametrize(('source', 'close'), [('portfolio_import', 110), ('yahoo', 0), ('yahoo', float('nan'))])
def test_cached_import_or_invalid_price_is_not_a_current_market_quote(source, close):
    item = row()
    item.current_price_date = _market_quote_date(close, source, '2026-10-06')
    assert portfolio._position_quote_status(item) == {'quote_status': 'missing'}


def test_london_bank_holiday_uses_friday_reference(fixed_clock):
    fixed_clock.current = datetime(2026, 9, 2, 8, tzinfo=UTC)
    item = row()
    item.ticker = 'ARKK.L'
    result = portfolio._position_daily_change(item, [bar('2026-08-28', 100), bar('2026-09-01', 110)])
    assert result['previous_close_date'] == '2026-08-28'
    assert result['daily_pnl_abs'] == pytest.approx(100)


NOW = datetime(2026, 10, 6, 16, tzinfo=UTC)


def quote(day=6, close=110, hour=15, currency="USD"):
    return SimpleNamespace(date=date(2026, 10, day), close=close, source="yfinance", id="q",
                           fetched_at=datetime(2026, 10, day, hour, tzinfo=UTC), quote_currency=currency)


def holding(ticker="AAPL", shares=10, value=1100, **updates):
    return position(base_market_value=value, quote_as_of="2026-10-06").model_copy(
        update=dict(ticker=ticker, shares=shares, **updates))


def booking(kind, shares, net):
    return SimpleNamespace(ticker="AAPL", shares=shares, net_amount=net, currency="USD",
                           date=NOW.date(), transaction_type=kind)


@pytest.fixture
def calculate(monkeypatch):
    from app.services import portfolio_day as service

    def run(positions, total, trades=(), flows=(), series=None, now=NOW):
        if series is None:
            series = {"AAPL": [quote(5, 100, 21), quote()]}
        monkeypatch.setattr(service.portfolio, "day_bookings", lambda since: (trades, flows))
        monkeypatch.setattr(service.prices, "list_price_bars_for_tickers", lambda *a, **k: series)
        return service.portfolio_day(positions, total, "USD", now, portfolio.TR_EXTERNAL_FLOW_TYPES)
    return run


def test_portfolio_change_uses_weighted_prior_position_value(calculate):
    day = calculate([holding(), holding("MSFT", 20, 3800)], 4900, series={
        "AAPL": [quote(5, 100, 21), quote()], "MSFT": [quote(5, 200, 21), quote(close=190)]})
    assert day.contributions == {"AAPL": 100, "MSFT": -200}
    assert day.previous_value == 5000 and day.provisional
    assert day.fetched_at == quote().fetched_at.isoformat()
    kpi = portfolio._portfolio_daily_change_kpi(day, "USD")
    assert kpi.value == '-100.00 USD'
    assert '-2.00%' in kpi.detail
    assert kpi.tone == 'bad'


def test_incomplete_or_unconvertible_portfolio_does_not_show_partial_total(calculate, monkeypatch):
    from app.services import portfolio_day as service
    monkeypatch.setattr(service, "conversion", lambda unit, base: SimpleNamespace(rate=1) if unit == base else None)
    for series in ([], [quote(5, 100, 15), quote()], [quote(5, 100, 21)], [quote(5, 100, 21, "EUR"), quote()]):
        day = calculate([holding(), holding("MSFT")], 2200, series={"AAPL": [quote(5, 100, 21), quote()], "MSFT": series})
        assert day.missing == ["MSFT"] and day.contributions == {"AAPL": 100}
        assert day.amount is day.percent is day.previous_value is None
        assert portfolio._portfolio_daily_change_kpi(day, "USD").value == "n/a"


def test_cash_and_transactions_are_reconciled(calculate):
    # 8 old shares at 100 plus 1200 cash. Buy 3 at 105 and sell one at 109 net.
    flow = SimpleNamespace(date=NOW.date(), currency="USD", amount=400, flow_type="deposit")
    day = calculate([holding()], 1100 + 1200 - 315 + 109 + 400 - 100,
                    [booking("buy", 3, -315), booking("sell", 1, 109), booking("withdrawal", 0, -100)], [flow])
    assert (day.amount, day.percent, day.previous_value, day.flows) == (94, 4.7, 2000, 300)


def test_same_day_purchase_needs_no_previous_quote(calculate):
    day = calculate([holding()], 2049, [booking("buy", 10, 1051)], series={"AAPL": [quote()]})
    assert (day.amount, day.percent) == (49, 2.45)
    day = calculate([holding(buy_date="2026-10-06", entry_price=107)], 1100)
    assert day.amount == 30 and day.percent is None and day.flows == 1070


def test_closed_position_still_counts(calculate):
    day = calculate([], 1095, [booking("sell", 10, 1095)], series={"AAPL": [quote(5, 100, 21)]})
    assert (day.amount, day.percent) == (95, 9.5)


def test_mixed_currency_uses_fixed_rate_and_does_not_repeat_yesterdays_move(calculate, monkeypatch):
    from app.services import portfolio_day as service
    monkeypatch.setattr(service, "conversion", lambda unit, base: SimpleNamespace(rate=1.2 if unit == "EUR" else 1))
    day = calculate([holding(value=1000, quote_as_of="2026-10-05"), holding("SAP.DE", 10, 1320, currency="EUR")],
                    2520, series={"AAPL": [quote(5, 100, 21)],
                                  "SAP.DE": [quote(5, 100, 17, "EUR"), quote(6, 110, 10, "EUR")]},
                    now=NOW.replace(hour=11))
    assert day.carried == ["AAPL"] and day.contributions == {"AAPL": 0, "SAP.DE": 120}
    assert (day.amount, day.percent) == (120, 5)


def test_weekend_uses_dated_friday_close(calculate):
    day = calculate([holding(quote_as_of="2026-10-09")], 2000,
                    series={"AAPL": [quote(8, 110, 21), quote(9, 110, 21)]}, now=NOW.replace(day=11))
    assert day.date == "2026-10-09" and day.previous_dates == ["2026-10-08"]
    assert day.amount == day.percent == 0 and not day.provisional


def test_dividend_with_share_count_and_fees_affect_income_not_quantity(calculate):
    fee = SimpleNamespace(date=NOW.date(), currency="USD", amount=2, flow_type="fee")
    day = calculate([holding()], 2110, [booking("dividend", 10, 12)], [fee])
    assert day.contributions == {"AAPL": 100, "Barbuchungen": 10}
    assert (day.amount, day.percent) == (110, 5.5)


def test_same_day_import_is_not_an_exchange_reference(calculate):
    prior = quote(5, 95, 22)
    prior.source = "portfolio_import"
    day = calculate([holding()], 1100, series={"AAPL": [prior, quote()]})
    assert day.amount is None and day.missing == ["AAPL"]
