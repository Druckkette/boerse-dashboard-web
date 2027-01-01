from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.domain.stocks.relative_strength import ClosePoint
from app.repositories.relative_strength import RsRatingRow, RsRatingWrite
from app.services import relative_strength as service


def test_computed_refresh_does_not_call_external_rating_import(monkeypatch):
    expected = {"ok": True, "source": "computed", "ratings_count": 5987}
    monkeypatch.setattr(service, "configured_rs_source", lambda: "computed")
    monkeypatch.setattr(service, "refresh_relative_strength_ratings", lambda **kwargs: expected)

    def external_import(**kwargs):
        raise AssertionError("Computed ratings must not download Fred's CSV")

    monkeypatch.setattr(service, "refresh_external_relative_strength_ratings", external_import)
    assert service.refresh_selected_relative_strength_ratings() == expected


def test_refresh_relative_strength_uses_cached_prices_and_persists(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "MIN_FRED_RATINGS", 1)
    stored: list[RsRatingWrite] = []

    def fake_load_cached_prices(tickers: list[str], *, start_date: date):
        assert "SPY" in tickers
        assert start_date < date.today()
        return {
            "SPY": _series(0.0010),
            "NVDA": _series(0.0022),
            "MSFT": _series(0.0012),
            "PLTR": _series(0.0003),
        }

    def fake_upsert(rows: list[RsRatingWrite], *, replace_computed_snapshot=False) -> int:
        assert replace_computed_snapshot
        stored.extend(rows)
        return len(rows)

    def fake_latest(*, limit: int = 100, source: str | None = None):
        return [
            RsRatingRow(
                ticker=row.ticker,
                name=row.ticker,
                date=row.date,
                rating=row.rating,
                score=row.score,
                percentile=row.percentile,
                method=row.method,
                source=row.source,
                universe_size=row.universe_size,
                metadata_json=row.metadata_json,
            )
            for row in sorted(stored, key=lambda item: item.rating, reverse=True)[:limit]
        ]

    from types import SimpleNamespace
    monkeypatch.setattr(service, "load_fred_price_snapshot", lambda day: SimpleNamespace(
        series=fake_load_cached_prices(["SPY"], start_date=date.today()-timedelta(days=430)), metadata={"as_of":str(day)}))
    monkeypatch.setattr(service.market_repository, "load_cached_prices", fake_load_cached_prices)
    monkeypatch.setattr(service, "list_verified_price_jumps", lambda tickers: {})
    monkeypatch.setattr(service.rs_repository, "upsert_rs_ratings", fake_upsert)
    monkeypatch.setattr(service.rs_repository, "list_latest_rs_ratings", fake_latest)

    result = service.refresh_relative_strength_ratings(tickers=["NVDA", "MSFT", "PLTR"], benchmark_ticker="SPY")

    assert result["ok"] is True
    assert result["records_written"] == 3
    assert result["top"][0]["ticker"] == "NVDA"
    assert stored[0].source == "computed"
    assert len({row.date for row in stored}) == 1
    assert all(row.metadata_json["snapshot_date"] == result["as_of"] for row in stored)
    assert all(row.metadata_json["data_as_of"] for row in stored)
    assert stored[0].metadata_json["rs_ema21_last"] is not None
    assert stored[0].metadata_json["rs_sma50_last"] is not None


