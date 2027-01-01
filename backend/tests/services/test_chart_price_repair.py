"""Fresh source validation and cache preservation for targeted chart repairs."""

from dataclasses import replace
from types import SimpleNamespace

from billiard.exceptions import SoftTimeLimitExceeded
import pytest

from app.data_sources.yfinance_client import FetchedPriceBar
from app.services import chart_price_repair as service
from tests.domain.test_chart_patterns import series


@pytest.fixture
def setup(monkeypatch):
    bars = [FetchedPriceBar(**b.__dict__, adj_close=b.close) for b in series([100] * 50)]
    writes, calls = [], []
    monkeypatch.setattr(service, "list_price_bars", lambda *a, **kw: list(bars))

    def fetch(symbol, **kwargs):
        calls.append((symbol, kwargs))
        return list(bars)

    monkeypatch.setattr(service, "fetch_daily_price_bars", fetch)
    monkeypatch.setattr(
        service, "upsert_price_bars", lambda *a, **kw: writes.append((a, kw)) or len(a[1])
    )

    def run(ticker="TEST", symbol=None):
        return service.repair_chart_history(
            ticker, symbol, start_date=bars[0].date, end_date=bars[-1].date
        )

    return SimpleNamespace(bars=bars, calls=calls, writes=writes, run=run)


def test_valid_complete_refresh_writes_without_price_conversion(setup):
    setup.bars[20] = replace(setup.bars[20], stock_split=2, split_adjustment_factor=0.5)
    result = setup.run()
    assert result["ok"] and result["records_written"] == 50
    assert result["split_events"] == {setup.bars[20].date.isoformat(): 2}
    written = setup.writes[0][0][1][20]
    assert written.close == 100 and written.split_adjustment_factor == 0.5
    assert len(setup.calls) == 1 and setup.calls[0][1]["timeout"] == 10


@pytest.mark.parametrize(
    "field,value",
    [("open", None), ("high", 90), ("low", 110), ("close", float("inf")), ("volume", -1)],
)
def test_invalid_fresh_quotes_leave_cache_unchanged(setup, field, value):
    setup.bars[20] = replace(setup.bars[20], **{field: value})
    result = setup.run()
    assert not result["ok"] and result["invalid_records"] == 1
    assert not setup.writes


def test_empty_truncated_and_sparse_histories_never_replace_old_basis(setup, monkeypatch):
    for fetched in [[], setup.bars[-24:], setup.bars[25:], setup.bars[::2]]:
        monkeypatch.setattr(service, "fetch_daily_price_bars", lambda *a, **kw: fetched)
        result = setup.run()
        assert not result["ok"] and not setup.writes


def test_duplicate_fresh_dates_are_not_silently_deduplicated(setup):
    setup.bars.append(setup.bars[-1])
    result = setup.run()
    assert result["invalid_records"] == 1 and not setup.writes


def test_persisting_jump_is_reported_without_adjusting_prices(setup):
    setup.bars[25:] = [replace(b, open=200, high=201, low=199, close=200) for b in setup.bars[25:]]
    result = setup.run()
    assert not result["ok"] and result["fresh_jump_verified"]
    assert result["records_written"] == 50
    assert setup.writes[0][0][1][25].close == 200


def test_smaller_confirmed_real_jump_is_recorded_to_avoid_repair_loop(setup):
    setup.bars[25:] = [replace(b, open=150, high=151, low=149, close=150) for b in setup.bars[25:]]
    result = setup.run()
    assert result["records_written"] == 50
    assert result["extreme_jump_dates"] == [setup.bars[25].date.isoformat()]
    assert setup.writes[0][1]["verified_jump_dates"] == result["extreme_jump_dates"]


def test_unadjusted_two_for_one_split_cannot_be_verified_as_real_loss(setup):
    setup.bars[25:] = [replace(b, open=50, high=51, low=49, close=50) for b in setup.bars[25:]]
    setup.bars[25] = replace(setup.bars[25], stock_split=2)
    result = setup.run()
    assert result["reason_code"] == "split_unconfirmed"
    assert not setup.writes


def test_provider_error_rate_limit_and_worker_interrupt_are_distinct(setup, monkeypatch):
    for exc, code in [
        (RuntimeError("private-token=never-return"), "provider_error"),
        (RuntimeError("429 Too Many Requests"), "rate_limited"),
    ]:

        def fail(*a, **kw):
            raise exc

        monkeypatch.setattr(service, "fetch_daily_price_bars", fail)
        result = setup.run()
        assert result["reason_code"] == code and "private-token" not in str(result)
        assert not setup.writes

    def interrupted(*a, **kw):
        raise SoftTimeLimitExceeded()

    monkeypatch.setattr(service, "fetch_daily_price_bars", interrupted)
    with pytest.raises(SoftTimeLimitExceeded):
        setup.run()


def test_hong_kong_alias_preserves_explicit_different_mapping(setup):
    setup.run("2318-HK", "2318-HK")
    assert setup.calls[-1][0] == "2318.HK"
    setup.run("2318-HK", "9999.HK")
    assert setup.calls[-1][0] == "9999.HK"


def test_repository_failure_propagates_instead_of_becoming_provider_failure(setup, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(service, "upsert_price_bars", fail)
    with pytest.raises(RuntimeError, match="database unavailable"):
        setup.run()


def test_basis_change_must_also_cover_quotes_older_than_chart_window(setup, monkeypatch):
    old = list(setup.bars)
    fresh = [replace(b, open=25, high=26, low=24, close=25, adj_close=25) for b in old]
    calls = []

    def incomplete(symbol, **kwargs):
        calls.append(kwargs)
        return fresh[10:]

    monkeypatch.setattr(service, "fetch_daily_price_bars", incomplete)
    result = service.repair_chart_history("TEST", start_date=old[10].date, end_date=old[-1].date)
    assert calls[0]["start"] == old[0].date
    assert not result["ok"] and not setup.writes
    monkeypatch.setattr(service, "fetch_daily_price_bars", lambda *a, **kw: fresh)
    result = service.repair_chart_history("TEST", start_date=old[10].date, end_date=old[-1].date)
    assert result["ok"] and result["records_written"] == 50
    assert all(b.close == 25 for b in setup.writes[-1][0][1])


def test_new_history_must_confirm_the_reported_split(setup, monkeypatch):
    day = setup.bars[-1].date
    monkeypatch.setattr(service, "fetch_daily_price_bars", lambda *a, **kw: setup.bars)
    result = service.repair_chart_history("TEST", start_date=setup.bars[0].date, end_date=day,
                                          expected_splits={day.isoformat(): 0.0125})
    assert result["reason_code"] == "split_unconfirmed"
    assert not setup.writes


def test_existing_quote_after_analysis_cutoff_must_share_the_new_basis(setup, monkeypatch):
    old = list(setup.bars)
    calls = []
    fresh = [replace(b, open=25, high=26, low=24, close=25, adj_close=25) for b in old]

    def fetch(symbol, **kwargs):
        calls.append(kwargs)
        return fresh

    monkeypatch.setattr(service, "fetch_daily_price_bars", fetch)
    result = service.repair_chart_history("TEST", start_date=old[0].date, end_date=old[-2].date)
    assert result["ok"] and result["records_written"] == 50
    assert calls[0]["end"] > old[-1].date


def test_sixty_percent_movement_is_persisted_as_verified_real_price_move(setup):
    setup.bars[25:] = [replace(b, open=160, high=161, low=159, close=160) for b in setup.bars[25:]]
    result = setup.run()
    assert result["records_written"] == 50
    assert result["extreme_jump_dates"] == [setup.bars[25].date.isoformat()]