def test_external_rs_refresh_uses_provider_universe(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict = {}

    def fake_external(*, tickers=None, url=service.DEFAULT_RS_CSV_URL):
        captured["tickers"] = tickers
        return {"ok": True, "source": "csv_latest", "ratings_count": 5910}

    monkeypatch.setattr(service, "refresh_external_relative_strength_ratings", fake_external)
    monkeypatch.setattr(
        service,
        "refresh_relative_strength_ratings",
        lambda **kwargs: {"ok": True, "as_of": "2026-07-30", "ratings_count": 3, "records_written": 3},
    )

    result = service.refresh_selected_relative_strength_ratings(
        tickers=["NVDA", "MSFT"],
        source="csv_latest",
    )

    assert result["ratings_count"] == 5910
    assert result["technical_lines"]["ratings_count"] == 3
    assert captured["tickers"] is None


def test_targeted_rs_line_refresh_enriches_selected_rating_without_changing_rank(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stored = []
    selected = RsRatingRow(
        ticker="TWLO",
        name="Twilio",
        date=date(2026, 9, 2),
        rating=84,
        score=84.0,
        percentile=84.0,
        method="external_csv",
        source="csv_latest",
        universe_size=5910,
        metadata_json={"external_source": "test"},
    )
    monkeypatch.setattr(service, "configured_rs_source", lambda: "csv_latest")
    monkeypatch.setattr(service, "list_verified_price_jumps", lambda tickers: {})
    monkeypatch.setattr(
        service.market_repository,
        "load_cached_prices",
        lambda tickers, start_date: {"TWLO": _series(0.0020), "SPY": _series(0.0010)},
    )
    monkeypatch.setattr(
        service.rs_repository,
        "get_latest_rs_rating",
        lambda ticker, source=None, snapshot_only=False: selected,
    )
    monkeypatch.setattr(
        service.rs_repository,
        "update_rs_line",
        lambda row, metadata: stored.append((row, metadata)) or 1,
    )

    result = service.refresh_relative_strength_line_for_ticker("TWLO")

    assert result["ok"] is True
    assert result["above_21"] is True
    row, metadata = stored[0]
    assert row.rating == 84
    assert row.source == "csv_latest"
    assert metadata["rs_ema21_last"] is not None
    assert metadata["rs_line_data_as_of"] == result["as_of"]


def test_missing_fred_symbol_uses_only_a_current_validated_local_rating(monkeypatch) -> None:
    from dataclasses import replace
    from types import SimpleNamespace

    day = date(2026, 11, 6)
    computed = RsRatingRow("BRK-B", "Berkshire", day, 77, 0.1, 78, "universe_percentile", "computed", 5000,
                           {"price_basis_version": service.RS_PRICE_BASIS_VERSION, "data_as_of": day.isoformat(), "fred_price_as_of": day.isoformat()})
    rows = {"csv_latest": None, "computed": computed}
    monkeypatch.setattr(service, "configured_rs_source", lambda: "csv_latest")
    monkeypatch.setattr(service, "completed_us_market_session", lambda: SimpleNamespace(date=day))

    def latest(ticker, *, source, snapshot_only):
        assert snapshot_only
        return rows[source]

    monkeypatch.setattr(service.rs_repository, "get_latest_rs_rating", latest)
    result = service.get_relative_strength_for_ticker("BRK-B")
    assert result.found and result.source == "computed" and result.item.rating == 77

    rows["csv_latest"] = replace(computed, source="csv_latest", rating=None)
    assert service.get_stock_rs_rating("BRK-B") == computed

    rows["computed"] = replace(computed, date=day - timedelta(days=1))
    assert service.get_stock_rs_rating("BRK-B") is None
    rows["computed"] = replace(computed, metadata_json={})
    assert not service.get_relative_strength_for_ticker("BRK-B").found

    rows["computed"] = computed
    rows["csv_latest"] = replace(computed, source="csv_latest", rating=70)
    result = service.get_relative_strength_for_ticker("BRK-B")
    assert result.source == "csv_latest" and result.item.rating == 70


def test_failed_fred_download_does_not_prevent_own_calculation(monkeypatch) -> None:
    def unavailable(**kwargs):
        raise RuntimeError("CSV unavailable")

    monkeypatch.setattr(service, "refresh_external_relative_strength_ratings", unavailable)
    monkeypatch.setattr(service, "refresh_relative_strength_ratings", lambda **kwargs: {"ok": True, "ratings_count": 40})
    result = service.refresh_selected_relative_strength_ratings(source="csv_latest")
    assert result["partial"] and result["technical_lines"]["ratings_count"] == 40


def test_external_rs_ranking_accepts_configured_csv_source(monkeypatch: pytest.MonkeyPatch) -> None:
    row = RsRatingRow(
        ticker="NVDA",
        name="NVIDIA",
        date=date(2026, 7, 30),
        rating=99,
        score=98.2,
        percentile=99.0,
        method="external_csv",
        source="csv_latest",
        universe_size=5910,
        metadata_json={},
    )
    monkeypatch.setattr(service, "configured_rs_source", lambda: "csv_latest")
    monkeypatch.setattr(service.rs_repository, "ranked_rs_ratings", lambda **kwargs: (5910, [row]))

    result = service.get_relative_strength_ranking(limit=120)

    assert result.source == "csv_latest"
    assert result.total_count == 5910
    assert result.rows[0].ticker == "NVDA"


def test_relative_strength_universe_is_not_truncated_to_5000() -> None:
    tickers = [f"TEST{index}" for index in range(5601)]

    assert service._normalize_tickers(tickers) == tickers


def test_refresh_uses_completed_fresh_adjusted_snapshot_and_separate_technical_cache(monkeypatch) -> None:
    from types import SimpleNamespace
    points = _series(.001)
    cutoff = points[-2].date
    captured = {}
    monkeypatch.setattr(service, "completed_us_market_session", lambda: SimpleNamespace(date=cutoff))
    monkeypatch.setattr(service.market_repository, "load_cached_prices", lambda *a, **kw: {"SPY": points, "TEST": points})
    monkeypatch.setattr(service, "list_verified_price_jumps", lambda tickers: {})
    fresh={"SPY": points[:-1], "TEST": points[:-1]}
    monkeypatch.setattr(service, "load_fred_price_snapshot", lambda day: SimpleNamespace(series=fresh, metadata={"as_of":str(day)}))
    def compute(series, **kwargs):
        assert series is fresh
        captured.update(kwargs)
        assert all(point.date <= cutoff for values in kwargs["technical_series"].values() for point in values)
        return []
    monkeypatch.setattr(service, "compute_relative_strength_ratings", compute)
    service.refresh_relative_strength_ratings(tickers=["TEST"])
    assert "special_distributions" not in captured  # auto_adjust already includes payouts.


def _series(daily_growth: float, *, days: int = 320) -> list[ClosePoint]:
    start = date(2025, 1, 1)
    price = 100.0
    points: list[ClosePoint] = []
    for offset in range(days):
        price *= 1 + daily_growth
        points.append(ClosePoint(date=start + timedelta(days=offset), close=price))
    return points


def test_unavailable_central_settings_do_not_switch_to_computed(monkeypatch):
    def offline():
        raise service.settings_repository.SettingsRepositoryUnavailable("offline")

    monkeypatch.setattr(service.settings_repository, "read_settings", offline)
    assert service.get_relative_strength_ranking().source == "missing"
    assert not service.get_relative_strength_for_ticker("TEST").found
    with pytest.raises(service.RelativeStrengthRepositoryUnavailable):
        service.refresh_selected_relative_strength_ratings()
